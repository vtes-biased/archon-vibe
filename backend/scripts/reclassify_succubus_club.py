"""One-time post-deploy reclassification of existing Succubus Club tournaments
from Unsanctioned to Succubus Club, catching up online ratings and TWDA
submission for finished ones.

    # report matching tournaments without writing
    /opt/archon/backend/.venv/bin/python \
      /opt/archon/backend/scripts/reclassify_succubus_club.py

    # reclassify, recompute online ratings, submit TWDA, and rebuild snapshots
    … reclassify_succubus_club.py --apply

Idempotent: targets only live online tournaments still carrying platform
`Unsanctioned` (the two reviewed events 13736 and 1DVP9D, plus any other
Unsanctioned online event naming Succubus Club).
"""

import argparse
import asyncio
import importlib.util
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

try:
    _have_backend = importlib.util.find_spec("backend.src") is not None
except ModuleNotFoundError:
    _have_backend = False
if not _have_backend:
    sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from backend.src import db, http_client  # noqa: E402
from backend.src.models import OnlinePlatform, Role, TournamentState  # noqa: E402
from backend.src.ratings import (  # noqa: E402
    rating_category_for_tournament,
    recompute_ratings_for_players,
)
from backend.src.routes.tournaments import _process_event  # noqa: E402
from backend.src.snapshots import generate_snapshots  # noqa: E402
from backend.src.twda import maybe_submit_twda  # noqa: E402

# 13736 ("Succubus Club") and 1DVP9D ("New Years Blood 2027")
KNOWN_UIDS = [
    "01a2048f-20c0-710d-a58b-4efa7bf3e1af",
    "01a2a472-2601-7110-99ef-224b49d0b085",
]

FIND_TARGETS_QUERY = r"""
    SELECT uid, "full"->>'event_code', "full"->>'state', "full"->>'name'
    FROM objects
    WHERE type = 'tournament'
      AND deleted_at IS NULL
      AND ("full"->>'online')::boolean IS TRUE
      AND "full"->>'platform' = 'Unsanctioned'
      AND (
        uid = ANY(%s)
        OR concat_ws(
          ' ',
          "full"->>'name',
          "full"->>'venue',
          "full"->>'venue_url',
          "full"->>'description'
        ) ~* '\msuccubus\s*club\M'
      )
    ORDER BY "full"->>'start' NULLS LAST, uid
"""


async def reclassify(*, apply: bool = False) -> list[str]:
    async with db.get_connection() as conn:
        result = await conn.execute(FIND_TARGETS_QUERY, (KNOWN_UIDS,))
        targets = await result.fetchall()

    reclassified: list[str] = []
    for uid, event_code, state, name in targets:
        label = f"{event_code or '-'} ({uid}) [{state}] {name}"
        if not apply:
            print(f"  would reclassify: {label}")
            continue

        actor = {
            "uid": "post-deploy",
            "roles": [Role.IC.value],
            "is_organizer": True,
            "can_organize_league_uids": [],
            "now": datetime.now(UTC).isoformat(),
        }
        action = {
            "type": "UpdateConfig",
            "config": {"platform": OnlinePlatform.SUCCUBUS_CLUB.value},
        }
        async with db.tournament_transaction(uid) as (locked, tx_conn):
            if locked is None or locked.platform != OnlinePlatform.UNSANCTIONED:
                print(f"  skipped (moved): {label}")
                continue
            updated, _deck_ops, _bd = await _process_event(
                locked, action, actor, tx_conn
            )

        reclassified.append(uid)
        detail = f"platform={updated.platform}"
        if updated.state == TournamentState.FINISHED:
            player_uids = {p.user_uid for p in updated.players if p.user_uid}
            category = rating_category_for_tournament(updated)
            rated = await recompute_ratings_for_players(player_uids, category)
            await maybe_submit_twda(updated)
            refreshed = await db.get_tournament_by_uid(uid)
            status = refreshed.twda_status if refreshed else None
            twda_summary = (
                f"{status.outcome.value}:{status.reason or status.pr_url}"
                if status
                else "none"
            )
            detail += f", ratings_updated={len(rated)}, twda={twda_summary}"
        print(f"  reclassified: {label} -> {detail}")

    return reclassified


async def run(args: argparse.Namespace) -> int:
    db.DB_URL = args.dsn
    os.environ["DATABASE_URL"] = args.dsn
    await db.init_db()
    try:
        changed = await reclassify(apply=args.apply)
        if not args.apply:
            print("Dry run — pass --apply to write.")
            return 0
        print(f"Reclassified {len(changed)} tournament(s).")
        if changed:
            print(f"Snapshots regenerated: {await generate_snapshots()}")
        return 0
    finally:
        await http_client.close()
        await db.close_db()


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dsn", default=os.getenv("DATABASE_URL"), help="target DSN")
    p.add_argument(
        "--apply", action="store_true", help="write; without it, report only"
    )
    args = p.parse_args()
    if not args.dsn:
        p.error("--dsn or DATABASE_URL is required")
    return args


if __name__ == "__main__":
    sys.exit(asyncio.run(run(parse_args())))
