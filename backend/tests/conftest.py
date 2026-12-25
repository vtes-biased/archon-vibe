"""Test fixtures and configuration."""

import os
import sys
from collections.abc import AsyncIterator
from pathlib import Path
from urllib.parse import urlparse, urlunparse

import psycopg
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from psycopg import sql

backend_src = Path(__file__).parent.parent / "src"
sys.path.insert(0, str(backend_src.parent))

_TEST_DB_URL = os.getenv(
    "TEST_DATABASE_URL",
    "postgresql://archon:archon_dev_password@localhost:5433/archon_test",
)
os.environ["DATABASE_URL"] = _TEST_DB_URL
# A two-card subset of the real card database: engine/data/cards.json is a
# generated artifact that CI never downloads, so tests pin their own.
os.environ["CARDS_JSON_PATH"] = str(Path(__file__).parent / "fixtures" / "cards.json")
os.environ["LINK_CHECKS_ENABLED"] = "false"


def _ensure_test_db_exists() -> None:
    """Create the test database if it doesn't exist and disable WAL fsync on it."""
    parsed = urlparse(_TEST_DB_URL)
    db_name = parsed.path.lstrip("/")
    if db_name == "archon":
        raise RuntimeError("Refusing to run tests against the dev 'archon' database")
    admin_url = urlunparse(parsed._replace(path="/postgres"))
    with psycopg.connect(admin_url, autocommit=True) as conn:
        exists = conn.execute(
            "SELECT 1 FROM pg_database WHERE datname = %s", (db_name,)
        ).fetchone()
        if not exists:
            conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(db_name)))
        conn.execute(
            sql.SQL("ALTER DATABASE {} SET synchronous_commit = off").format(
                sql.Identifier(db_name)
            )
        )


# migrate_from_archon.py imports as `backend.src.*`; this harness sets up `src.*`.
# Alias both names to one module object, or the script's db calls miss test_db()'s init_db().
import importlib
import types
from datetime import UTC, datetime, timedelta
from uuid import uuid7

from src import db, http_client
from src.main import app
from src.models import ObjectType, Role, User
from src.routes.auth import create_access_token

sys.modules.setdefault("backend", types.ModuleType("backend"))
sys.modules["backend"].src = sys.modules["src"]
sys.modules["backend.src"] = sys.modules["src"]
for _mod in ("db", "models"):
    sys.modules[f"backend.src.{_mod}"] = importlib.import_module(f"src.{_mod}")


def _generate_test_users(count: int = 400) -> list[User]:
    countries = ("US", "FR", "DE", "ES", "BR", "SE", "PL", "FI")
    role_cycle: list[list[Role]] = [[Role.IC], [Role.NC], [Role.PRINCE], []]
    base_time = datetime.now(UTC)
    users = []
    for i in range(count):
        roles = role_cycle[i] if i < len(role_cycle) else []
        vekn_id = str(1000000 + i) if (roles or i % 5 != 0) else None
        users.append(
            User(
                uid=str(uuid7()),
                modified=base_time - timedelta(minutes=i),
                name=f"Player {i}",
                country=countries[i % len(countries)],
                vekn_id=vekn_id,
                roles=roles,
            )
        )
    return users


def make_auth_header(user_uid: str) -> dict[str, str]:
    token, _ = create_access_token(user_uid)
    return {"Authorization": f"Bearer {token}"}


async def seed_tournament(tournament):
    """Persist a tournament in test setup. save_tournament requires a conn (the prod
    row-lock invariant); a fresh seed just needs any connection, no FOR UPDATE lock."""
    async with db.get_connection() as conn:
        return await db.save_tournament(tournament, conn=conn)


@pytest_asyncio.fixture(scope="session")
async def _db_session() -> AsyncIterator[str]:
    _ensure_test_db_exists()
    await db.init_db()
    async with db.get_connection() as conn:
        rows = await (
            await conn.execute(
                "SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename"
            )
        ).fetchall()
    wipe_sql = "; ".join(f'DELETE FROM "{r[0]}"' for r in rows)
    async with db.get_connection() as conn:
        await conn.execute(wipe_sql)
    try:
        yield wipe_sql
    finally:
        await http_client.close()
        await db.close_db()


@pytest_asyncio.fixture
async def test_db(_db_session: str) -> AsyncIterator[None]:
    try:
        yield
    finally:
        async with db.get_connection() as conn:
            await conn.execute(_db_session)


@pytest_asyncio.fixture
async def test_client(test_db) -> AsyncIterator[AsyncClient]:
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        yield client


@pytest_asyncio.fixture
async def populated_db(test_db) -> list[User]:
    users = _generate_test_users(400)
    async with db.get_connection() as conn, conn.transaction():
        for user in users:
            await db.save_object_from_model(ObjectType.USER, user, conn=conn)
    return users
