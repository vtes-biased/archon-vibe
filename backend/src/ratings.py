"""Rating aggregation: recomputes player ratings when tournaments finish, using
the Rust engine for per-tournament point calculation. Embedded into User objects,
no separate Rating table."""

import calendar
import logging
from contextlib import aclosing
from datetime import UTC, datetime

import msgspec
from archon_engine import PyEngine

from .broadcast import broadcast_precomputed
from .db import (
    BroadcastData,
    decode_json,
    get_all_tournament_wins,
    get_connection,
    get_sanctions_for_tournament,
    get_user_uids_with_rating,
    get_user_uids_with_wins,
    get_users_by_uids,
    save_user,
    stream_finished_tournaments_for_category,
    stream_objects_new,
)
from .models import (
    CategoryRating,
    PlayerState,
    RatingCategory,
    SanctionLevel,
    Tournament,
    TournamentRatingEntry,
    User,
)

logger = logging.getLogger(__name__)

# Rolling window for rating computation
RATING_WINDOW_MONTHS = 18
TOP_N = 8
_USER_BATCH = 500

_engine = PyEngine()


def rating_category_for_tournament(t: Tournament) -> RatingCategory:
    """Map tournament format + online to RatingCategory."""
    engine = _engine
    cat_str = engine.rating_category(t.format.value, t.online)
    return RatingCategory(cat_str)


def _players_with_rounds(t: Tournament) -> set[str]:
    """user_uids of players who played at least 1 round. Gates on `rounds`, not
    `finals`: a VEKN import has no per-round detail but DOES carry a reconstructed
    finals object (a subset), so counting it would undercount the field."""
    if t.rounds:
        played = set()
        for round_tables in t.rounds:
            for table in round_tables:
                for seat in table.seating:
                    if seat.player_uid:
                        played.add(seat.player_uid)
        if t.finals:
            for seat in t.finals.seating:
                if seat.player_uid:
                    played.add(seat.player_uid)
        return played
    # VEKN-synced or rounds-less: use standings (finalists always carry prelim TP)
    return {s.user_uid for s in t.standings if s.gw or s.vp or s.tp}


def _final_standings(t: Tournament) -> list[dict]:
    """The engine's final placement sheet for one finished tournament: winner
    first, then finalists, then the DQ'd/proxy/no-show tail, each row stamped with
    its `rank`, its `finalist_position` and the derived `no_show`."""
    config = msgspec.json.encode(
        {"standings": t.standings, "winner": t.winner}
    ).decode()
    return msgspec.json.decode(_engine.compute_final_standings(config))


def _final_positions(t: Tournament) -> dict[str, tuple[int, int]]:
    """{user_uid: (final placement, finalist position)} for one finished tournament,
    from the engine's shared rule — computed once per tournament, never per
    (user, tournament)."""
    # Drops the DQ'd/proxy/no-show tail (ranks past the whole field) using the row
    # flags, not the player-state signal callers use — absent = no placement.
    return {
        s["user_uid"]: (s["rank"], s["finalist_position"])
        for s in _final_standings(t)
        if not s.get("disqualified")
        and not s.get("non_competing")
        and not s.get("no_show")
    }


def _is_disqualified(t: Tournament, sanctions: list | None, user_uid: str) -> bool:
    """A DQ'd player earns no rating from this tournament — not even the
    participation base. Mirrors the engine's dual signal (player state set by the
    DQ-sanction route, or an active disqualification sanction)."""
    for p in t.players:
        if p.user_uid == user_uid and p.state == PlayerState.DISQUALIFIED:
            return True
    return any(
        s.user_uid == user_uid
        and s.level == SanctionLevel.DISQUALIFICATION
        and s.lifted_at is None
        and s.deleted_at is None
        for s in (sanctions or [])
    )


def _is_non_competing(t: Tournament, user_uid: str) -> bool:
    """A proxied (non-competing) player earns no rating from this tournament — a
    non-competing official stood in for them. Unlike DQ the score is not zeroed, so
    they must be skipped explicitly here (mirrors the engine's standings/finals
    exclusion)."""
    return any(p.user_uid == user_uid and p.non_competing for p in t.players)


def _compute_entry(
    t: Tournament,
    t_json: str,
    sanctions_json: str,
    user_uid: str,
    player_count: int,
    positions: dict[str, tuple[int, int]],
) -> TournamentRatingEntry:
    """Core entry computation from pre-encoded JSON + precomputed player count.
    VP/GW come from the Rust engine, so the SA-penalty scoring rule lives once, not here."""
    engine = _engine
    vp, gw = engine.compute_rating_vp_gw(t_json, sanctions_json, user_uid)
    gw = int(gw)
    position, fp = positions.get(user_uid, (0, 0))
    points = engine.compute_rating_points(vp, gw, fp, player_count, t.rank.value)
    return TournamentRatingEntry(
        tournament_uid=t.uid,
        tournament_name=t.name,
        date=(t.finish or t.start or t.modified).date().isoformat(),
        player_count=player_count,
        rank=t.rank.value,
        vp=vp,
        gw=gw,
        finalist_position=fp,
        points=points,
        position=position,
    )


def _compute_entry_sync(
    t: Tournament, user_uid: str, sanctions: list | None = None
) -> TournamentRatingEntry:
    """Compute a TournamentRatingEntry without DB access (uses pre-loaded sanctions);
    encodes + counts on the spot, delegating to _compute_entry."""
    t_json = msgspec.json.encode(t).decode()
    return _compute_entry(
        t,
        t_json,
        msgspec.json.encode(sanctions or []).decode(),
        user_uid,
        _engine.attested_player_count(t_json),
        _final_positions(t),
    )


async def recompute_ratings_for_players(
    player_uids: set[str], category: RatingCategory
) -> list[tuple[User, BroadcastData]]:
    """Recompute ratings for an explicit set of players in a category, embedding
    rating data directly into User objects. Returns (user, BroadcastData) tuples."""
    if not player_uids:
        return []

    now = datetime.now(UTC)
    # Exact calendar months (not 30-day approximation) to match VEKN.net
    y, m = now.year, now.month - RATING_WINDOW_MONTHS
    while m <= 0:
        y -= 1
        m += 12
    max_day = calendar.monthrange(y, m)[1]
    cutoff = now.replace(year=y, month=m, day=min(now.day, max_day))
    cutoff_str = cutoff.isoformat()

    if category in (
        RatingCategory.CONSTRUCTED_ONLINE,
        RatingCategory.CONSTRUCTED_OFFLINE,
    ):
        formats = ["Standard", "V5"]
    else:
        formats = ["Limited"]
    online = category in (
        RatingCategory.CONSTRUCTED_ONLINE,
        RatingCategory.LIMITED_ONLINE,
    )

    entries_by_user: dict[str, list[TournamentRatingEntry]] = {
        uid: [] for uid in player_uids
    }
    async with get_connection() as conn:
        for fmt in formats:
            async with aclosing(
                stream_finished_tournaments_for_category(conn, fmt, online, cutoff_str)
            ) as tournaments:
                async for t in tournaments:
                    players = _players_with_rounds(t) & player_uids
                    if not players:
                        continue
                    t_json = msgspec.json.encode(t).decode()
                    # Same single-sourced predicate the frontend ranked/unranked badge displays.
                    if _engine.ranking_eligibility(t_json) != "eligible":
                        continue
                    sanctions = await get_sanctions_for_tournament(t.uid, conn=conn)
                    sanctions_json = msgspec.json.encode(sanctions).decode()
                    # Who earns an entry vs how big the field was: two questions, two counts.
                    count = _engine.attested_player_count(t_json)
                    positions = _final_positions(t)
                    for user_uid in players:
                        if _is_disqualified(t, sanctions, user_uid):
                            continue  # DQ'd: no rating entry, no participation base
                        if _is_non_competing(t, user_uid):
                            continue  # proxy: non-competing official stood in — no rating
                        entries_by_user[user_uid].append(
                            _compute_entry(
                                t, t_json, sanctions_json, user_uid, count, positions
                            )
                        )

    updated_users: list[tuple[User, BroadcastData]] = []
    uids = sorted(player_uids)
    for i in range(0, len(uids), _USER_BATCH):
        users_by_uid = await get_users_by_uids(set(uids[i : i + _USER_BATCH]))
        for user_uid, user in users_by_uid.items():
            entries = entries_by_user[user_uid]
            # Explicit tie-break so the no-change comparison below isn't fooled by the
            # unordered tournament fetch varying row order between runs.
            entries.sort(key=lambda e: (-e.points, e.tournament_uid))
            top_entries = entries[:TOP_N]
            total = sum(e.points for e in top_entries)

            cat_rating = CategoryRating(total=total, tournaments=entries)

            # No-change guard: skip the JSONB upsert + SSE delta when it didn't move —
            # keeps `modified` meaningful and avoids churning the corpus daily.
            if cat_rating == getattr(user, category.value):
                continue

            setattr(user, category.value, cat_rating)
            user.modified = now

            bd = await save_user(user)
            updated_users.append((user, bd))

    logger.info(f"Recomputed {len(updated_users)} ratings for {category.value}")
    return updated_users


async def recompute_wins(
    user_uids: set[str] | None = None,
) -> list[tuple[User, BroadcastData]]:
    """Hall-of-Fame win lists, as their own pass over their own predicate.

    The divergence from `ranking_eligibility` is the point, not an oversight: the
    Hall of Fame counts a win that would have made the TWDA — 10 players and the
    winner's deck on record — while a rating needs 8 players and no deck at all.
    Do not unify them. `user_uids` narrows the rewrite to a finished event's
    players; None recomputes the whole corpus.
    """
    wins_map = await get_all_tournament_wins(user_uids)
    if user_uids is None:
        user_uids = set(wins_map) | await get_user_uids_with_wins()
    users_by_uid = await get_users_by_uids(user_uids)

    now = datetime.now(UTC)
    updated_users: list[tuple[User, BroadcastData]] = []
    for user_uid in user_uids:
        user = users_by_uid.get(user_uid)
        if not user:
            continue
        new_wins = sorted(wins_map.get(user_uid, []))
        if new_wins == user.wins:
            continue
        user.wins = new_wins
        user.modified = now
        updated_users.append((user, await save_user(user)))

    logger.info(f"Recomputed wins for {len(updated_users)} users")
    return updated_users


async def recompute_all_ratings() -> int:
    """Full recomputation of all ratings and wins, called daily. Broadcasts each
    category's deltas as produced and returns only the count: holding every
    (User, BroadcastData) until the end would spike memory on a full-corpus run."""
    # Pass 1: stream tournaments to collect player sets per category
    players_by_category: dict[RatingCategory, set[str]] = {
        cat: set() for cat in RatingCategory
    }

    async for json_batch, _ in stream_objects_new("tournament", "full"):
        for json_str in json_batch:
            t = decode_json(json_str, Tournament)
            if t.state != "Finished" or t.deleted_at:
                continue
            if _engine.ranking_eligibility(json_str) != "eligible":
                continue
            category = rating_category_for_tournament(t)
            players_by_category[category].update(
                p.user_uid for p in t.players if p.user_uid
            )

    for category in RatingCategory:
        players_by_category[category].update(await get_user_uids_with_rating(category))

    # Pass 2: recompute per category using the normal code path
    updated = 0
    for category, player_uids in players_by_category.items():
        if not player_uids:
            continue
        for _user, bd in await recompute_ratings_for_players(player_uids, category):
            broadcast_precomputed(bd)
            updated += 1

    # Pass 3: wins, over every tournament rather than every rated player — the
    # only pass that can see a historic winner who never entered a rated event.
    for _user, bd in await recompute_wins():
        broadcast_precomputed(bd)
        updated += 1

    logger.info(f"Full rating recompute: {updated} users updated")
    return updated
