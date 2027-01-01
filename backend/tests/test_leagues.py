"""League API tests for the optional best_n standings cap."""

from datetime import UTC, datetime
from uuid import uuid7

import pytest
from httpx import AsyncClient
from src import db
from src.models import Role, User

from tests.conftest import make_auth_header


@pytest.mark.asyncio
async def test_league_best_n_lifecycle(test_client: AsyncClient, test_db):
    ic = User(
        uid=str(uuid7()),
        modified=datetime.now(UTC),
        name="IC",
        country="CZ",
        roles=[Role.IC],
    )
    await db.save_user(ic)
    headers = make_auth_header(ic.uid)

    bad = await test_client.post(
        "/api/leagues",
        json={"name": "Bad", "best_n": -1},
        headers=headers,
    )
    assert bad.status_code == 400

    created = await test_client.post(
        "/api/leagues",
        json={
            "name": "Czechia 2026",
            "country": "CZ",
            "standings_mode": "GP",
            "best_n": 3,
        },
        headers=headers,
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["best_n"] == 3
    uid = body["uid"]

    renamed = await test_client.put(
        f"/api/leagues/{uid}",
        json={"name": "Czechia League 2026"},
        headers=headers,
    )
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["best_n"] == 3

    zeroed = await test_client.put(
        f"/api/leagues/{uid}",
        json={"best_n": 0},
        headers=headers,
    )
    assert zeroed.status_code == 200, zeroed.text
    assert zeroed.json()["best_n"] is None

    capped = await test_client.put(
        f"/api/leagues/{uid}",
        json={"best_n": 4},
        headers=headers,
    )
    assert capped.status_code == 200
    assert capped.json()["best_n"] == 4

    cleared = await test_client.put(
        f"/api/leagues/{uid}",
        json={"best_n": None},
        headers=headers,
    )
    assert cleared.status_code == 200
    assert cleared.json()["best_n"] is None

    bad_update = await test_client.put(
        f"/api/leagues/{uid}",
        json={"best_n": -2},
        headers=headers,
    )
    assert bad_update.status_code == 400
