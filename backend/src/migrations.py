"""Ordered rewrites of stored documents, run from the lifespan before serving.

Report mode runs the same guards without the app:

    uv run python -m backend.src.migrations --dsn "$DATABASE_URL"
    uv run python -m backend.src.migrations --dsn "$DATABASE_URL" --apply
"""

import argparse
import asyncio
import json
import logging
import os
import sys
from collections.abc import Callable
from dataclasses import dataclass

from . import db
from .geonames import load_cities
from .models import ObjectType

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Migration:
    name: str
    obj_type: ObjectType | None
    pending: str
    rewrite: Callable[..., None]


def _pick_member_city(full: dict) -> None:
    country = (full.get("country") or "").upper()
    name = full["city"].casefold()
    picked = next(
        (
            c
            for c in load_cities()
            if country
            and c["country_code"].upper() == country
            and name in (c["name"].casefold(), c["ascii_name"].casefold())
        ),
        None,
    )
    full["city"] = picked["name"] if picked else None
    full["city_geoname_id"] = picked["geoname_id"] if picked else None


MIGRATIONS: tuple[Migration, ...] = (
    Migration(
        name="member-city-picked",
        obj_type=ObjectType.USER,
        pending="""
            SELECT uid FROM objects
            WHERE type = 'user'
              AND coalesce("full"->>'city', '') <> ''
              AND "full"->>'city_geoname_id' IS NULL
        """,
        rewrite=_pick_member_city,
    ),
)

_LOCK_ROW = 'SELECT "full", deleted_at FROM objects WHERE uid = %s FOR UPDATE'
_LOCK_AUTH_METHOD = "SELECT data FROM auth_methods WHERE uid = %s FOR UPDATE"


async def run_migrations(*, apply: bool = True) -> dict[str, int]:
    """Rewrite every pending row, entry by entry, and return the counts."""
    counts: dict[str, int] = {}
    for migration in MIGRATIONS:
        async with db.batch_read_connection() as conn:
            result = await conn.execute(migration.pending)
            rows = await result.fetchall()
        if not rows:
            continue
        if not apply:
            counts[migration.name] = len(rows)
            continue

        rewritten = 0
        async with db.get_connection() as conn:
            for uid, *computed in rows:
                # One transaction PER ROW: a shared CURRENT_TIMESTAMP is what a
                # catch-up cursor's strict `modified_at > since` splits across.
                async with conn.transaction():
                    if migration.obj_type is None:
                        result = await conn.execute(_LOCK_AUTH_METHOD, (uid,))
                        row = await result.fetchone()
                        if row is None:
                            continue
                        migration.rewrite(row[0], *computed)
                        await conn.execute(
                            "UPDATE auth_methods SET data = %s WHERE uid = %s",
                            (json.dumps(row[0]), uid),
                        )
                        rewritten += 1
                        continue
                    result = await conn.execute(_LOCK_ROW, (uid,))
                    row = await result.fetchone()
                    if row is None:
                        continue  # hard-deleted since the sweep began
                    full_data, deleted_at = row
                    migration.rewrite(full_data, *computed)
                    await db.save_object(
                        migration.obj_type,
                        uid,
                        full_data,
                        conn=conn,
                        deleted_at=deleted_at.isoformat() if deleted_at else None,
                    )
                    rewritten += 1
        counts[migration.name] = rewritten
        logger.info(f"Migration {migration.name}: rewrote {rewritten} row(s)")
    return counts


async def _report(args: argparse.Namespace) -> int:
    db.DB_URL = args.dsn
    await db.init_db()
    try:
        counts = await run_migrations(apply=args.apply)
    finally:
        await db.close_db()
    verb = "rewritten" if args.apply else "to rewrite (use --apply)"
    for migration in MIGRATIONS:
        print(f"{migration.name}: {counts.get(migration.name, 0)} row(s) {verb}.")
    return 0


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Run the stored-value migrations.")
    p.add_argument("--dsn", default=os.getenv("DATABASE_URL"), help="target DSN")
    p.add_argument("--apply", action="store_true", help="write the rewrites")
    args = p.parse_args()
    if not args.dsn:
        p.error("--dsn or DATABASE_URL is required")
    return args


if __name__ == "__main__":
    sys.exit(asyncio.run(_report(parse_args())))
