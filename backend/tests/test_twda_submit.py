"""TWDA submission: the header layout the archive expects, and the designer credit:
`attribution` and nothing else — a credit that names nobody must never leak a
name into an archive that keeps it forever.

Real DB, real engine, real (pinned) card data: every assertion below reads the
TWDA text that would be published, not an intermediate the code hands a stub.
"""

import io
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime
from pathlib import Path
from uuid import uuid7

import msgspec
import pytest
from krcg import loader as krcg_loader
from krcg import parser as krcg_parser
from src import db
from src.db import TWDA_MIN_PLAYERS
from src.geonames import city_index
from src.models import (
    AttributionKind,
    DeckAttribution,
    DeckObject,
    FinalsTable,
    ObjectType,
    OnlinePlatform,
    Player,
    Score,
    Seat,
    Standing,
    Table,
    TableState,
    Tournament,
    TournamentFormat,
    TournamentRank,
    TournamentState,
    TwdaOutcome,
    User,
)
from src.twda import (
    keep_curated_header,
    maybe_submit_twda,
    same_archived_entry,
    winner_deck_twda,
)
from src.twda_import import TwdaEntry, twda_city

from tests.conftest import seed_tournament

CREDIT = "Created by: "
ARCHIVE_PAIRS = Path(__file__).parent / "fixtures" / "twda"


def _user(uid: str, name: str, vekn_id: str = "") -> User:
    return User(
        uid=uid,
        modified=datetime(2025, 1, 1, tzinfo=UTC),
        name=name,
        vekn_id=vekn_id,
    )


@asynccontextmanager
async def _published(
    *,
    attribution: DeckAttribution,
    designer: User | None = None,
    winner_name: str = "Winner Wendy",
    winner_vekn: str = "1000001",
    seated: int = TWDA_MIN_PLAYERS,
    no_shows: int = 0,
    online: bool = False,
    platform: OnlinePlatform | None = None,
    country: str | None = "FR",
    city: str | None = "Paris",
    city_geoname_id: int | None = 2988507,
    cards: dict[str, int] | None = None,
    comments: str = "",
    report: str = "",
):
    """Seed a finished event whose winner has a deck, and yield its TWDA text."""
    winner = _user(str(uuid7()), winner_name, winner_vekn)
    await db.save_user(winner)
    if designer:
        await db.save_user(designer)

    player_uids = [winner.uid] + [str(uuid7()) for _ in range(seated - 1)]
    for uid in player_uids[1:]:
        await db.save_user(_user(uid, f"Player {uid[:8]}", ""))

    seats = [Seat(player_uid=u) for u in player_uids]
    tournament = Tournament(
        uid=str(uuid7()),
        modified=datetime(2025, 6, 1, tzinfo=UTC),
        name="Test Tournament",
        format=TournamentFormat.Standard,
        # BASIC on purpose: rank (the Basic/NC/CC championship axis) must not gate
        # TWDA — the old rank!=BASIC check skipped every ordinary tournament.
        rank=TournamentRank.BASIC,
        online=online,
        platform=platform,
        state=TournamentState.FINISHED,
        start=datetime(2025, 6, 1, tzinfo=UTC),
        country=country,
        city=city,
        city_geoname_id=city_geoname_id,
        external_ids={"vekn": "12345"},
        # What the backfill leaves on a vekn-bearing row: the submission keys on
        # the code, and the code of such a row is its vekn event id.
        event_code="12345",
        winner=winner.uid,
        players=[Player(user_uid=u) for u in player_uids]
        + [Player(user_uid=str(uuid7())) for _ in range(no_shows)],
        rounds=[
            [
                Table(seating=seats[i : i + 5], state=TableState.FINISHED)
                for i in range(0, len(seats), 5)
            ]
        ],
        standings=[Standing(user_uid=winner.uid, gw=1, vp=4.5)],
        finals=FinalsTable(
            seating=[Seat(player_uid=winner.uid, result=Score(gw=1, vp=3))],
            seed_order=[winner.uid],
        ),
    )
    deck = DeckObject(
        uid=str(uuid7()),
        modified=datetime(2025, 6, 1, tzinfo=UTC),
        tournament_uid=tournament.uid,
        user_uid=winner.uid,
        name="My Deck",
        comments=comments,
        report=report,
        attribution=attribution,
        cards={"200001": 12, "100001": 60} if cards is None else cards,
    )
    try:
        await seed_tournament(tournament)
        await db.save_object_from_model(ObjectType.DECK, deck)
        yield tournament, await winner_deck_twda(tournament)
    finally:
        async with db.get_connection() as conn:
            await conn.execute("DELETE FROM objects WHERE uid = %s", (deck.uid,))
            await conn.execute("DELETE FROM objects WHERE uid = %s", (tournament.uid,))


@pytest.mark.asyncio
async def test_header_follows_the_archive_convention(test_db):
    async with _published(attribution=DeckAttribution(kind=AttributionKind.OWNER)) as (
        _t,
        twda,
    ):
        lines = twda.splitlines()
        assert lines[2] == "June 1st 2025"
        assert lines[7:10] == ["", "-- 1GW4.5 + 3vp in final", ""]
        parsed = krcg_parser.deck_from_txt(
            io.StringIO(twda), krcg_loader.load(), id="12345", twda=True
        )
        assert parsed.event.date == date(2025, 6, 1)
        assert (parsed.event.rounds, parsed.event.finals) == (1, True)
        assert parsed.event.country.code == "FR"
        assert parsed.event.url.endswith("/t/12345")
        assert parsed.player == "Winner Wendy"
        assert (
            parsed.score.round_gw,
            parsed.score.round_vp,
            parsed.score.finals_vp,
        ) == (1, 4.5, 3)


@pytest.mark.asyncio
async def test_header_counts_the_field_not_the_roster(test_db):
    async with _published(
        attribution=DeckAttribution(kind=AttributionKind.OWNER), no_shows=2
    ) as (_t, twda):
        parsed = krcg_parser.deck_from_txt(
            io.StringIO(twda), krcg_loader.load(), id="12345", twda=True
        )
        assert parsed.event.players_count == TWDA_MIN_PLAYERS


@pytest.mark.asyncio
async def test_update_keeps_the_maintainers_header(test_db):
    async with _published(attribution=DeckAttribution(kind=AttributionKind.OWNER)) as (
        _t,
        twda,
    ):
        archived = "EC 2026 - Day 1\nKablys, Vilnius, France\n2025-06-01 09:00:00\n"
        parsed = krcg_parser.deck_from_txt(
            io.StringIO(keep_curated_header(archived, twda)),
            krcg_loader.load(),
            id="12345",
            twda=True,
        )
        assert parsed.event.name == "EC 2026 - Day 1"
        assert parsed.event.place == "Kablys, Vilnius, France"
        assert parsed.event.date == date(2025, 6, 1)
        assert parsed.event.players_count == TWDA_MIN_PLAYERS
        assert parsed.player == "Winner Wendy"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("country", "city", "geoname_id", "place"),
    [
        ("FR", "Paris", 2988507, "Paris, France"),
        ("US", "Metairie", 4333177, "Metairie (LA), USA"),
        ("US", "Springfield (Illinois)", 4250542, "Springfield (IL), USA"),
        ("BR", "Belém (Paraiba)", 3405863, "Belém (PB), Brazil"),
    ],
)
async def test_place_line_is_the_archives(test_db, country, city, geoname_id, place):
    async with _published(
        attribution=DeckAttribution(kind=AttributionKind.OWNER),
        country=country,
        city=city,
        city_geoname_id=geoname_id,
    ) as (_t, twda):
        assert twda.splitlines()[1] == place
        parsed = krcg_parser.deck_from_txt(
            io.StringIO(twda), krcg_loader.load(), id="12345", twda=True
        )
        assert parsed.event.place == place
        assert parsed.event.country.code == country
        entry = msgspec.convert({"id": "12345", "event": {"place": place}}, TwdaEntry)
        assert twda_city(entry, city_index())["geoname_id"] == geoname_id


@pytest.mark.asyncio
async def test_anonymous_credits_nobody(test_db):
    async with _published(
        attribution=DeckAttribution(kind=AttributionKind.ANONYMOUS)
    ) as (_t, twda):
        assert CREDIT not in twda


@pytest.mark.asyncio
async def test_own_deck_omits_the_credit(test_db):
    """Crediting the winner as their own designer is noise in the archive."""
    async with _published(attribution=DeckAttribution(kind=AttributionKind.OWNER)) as (
        _t,
        twda,
    ):
        assert CREDIT not in twda


@pytest.mark.asyncio
async def test_member_credit_resolves_the_current_name(test_db):
    """A member credit names that member now, not whatever was typed once."""
    designer = _user(str(uuid7()), "Designer Dave", "1000002")
    async with _published(
        attribution=DeckAttribution(kind=AttributionKind.MEMBER, vekn_id="1000002"),
        designer=designer,
    ) as (_t, twda):
        assert f"{CREDIT}Designer Dave" in twda


@pytest.mark.asyncio
async def test_member_credit_naming_nobody_credits_nobody(test_db):
    """An id no member holds names nobody — the typed credit keeps no free text
    to fall back on, which is the whole point of it."""
    async with _published(
        attribution=DeckAttribution(kind=AttributionKind.MEMBER, vekn_id="9999999")
    ) as (_t, twda):
        assert CREDIT not in twda


@pytest.mark.asyncio
async def test_archive_credit_passes_its_name_through(test_db):
    async with _published(
        attribution=DeckAttribution(
            kind=AttributionKind.ARCHIVE, name="Archived Author"
        )
    ) as (_t, twda):
        assert f"{CREDIT}Archived Author" in twda


@pytest.mark.asyncio
async def test_below_participation_floor_skips_twda(test_db):
    """Under the floor the event never reaches the archive, and says why."""
    async with _published(
        attribution=DeckAttribution(kind=AttributionKind.ANONYMOUS),
        seated=TWDA_MIN_PLAYERS - 1,
    ) as (tournament, _twda):
        await maybe_submit_twda(tournament)
        stored = await db.get_tournament_by_uid(tournament.uid)
        assert stored is not None
        assert stored.twda_status is not None
        assert stored.twda_status.outcome == TwdaOutcome.SKIPPED
        assert stored.twda_status.reason == "too_few_players"


@pytest.mark.asyncio
async def test_reconstruction_never_reaches_the_archive(test_db):
    async with _published(
        attribution=DeckAttribution(kind=AttributionKind.ANONYMOUS)
    ) as (tournament, _twda):
        tournament.external_ids["twda"] = tournament.event_code
        await maybe_submit_twda(tournament)
        stored = await db.get_tournament_by_uid(tournament.uid)
        assert stored is not None
        assert stored.twda_status is not None
        assert stored.twda_status.outcome == TwdaOutcome.SKIPPED
        assert stored.twda_status.reason == "reconstructed"


@pytest.mark.asyncio
async def test_event_with_no_place_skips_twda(test_db):
    async with _published(
        attribution=DeckAttribution(kind=AttributionKind.ANONYMOUS), country=None
    ) as (tournament, _twda):
        await maybe_submit_twda(tournament)
        stored = await db.get_tournament_by_uid(tournament.uid)
        assert stored is not None
        assert stored.twda_status is not None
        assert stored.twda_status.outcome == TwdaOutcome.SKIPPED
        assert stored.twda_status.reason == "no_place"


@pytest.mark.asyncio
async def test_unsanctioned_online_event_skips_twda(test_db):
    async with _published(
        attribution=DeckAttribution(kind=AttributionKind.ANONYMOUS),
        online=True,
        platform=OnlinePlatform.UNSANCTIONED,
        country=None,
        city=None,
        city_geoname_id=None,
    ) as (tournament, _twda):
        await maybe_submit_twda(tournament)
        stored = await db.get_tournament_by_uid(tournament.uid)
        assert stored is not None
        assert stored.twda_status is not None
        assert stored.twda_status.outcome == TwdaOutcome.SKIPPED
        assert stored.twda_status.reason == "unranked"


@pytest.mark.asyncio
async def test_succubus_club_online_event_clears_twda_eligibility(test_db):
    async with _published(
        attribution=DeckAttribution(kind=AttributionKind.ANONYMOUS),
        online=True,
        platform=OnlinePlatform.SUCCUBUS_CLUB,
        country=None,
        city=None,
        city_geoname_id=None,
    ) as (tournament, _twda):
        await maybe_submit_twda(tournament)
        stored = await db.get_tournament_by_uid(tournament.uid)
        assert stored is not None
        assert stored.twda_status is not None
        assert stored.twda_status.outcome == TwdaOutcome.SKIPPED
        assert stored.twda_status.reason == "not_configured"


def _pair(code: str) -> tuple[str, str]:
    return (
        (ARCHIVE_PAIRS / f"{code}-archived.txt").read_text(),
        (ARCHIVE_PAIRS / f"{code}-ours.txt").read_text(),
    )


@pytest.mark.parametrize("code", ["13599", "13544", "13085"])
def test_maintainers_rewrite_of_an_archived_entry_is_the_same_entry(code):
    """Real pairs: the archive's reformat (13599), a dropped comment (13544), the
    winner's name completed (13085) against the export that would revert them."""
    archived, ours = _pair(code)
    assert same_archived_entry(archived, ours)


def test_de_accented_winner_is_the_same_winner():
    archived, ours = _pair("13599")
    assert same_archived_entry(
        archived.replace("Julio García Martín", "Paweł Kowalski"),
        ours.replace("Julio García Martín", "Pawel Kowalski"),
    )


def test_card_change_is_a_new_entry():
    archived, ours = _pair("13599")
    assert not same_archived_entry(
        archived, ours.replace("2x Trochomancy", "3x Trochomancy")
    )


def test_winner_change_is_a_new_entry():
    archived, ours = _pair("13599")
    assert not same_archived_entry(
        archived, ours.replace("Julio García Martín", "Ana López")
    )


@pytest.mark.asyncio
async def test_twda_exports_comments_only_never_report(test_db):
    async with _published(
        attribution=DeckAttribution(kind=AttributionKind.OWNER),
        comments="Short **deck** notes for TWDA.",
        report="## Round 1\nLong tournament report for Archon only.",
    ) as (_t, twda):
        assert "Short **deck** notes for TWDA." in twda
        assert "Long tournament report for Archon only." not in twda
        assert "## Round 1" not in twda
        parsed = krcg_parser.deck_from_txt(
            io.StringIO(twda), krcg_loader.load(), id="12345", twda=True
        )
        assert "Short **deck** notes for TWDA." in parsed.comment
        assert "Archon only" not in parsed.comment


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "cards", [{}, {"200001": 12, "100001": 10}], ids=["empty", "invalid"]
)
async def test_unplayable_winner_deck_is_no_deck(test_db, cards):
    async with _published(
        attribution=DeckAttribution(kind=AttributionKind.ANONYMOUS), cards=cards
    ) as (_t, twda):
        assert twda is None
