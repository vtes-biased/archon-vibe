from datetime import UTC, datetime
from uuid import uuid7

import pytest
import src.db as db
from src.models import Role, User

from tests.conftest import make_auth_header

PARIS = 2988507


@pytest.mark.asyncio
async def test_in_person_event_needs_a_geonames_city(test_client):
    ic = User(uid=str(uuid7()), modified=datetime.now(UTC), name="IC", roles=[Role.IC])
    await db.save_user(ic)
    h = make_auth_header(ic.uid)
    event = {"name": "City", "start": "2026-10-10T10:00", "country": "FR"}
    created = None
    try:
        missing = await test_client.post("/api/tournaments/", json=event, headers=h)
        assert missing.status_code == 422

        abroad = event | {"city_geoname_id": 2692969}
        foreign = await test_client.post("/api/tournaments/", json=abroad, headers=h)
        assert foreign.status_code == 422

        named = event | {"city": "Lutetia", "city_geoname_id": PARIS}
        created = await test_client.post("/api/tournaments/", json=named, headers=h)
        assert created.status_code == 201
        assert (created.json()["city"], created.json()["city_geoname_id"]) == (
            "Paris",
            PARIS,
        )
    finally:
        async with db.get_connection() as conn:
            if created is not None and created.status_code == 201:
                await conn.execute(
                    "DELETE FROM objects WHERE uid = %s", (created.json()["uid"],)
                )
            await conn.execute("DELETE FROM objects WHERE uid = %s", (ic.uid,))


@pytest.mark.asyncio
async def test_a_member_city_is_picked_never_typed(test_client):
    member = User(uid=str(uuid7()), modified=datetime.now(UTC), name="M", country="FR")
    await db.save_user(member)
    h = make_auth_header(member.uid)
    try:
        typed = await test_client.patch("/auth/me", json={"city": "Paris"}, headers=h)
        assert typed.status_code == 422

        abroad = {"city_geoname_id": 2692969}
        foreign = await test_client.patch("/auth/me", json=abroad, headers=h)
        assert foreign.status_code == 422

        named = {"city": "Lutetia", "city_geoname_id": PARIS}
        picked = await test_client.patch("/auth/me", json=named, headers=h)
        assert picked.status_code == 200
        user = picked.json()["user"]
        assert (user["city"], user["city_geoname_id"]) == ("Paris", PARIS)

        moved = await test_client.patch("/auth/me", json={"country": "SE"}, headers=h)
        assert moved.json()["user"].get("city") is None
    finally:
        async with db.get_connection() as conn:
            await conn.execute("DELETE FROM objects WHERE uid = %s", (member.uid,))


@pytest.mark.asyncio
async def test_resending_a_held_city_never_rechecks_it(test_client):
    member = User(
        uid=str(uuid7()),
        modified=datetime.now(UTC),
        name="M",
        country="FR",
        city="Malmö",
        city_geoname_id=2692969,
    )
    await db.save_user(member)
    try:
        resent = {"nickname": "m", "city": "Malmö", "city_geoname_id": 2692969}
        saved = await test_client.patch(
            "/auth/me", json=resent, headers=make_auth_header(member.uid)
        )
        assert saved.status_code == 200
    finally:
        async with db.get_connection() as conn:
            await conn.execute("DELETE FROM objects WHERE uid = %s", (member.uid,))
