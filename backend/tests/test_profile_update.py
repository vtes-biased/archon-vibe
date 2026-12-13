"""Tests for PATCH /auth/me profile update — community_links security boundary."""

from datetime import UTC, datetime
from uuid import uuid7

import msgspec
import pytest
from httpx import AsyncClient
from src import db
from src.migrations import run_migrations
from src.models import CommunityLink, Role, User

from tests.conftest import make_auth_header


async def _insert_user(roles: list[Role], **kwargs) -> User:
    uid = str(uuid7())
    user = User(
        uid=uid,
        modified=datetime.now(UTC),
        name="Test User",
        country="FR",
        roles=roles,
        **kwargs,
    )
    await db.save_user(user)
    return user


@pytest.mark.asyncio
async def test_non_member_cannot_set_community_links(test_client: AsyncClient, test_db):
    """User without VEKN ID gets 403 when trying to set community_links."""
    user = await _insert_user(roles=[])
    response = await test_client.patch(
        "/auth/me",
        json={
            "community_links": [
                {"type": "discord", "url": "https://discord.gg/test", "label": "Test"}
            ]
        },
        headers=make_auth_header(user.uid),
    )
    assert response.status_code == 403
    assert "vekn" in response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_nc_can_set_community_links(test_client: AsyncClient, test_db):
    """NC user can successfully set community_links via PATCH /me."""
    user = await _insert_user(roles=[Role.NC], vekn_id="1000001")
    response = await test_client.patch(
        "/auth/me",
        json={
            "community_links": [
                {
                    "type": "discord",
                    "url": "https://discord.gg/vtes",
                    "label": "VTES",
                    "countries": ["FR", "BE"],
                    "languages": ["fr"],
                },
                {
                    "type": "website",
                    "url": "https://vtes.example.com",
                    "label": "VTES Example",
                    "languages": ["fr"],
                },
            ]
        },
        headers=make_auth_header(user.uid),
    )
    assert response.status_code == 200
    data = response.json()
    links = data["user"]["community_links"]
    assert len(links) == 2
    assert links[0]["type"] == "discord"
    assert links[0]["url"] == "https://discord.gg/vtes"
    assert links[0]["languages"] == []
    assert links[1]["type"] == "website"
    assert [link["countries"] for link in links] == [["BE", "FR"], []]


@pytest.mark.asyncio
async def test_content_link_without_language_rejected(
    test_client: AsyncClient, test_db
):
    """The content pool filters on language, so a content link must declare one."""
    user = await _insert_user(roles=[Role.NC], vekn_id="1000005")
    response = await test_client.patch(
        "/auth/me",
        json={"community_links": [{"type": "youtube", "url": "https://youtu.be/x"}]},
        headers=make_auth_header(user.uid),
    )
    assert response.status_code == 422
    assert "language" in response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_community_links_invalid_type_rejected(test_client: AsyncClient, test_db):
    """Invalid link type returns 422."""
    user = await _insert_user(roles=[Role.NC], vekn_id="1000002")
    response = await test_client.patch(
        "/auth/me",
        json={
            "community_links": [{"type": "myspace", "url": "https://myspace.com/test"}]
        },
        headers=make_auth_header(user.uid),
    )
    assert response.status_code == 422
    assert "invalid link type" in response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_community_links_bad_url_rejected(test_client: AsyncClient, test_db):
    """URL without http(s) scheme returns 422."""
    user = await _insert_user(roles=[Role.NC], vekn_id="1000003")
    response = await test_client.patch(
        "/auth/me",
        json={"community_links": [{"type": "discord", "url": "ftp://discord.gg/test"}]},
        headers=make_auth_header(user.uid),
    )
    assert response.status_code == 422
    assert "invalid url" in response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_owner_pin_takes_the_capability_that_scope_needs(
    test_client: AsyncClient, test_db
):
    """An owner pins their own link through the ordinary country-scoped grant,
    so an NC may pin nationally in their country and never globally."""
    user = await _insert_user(roles=[Role.NC], vekn_id="1000007")
    link = {
        "type": "discord",
        "url": "https://discord.gg/fr",
        "label": "VTES France",
        "countries": ["FR"],
        "pinned_countries": ["FR"],
    }
    response = await test_client.patch(
        "/auth/me",
        json={"community_links": [link]},
        headers=make_auth_header(user.uid),
    )
    assert response.status_code == 200
    assert response.json()["user"]["community_links"][0]["pinned_countries"] == ["FR"]

    response = await test_client.patch(
        "/auth/me",
        json={"community_links": [{**link, "pinned_countries": [], "state": "global"}]},
        headers=make_auth_header(user.uid),
    )
    assert response.status_code == 403


@pytest.mark.asyncio
async def test_member_cannot_pin_their_own_link(test_client: AsyncClient, test_db):
    """The whole point of the country-scoped grant: no self-service exemption."""
    user = await _insert_user(roles=[], vekn_id="1000008")
    response = await test_client.patch(
        "/auth/me",
        json={
            "community_links": [
                {
                    "type": "discord",
                    "url": "https://discord.gg/x",
                    "label": "Club",
                    "countries": ["FR"],
                    "pinned_countries": ["FR"],
                }
            ]
        },
        headers=make_auth_header(user.uid),
    )
    assert response.status_code == 403


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1:9/",
        "http://169.254.169.254/latest/meta-data/",
        "http://localhost:9/",
    ],
)
async def test_link_title_refuses_internal_addresses(
    test_client: AsyncClient, test_db, url: str
):
    """A member-supplied address must not be usable to read our own network."""
    user = await _insert_user(roles=[Role.NC], vekn_id="1000006")
    response = await test_client.get(
        f"/auth/me/link-title?url={url}", headers=make_auth_header(user.uid)
    )
    assert response.status_code == 422
    assert "not reachable" in response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_prince_cannot_clear_their_last_contact_channel(
    test_client: AsyncClient, test_db
):
    prince = await _insert_user(
        roles=[Role.PRINCE],
        vekn_id="1000006",
        contact_email="prince@example.com",
        contact_phone="+33123456789",
    )
    headers = make_auth_header(prince.uid)
    response = await test_client.patch(
        "/auth/me", json={"contact_phone": ""}, headers=headers
    )
    assert response.status_code == 200
    assert response.json()["user"]["contact_phone"] is None
    response = await test_client.patch(
        "/auth/me", json={"contact_email": ""}, headers=headers
    )
    assert response.status_code == 422
    assert (await db.get_user_by_uid(prince.uid)).contact_email == "prince@example.com"


@pytest.mark.asyncio
async def test_community_links_duplicate_url_rejected(
    test_client: AsyncClient, test_db
):
    """A URL repeated in one member's links returns 422."""
    user = await _insert_user(roles=[Role.NC], vekn_id="1000009")
    link = {"type": "blog", "url": "https://example.com/", "languages": ["en"]}
    response = await test_client.patch(
        "/auth/me",
        json={"community_links": [link, {**link, "type": "facebook"}]},
        headers=make_auth_header(user.uid),
    )
    assert response.status_code == 422
    assert "already have a link" in response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_one_site_one_owner(test_client: AsyncClient, test_db):
    """A site another member lists is refused however its address is written,
    while a duplicate predating the rule still saves unchanged."""
    legacy = [
        CommunityLink(type="website", url="https://vtes.es", label="Cónclave"),
        CommunityLink(
            type="discord",
            url="https://discord.gg/vtes-official",
            label="VTES Official",
        ),
    ]
    first = await _insert_user(roles=[], vekn_id="1000010", community_links=legacy)
    await _insert_user(roles=[], vekn_id="1000011", community_links=legacy)
    newcomer = await _insert_user(roles=[], vekn_id="1000012")

    for url in ("http://www.vtes.es/", "https://discord.com/invite/vtes-official"):
        response = await test_client.patch(
            "/auth/me",
            json={
                "community_links": [
                    {
                        "type": "discord" if "discord" in url else "website",
                        "url": url,
                        "label": "Cónclave Ibérico",
                        "languages": ["es"],
                    }
                ]
            },
            headers=make_auth_header(newcomer.uid),
        )
        assert response.status_code == 409
        assert "Test User" in response.json()["detail"]

    response = await test_client.patch(
        "/auth/me",
        json={
            "community_links": [
                {"type": "website", "url": "https://vtes.es", "label": "Cónclave"}
            ]
        },
        headers=make_auth_header(first.uid),
    )
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_link_names_and_personal_placement(test_client: AsyncClient, test_db):
    """A bare platform name is no name, social platforms cannot be content, and
    a personal link is never pinned."""
    user = await _insert_user(roles=[Role.NC], vekn_id="1000013")
    mine = {
        "type": "website",
        "url": "https://vtesdecks.com/user/me",
        "label": "My decks",
        "placement": "personal",
    }
    for links, status in [
        ([{**mine, "label": "Instagram"}], 422),
        ([{**mine, "pinned_countries": ["FR"]}], 422),
        (
            [
                {
                    "type": "instagram",
                    "url": "https://instagram.com/vtes",
                    "label": "VTES IG",
                    "placement": "content",
                    "languages": ["en"],
                }
            ],
            422,
        ),
        ([mine], 200),
    ]:
        response = await test_client.patch(
            "/auth/me",
            json={"community_links": links},
            headers=make_auth_header(user.uid),
        )
        assert response.status_code == status
    saved = response.json()["user"]["community_links"][0]
    assert (saved["placement"], saved["countries"], saved["pinned_countries"]) == (
        "personal",
        [],
        [],
    )

    pinned = CommunityLink(
        type="discord",
        url="https://discord.gg/mine",
        label="Mine",
        placement="community",
        countries=["FR"],
        moderation="global",
    )
    owner = await _insert_user(roles=[], vekn_id="1000014", community_links=[pinned])
    response = await test_client.patch(
        "/auth/me",
        json={
            "community_links": [
                {
                    "type": "discord",
                    "url": pinned.url,
                    "label": pinned.label,
                    "placement": "personal",
                }
            ]
        },
        headers=make_auth_header(owner.uid),
    )
    assert response.status_code == 200
    [converted] = response.json()["user"]["community_links"]
    assert (converted["placement"], converted.get("moderation")) == ("personal", None)


@pytest.mark.asyncio
async def test_a_resave_keeps_a_failing_links_date(test_client: AsyncClient, test_db):
    """The failure date is server-written: only a check clears it, never the
    owner resubmitting the array, while a rewritten address starts clear."""
    since = datetime(2026, 12, 1, 6, 15, tzinfo=UTC)
    dead = CommunityLink(
        type="discord",
        url="https://discord.gg/gone",
        label="Old club",
        countries=["FR"],
    )
    owner = await _insert_user(
        roles=[],
        vekn_id="1000020",
        community_links=[msgspec.structs.replace(dead, unreachable_since=since)],
    )

    response = await test_client.patch(
        "/auth/me",
        json={
            "community_links": [
                {
                    "type": "discord",
                    "url": dead.url,
                    "label": "Old club",
                    "countries": ["FR"],
                },
                {
                    "type": "discord",
                    "url": "https://discord.gg/new",
                    "label": "Club",
                    "countries": ["FR"],
                },
            ]
        },
        headers=make_auth_header(owner.uid),
    )
    assert response.status_code == 200
    saved = (await db.get_user_by_uid(owner.uid)).community_links
    assert [link.unreachable_since for link in saved] == [since, None]


@pytest.mark.asyncio
async def test_rework_community_links_migration(test_db):
    """Stored legacy links rewrite to the new placement, countries, pins and
    worldwide rules, and the guard converges to zero."""
    uid = str(uuid7())
    legacy_user = {
        "uid": uid,
        "modified": datetime.now(UTC).isoformat(),
        "name": "Legacy Holder",
        "country": "FR",
        "vekn_id": "1000099",
        "roles": [],
        "community_links": [
            {
                "type": "discord",
                "url": "https://discord.com/invite/vampire-the-eternal-struggle-official-887471681277399091",
                "label": "VTES Discord",
                "note": "Old note",
                "country": "FR",
                "languages": ["fr"],
                "placement": "channel",
                "moderation": "global",
            },
            {
                "type": "reddit",
                "url": "https://www.reddit.com/r/VTES/",
                "label": "r/VTES",
                "country": "FR",
                "languages": ["fr"],
                "placement": None,
                "moderation": None,
            },
            {
                "type": "forum",
                "url": "https://www.vekn.fr/forum/",
                "label": "VEKN France",
                "country": "FR",
                "languages": ["fr"],
                "placement": "channel",
                "moderation": "national",
            },
            {
                "type": "youtube",
                "url": "https://youtube.com/@vtes",
                "label": "VTES YT",
                "country": "DE",
                "languages": ["en"],
                "placement": "content",
                "moderation": "national",
            },
            {
                "type": "website",
                "url": "https://vtesdecks.com/user/me",
                "label": "My decks",
                "country": None,
                "languages": [],
                "placement": "profile",
                "moderation": None,
            },
        ],
    }
    await db.save_object("user", uid, legacy_user)

    first = await run_migrations(apply=True)
    assert first.get("rework-community-links") == 1
    assert (await run_migrations(apply=False)).get("rework-community-links", 0) == 0

    migrated = await db.get_user_by_uid(uid)
    assert migrated is not None
    by_url = {link.url: link for link in migrated.community_links}

    discord = by_url[
        "https://discord.com/invite/vampire-the-eternal-struggle-official-887471681277399091"
    ]
    assert (
        discord.placement,
        discord.countries,
        discord.pinned_countries,
        discord.languages,
        discord.moderation,
    ) == (
        "community",
        [],
        [],
        [],
        "global",
    )

    reddit = by_url["https://www.reddit.com/r/VTES/"]
    assert (reddit.placement, reddit.countries, reddit.languages) == (
        "community",
        [],
        [],
    )

    forum = by_url["https://www.vekn.fr/forum/"]
    assert (
        forum.placement,
        forum.countries,
        forum.pinned_countries,
        forum.languages,
        forum.moderation,
    ) == (
        "community",
        ["FR"],
        ["FR"],
        [],
        None,
    )

    yt = by_url["https://youtube.com/@vtes"]
    assert (
        yt.placement,
        yt.countries,
        yt.pinned_countries,
        yt.languages,
        yt.moderation,
    ) == (
        "content",
        [],
        ["DE"],
        ["en"],
        None,
    )

    personal = by_url["https://vtesdecks.com/user/me"]
    assert (personal.placement, personal.countries, personal.pinned_countries) == (
        "personal",
        [],
        [],
    )
