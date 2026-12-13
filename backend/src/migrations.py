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
from .community_links import link_key
from .geonames import load_cities
from .models import LINK_DEFAULT_PLACEMENT, CommunityLinkType, ObjectType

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


_PLACEMENT_RENAME = {"channel": "community", "profile": "personal"}
_WORLDWIDE_LINK_KEYS = frozenset(
    {
        "discord.gg/vampire-the-eternal-struggle-official-887471681277399091",
        "reddit.com/r/vtes",
        "old.reddit.com/r/vtes",
    }
)


def _rework_community_links(full: dict) -> None:
    owner_country = (full.get("country") or "").upper() or None
    for link in full.get("community_links") or []:
        raw_place = link.get("placement")
        if raw_place is None:
            placement = LINK_DEFAULT_PLACEMENT[CommunityLinkType(link["type"])].value
        else:
            placement = _PLACEMENT_RENAME.get(raw_place, raw_place)
        link["placement"] = placement
        link.pop("note", None)
        old_country = (link.pop("country", None) or "").upper() or None
        old_mod = link.get("moderation")
        worldwide = link_key(link["url"]).casefold() in _WORLDWIDE_LINK_KEYS

        if placement == "community":
            if worldwide:
                countries: list[str] = []
            elif link.get("countries"):
                countries = sorted({c.upper() for c in link["countries"] if c})
            else:
                fallback = old_country or owner_country
                countries = [fallback] if fallback else []
        else:
            countries = []

        existing_pins = {c.upper() for c in (link.get("pinned_countries") or []) if c}
        if old_mod == "national":
            link["moderation"] = None
            pin_country = old_country or owner_country
            if placement != "personal" and not worldwide and pin_country:
                existing_pins.add(pin_country)
            pins = (
                sorted(existing_pins & set(countries))
                if placement == "community"
                else (sorted(existing_pins) if placement == "content" else [])
            )
        elif old_mod in ("hidden", "global"):
            if placement == "personal" and old_mod == "global":
                link["moderation"] = None
            pins = []
        else:
            link["moderation"] = None
            pins = (
                sorted(existing_pins & set(countries))
                if placement == "community"
                else (sorted(existing_pins) if placement == "content" else [])
            )

        link["countries"] = countries
        link["pinned_countries"] = pins
        link["languages"] = (
            list(link.get("languages") or []) if placement == "content" else []
        )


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
    Migration(
        name="rework-community-links",
        obj_type=ObjectType.USER,
        pending="""
            SELECT uid FROM objects
            WHERE type = 'user'
              AND "full"->'community_links' <> '[]'::jsonb
              AND EXISTS (
                SELECT 1 FROM jsonb_array_elements("full"->'community_links') el
                WHERE el ? 'country'
                   OR el ? 'note'
                   OR NOT (el ? 'countries')
                   OR NOT (el ? 'pinned_countries')
                   OR el->>'placement' IS NULL
                   OR el->>'placement' IN ('channel', 'profile')
                   OR el->>'moderation' = 'national'
                   OR (el->>'placement' <> 'content'
                       AND coalesce(el->'languages', '[]'::jsonb) <> '[]'::jsonb)
              )
        """,
        rewrite=_rework_community_links,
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
