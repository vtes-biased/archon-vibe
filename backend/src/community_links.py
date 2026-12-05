"""The rules a community link obeys, whoever writes it: its owner, a moderator,
or an official filing it for a member."""

import asyncio
import hashlib
import logging
import os
from collections.abc import Sequence
from datetime import UTC, datetime

import msgspec
from archon_engine import PyEngine
from litestar.exceptions import HTTPException

from . import db, permissions
from .broadcast import broadcast_precomputed
from .link_preview import LinkPreviewError, fetch_link_image, link_is_gone
from .models import (
    LINK_BARE_NAMES,
    LINK_DEFAULT_PLACEMENT,
    LINK_MEDIA,
    CommunityLink,
    CommunityLinkType,
    LinkModeration,
    LinkPlacement,
    User,
)

logger = logging.getLogger(__name__)

_engine = PyEngine()

MAX_LANGUAGES = 5
MAX_NOTE = 80


class CommunityLinkInput(msgspec.Struct):
    type: str
    url: str
    label: str = ""
    note: str = ""
    languages: list[str] = []
    country: str | None = None
    state: str | None = None
    placement: str | None = None


def link_key(url: str) -> str:
    return _engine.community_link_key(url)


async def record_hides(
    saved: list[CommunityLink], removed: Sequence[CommunityLink] = ()
) -> None:
    """Call after the save: `hidden_links` follows the saved links' state, and
    keeps a removed link's hide for when it comes back."""
    hidden = {
        link_key(link.url)
        for link in [*saved, *removed]
        if link.moderation is LinkModeration.HIDDEN
    }
    shown = {link_key(link.url) for link in saved} - hidden
    await db.record_link_hides(sorted(hidden), sorted(shown))


def thumbnail_key(url: str) -> str:
    return hashlib.sha256(link_key(url).encode()).hexdigest()[:20]


def kept_thumbnail(link: CommunityLink) -> CommunityLink:
    if placement_of(link) is LinkPlacement.CONTENT:
        return link
    return msgspec.structs.replace(link, thumbnail=None)


def needs_thumbnail(link: CommunityLink) -> bool:
    return placement_of(link) is LinkPlacement.CONTENT and not link.thumbnail


UNJUDGED = frozenset(
    {
        CommunityLinkType.FACEBOOK,
        CommunityLinkType.INSTAGRAM,
        CommunityLinkType.REDDIT,
        CommunityLinkType.X,
        CommunityLinkType.WHATSAPP,
    }
)
CHECKS_ENABLED = os.getenv("LINK_CHECKS_ENABLED", "true").lower() == "true"
_checking = asyncio.Semaphore(8)
_following: set[asyncio.Task] = set()


def follow_up(
    owner_uid: str, thumbnails: list[str], checks: list[CommunityLink]
) -> None:
    """Call after the save that wrote these links, never before it."""
    if not CHECKS_ENABLED:
        checks = []
    if not thumbnails and not checks:
        return
    task = asyncio.create_task(_follow_up(owner_uid, thumbnails, checks))
    _following.add(task)
    task.add_done_callback(_following.discard)


async def refresh_and_prune_thumbnails() -> None:
    for holder in await db.get_community_link_holders():
        urls = [link.url for link in holder.community_links if needs_thumbnail(link)]
        if urls:
            await _follow_up(holder.uid, urls, [])
    keep = [
        thumbnail_key(link.url)
        for holder in await db.get_community_link_holders()
        for link in holder.community_links
        if link.thumbnail
    ]
    dropped = await db.prune_link_thumbnails(keep)
    if dropped:
        logger.info(f"Pruned {dropped} unused link thumbnails")


async def check_all_links() -> None:
    await asyncio.gather(
        *(
            _follow_up(holder.uid, [], holder.community_links)
            for holder in await db.get_community_link_holders()
        )
    )


async def _is_failing(link: CommunityLink) -> bool:
    if link.type in UNJUDGED:
        return False
    async with _checking:
        failing = await link_is_gone(link.url)
    if failing:
        logger.info(f"{link.url} does not answer")
    return failing


async def _follow_up(
    owner_uid: str, thumbnails: list[str], checks: list[CommunityLink]
) -> None:
    paths: dict[str, str] = {}
    for url in thumbnails:
        try:
            image = await fetch_link_image(url)
        except LinkPreviewError as e:
            logger.info(f"No thumbnail for {url}: {e}")
            continue
        if image is None:
            continue
        key = thumbnail_key(url)
        await db.upsert_link_thumbnail(key, image)
        version = int(datetime.now(UTC).timestamp() * 1000)
        paths[url] = f"/api/link-thumbnails/{key}?v={version}"
    verdicts = await asyncio.gather(*(_is_failing(link) for link in checks))
    failing = {
        link.url: verdict for link, verdict in zip(checks, verdicts, strict=True)
    }
    if not paths and not failing:
        return
    # Re-read after the fetches: an edit saved meanwhile must not be reverted.
    owner = await db.get_user_by_uid(owner_uid)
    if owner is None:
        return
    now = datetime.now(UTC)
    links = [_followed(link, paths, failing, now) for link in owner.community_links]
    if links == owner.community_links:
        return
    owner.community_links = links
    owner.modified = now
    broadcast_precomputed(await db.save_user(owner))


def _followed(
    link: CommunityLink,
    paths: dict[str, str],
    failing: dict[str, bool],
    now: datetime,
) -> CommunityLink:
    if link.url in paths and needs_thumbnail(link):
        link = msgspec.structs.replace(link, thumbnail=paths[link.url])
    if link.url in failing:
        since = (link.unreachable_since or now) if failing[link.url] else None
        link = msgspec.structs.replace(link, unreachable_since=since)
    return link


def placement_of(link: CommunityLink) -> LinkPlacement:
    return link.placement or LINK_DEFAULT_PLACEMENT[link.type]


async def claimed_by(urls: list[str], owner_uid: str) -> tuple[str, User] | None:
    """The first of `urls` another member already lists, with that member."""
    keys = {link_key(url): url for url in urls}
    if not keys:
        return None
    for holder in await db.get_community_link_holders():
        if holder.uid == owner_uid:
            continue
        for link in holder.community_links:
            if (url := keys.get(link_key(link.url))) is not None:
                return url, holder
    return None


def refuse_claimed(claim: tuple[str, User] | None) -> None:
    if claim is not None:
        raise HTTPException(
            status_code=409,
            detail=f"{claim[0]} is already shared by {claim[1].name}",
        )


def moderation_for(
    actor: User,
    state: str,
    country: str | None,
    current: LinkModeration | None,
    target_uid: str,
    url: str,
) -> LinkModeration | None:
    if state == "global":
        allowed = permissions.can_promote_link_global(actor)
    elif state == "national":
        allowed = permissions.can_promote_link_national(actor, country)
    elif state in ("none", "hidden"):
        allowed = permissions.can_moderate_link(actor, country)
    else:
        raise HTTPException(status_code=422, detail=f"Invalid moderation: {state}")
    if not allowed:
        raise HTTPException(
            status_code=403,
            detail=f"You don't have the authority to set a link {state} in {country}",
        )
    if state == (current.value if current else "none"):
        return current
    logger.info(f"{actor.uid} moderated {target_uid}'s {url} ({country}) to {state}")
    return None if state == "none" else LinkModeration(state)


def country_and_moderation(
    actor: User,
    where: LinkPlacement,
    raw_country: str | None,
    state: str | None,
    prior: CommunityLink | None,
    owner: User,
    url: str,
    hidden: bool = False,
) -> tuple[str | None, LinkModeration | None]:
    """The country and moderation a link is saved with; `hidden` says a
    moderator hid this address before."""
    if prior:
        current = prior.moderation
    else:
        current = LinkModeration.HIDDEN if hidden else None
    if where is LinkPlacement.PROFILE:
        if state in ("national", "global"):
            raise HTTPException(
                status_code=422,
                detail="A link listed on its owner's profile only cannot be pinned",
            )
        if current is not LinkModeration.HIDDEN:
            current = None
        if state is None:
            return None, current
        return None, moderation_for(
            actor, state, owner.country, current, owner.uid, url
        )

    if where is LinkPlacement.CHANNEL:
        country = validated_country(
            raw_country, (prior and prior.country) or owner.country
        )
        if state is None:
            return country, current
        return country, moderation_for(actor, state, country, current, owner.uid, url)

    pinned_in = None
    if current is LinkModeration.NATIONAL:
        pinned_in = (prior and prior.country) or owner.country
    if state is None:
        return pinned_in, current
    sits_in = pinned_in or owner.country
    lands_in = sits_in
    if state == "national" and current is not LinkModeration.NATIONAL:
        if current is not None and not permissions.can_moderate_link(actor, sits_in):
            raise HTTPException(
                status_code=403,
                detail=f"Only a moderator in {sits_in} can pin a {current.value} link",
            )
        lands_in = validated_country(actor.country, None)
    elif state == "national" and not permissions.can_promote_link_national(
        actor, pinned_in
    ):
        raise HTTPException(
            status_code=403, detail=f"This link is already pinned in {pinned_in}"
        )
    mod = moderation_for(actor, state, lands_in, current, owner.uid, url)
    return (lands_in if mod is LinkModeration.NATIONAL else None), mod


def build_link(
    actor: User,
    owner: User,
    data: CommunityLinkInput,
    prior: CommunityLink | None,
    hidden: bool = False,
) -> CommunityLink:
    link_type = validated_type(data.type)
    if not data.url.startswith(("http://", "https://")):
        raise HTTPException(status_code=422, detail=f"Invalid URL: {data.url}")
    where = validated_placement(data.placement, link_type, prior)
    languages = validated_languages(data.languages, where, prior)
    country, mod = country_and_moderation(
        actor, where, data.country, data.state, prior, owner, data.url, hidden
    )
    return kept_thumbnail(
        CommunityLink(
            type=link_type,
            url=data.url,
            label=validated_label(data.label, prior),
            note=validated_note(data.note),
            thumbnail=prior.thumbnail if prior else None,
            unreachable_since=prior.unreachable_since if prior else None,
            languages=languages,
            country=country,
            moderation=mod,
            placement=where,
        )
    )


def validated_type(raw: str) -> CommunityLinkType:
    try:
        return CommunityLinkType(raw)
    except ValueError:
        raise HTTPException(
            status_code=422, detail=f"Invalid link type: {raw}"
        ) from None


def validated_placement(
    raw: str | None, link_type: CommunityLinkType, prior: CommunityLink | None
) -> LinkPlacement:
    if raw is None:
        if prior is not None and prior.type == link_type:
            return placement_of(prior)
        return LINK_DEFAULT_PLACEMENT[link_type]
    try:
        where = LinkPlacement(raw)
    except ValueError:
        raise HTTPException(
            status_code=422, detail=f"Invalid placement: {raw}"
        ) from None
    if where is LinkPlacement.CONTENT and LINK_MEDIA[link_type] is None:
        raise HTTPException(
            status_code=422, detail=f"A {link_type.value} link cannot be content"
        )
    return where


def validated_label(raw: str, prior: CommunityLink | None) -> str:
    label = raw.strip()
    if prior is not None and label == prior.label:
        return label
    if not label or label.casefold() in LINK_BARE_NAMES:
        raise HTTPException(
            status_code=422, detail="Give the link a name people will recognise"
        )
    return label


def validated_note(raw: str) -> str:
    note = raw.strip()
    if len(note) > MAX_NOTE:
        raise HTTPException(
            status_code=422, detail=f"Keep the note under {MAX_NOTE} characters"
        )
    return note


def validated_languages(
    languages: list[str], where: LinkPlacement, prior: CommunityLink | None
) -> list[str]:
    if len(languages) > MAX_LANGUAGES:
        raise HTTPException(
            status_code=422, detail=f"Maximum {MAX_LANGUAGES} languages per link"
        )
    for lang in languages:
        if not (len(lang) == 2 and lang.isascii() and lang.islower()):
            raise HTTPException(
                status_code=422, detail=f"Invalid language code: {lang}"
            )
    # A language-less content link predating the rule may be resubmitted
    # unchanged, so one legacy entry cannot block every later edit.
    grandfathered = prior is not None and placement_of(prior) is LinkPlacement.CONTENT
    if where is LinkPlacement.CONTENT and not languages and not grandfathered:
        raise HTTPException(
            status_code=422, detail="A content link must declare a language"
        )
    return languages


def validated_country(raw: str | None, fallback: str | None) -> str:
    country = (raw or fallback or "").upper()
    if not country:
        raise HTTPException(
            status_code=422,
            detail="A community link needs a country",
        )
    if not (len(country) == 2 and country.isascii() and country.isalpha()):
        raise HTTPException(status_code=422, detail=f"Invalid country: {raw}")
    return country
