"""Tests for PATCH /api/users/{uid}/community-link-moderation — the
moderation permission matrix.

This guards an access-control boundary with no other coverage: who may
hide/clear/promote a community link, and on whom. A widened branch (e.g. a
Prince gaining promote rights, an NC promoting cross-country or
internationally, a non-official slipping through) would silently push
unauthorized content into the public projection seen by the whole community.
The matrix below pins each authorized/forbidden cell at the HTTP interface,
so a behavior-preserving refactor of the route's `match` block stays green
while any loosening of the policy turns it red. Any NC may also pin or unpin
a non-hidden content link in their own country's scene independently.
"""

from datetime import UTC, datetime
from uuid import uuid7

import pytest
from httpx import AsyncClient
from src import db
from src.models import CommunityLink, Role, User

from tests.conftest import make_auth_header

LINK_URL = "https://discord.gg/vtes"


async def _insert_user(roles: list[Role], country: str = "FR", **kwargs) -> User:
    user = User(
        uid=str(uuid7()),
        modified=datetime.now(UTC),
        name="Test User",
        country=country,
        roles=roles,
        community_links=kwargs.pop(
            "community_links",
            [
                CommunityLink(
                    type="discord",
                    url=LINK_URL,
                    label="VTES",
                    countries=[country] if country else [],
                )
            ],
        ),
        **kwargs,
    )
    await db.save_user(user)
    return user


# (moderator_roles, payload, target_country, expected_status)
# moderator is always FR; target_country flips the same-country dimension.
MATRIX = [
    # --- non-official is locked out of every action ---
    ([], {"state": "hidden"}, "FR", 403),
    ([Role.JUDGE], {"state": "hidden"}, "FR", 403),
    # --- hide/clear: IC anywhere, NC same-country only; never a Prince ---
    ([Role.IC], {"state": "hidden"}, "FR", 200),
    ([Role.IC], {"state": "hidden"}, "US", 200),
    ([Role.NC], {"state": "hidden"}, "FR", 200),
    ([Role.NC], {"state": "hidden"}, "US", 403),
    ([Role.PRINCE], {"state": "none"}, "FR", 403),
    ([Role.PRINCE], {"state": "none"}, "US", 403),
    # --- worldwide community link: IC only ---
    ([Role.IC], {"state": "hidden"}, "", 200),
    ([Role.NC], {"state": "hidden"}, "", 403),
    # --- promote_national: IC anywhere, NC same-country; NOT Prince ---
    ([Role.IC], {"pinned_countries": ["US"]}, "US", 200),
    ([Role.NC], {"pinned_countries": ["FR"]}, "FR", 200),
    ([Role.NC], {"pinned_countries": ["US"]}, "US", 403),
    ([Role.PRINCE], {"pinned_countries": ["FR"]}, "FR", 403),
    # --- promote_global: IC only ---
    ([Role.IC], {"state": "global"}, "FR", 200),
    ([Role.NC], {"state": "global"}, "FR", 403),
    ([Role.PRINCE], {"state": "global"}, "FR", 403),
]


@pytest.mark.asyncio
@pytest.mark.parametrize("roles,payload,target_country,expected", MATRIX)
async def test_moderation_permission_matrix(
    test_client: AsyncClient, test_db, roles, payload, target_country, expected
):
    moderator = await _insert_user(roles=roles, country="FR", vekn_id=None)
    target = await _insert_user(roles=[], country=target_country)

    response = await test_client.patch(
        f"/api/users/{target.uid}/community-link-moderation",
        json={"url": LINK_URL, **payload},
        headers=make_auth_header(moderator.uid),
    )
    assert response.status_code == expected


@pytest.mark.asyncio
async def test_promote_persists_scope(test_client: AsyncClient, test_db):
    """A national pin lives per country in `pinned_countries`; a global pin
    lives in `moderation`."""
    nc = await _insert_user(roles=[Role.NC], country="FR")
    ic = await _insert_user(roles=[Role.IC], country="FR")
    target_nat = await _insert_user(roles=[], country="FR")
    target_intl = await _insert_user(roles=[], country="FR")

    r1 = await test_client.patch(
        f"/api/users/{target_nat.uid}/community-link-moderation",
        json={"url": LINK_URL, "pinned_countries": ["FR"]},
        headers=make_auth_header(nc.uid),
    )
    assert r1.status_code == 200
    stored = await db.get_user_by_uid(target_nat.uid)
    assert stored.community_links[0].pinned_countries == ["FR"]
    assert stored.community_links[0].moderation is None

    r2 = await test_client.patch(
        f"/api/users/{target_intl.uid}/community-link-moderation",
        json={"url": LINK_URL, "state": "global"},
        headers=make_auth_header(ic.uid),
    )
    assert r2.status_code == 200
    stored = await db.get_user_by_uid(target_intl.uid)
    assert stored.community_links[0].moderation == "global"
    assert stored.community_links[0].pinned_countries == []


@pytest.mark.asyncio
async def test_multi_country_community_link_pins_are_per_country(
    test_client: AsyncClient, test_db
):
    """Each listed country's NC may pin/unpin only their own country without
    disturbing the others."""
    owner = await _insert_user(
        roles=[],
        country="FR",
        community_links=[
            CommunityLink(
                type="discord",
                url=LINK_URL,
                label="Francophonie",
                countries=["BE", "FR"],
            )
        ],
    )
    fr_nc = await _insert_user(roles=[Role.NC], country="FR", community_links=[])
    be_nc = await _insert_user(roles=[Role.NC], country="BE", community_links=[])
    us_nc = await _insert_user(roles=[Role.NC], country="US", community_links=[])
    endpoint = f"/api/users/{owner.uid}/community-link-moderation"

    assert (
        await test_client.patch(
            endpoint,
            json={"url": LINK_URL, "pinned_countries": ["FR"]},
            headers=make_auth_header(fr_nc.uid),
        )
    ).status_code == 200
    assert (
        await test_client.patch(
            endpoint,
            json={"url": LINK_URL, "pinned_countries": ["BE", "FR"]},
            headers=make_auth_header(be_nc.uid),
        )
    ).status_code == 200
    stored = (await db.get_user_by_uid(owner.uid)).community_links[0]
    assert stored.pinned_countries == ["BE", "FR"]

    assert (
        await test_client.patch(
            endpoint,
            json={"url": LINK_URL, "pinned_countries": ["FR"]},
            headers=make_auth_header(fr_nc.uid),
        )
    ).status_code == 403
    assert (
        await test_client.patch(
            endpoint,
            json={"url": LINK_URL, "countries": ["FR"]},
            headers=make_auth_header(fr_nc.uid),
        )
    ).status_code == 403
    assert (
        await test_client.patch(
            endpoint,
            json={"url": LINK_URL, "placement": "personal"},
            headers=make_auth_header(fr_nc.uid),
        )
    ).status_code == 403
    assert (
        await test_client.patch(
            endpoint,
            json={
                "url": LINK_URL,
                "type": "website",
                "placement": "content",
                "languages": ["fr"],
            },
            headers=make_auth_header(fr_nc.uid),
        )
    ).status_code == 403
    assert (
        await test_client.patch(
            endpoint,
            json={"url": LINK_URL, "state": "hidden"},
            headers=make_auth_header(us_nc.uid),
        )
    ).status_code == 403

    assert (
        await test_client.patch(
            endpoint,
            json={"url": LINK_URL, "pinned_countries": ["BE"]},
            headers=make_auth_header(fr_nc.uid),
        )
    ).status_code == 200
    stored = (await db.get_user_by_uid(owner.uid)).community_links[0]
    assert stored.pinned_countries == ["BE"]

    assert (
        await test_client.patch(
            endpoint,
            json={"url": LINK_URL, "state": "hidden", "pinned_countries": []},
            headers=make_auth_header(fr_nc.uid),
        )
    ).status_code == 200
    stored = (await db.get_user_by_uid(owner.uid)).community_links[0]
    assert (stored.moderation, stored.pinned_countries) == ("hidden", [])


@pytest.mark.asyncio
async def test_nc_cannot_make_a_link_worldwide_or_strip_a_global_pin(
    test_client: AsyncClient, test_db
):
    """Switching a content/personal link to worldwide community or flipping a
    globally pinned link to personal stays IC-only."""
    fr_nc = await _insert_user(roles=[Role.NC], country="FR", community_links=[])
    content_url = "https://youtube.com/@frclub"
    global_url = "https://discord.gg/global-fr"
    owner = await _insert_user(
        roles=[],
        country="FR",
        community_links=[
            CommunityLink(
                type="youtube",
                url=content_url,
                label="FR Club",
                placement="content",
                languages=["fr"],
            ),
            CommunityLink(
                type="discord",
                url=global_url,
                label="Global FR",
                placement="community",
                countries=["FR"],
                moderation="global",
            ),
        ],
    )
    endpoint = f"/api/users/{owner.uid}/community-link-moderation"

    for body in (
        {"url": content_url, "placement": "community"},
        {"url": content_url, "placement": "community", "countries": []},
    ):
        assert (
            await test_client.patch(
                endpoint, json=body, headers=make_auth_header(fr_nc.uid)
            )
        ).status_code == 403

    assert (
        await test_client.patch(
            endpoint,
            json={"url": content_url, "placement": "community", "countries": ["FR"]},
            headers=make_auth_header(fr_nc.uid),
        )
    ).status_code == 200

    assert (
        await test_client.patch(
            endpoint,
            json={"url": global_url, "placement": "personal"},
            headers=make_auth_header(fr_nc.uid),
        )
    ).status_code == 403
    stored = {
        link.url: link for link in (await db.get_user_by_uid(owner.uid)).community_links
    }
    assert stored[global_url].moderation == "global"


@pytest.mark.asyncio
async def test_self_moderation_allowed(test_client: AsyncClient, test_db):
    """Self-moderation is allowed (was 403 before): an official pins their own
    link. Re-introducing the self-target block would silently break this."""
    ic = await _insert_user(roles=[Role.IC], country="FR")
    response = await test_client.patch(
        f"/api/users/{ic.uid}/community-link-moderation",
        json={"url": LINK_URL, "state": "global"},
        headers=make_auth_header(ic.uid),
    )
    assert response.status_code == 200
    stored = await db.get_user_by_uid(ic.uid)
    assert stored.community_links[0].moderation == "global"


@pytest.mark.asyncio
async def test_any_nc_pins_unpinned_content_into_their_own_card(
    test_client: AsyncClient, test_db
):
    url = "https://youtube.com/@vtes"
    owner = await _insert_user(roles=[], country="BR")
    owner.community_links = [
        CommunityLink(type="youtube", url=url, label="VTES", languages=["pt"])
    ]
    await db.save_user(owner)
    fr_nc = await _insert_user(roles=[Role.NC], country="FR", community_links=[])
    us_nc = await _insert_user(roles=[Role.NC], country="US", community_links=[])
    endpoint = f"/api/users/{owner.uid}/community-link-moderation"

    async def send(actor: User, **body) -> int:
        response = await test_client.patch(
            endpoint, json={"url": url, **body}, headers=make_auth_header(actor.uid)
        )
        return response.status_code

    assert await send(fr_nc, state="hidden") == 403
    assert await send(fr_nc, pinned_countries=["FR"], label="Renamed") == 403
    assert await send(fr_nc, pinned_countries=["FR"]) == 200
    assert await send(us_nc, pinned_countries=["FR", "US"]) == 200
    stored = (await db.get_user_by_uid(owner.uid)).community_links[0]
    assert stored.pinned_countries == ["FR", "US"]

    assert await send(fr_nc, pinned_countries=["US"]) == 200
    stored = (await db.get_user_by_uid(owner.uid)).community_links[0]
    assert stored.pinned_countries == ["US"]


@pytest.mark.asyncio
async def test_nc_moves_a_link_to_another_member(test_client: AsyncClient, test_db):
    """The owner field hands the link, pin included, to another member; a Prince
    may not."""
    nc = await _insert_user(roles=[Role.NC], community_links=[])
    prince = await _insert_user(roles=[Role.PRINCE], community_links=[])
    target = await _insert_user(roles=[], vekn_id="2000001")
    receiver = await _insert_user(roles=[], vekn_id="2000002", community_links=[])
    move = {"url": LINK_URL, "pinned_countries": ["FR"], "owner_uid": receiver.uid}

    response = await test_client.patch(
        f"/api/users/{target.uid}/community-link-moderation",
        json=move,
        headers=make_auth_header(prince.uid),
    )
    assert response.status_code == 403

    response = await test_client.patch(
        f"/api/users/{target.uid}/community-link-moderation",
        json=move,
        headers=make_auth_header(nc.uid),
    )
    assert response.status_code == 200
    assert (await db.get_user_by_uid(target.uid)).community_links == []
    [moved] = (await db.get_user_by_uid(receiver.uid)).community_links
    assert (moved.url, moved.pinned_countries) == (LINK_URL, ["FR"])


@pytest.mark.asyncio
async def test_moving_a_duplicate_to_its_other_holder_settles_it(
    test_client: AsyncClient, test_db
):
    nc = await _insert_user(roles=[Role.NC], community_links=[])
    target = await _insert_user(roles=[], vekn_id="2000001")
    keeper = await _insert_user(
        roles=[],
        vekn_id="2000002",
        community_links=[
            CommunityLink(
                type="discord",
                url=LINK_URL + "/",
                label="Kept",
                countries=["FR"],
                pinned_countries=["FR"],
            )
        ],
    )
    response = await test_client.patch(
        f"/api/users/{target.uid}/community-link-moderation",
        json={"url": LINK_URL, "owner_uid": keeper.uid},
        headers=make_auth_header(nc.uid),
    )
    assert response.status_code == 200
    assert (await db.get_user_by_uid(target.uid)).community_links == []
    [kept] = (await db.get_user_by_uid(keeper.uid)).community_links
    assert (kept.label, kept.pinned_countries) == ("Kept", ["FR"])


@pytest.mark.asyncio
async def test_prince_files_a_link_for_a_local_member(
    test_client: AsyncClient, test_db
):
    prince = await _insert_user(roles=[Role.PRINCE], community_links=[])
    local = await _insert_user(roles=[], vekn_id="2000003", community_links=[])
    abroad = await _insert_user(
        roles=[], country="US", vekn_id="2000004", community_links=[]
    )
    link = {
        "type": "youtube",
        "url": "https://youtube.com/@club",
        "label": "Club channel",
        "languages": ["fr"],
    }

    response = await test_client.post(
        f"/api/users/{abroad.uid}/community-links",
        json=link,
        headers=make_auth_header(prince.uid),
    )
    assert response.status_code == 403

    response = await test_client.post(
        f"/api/users/{local.uid}/community-links",
        json=link,
        headers=make_auth_header(prince.uid),
    )
    assert response.status_code == 201
    [filed] = (await db.get_user_by_uid(local.uid)).community_links
    assert (filed.url, filed.placement) == (link["url"], "content")


@pytest.mark.asyncio
async def test_a_hide_outlives_its_owner_removing_and_re_adding_the_link(
    test_client: AsyncClient, test_db
):
    nc = await _insert_user(roles=[Role.NC], country="FR", community_links=[])
    owner = await _insert_user(roles=[], country="FR", vekn_id="1000001")
    hide = await test_client.patch(
        f"/api/users/{owner.uid}/community-link-moderation",
        json={"url": LINK_URL, "state": "hidden"},
        headers=make_auth_header(nc.uid),
    )
    assert hide.status_code == 200
    async with db.get_connection() as conn:
        await conn.execute("DELETE FROM hidden_links")

    for links in (
        [],
        [
            {
                "type": "discord",
                "url": LINK_URL + "/",
                "label": "VTES",
                "countries": ["FR"],
            }
        ],
    ):
        response = await test_client.patch(
            "/auth/me",
            json={"community_links": links},
            headers=make_auth_header(owner.uid),
        )
        assert response.status_code == 200
    stored = await db.get_user_by_uid(owner.uid)
    assert stored.community_links[0].moderation == "hidden"

    await test_client.patch(
        f"/api/users/{owner.uid}/community-link-moderation",
        json={"url": LINK_URL + "/", "state": "none"},
        headers=make_auth_header(nc.uid),
    )
    await test_client.patch(
        "/auth/me", json={"community_links": []}, headers=make_auth_header(owner.uid)
    )
    response = await test_client.patch(
        "/auth/me",
        json={
            "community_links": [
                {
                    "type": "discord",
                    "url": LINK_URL,
                    "label": "VTES",
                    "countries": ["FR"],
                }
            ]
        },
        headers=make_auth_header(owner.uid),
    )
    assert response.json()["user"]["community_links"][0].get("moderation") is None
