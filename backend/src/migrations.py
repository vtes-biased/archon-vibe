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
import re
import sys
from collections.abc import Callable
from dataclasses import dataclass

from . import db
from .models import ObjectType, OnlinePlatform

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Migration:
    name: str
    obj_type: ObjectType | None
    pending: str
    rewrite: Callable[..., None]


_ONLINE_PLATFORM_OVERRIDES: dict[str, str] = {
    "019f1a1a-5f99-712d-8226-00ee34c63b79": OnlinePlatform.JOL.value,
    "019f1a1a-887d-70b8-8ee2-89469db2b52f": OnlinePlatform.JOL.value,
    "019f1a1a-9fed-7080-a223-2fbcae765f50": OnlinePlatform.JOL.value,
    "019f1a1a-ad39-773b-acdc-63a6f149bb7c": OnlinePlatform.JOL.value,
    "019f1a1a-c2d9-74a2-ad6d-118f661954b7": OnlinePlatform.JOL.value,
    "04a77bd0-f114-4cad-86ad-9ed7c7436f11": OnlinePlatform.JOL.value,
    "2655f085-b7a5-4e04-855f-9aae744e19da": OnlinePlatform.JOL.value,
    "019fac82-5cb4-74e5-8f82-fe5732e5e2f7": OnlinePlatform.JOL.value,
    "01a0fd2b-5dbe-77ad-ba72-40f2aa79ed24": OnlinePlatform.JOL.value,
    "01a1d67e-b518-77b5-82bc-e2b1cfc2be68": OnlinePlatform.JOL.value,
    "01a299ec-8883-7156-8d29-9ab85c9ba119": OnlinePlatform.JOL.value,
    "019f1a1a-3b56-71df-9117-199f2b638a8a": OnlinePlatform.UNSANCTIONED.value,
    "4750d44c-8042-4e1c-b87b-430ceb3fd763": OnlinePlatform.UNSANCTIONED.value,
    "e8c6e3e9-614e-4e35-ab0e-713ba861d1e5": OnlinePlatform.UNSANCTIONED.value,
    "bb086b7b-8ee5-4685-b63b-16d41301d944": OnlinePlatform.UNSANCTIONED.value,
    "a50ecb45-a17e-4af5-8412-6b0f3e169339": OnlinePlatform.UNSANCTIONED.value,
    "762e17d5-e919-4256-b073-acda487d40d0": OnlinePlatform.UNSANCTIONED.value,
    "17ce8940-fa6d-4450-8f21-79ca9fcd41d1": OnlinePlatform.UNSANCTIONED.value,
    "01a14463-3e6e-7433-a841-6d1bd661b11f": OnlinePlatform.UNSANCTIONED.value,
    "01a1bf71-fa07-75d2-9753-3199a1e74c25": OnlinePlatform.UNSANCTIONED.value,
    "01a2048f-20c0-710d-a58b-4efa7bf3e1af": OnlinePlatform.UNSANCTIONED.value,
    "01a2a472-2601-7110-99ef-224b49d0b085": OnlinePlatform.UNSANCTIONED.value,
    "01a2c489-b065-71e4-8ed1-52bedc043563": OnlinePlatform.UNSANCTIONED.value,
    "01a2c10c-a279-75c6-b6a1-3a6883a7b94b": OnlinePlatform.UNSANCTIONED.value,
}
_JOL_RE = re.compile(r"\b(jol|jyhad\s*online|deckserver\.net)\b", re.I)
_UNSANCTIONED_RE = re.compile(
    r"\b(tts|tabletop\s*simulator|meia\s*lua|meialua|succubus\s*club|multi[- ]?platform)\b",
    re.I,
)


def _backfill_online_platform(full: dict) -> None:
    uid = full.get("uid") or ""
    if uid in _ONLINE_PLATFORM_OVERRIDES:
        platform = _ONLINE_PLATFORM_OVERRIDES[uid]
    else:
        text = " ".join(
            str(full.get(k) or "")
            for k in ("name", "venue", "venue_url", "description")
        )
        if _UNSANCTIONED_RE.search(text):
            platform = OnlinePlatform.UNSANCTIONED.value
        elif _JOL_RE.search(text):
            platform = OnlinePlatform.JOL.value
        else:
            platform = OnlinePlatform.LACKEY.value
    full["platform"] = platform
    if platform == OnlinePlatform.UNSANCTIONED.value and full.get("rank"):
        full["rank"] = ""


MIGRATIONS: tuple[Migration, ...] = (
    Migration(
        name="online-tournament-platform",
        obj_type=ObjectType.TOURNAMENT,
        pending="""
            SELECT uid FROM objects
            WHERE type = 'tournament'
              AND deleted_at IS NULL
              AND ("full"->>'online')::boolean IS TRUE
              AND "full"->>'platform' IS NULL
        """,
        rewrite=_backfill_online_platform,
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
