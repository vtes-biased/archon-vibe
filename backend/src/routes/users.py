import logging
from datetime import UTC, datetime
from typing import Annotated
from uuid import uuid7

import msgspec
from litestar import Request, Response, Router, delete, get, patch, post, put
from litestar.datastructures import UploadFile
from litestar.enums import RequestEncodingType
from litestar.exceptions import HTTPException
from litestar.params import Body, FromPath

from .. import accounts, community_links, permissions
from ..broadcast import broadcast_precomputed
from ..db import (
    allocate_next_vekn_id,
    get_hidden_link_keys,
    get_user_by_email,
    get_user_by_uid,
    soft_delete_user,
)
from ..db import delete_avatar as db_delete_avatar
from ..db import get_avatar as db_get_avatar
from ..db import save_user as db_save_user
from ..db import upsert_avatar as db_upsert_avatar
from ..db import user_has_nda as db_user_has_nda
from ..geonames import stored_country
from ..middleware.auth import get_current_user
from ..models import LinkPlacement, Role, User
from .auth import send_invite_email

logger = logging.getLogger(__name__)
encoder = msgspec.json.Encoder()


class CreateUserRequest(msgspec.Struct):
    """JSON body for POST /api/users/."""

    name: str
    country: str
    city: str | None = None
    city_geoname_id: int | None = None
    state: str | None = None
    nickname: str | None = None
    email: str | None = None
    roles: list[str] | None = None


class UpdateUserRequest(msgspec.Struct):
    """JSON body for PUT /api/users/{uid}. All fields optional (omit = leave unchanged)."""

    name: str | None = None
    country: str | None = None
    city: str | None = None
    city_geoname_id: int | None = None
    state: str | None = None
    nickname: str | None = None
    roles: list[str] | None = None


@post("/")
async def create_user(request: Request, data: CreateUserRequest) -> Response:
    """Auto-allocates a VEKN ID. If email is provided, sends an invite email so
    the new member can log in."""
    current_user = await get_current_user(request)
    name = data.name
    country = stored_country(data.country)
    if data.country and country is None:
        raise HTTPException(status_code=422, detail=f"Invalid country: {data.country}")
    state, nickname, email, roles = data.state, data.nickname, data.email, data.roles

    if not permissions.can_sponsor_member(current_user):
        raise HTTPException(
            status_code=403,
            detail="Only IC, NC, or Prince can create users",
        )

    validated_roles: list[Role] = []
    if roles is not None:
        for role_str in roles:
            if not role_str:
                continue
            try:
                validated_roles.append(Role(role_str))
            except ValueError as err:
                raise HTTPException(
                    status_code=400,
                    detail=f"Invalid role: {role_str}. Valid roles: {[r.value for r in Role]}",
                ) from err

    # Door-dedup: an existing email match 409s with the matched uid instead of
    # minting a duplicate, so the caller pivots to sponsor+register that account.
    if email:
        existing = await get_user_by_email(email)
        if existing:
            return Response(
                {
                    "detail": "A member with this email already exists",
                    "code": "user.email_exists",
                    "params": {"uid": existing.uid},
                },
                status_code=409,
            )

    city, city_geoname_id = accounts.member_city(
        None, country, data.city, data.city_geoname_id
    )
    vekn_id = await allocate_next_vekn_id()

    user = User(
        uid=str(uuid7()),
        modified=datetime.now(UTC),
        name=name,
        country=country,
        vekn_id=vekn_id,
        city=city,
        city_geoname_id=city_geoname_id,
        state=state,
        nickname=nickname,
        contact_email=email.lower() if email else None,
        roles=validated_roles,
        coopted_by=current_user.uid,
        coopted_at=datetime.now(UTC),
    )

    for role in validated_roles:
        if not permissions.can_change_role(current_user, user, role):
            raise HTTPException(
                status_code=403,
                detail=f"You don't have permission to assign the {role.value} role",
            )

    bd = await db_save_user(user)

    if email:
        try:
            await send_invite_email(email.lower(), user.uid, user.name)
            logger.info(f"Invite email sent to {email} for user {user.uid}")
        except Exception as e:
            logger.error(f"Failed to send invite email to {email}: {e}")
            # Don't fail the request, user is already created

    broadcast_precomputed(bd)

    return Response(
        content=encoder.encode(user),
        media_type="application/json",
    )


@put("/{uid:str}")
async def update_user(
    request: Request, uid: FromPath[str], data: UpdateUserRequest
) -> Response:
    current_user = await get_current_user(request)
    name = data.name
    country = stored_country(data.country)
    if data.country and country is None:
        raise HTTPException(status_code=422, detail=f"Invalid country: {data.country}")
    city, city_geoname_id = data.city, data.city_geoname_id
    state, nickname, roles = data.state, data.nickname, data.roles

    user = await get_user_by_uid(uid)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    # Profile fields and roles are gated separately: a Rulemonger/PTC-only roles
    # request must pass even without edit authority, but any profile field turns it away.
    edits_profile = any(
        field is not None
        for field in (name, country, city, city_geoname_id, state, nickname)
    )
    if edits_profile and user.anonymized_at:
        raise HTTPException(
            status_code=400, detail="An anonymized member's profile cannot be edited"
        )
    if not permissions.can_edit_user(current_user, user) and (
        edits_profile or roles is None
    ):
        raise HTTPException(
            status_code=403, detail="You don't have permission to edit this user"
        )

    before = user

    # Changing country moves an official's FULL-data overlay scope, so it needs the
    # authority that could change their role — gated on the target's CURRENT roles.
    if (
        country is not None
        and country != before.country
        and not permissions.can_change_country(current_user, user)
    ):
        raise HTTPException(
            status_code=403,
            detail="You don't have permission to change this official's country",
        )

    validated_roles: list[Role] | None = None
    if roles is not None:
        validated_roles = []
        # An empty string in the list signals "clear all roles".
        for role_str in roles:
            if not role_str:
                continue
            try:
                validated_roles.append(Role(role_str))
            except ValueError as err:
                raise HTTPException(
                    status_code=400,
                    detail=f"Invalid role: {role_str}. Valid roles: {[r.value for r in Role]}",
                ) from err

        old_roles = set(user.roles)
        new_roles = set(validated_roles)
        added_roles = new_roles - old_roles
        removed_roles = old_roles - new_roles

        target_has_nda = await db_user_has_nda(uid)
        for role in added_roles | removed_roles:
            if not permissions.can_change_role(
                current_user, user, role, target_has_nda=target_has_nda
            ):
                raise HTTPException(
                    status_code=403,
                    detail=f"You don't have permission to change the {role.value} role",
                )

        if validated_roles and not user.vekn_id:
            raise HTTPException(
                status_code=400,
                detail="User must have a VEKN ID to be assigned roles",
            )

    if (
        name is not None
        or country is not None
        or city is not None
        or city_geoname_id is not None
        or state is not None
        or nickname is not None
        or validated_roles is not None
    ):
        new_country = country if country is not None else user.country
        city, city_geoname_id = accounts.member_city(
            user, new_country, city, city_geoname_id
        )
        user = msgspec.structs.replace(
            user,
            modified=datetime.now(UTC),
            name=name if name is not None else user.name,
            country=new_country,
            city=city,
            city_geoname_id=city_geoname_id,
            state=state if state is not None else user.state,
            nickname=nickname if nickname is not None else user.nickname,
            roles=validated_roles if validated_roles is not None else user.roles,
        )

    bd = await accounts.save_member(before, user)
    broadcast_precomputed(bd)

    return Response(
        content=encoder.encode(user),
        media_type="application/json",
    )


MAX_AVATAR_SIZE = 1024 * 1024


@post("/{uid:str}/avatar")
async def upload_avatar(
    request: Request,
    uid: FromPath[str],
    data: Annotated[UploadFile, Body(media_type=RequestEncodingType.MULTI_PART)],
) -> Response:
    current_user = await get_current_user(request)

    if current_user.uid != uid:
        raise HTTPException(status_code=403, detail="Can only upload your own avatar")

    if data.content_type not in ("image/webp", "image/png", "image/jpeg"):
        raise HTTPException(
            status_code=400,
            detail="Avatar must be webp, png, or jpeg",
        )

    payload = await data.read()
    if len(payload) > MAX_AVATAR_SIZE:
        raise HTTPException(
            status_code=400,
            detail=f"Avatar too large. Max size: {MAX_AVATAR_SIZE // 1024}KB",
        )

    await db_upsert_avatar(uid, payload, data.content_type or "image/webp")

    # Versioned avatar_path: a re-upload gets a new URL so SSE propagates the change
    # and clients refetch, while each version stays long-cacheable (see get_avatar).
    user = await get_user_by_uid(uid)
    if user:
        now = datetime.now(UTC)
        version = int(now.timestamp() * 1000)
        updated_user = msgspec.structs.replace(
            user,
            modified=now,
            avatar_path=f"/api/users/{uid}/avatar?v={version}",
        )
        bd = await db_save_user(updated_user)

        broadcast_precomputed(bd)

    return Response(
        content=b'{"success": true}',
        media_type="application/json",
    )


@get("/{uid:str}/avatar")
async def get_avatar(request: Request, uid: FromPath[str]) -> Response:
    """A versioned (?v=) URL is immutable content, cached for a year; a legacy
    unversioned request gets a short TTL and revalidates hourly."""
    result = await db_get_avatar(uid)
    if not result:
        raise HTTPException(status_code=404, detail="Avatar not found")

    data, content_type = result
    cache = (
        "public, max-age=31536000, immutable"
        if request.query_params.get("v")
        else "public, max-age=3600"
    )
    return Response(
        content=data,
        media_type=content_type,
        headers={"Cache-Control": cache, "Content-Length": str(len(data))},
    )


@delete("/{uid:str}/avatar", status_code=200)
async def delete_avatar(request: Request, uid: FromPath[str]) -> Response:
    current_user = await get_current_user(request)

    if current_user.uid != uid:
        raise HTTPException(status_code=403, detail="Can only delete your own avatar")

    deleted = await db_delete_avatar(uid)
    if not deleted:
        raise HTTPException(status_code=404, detail="Avatar not found")

    user = await get_user_by_uid(uid)
    if user:
        updated_user = msgspec.structs.replace(
            user,
            modified=datetime.now(UTC),
            avatar_path=None,
        )
        bd = await db_save_user(updated_user)

        broadcast_precomputed(bd)

    return Response(
        content=b'{"success": true}',
        media_type="application/json",
    )


class LinkEditRequest(msgspec.Struct):
    """Curate a link on another member's profile, addressed by its URL.

    The URL is the identity moderation is keyed on and is never rewritten.
    `owner_uid` hands the link, whole, to another member.
    """

    url: str
    type: str | None = None
    label: str | None = None
    languages: list[str] | None = None
    countries: list[str] | None = None
    pinned_countries: list[str] | None = None
    state: str | None = None
    placement: str | None = None
    owner_uid: str | None = None


@patch("/{user_uid:str}/community-link-moderation")
async def edit_community_link(
    request: Request, user_uid: FromPath[str], data: LinkEditRequest
) -> Response:
    """Curate a link on another member's profile."""
    current_user = await get_current_user(request)
    target = await get_user_by_uid(user_uid)
    if not target:
        raise HTTPException(status_code=404, detail="User not found")

    prior = next((el for el in target.community_links if el.url == data.url), None)
    if prior is None:
        raise HTTPException(status_code=404, detail="Link not found on target user")

    curates = community_links.can_moderate_link_for(current_user, prior, target)
    pins_content = (
        community_links.placement_of(prior) is LinkPlacement.CONTENT
        and prior.moderation is None
        and data.pinned_countries is not None
        and permissions.can_promote_link_national(current_user, current_user.country)
    )
    if not curates and not pins_content:
        raise HTTPException(
            status_code=403, detail="Can only moderate links in your country"
        )

    link_type = community_links.validated_type(data.type) if data.type else prior.type
    where = community_links.validated_placement(data.placement, link_type, prior)
    languages = community_links.validated_languages(
        prior.languages if data.languages is None else data.languages,
        where,
        prior,
    )
    countries, pins, mod = community_links.countries_and_moderation(
        current_user,
        where,
        data.countries,
        data.pinned_countries,
        data.state,
        prior,
        target,
        data.url,
    )
    if where is LinkPlacement.COMMUNITY:
        was_worldwide = (
            community_links.placement_of(prior) is LinkPlacement.COMMUNITY
            and not prior.countries
        )
        if (
            not countries
            and not was_worldwide
            and not permissions.can_moderate_link(current_user, None)
        ):
            raise HTTPException(
                status_code=403, detail="Only IC can make a link worldwide"
            )
        if data.countries is not None or (
            community_links.placement_of(prior) is not LinkPlacement.COMMUNITY
        ):
            changed = set(countries) ^ set(prior.countries)
            if any(not permissions.can_moderate_link(current_user, c) for c in changed):
                raise HTTPException(
                    status_code=403,
                    detail="Can only change your own country on this link",
                )

    edited = community_links.kept_thumbnail(
        msgspec.structs.replace(
            prior,
            type=link_type,
            label=prior.label
            if data.label is None
            else community_links.validated_label(data.label, prior),
            languages=languages,
            countries=countries,
            pinned_countries=pins,
            moderation=mod,
            placement=where,
        )
    )
    pinned_only = community_links.kept_thumbnail(
        msgspec.structs.replace(prior, pinned_countries=pins, placement=where)
    )
    fetch = (
        [data.url]
        if community_links.needs_thumbnail(edited)
        and community_links.placement_of(prior) is not LinkPlacement.CONTENT
        else []
    )
    if not curates and (
        edited != pinned_only
        or where is not community_links.placement_of(prior)
        or data.owner_uid not in (None, target.uid)
    ):
        raise HTTPException(
            status_code=403, detail="You can only pin this link into your country"
        )

    if data.owner_uid in (None, target.uid):
        target.community_links = [
            edited if link.url == data.url else link for link in target.community_links
        ]
        target.modified = datetime.now(UTC)
        broadcast_precomputed(await db_save_user(target))
        await community_links.record_hides([edited])
        community_links.follow_up(target.uid, fetch, [])
        return Response(content=b'{"success": true}', media_type="application/json")

    owner = await get_user_by_uid(data.owner_uid)
    if not owner:
        raise HTTPException(status_code=404, detail="New owner not found")
    if not owner.vekn_id:
        raise HTTPException(
            status_code=422, detail="The new owner needs a VEKN ID to hold links"
        )
    key = community_links.link_key(data.url)
    held = next(
        (
            link
            for link in owner.community_links
            if community_links.link_key(link.url) == key
        ),
        None,
    )
    if held:
        logger.info(
            f"{current_user.uid} dropped {data.url} from {target.uid}, held by {owner.uid}"
        )
    else:
        logger.info(
            f"{current_user.uid} moved {data.url} from {target.uid} to {owner.uid}"
        )
        owner.community_links = [*owner.community_links, edited]
        owner.modified = datetime.now(UTC)
        broadcast_precomputed(await db_save_user(owner))
        await community_links.record_hides([edited])
        community_links.follow_up(owner.uid, fetch, [])
    target.community_links = [
        link for link in target.community_links if link.url != data.url
    ]
    target.modified = datetime.now(UTC)
    broadcast_precomputed(await db_save_user(target))
    if held:
        await community_links.record_hides([held])
    return Response(content=b'{"success": true}', media_type="application/json")


@post("/{user_uid:str}/community-links")
async def add_community_link_for_member(
    request: Request, user_uid: FromPath[str], data: community_links.CommunityLinkInput
) -> Response:
    """File a community link on another member's profile."""
    current_user = await get_current_user(request)
    target = await get_user_by_uid(user_uid)
    if not target:
        raise HTTPException(status_code=404, detail="User not found")
    if not permissions.can_add_link_for_member(current_user, target.country):
        raise HTTPException(
            status_code=403, detail="Can only add links for members of your country"
        )
    if not target.vekn_id:
        raise HTTPException(
            status_code=422, detail="The member needs a VEKN ID to hold links"
        )
    key = community_links.link_key(data.url)
    if any(
        community_links.link_key(link.url) == key for link in target.community_links
    ):
        raise HTTPException(
            status_code=409, detail=f"{target.name} already lists this address"
        )
    community_links.refuse_claimed(
        await community_links.claimed_by([data.url], target.uid)
    )
    hidden = await get_hidden_link_keys([key])
    link = community_links.build_link(current_user, target, data, None, key in hidden)
    logger.info(f"{current_user.uid} added {data.url} for {target.uid}")
    target.community_links = [*target.community_links, link]
    target.modified = datetime.now(UTC)
    broadcast_precomputed(await db_save_user(target))
    await community_links.record_hides([link])
    community_links.follow_up(
        target.uid,
        [link.url] if community_links.needs_thumbnail(link) else [],
        [link],
    )
    return Response(
        content=msgspec.json.encode(link),
        media_type="application/json",
        status_code=201,
    )


class DeceasedRequest(msgspec.Struct):
    """JSON body for PATCH /api/users/{uid}/deceased."""

    deceased: bool


@patch("/{uid:str}/deceased")
async def set_deceased(
    request: Request, uid: FromPath[str], data: DeceasedRequest
) -> Response:
    """Mark or clear a member's deceased status. Not a soft-delete: history
    and ratings are preserved. Reversible."""
    current_user = await get_current_user(request)
    if current_user.uid == uid:
        raise HTTPException(
            status_code=403, detail="You cannot change your own deceased status"
        )

    target = await get_user_by_uid(uid)
    if not target:
        raise HTTPException(status_code=404, detail="User not found")

    if not permissions.can_mark_deceased(current_user, target.country):
        raise HTTPException(
            status_code=403,
            detail="Only IC, or the member's national coordinator, can change deceased status",
        )

    # Block only SETTING on a VEKN-less member (delete instead) — clearing a
    # legacy mis-mark stays allowed so it can't get stuck.
    if data.deceased and not target.vekn_id:
        raise HTTPException(
            status_code=400,
            detail="VEKN-less members cannot be marked deceased; delete them instead",
        )

    target = msgspec.structs.replace(
        target,
        modified=datetime.now(UTC),
        deceased_at=datetime.now(UTC) if data.deceased else None,
        deceased_by_uid=current_user.uid if data.deceased else None,
    )

    bd = await db_save_user(target)
    broadcast_precomputed(bd)
    return Response(content=encoder.encode(target), media_type="application/json")


class SponsorEditRequest(msgspec.Struct):
    """JSON body for PATCH /api/users/{uid}/sponsor. None clears the sponsor."""

    sponsor_uid: str | None


@patch("/{uid:str}/sponsor")
async def set_sponsor(
    request: Request, uid: FromPath[str], data: SponsorEditRequest
) -> Response:
    """Correct or clear who sponsored a member."""
    current_user = await get_current_user(request)
    if current_user.uid == uid:
        raise HTTPException(
            status_code=403, detail="You cannot change your own sponsor"
        )

    target = await get_user_by_uid(uid)
    if not target or target.deleted_at:
        raise HTTPException(status_code=404, detail="User not found")

    if not permissions.can_manage_vekn(current_user, target):
        raise HTTPException(
            status_code=403,
            detail="Only IC, or the member's national coordinator, can change a sponsor",
        )

    if not target.vekn_id or target.anonymized_at:
        raise HTTPException(
            status_code=400, detail="Only a VEKN member's sponsor can be changed"
        )

    if data.sponsor_uid is not None:
        if data.sponsor_uid == uid:
            raise HTTPException(
                status_code=400, detail="A member cannot sponsor themselves"
            )
        sponsor = await get_user_by_uid(data.sponsor_uid)
        if not sponsor or sponsor.deleted_at or not sponsor.vekn_id:
            raise HTTPException(
                status_code=400, detail="The sponsor must be a VEKN member"
            )

    target = msgspec.structs.replace(
        target,
        modified=datetime.now(UTC),
        coopted_by=data.sponsor_uid,
        coopted_at=target.coopted_at if data.sponsor_uid else None,
    )

    bd = await db_save_user(target)
    broadcast_precomputed(bd)
    return Response(content=encoder.encode(target), media_type="application/json")


@post("/{uid:str}/anonymize")
async def anonymize_member(request: Request, uid: FromPath[str]) -> Response:
    current_user = await get_current_user(request)
    if current_user.uid == uid:
        raise HTTPException(
            status_code=403, detail="You cannot anonymize your own account"
        )

    if not permissions.can_anonymize_member(current_user):
        raise HTTPException(status_code=403, detail="Only IC can anonymize members")

    target = await get_user_by_uid(uid)
    if not target:
        raise HTTPException(status_code=404, detail="User not found")

    if not target.vekn_id:
        raise HTTPException(
            status_code=400,
            detail="VEKN-less members cannot be anonymized; delete them instead",
        )
    if target.anonymized_at:
        raise HTTPException(status_code=400, detail="Member is already anonymized")

    user, broadcasts = await accounts.anonymize_user(target, current_user.uid)
    for bd in broadcasts:
        broadcast_precomputed(bd)
    return Response(content=encoder.encode(user), media_type="application/json")


@delete("/{uid:str}", status_code=200)
async def delete_member(request: Request, uid: FromPath[str]) -> Response:
    """Soft-delete a VEKN-less member (IC only)."""
    current_user = await get_current_user(request)
    if current_user.uid == uid:
        raise HTTPException(
            status_code=403, detail="You cannot delete your own account"
        )

    if not permissions.can_delete_member(current_user):
        raise HTTPException(status_code=403, detail="Only IC can delete members")

    try:
        result = await soft_delete_user(uid)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    if result is None:
        raise HTTPException(status_code=404, detail="User not found")
    user, bd = result
    broadcast_precomputed(bd)
    return Response(content=encoder.encode(user), media_type="application/json")


router = Router(
    "/api/users",
    route_handlers=[
        create_user,
        update_user,
        upload_avatar,
        get_avatar,
        delete_avatar,
        edit_community_link,
        add_community_link_for_member,
        set_deceased,
        set_sponsor,
        anonymize_member,
        delete_member,
    ],
)
