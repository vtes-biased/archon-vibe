"""Profile endpoints: /me GET, /me PATCH, password change, calendar token."""

import os
import secrets
import time
from datetime import UTC, datetime
from typing import Annotated, Literal

import msgspec
from argon2 import PasswordHasher
from litestar import Request, Response, delete, get, patch, post, put
from litestar.exceptions import HTTPException
from litestar.params import FromPath, FromQuery

from ... import permissions
from ...broadcast import broadcast_precomputed
from ...community_links import (
    CommunityLinkInput,
    build_link,
    claimed_by,
    follow_up,
    link_key,
    needs_thumbnail,
    placement_of,
    record_hides,
    refuse_claimed,
)
from ...db import (
    delete_auth_method_unless_last,
    delete_transient_token,
    get_agenda,
    get_auth_methods_for_user,
    get_calendar_token,
    get_hidden_link_keys,
    get_tournament_by_uid,
    get_transient_token,
    save_user,
    set_agenda_entry,
    update_auth_method,
)
from ...geonames import stored_country
from ...link_preview import LinkPreviewError, fetch_link_title, tidy_title
from ...middleware.auth import get_current_user
from ...models import AuthMethodType, LinkModeration, LinkPlacement

encoder = msgspec.json.Encoder()
ph = PasswordHasher()

_UNREACHABLE = (
    "An NC or Prince must stay reachable: keep a contact email, a phone number "
    "or a linked Discord login"
)


class ProfileUpdateRequest(msgspec.Struct):
    name: str | None = None
    nickname: str | None = None
    country: str | None = None
    city: str | None = None
    city_geoname_id: int | None = None
    contact_email: str | None = None
    contact_phone: str | None = None
    phone_is_whatsapp: bool | None = None
    community_links: list[CommunityLinkInput] | None = None


class PasswordChangeRequest(msgspec.Struct):
    password: Annotated[str, msgspec.Meta(min_length=8)]


async def _auth_methods_info(user_uid: str) -> list[dict]:
    return [
        {
            "uid": m.uid,
            "type": m.method_type.value,
            "identifier": m.identifier,
            "verified": m.verified,
            "username": m.username,
            "created_at": m.created_at,
            "last_used_at": m.last_used_at,
        }
        for m in await get_auth_methods_for_user(user_uid)
    ]


@get("/me")
async def get_me(request: Request) -> Response:
    current_user = await get_current_user(request)
    user = current_user

    user.calendar_token = await get_calendar_token(user.uid)
    user.agenda_hidden, user.agenda_added = await get_agenda(user.uid)

    response_data = {
        "user": msgspec.to_builtins(user),
        "auth_methods": await _auth_methods_info(user.uid),
    }
    return Response(
        content=encoder.encode(response_data),
        media_type="application/json",
    )


@patch("/me")
async def update_current_user(
    request: Request,
    data: ProfileUpdateRequest,
) -> Response:
    current_user = await get_current_user(request)
    user = current_user
    before = msgspec.structs.replace(user)

    if data.name is not None:
        user.name = data.name
    if data.nickname is not None:
        user.nickname = data.nickname if data.nickname else None
    if data.country is not None:
        new_country = stored_country(data.country)
        if data.country and new_country is None:
            raise HTTPException(
                status_code=422, detail=f"Invalid country: {data.country}"
            )
        # An NC/Prince can't change their own country: it scopes their FULL-data
        # overlay, so a self-edit would be an unauthorized scope change.
        if new_country != user.country and not permissions.can_change_country(
            user, user
        ):
            raise HTTPException(
                status_code=403,
                detail="An NC or Prince cannot change their own country; "
                "it must be changed by IC (or the country's NC for a Prince).",
            )
        user.country = new_country
    if data.city is not None:
        user.city = data.city if data.city else None
        if not data.city:
            user.city_geoname_id = None
    if data.city_geoname_id is not None:
        user.city_geoname_id = data.city_geoname_id if data.city_geoname_id else None
    if data.contact_email is not None:
        user.contact_email = data.contact_email if data.contact_email else None
    if data.contact_phone is not None:
        user.contact_phone = data.contact_phone if data.contact_phone else None
    if permissions.breaks_contact_floor(before, user):
        raise HTTPException(status_code=422, detail=_UNREACHABLE)
    if data.phone_is_whatsapp is not None:
        user.phone_is_whatsapp = data.phone_is_whatsapp
    if data.community_links is not None:
        if not user.vekn_id:
            raise HTTPException(
                status_code=403,
                detail="VEKN membership required to add community links",
            )
        is_official = permissions.is_official(user)
        max_links = 10 if is_official else 5
        if len(data.community_links) > max(max_links, len(user.community_links)):
            raise HTTPException(
                status_code=422,
                detail=f"Maximum {max_links} community links allowed",
            )
        keys = [link_key(link.url) for link in data.community_links]
        if len(set(keys)) < len(keys):
            raise HTTPException(
                status_code=422, detail="You already have a link to this address"
            )
        existing_by_url = {existing.url: existing for existing in user.community_links}
        held = {link_key(existing.url) for existing in user.community_links}
        added = [
            link.url
            for link, key in zip(data.community_links, keys, strict=True)
            if key not in held
        ]
        refuse_claimed(await claimed_by(added, user.uid))
        before = user.community_links
        hidden = await get_hidden_link_keys(keys) | {
            link_key(link.url)
            for link in before
            if link.moderation is LinkModeration.HIDDEN
        }
        links = [
            build_link(user, user, link, existing_by_url.get(link.url), key in hidden)
            for link, key in zip(data.community_links, keys, strict=True)
        ]
        user.community_links = links
        fetch = [
            link.url
            for link in links
            if needs_thumbnail(link)
            and (
                (prior := existing_by_url.get(link.url)) is None
                or placement_of(prior) is not LinkPlacement.CONTENT
            )
        ]

    user.modified = datetime.now(UTC)

    bd = await save_user(user)
    broadcast_precomputed(bd)
    if data.community_links is not None:
        kept = {link.url for link in user.community_links}
        await record_hides(
            user.community_links, [link for link in before if link.url not in kept]
        )
        follow_up(
            user.uid,
            [url for url in fetch if not _fetch_quota_exceeded(user.uid)],
            [
                link
                for link in user.community_links
                if link.url not in existing_by_url
                and not _fetch_quota_exceeded(user.uid)
            ],
        )

    user.calendar_token = await get_calendar_token(user.uid)
    user.agenda_hidden, user.agenda_added = await get_agenda(user.uid)

    response_data = {
        "user": msgspec.to_builtins(user),
        "auth_methods": await _auth_methods_info(user.uid),
    }
    return Response(
        content=encoder.encode(response_data),
        media_type="application/json",
    )


@post("/me/password", status_code=204)
async def change_password(
    request: Request,
    data: PasswordChangeRequest,
) -> None:
    current_user = await get_current_user(request)
    auth_methods = await get_auth_methods_for_user(current_user.uid)
    # An account merge carries every absorbed login over, so a member can hold
    # more than one email credential — all of them are theirs to sign in with.
    email_auths = [m for m in auth_methods if m.method_type == AuthMethodType.EMAIL]
    if not email_auths:
        raise HTTPException(
            status_code=404,
            detail="No email login to change. Set one up from your profile first.",
        )

    now = datetime.now(UTC)
    password_hash = ph.hash(data.password)
    for email_auth in email_auths:
        await update_auth_method(
            msgspec.structs.replace(
                email_auth, modified=now, credential_hash=password_hash
            )
        )


@delete("/me/methods/{method_uid:str}", status_code=204)
async def remove_auth_method(method_uid: FromPath[str], request: Request) -> None:
    current_user = await get_current_user(request)
    methods = await get_auth_methods_for_user(current_user.uid)
    target = next((m for m in methods if m.uid == method_uid), None)
    if target is None:
        raise HTTPException(status_code=404, detail="Login method not found")
    if target.method_type == AuthMethodType.EMAIL:
        raise HTTPException(status_code=422, detail="An email login cannot be removed")
    if (
        target.method_type == AuthMethodType.DISCORD
        and target.identifier == current_user.discord_id
        and not any(
            m.method_type == AuthMethodType.DISCORD and m.uid != target.uid
            for m in methods
        )
        and permissions.breaks_contact_floor(
            current_user, msgspec.structs.replace(current_user, discord_id=None)
        )
    ):
        raise HTTPException(status_code=409, detail=_UNREACHABLE)
    removed, remaining = await delete_auth_method_unless_last(
        current_user.uid, method_uid
    )
    if removed is None:
        raise HTTPException(status_code=409, detail="This is your last way to sign in")
    if removed.method_type != AuthMethodType.DISCORD:
        return

    stored = await get_transient_token(f"discord_rc:{current_user.uid}")
    if (
        stored
        and stored.get("discord_id", current_user.discord_id) == removed.identifier
    ):
        await delete_transient_token(f"discord_rc:{current_user.uid}")
    if current_user.discord_id != removed.identifier:
        return
    successor = max(
        (m for m in remaining if m.method_type == AuthMethodType.DISCORD),
        key=lambda m: (
            m.last_used_at or m.created_at or datetime.min.replace(tzinfo=UTC)
        ),
        default=None,
    )
    user = msgspec.structs.replace(
        current_user,
        modified=datetime.now(UTC),
        discord_id=successor.identifier if successor else None,
        contact_discord=successor.username if successor else None,
    )
    broadcast_precomputed(await save_user(user))


# In-process (per-worker) quota on a member's fetches of addresses they typed:
# link titles, new content links' preview images and new links' first check.
# Generous enough to add a full set of links in one sitting.
_FETCH_BURST = 15
_FETCH_DAILY_CAP = 150
_fetch_calls: dict[str, list[float]] = {}


def _fetch_quota_exceeded(user_uid: str) -> bool:
    now = time.monotonic()
    times = [t for t in _fetch_calls.get(user_uid, []) if now - t < 86400]
    exceeded = (
        len(times) >= _FETCH_DAILY_CAP
        or len([t for t in times if now - t < 60]) >= _FETCH_BURST
    )
    if not exceeded:
        times.append(now)
    _fetch_calls[user_uid] = times
    return exceeded


@get("/me/link-title")
async def read_link_title(url: FromQuery[str], request: Request) -> Response:
    """Suggest a label for a community link from the target's own title."""
    current_user = await get_current_user(request)
    if not current_user.vekn_id:
        raise HTTPException(
            status_code=403, detail="VEKN membership required to add community links"
        )
    if _fetch_quota_exceeded(current_user.uid):
        raise HTTPException(
            status_code=429, detail="Too many link lookups — try again in a minute"
        )
    try:
        title = tidy_title(await fetch_link_title(url))
    except LinkPreviewError as e:
        raise HTTPException(status_code=422, detail=str(e)) from None
    return Response(
        content=encoder.encode({"title": title}), media_type="application/json"
    )


class AgendaEntryRequest(msgspec.Struct):
    entry: Literal["hidden", "added"] | None = None


@put("/me/agenda/{tournament_uid:str}")
async def set_agenda(
    tournament_uid: FromPath[str], request: Request, data: AgendaEntryRequest
) -> Response:
    current_user = await get_current_user(request)
    if not current_user.vekn_id:
        raise HTTPException(status_code=403, detail="VEKN membership required")
    if data.entry is not None:
        tournament = await get_tournament_by_uid(tournament_uid)
        if tournament is None or tournament.deleted_at is not None:
            raise HTTPException(status_code=404, detail="Tournament not found")
    hidden, added = await set_agenda_entry(current_user.uid, tournament_uid, data.entry)
    user = current_user
    user.modified = datetime.now(UTC)
    broadcast_precomputed(await save_user(user))
    return Response(
        content=encoder.encode({"agenda_hidden": hidden, "agenda_added": added}),
        media_type="application/json",
    )


@post("/me/calendar-token")
async def generate_calendar_token(request: Request) -> Response:
    current_user = await get_current_user(request)
    user = current_user

    cal_token = secrets.token_urlsafe(32)
    user.calendar_token = cal_token
    user.modified = datetime.now(UTC)
    await save_user(user)

    api_base = os.getenv("API_BASE_URL", "http://localhost:8000")
    calendar_url = f"{api_base}/api/calendar/tournaments.ics?token={cal_token}"

    return Response(
        content=encoder.encode(
            {
                "calendar_token": cal_token,
                "calendar_url": calendar_url,
            }
        ),
        media_type="application/json",
    )


handlers = [
    get_me,
    update_current_user,
    change_password,
    remove_auth_method,
    read_link_title,
    set_agenda,
    generate_calendar_token,
]
