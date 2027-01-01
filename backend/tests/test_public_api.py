"""The public API's standing claims, asserted against the app itself: it is
read-only behind a token, its reference page renders, the schema it documents is
the projection it actually serves, and a daemon identity opens it while the app
stays shut to that same token."""

import gzip
import json
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid7

import msgspec
import pytest
import pytest_asyncio
import src.db as db
import src.snapshots as snapshots
from httpx import ASGITransport, AsyncClient
from src.access_levels import compute_api
from src.db_oauth import (
    get_oauth_client_by_client_id,
    insert_oauth_client,
    insert_oauth_token,
    update_oauth_client,
)
from src.models import (
    AttributionKind,
    CommunityLink,
    DeckAttribution,
    DeckListsMode,
    DeckObject,
    League,
    LinkPlacement,
    OAuthClient,
    OAuthScope,
    OAuthToken,
    ObjectType,
    Player,
    Role,
    Sanction,
    SanctionCategory,
    SanctionLevel,
    Tournament,
    TournamentState,
    User,
)
from src.public_api import db as public_db
from src.public_api.examples import (
    COMMUNITY_LINK_ENTRY,
    MEMBER_TOURNAMENT,
    ROUND_DECKS,
    SANCTION,
)
from src.public_api.main import app
from src.public_api.schemas import COMPONENTS
from src.routes.oauth import ACCESS_TOKEN_LIFETIME, _create_oauth_jwt, ph

from tests.conftest import seed_tournament

_WRITES = ("POST", "PUT", "PATCH", "DELETE")
_UNDOCUMENTED = ("/docs", "/openapi.json", "/llms.txt", "/robots.txt")
_STATIC_DIR = Path(__file__).resolve().parents[2] / "frontend" / "static"


def _paths() -> list[str]:
    documented = [
        re.sub(r"\{[^}]+\}", "x", path) for path in app.openapi_schema.paths or {}
    ]
    assert documented
    return [*documented, *_UNDOCUMENTED]


def _every_field(struct, **overrides) -> dict:
    full = {field.name: None for field in msgspec.structs.fields(struct)}
    full.update(overrides)
    return full


# A maximal object of each type — every field the struct declares, the user an
# official since only an official's row carries a city — so the key set the
# projection returns is the whole of what the column can ever carry.
_SAMPLES = {
    ObjectType.TOURNAMENT: (
        "Tournament",
        _every_field(Tournament, players=[_every_field(Player)]),
    ),
    ObjectType.USER: (
        "User",
        _every_field(User, vekn_id="1000001", roles=[Role.JUDGE]),
    ),
    ObjectType.LEAGUE: ("League", _every_field(League)),
    ObjectType.DECK: (
        "DeckObject",
        _every_field(
            DeckObject,
            public=True,
            winner=True,
            finalist=True,
            attribution=_every_field(DeckAttribution),
        ),
    ),
}


@pytest_asyncio.fixture
async def client():
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://api"
    ) as api:
        yield api


@pytest_asyncio.fixture
async def live_api(test_db):
    # The API's pool is its own — nothing else in this process opens it.
    await public_db.open_pool()
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://api"
    ) as api:
        yield api
    await public_db.close_pool()


async def _register(name: str, scopes: list[OAuthScope]) -> tuple[str, str]:
    secret = f"secret-for-{name}"
    client_id = f"client-{name}-{uuid7()}"
    await insert_oauth_client(
        OAuthClient(
            uid=str(uuid7()),
            modified=datetime.now(UTC),
            name=name,
            client_id=client_id,
            client_secret_hash=ph.hash(secret),
            redirect_uris=[],
            scopes=scopes,
            created_by_uid="tests",
        )
    )
    return client_id, secret


def _grant(client_id: str, secret: str) -> dict:
    return {
        "grant_type": "client_credentials",
        "client_id": client_id,
        "client_secret": secret,
    }


async def _mint(app_client, client_id: str, secret: str):
    return await app_client.post("/oauth/token", json=_grant(client_id, secret))


class TestReadOnlyAndGated:
    @pytest.mark.asyncio
    async def test_no_route_accepts_a_write(self, client):
        for path in _paths():
            for method in _WRITES:
                response = await client.request(method, path)
                assert response.status_code == 405, f"{method} {path}"

    @pytest.mark.asyncio
    async def test_no_data_route_answers_without_a_token(self, client):
        for path in _paths():
            if path in _UNDOCUMENTED:
                continue
            assert (await client.get(path)).status_code == 401, path

    @pytest.mark.asyncio
    async def test_the_reference_page_and_its_schema_are_open(self, client):
        assert "scalar" in (await client.get("/docs")).text.lower()
        schemas = (await client.get("/openapi.json")).json()["components"]["schemas"]
        assert set(COMPONENTS) <= set(schemas)

    @pytest.mark.asyncio
    @pytest.mark.parametrize("name", ("llms.txt", "robots.txt"))
    async def test_discovery_files_are_open(self, client, name):
        resp = await client.get(f"/{name}")
        assert resp.status_code == 200
        assert resp.headers["content-type"].startswith("text/plain")
        assert resp.text == (_STATIC_DIR / name).read_text(encoding="utf-8")


class TestDocumentedSchemaMatchesProjection:
    @pytest.mark.parametrize("obj_type", sorted(_SAMPLES))
    def test_documented_properties_are_the_projected_keys(self, obj_type):
        name, sample = _SAMPLES[obj_type]
        projected = compute_api(obj_type, sample)
        assert set(projected) == set(COMPONENTS[name]["properties"])

    def test_documented_player_properties_are_the_projected_keys(self):
        _, sample = _SAMPLES[ObjectType.TOURNAMENT]
        projected = compute_api(ObjectType.TOURNAMENT, sample)
        assert set(projected["players"][0]) == set(COMPONENTS["Player"]["properties"])

    def test_documented_deck_attribution_and_optional_owner_match_projection(self):
        _, sample = _SAMPLES[ObjectType.DECK]
        projected = compute_api(ObjectType.DECK, sample)
        assert set(projected["attribution"]) == set(
            COMPONENTS["DeckAttribution"]["properties"]
        )
        assert "user_uid" not in COMPONENTS["DeckObject"].get("required", [])


class TestPublishedExamples:
    """The Member API examples are the app's own documents, published from the
    other side of the isolation line, so nothing else would catch a model change
    that leaves one describing a shape the app no longer sends."""

    @pytest.mark.parametrize(
        "struct,payload",
        [
            (Tournament, MEMBER_TOURNAMENT),
            (DeckObject, ROUND_DECKS["rounds"][0]["decks"][0]),
            (Sanction, SANCTION),
            (CommunityLink, COMMUNITY_LINK_ENTRY["link"]),
        ],
        ids=["tournament", "deck", "sanction", "community_link"],
    )
    def test_an_example_still_decodes_into_its_model(self, struct, payload):
        msgspec.json.decode(msgspec.json.encode(payload), type=struct)


class TestDaemonIdentity:
    @pytest.mark.asyncio
    async def test_a_daemon_token_reads_the_api(self, test_client, live_api):
        client_id, secret = await _register("daemon", [OAuthScope.API_READ])
        minted = await _mint(test_client, client_id, secret)
        assert minted.status_code == 200, minted.text
        body = minted.json()
        assert body["scope"] == "api:read"
        assert "refresh_token" not in body

        headers = {"Authorization": f"Bearer {body['access_token']}"}
        assert (
            await live_api.get("/v1/tournaments", headers=headers)
        ).status_code == 200

    @pytest.mark.asyncio
    async def test_the_app_refuses_the_token_it_minted(self, test_client):
        client_id, secret = await _register("app-refuses", [OAuthScope.API_READ])
        token = (await _mint(test_client, client_id, secret)).json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        assert (
            await test_client.get("/oauth/userinfo", headers=headers)
        ).status_code == 401

    @pytest.mark.asyncio
    async def test_deactivating_the_client_kills_a_live_token(
        self, test_client, live_api
    ):
        client_id, secret = await _register("revoked", [OAuthScope.API_READ])
        token = (await _mint(test_client, client_id, secret)).json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        assert (
            await live_api.get("/v1/tournaments", headers=headers)
        ).status_code == 200

        record = await get_oauth_client_by_client_id(client_id)
        await update_oauth_client(msgspec.structs.replace(record, active=False))
        assert (
            await live_api.get("/v1/tournaments", headers=headers)
        ).status_code == 401

    @pytest.mark.asyncio
    async def test_removing_the_scope_kills_a_live_token(self, test_client, live_api):
        client_id, secret = await _register("unscoped", [OAuthScope.API_READ])
        token = (await _mint(test_client, client_id, secret)).json()["access_token"]
        headers = {"Authorization": f"Bearer {token}"}
        assert (
            await live_api.get("/v1/tournaments", headers=headers)
        ).status_code == 200

        record = await get_oauth_client_by_client_id(client_id)
        await update_oauth_client(
            msgspec.structs.replace(record, scopes=[OAuthScope.PROFILE_READ])
        )
        assert (
            await live_api.get("/v1/tournaments", headers=headers)
        ).status_code == 401

    @pytest.mark.asyncio
    async def test_revoking_a_member_token_kills_it(self, test_client, live_api):
        client_id, secret = await _register("member-revoked", [OAuthScope.PROFILE_READ])
        jti = str(uuid7())
        await insert_oauth_token(
            OAuthToken(
                uid=str(uuid7()),
                modified=datetime.now(UTC),
                token_jti=jti,
                client_id=client_id,
                user_uid=str(uuid7()),
                scopes=[OAuthScope.PROFILE_READ],
                token_type="access",
                expires_at=datetime.now(UTC) + ACCESS_TOKEN_LIFETIME,
            )
        )
        token = _create_oauth_jwt(
            "member",
            "access",
            [OAuthScope.PROFILE_READ],
            client_id,
            jti,
            ACCESS_TOKEN_LIFETIME,
        )
        headers = {"Authorization": f"Bearer {token}"}
        assert (
            await live_api.get("/v1/tournaments", headers=headers)
        ).status_code == 200

        revoked = await test_client.post(
            "/oauth/revoke", json={**_grant(client_id, secret), "token": token}
        )
        assert revoked.status_code == 200, revoked.text
        assert (
            await live_api.get("/v1/tournaments", headers=headers)
        ).status_code == 401

    @pytest.mark.asyncio
    async def test_the_rfc_form_encoding_mints_the_same_token(
        self, test_client, live_api
    ):
        client_id, secret = await _register("form", [OAuthScope.API_READ])
        minted = await test_client.post("/oauth/token", data=_grant(client_id, secret))
        assert minted.status_code == 200, minted.text
        headers = {"Authorization": f"Bearer {minted.json()['access_token']}"}
        assert (
            await live_api.get("/v1/tournaments", headers=headers)
        ).status_code == 200

    @pytest.mark.asyncio
    async def test_a_client_without_the_scope_cannot_mint(self, test_client):
        client_id, secret = await _register("no-scope", [OAuthScope.PROFILE_READ])
        assert (await _mint(test_client, client_id, secret)).status_code == 400


class TestMemberSanctions:
    @pytest.mark.asyncio
    async def test_only_an_app_token_reads_standing_suspensions_and_probations(
        self, test_client, live_api
    ):
        now = datetime.now(UTC)
        member = User(uid=str(uuid7()), modified=now, name="Banned", vekn_id="7654321")
        await db.save_user(member)
        event = Tournament(
            uid=str(uuid7()),
            modified=now,
            name="Where it happened",
            state=TournamentState.FINISHED,
        )
        await seed_tournament(event)

        def sanction(level, expires_at=None, **fields) -> Sanction:
            return Sanction(
                uid=str(uuid7()),
                modified=now,
                user_uid=member.uid,
                issued_by_uid="tests",
                level=level,
                category=SanctionCategory.UNSPORTSMANLIKE_CONDUCT,
                description="test",
                issued_at=now - timedelta(days=60),
                expires_at=expires_at,
                **fields,
            )

        standing = [
            sanction(SanctionLevel.SUSPENSION),
            sanction(SanctionLevel.PROBATION, now + timedelta(days=30)),
        ]
        for s in [
            *standing,
            sanction(SanctionLevel.SUSPENSION, lifted_at=now, lifted_by_uid="tests"),
            sanction(SanctionLevel.PROBATION, now - timedelta(days=1)),
            sanction(SanctionLevel.SUSPENSION, deleted_at=now),
            sanction(SanctionLevel.WARNING, tournament_uid=event.uid),
        ]:
            await db.save_sanction(s)

        try:
            client_id, secret = await _register("bridge", [OAuthScope.API_READ])
            app_token = (await _mint(test_client, client_id, secret)).json()[
                "access_token"
            ]
            jti = str(uuid7())
            await insert_oauth_token(
                OAuthToken(
                    uid=str(uuid7()),
                    modified=now,
                    token_jti=jti,
                    client_id=client_id,
                    user_uid=member.uid,
                    scopes=[OAuthScope.PROFILE_READ],
                    token_type="access",
                    expires_at=now + ACCESS_TOKEN_LIFETIME,
                )
            )
            member_token = _create_oauth_jwt(
                member.uid,
                "access",
                [OAuthScope.PROFILE_READ],
                client_id,
                jti,
                ACCESS_TOKEN_LIFETIME,
            )

            as_app = await live_api.get(
                f"/v1/users/{member.vekn_id}",
                headers={"Authorization": f"Bearer {app_token}"},
            )
            assert as_app.status_code == 200, as_app.text
            assert as_app.json()["sanctions"] == [
                {
                    "level": s.level.value,
                    "expires_at": msgspec.to_builtins(s.expires_at),
                }
                for s in standing
            ]

            as_member = await live_api.get(
                f"/v1/users/{member.uid}",
                headers={"Authorization": f"Bearer {member_token}"},
            )
            assert as_member.status_code == 200, as_member.text
            assert "sanctions" not in as_member.json()
        finally:
            async with db.get_connection() as conn:
                await conn.execute(
                    "DELETE FROM objects WHERE uid = %s OR "
                    "(type = 'sanction' AND \"full\"->>'user_uid' = %s)",
                    (event.uid, member.uid),
                )


class TestExportDeckOwnership:
    @pytest.mark.asyncio
    async def test_export_omits_user_uid_on_non_finalists_and_anonymous_finalists(
        self, test_client, live_api, tmp_path, monkeypatch
    ):
        now = datetime.now(UTC)
        event = Tournament(
            uid=str(uuid7()),
            modified=now,
            name="All-mode export check",
            state=TournamentState.FINISHED,
            decklists_mode=DeckListsMode.ALL,
        )
        await seed_tournament(event)

        cases = [
            ("winner-anon", "u-win", True, True, AttributionKind.ANONYMOUS, True),
            ("finalist-owner", "u-fin-1", False, True, AttributionKind.OWNER, True),
            ("finalist-anon", "u-fin-2", False, True, AttributionKind.ANONYMOUS, False),
            ("other-owner", "u-nf-1", False, False, AttributionKind.OWNER, False),
            ("other-anon", "u-nf-2", False, False, AttributionKind.ANONYMOUS, False),
        ]
        decks: list[DeckObject] = []
        for label, user_uid, winner, finalist, kind, _ in cases:
            deck = DeckObject(
                uid=str(uuid7()),
                modified=now,
                tournament_uid=event.uid,
                user_uid=user_uid,
                name=label,
                cards={"100001": 4},
                attribution=DeckAttribution(kind=kind),
                public=True,
                winner=winner,
                finalist=finalist,
            )
            decks.append(deck)
            await db.save_object_from_model(ObjectType.DECK, deck)

        try:
            monkeypatch.setattr(snapshots, "SNAPSHOT_DIR", tmp_path)
            monkeypatch.setattr(snapshots, "_built_from", None)
            await snapshots.generate_snapshots()

            client_id, secret = await _register("exporter", [OAuthScope.API_READ])
            token = (await _mint(test_client, client_id, secret)).json()["access_token"]
            resp = await live_api.get(
                "/v1/export", headers={"Authorization": f"Bearer {token}"}
            )
            assert resp.status_code == 200, resp.text

            exported = {}
            for line in gzip.decompress(resp.content).decode().splitlines():
                row = json.loads(line)
                if row["type"] == "deck":
                    exported[row["data"]["uid"]] = row["data"]

            for deck, (_, user_uid, _, _, _, expect_uid) in zip(
                decks, cases, strict=True
            ):
                payload = exported[deck.uid]
                if expect_uid:
                    assert payload["user_uid"] == user_uid, deck.name
                else:
                    assert "user_uid" not in payload, deck.name
        finally:
            async with db.get_connection() as conn:
                await conn.execute(
                    "DELETE FROM objects WHERE uid = ANY(%s)",
                    ([event.uid, *(d.uid for d in decks)],),
                )


class TestCommunityLinksStream:
    @pytest.mark.asyncio
    async def test_community_links_emits_placement_countries_and_pins(
        self, test_client, live_api
    ):
        now = datetime.now(UTC)
        member = User(
            uid=str(uuid7()),
            modified=now,
            name="Linker",
            country="FR",
            vekn_id="7654322",
            community_links=[
                CommunityLink(
                    type="discord",
                    url="https://discord.gg/vtes-world",
                    label="World Discord",
                    placement=LinkPlacement.COMMUNITY,
                    countries=[],
                ),
                CommunityLink(
                    type="forum",
                    url="https://forum.vtes.fr/",
                    label="VTES France",
                    countries=["BE", "FR"],
                    pinned_countries=["FR"],
                ),
            ],
        )
        await db.save_user(member)
        client_id, secret = await _register("links-reader", [OAuthScope.API_READ])
        token = (await _mint(test_client, client_id, secret)).json()["access_token"]
        resp = await live_api.get(
            "/v1/community-links", headers={"Authorization": f"Bearer {token}"}
        )
        assert resp.status_code == 200, resp.text
        rows = [
            json.loads(line)["data"]["link"]
            for line in resp.text.splitlines()
            if json.loads(line)["type"] == "community_link"
        ]
        by_url = {row["url"]: row for row in rows}
        world = by_url["https://discord.gg/vtes-world"]
        assert (world["placement"], world["countries"], world["pinned_countries"]) == (
            "community",
            [],
            [],
        )
        assert "country" not in world and "note" not in world
        fr = by_url["https://forum.vtes.fr/"]
        assert (fr["placement"], fr["countries"], fr["pinned_countries"]) == (
            "community",
            ["BE", "FR"],
            ["FR"],
        )
