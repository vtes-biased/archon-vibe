"""Targeted organizer-view invalidation (205d).

When an organizer is removed, the old code forced a full resync. The new path
(_invalidate_organizer_view) instead pushes just the affected objects to just that user:
the tournament downgraded to member, and — the leak fix — a TOMBSTONE for each private
deck, whose member projection is null and so could never be evicted by the since-catch-up.
Both frames carry the recomputed access-version so the client doesn't resync at reconnect.
"""

import json
from datetime import UTC, datetime

import pytest
from src import db
from src.broadcast import SSEConnection, _sse_connections
from src.decks import withdraw_private_decks
from src.main import _overlay_frames
from src.models import (
    DeckAttribution,
    DeckObject,
    DeckView,
    ObjectType,
    Tournament,
    TournamentState,
    User,
)
from src.routes.tournaments import _invalidate_organizer_view

from tests.conftest import seed_tournament

NOW = datetime.now(UTC)
PUSH_TS = "2026-06-15T00:00:00"


async def _drain(conn: SSEConnection) -> dict[str, dict]:
    frames = {}
    while not conn.queue.empty():
        f = json.loads(conn.queue.get_nowait().removeprefix("data: ").strip())
        frames[f["type"]] = f
    return frames


@pytest.mark.asyncio
async def test_remove_organizer_tombstones_private_deck(test_db):
    org = User(uid="org-x", modified=NOW, name="Org", vekn_id="111")
    await db.save_user(org)
    # A private (non-public) deck owned by another player — its member projection is null.
    deck = DeckObject(
        uid="deck-x",
        modified=NOW,
        tournament_uid="trn-x",
        user_uid="other",
        public=False,
        cards={"Card": 1},
    )
    await db.save_object_from_model(ObjectType.DECK, deck)
    # The tournament AFTER removal: `org` is no longer an organizer.
    t = Tournament(uid="trn-x", modified=NOW, name="T", organizers_uids=[])
    bd = await seed_tournament(t)
    assert (
        bd.modified_at
    )  # self-heal invariant: the row was (re)written, modified_at moved

    conn = SSEConnection(user=org)
    _sse_connections.clear()
    _sse_connections.add(conn)
    try:
        await _invalidate_organizer_view(t, "org-x", PUSH_TS)
        frames = await _drain(conn)
    finally:
        _sse_connections.clear()
        async with db.get_connection() as c:
            await c.execute("DELETE FROM objects WHERE uid IN ('trn-x', 'deck-x')")

    # Tournament downgraded to member: the full-only checkin_code is gone; av rides along.
    assert "checkin_code" not in frames["tournament"]["data"]
    assert frames["tournament"]["av"]
    # Private deck evicted via tombstone — contents gone, deleted_at set.
    assert frames["deck"]["data"]["deleted_at"] == PUSH_TS
    assert "cards" not in frames["deck"]["data"]
    assert frames["deck"]["av"] == frames["tournament"]["av"]


@pytest.mark.asyncio
async def test_withdraw_private_decks_and_overlay_deliver_stub_not_contents(test_db):
    org = User(uid="org-w", modified=NOW, name="Org", vekn_id="112")
    await db.save_user(org)
    t = Tournament(
        uid="trn-w",
        modified=NOW,
        name="Finished Event",
        state=TournamentState.FINISHED,
        organizers_uids=[org.uid],
        winner="winner-w",
    )
    await seed_tournament(t)

    non_winner = DeckObject(
        uid="deck-nw",
        modified=NOW,
        tournament_uid=t.uid,
        user_uid="player-w",
        name="Secret Deck",
        comments="Do not leak",
        cards={"100001": 12},
        attribution=DeckAttribution(kind="Member", vekn_id="1000001"),
        public=False,
        winner=False,
        private=True,
        views=[DeckView(user_uid=org.uid, round=0)],
    )
    winner = DeckObject(
        uid="deck-win",
        modified=NOW,
        tournament_uid=t.uid,
        user_uid="winner-w",
        name="Winning Deck",
        cards={"100001": 12},
        public=True,
        winner=True,
        finalist=True,
        private=True,
    )
    own = DeckObject(
        uid="deck-own",
        modified=NOW,
        tournament_uid=t.uid,
        user_uid=org.uid,
        name="Org Own Private",
        cards={"100002": 10},
        public=False,
        winner=False,
        private=True,
    )
    for d in (non_winner, winner, own):
        await db.save_object_from_model(ObjectType.DECK, d)

    conn = SSEConnection(user=org)
    _sse_connections.clear()
    _sse_connections.add(conn)
    try:
        await withdraw_private_decks(t)
        pushed: dict[str, dict] = {}
        while not conn.queue.empty():
            f = json.loads(conn.queue.get_nowait().removeprefix("data: ").strip())
            if f["type"] == "deck":
                pushed[f["data"]["uid"]] = f["data"]
    finally:
        _sse_connections.clear()

    assert pushed["deck-nw"]["private"] is True
    assert pushed["deck-nw"]["cards"] == {}
    assert pushed["deck-nw"]["name"] == ""
    assert pushed["deck-nw"]["comments"] == ""
    assert pushed["deck-nw"]["views"] == []

    assert pushed["deck-win"]["cards"] == {"100001": 12}
    assert "private" not in pushed["deck-win"]

    assert pushed["deck-own"]["cards"] == {"100002": 10}
    assert pushed["deck-own"]["private"] is True

    overlay_frames, _ = await _overlay_frames(org)
    overlay_decks: dict[str, dict] = {}
    for line in overlay_frames:
        msg = json.loads(line.removeprefix("data: ").strip())
        if msg["type"] == "decks":
            for item in msg["data"]:
                overlay_decks[item["uid"]] = item

    assert overlay_decks["deck-nw"]["private"] is True
    assert overlay_decks["deck-nw"]["cards"] == {}
    assert overlay_decks["deck-own"]["cards"] == {"100002": 10}
    assert "deck-win" not in overlay_decks

    async with db.get_connection() as c:
        row_nw = await (
            await c.execute(
                'SELECT "public", "member", "api" FROM objects WHERE uid = %s',
                ("deck-nw",),
            )
        ).fetchone()
        assert row_nw == (None, None, None)
        row_win = await (
            await c.execute(
                'SELECT "public", "member", "api" FROM objects WHERE uid = %s',
                ("deck-win",),
            )
        ).fetchone()
        assert row_win is not None and row_win[0] is None
        assert "private" not in row_win[1]
        assert "private" not in row_win[2]
