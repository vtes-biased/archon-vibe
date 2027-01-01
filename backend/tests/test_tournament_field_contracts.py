"""The hand-maintained field lists in `routes/tournaments.py`, pinned."""

import re
from pathlib import Path

import msgspec
import pytest
from archon_engine import PyEngine
from src.models import Tournament, TournamentConfig
from src.routes.tournaments import (
    _ACTION_TRUTHY_ONLY,
    CreateTournamentRequest,
    TournamentActionRequest,
)

# Carried by TournamentConfig but not organizer-editable: identity and soft-delete
# stamps, the lifecycle state the events own, and the organizer roster managed by
# AddOrganizer/RemoveOrganizer.
NON_CONFIG_FIELDS = {"uid", "modified", "deleted_at", "state", "organizers_uids"}

ENGINE = PyEngine()

SAMPLE_CONFIG = {
    "name": "Sample Event",
    "format": "Limited",
    "rank": "",
    "online": True,
    "platform": "JOL",
    "start": "2026-03-01T10:00:00",
    "finish": "2026-03-01T20:00:00",
    "timezone": "Europe/Paris",
    "country": "FR",
    "city": "Paris",
    "city_geoname_id": 2988507,
    "venue": "Sample Venue",
    "venue_url": "https://example.invalid/venue",
    "address": "1 Sample Street",
    "map_url": "https://example.invalid/map",
    "registration_url": "https://example.invalid/tickets",
    "proxies": True,
    "multideck": True,
    "decklist_required": True,
    "description": "Sample description",
    "standings_mode": "Public",
    "decklists_mode": "Winner",
    "max_rounds": 3,
    "max_players": 40,
    "open_rounds": True,
    "self_organized_rounds": True,
    "table_rooms": [{"name": "Cellar", "count": 2}],
    "first_table_number": 15,
    "continue_room_numbering": False,
    "league_uid": "league-0001",
    "round_time": 7200,
    "finals_time": 5400,
}

ACTOR = {
    "uid": "organizer-1",
    "roles": ["IC"],
    "is_organizer": True,
    "can_organize_league_uids": ["league-0001"],
}


@pytest.fixture(scope="module")
def config_fields() -> set[str]:
    return set(ENGINE.config_fields())


def test_python_config_model_matches_engine(config_fields):
    model_fields = {f.name for f in msgspec.structs.fields(TournamentConfig)}
    assert model_fields - NON_CONFIG_FIELDS == config_fields


def test_create_request_matches_engine(config_fields):
    assert set(CreateTournamentRequest.__struct_fields__) == config_fields


def test_sample_covers_every_config_field(config_fields):
    assert set(SAMPLE_CONFIG) == config_fields


def test_engine_create_carries_every_config_field():
    config = SAMPLE_CONFIG | {"uid": "t-sample", "now": "2026-01-01T00:00:00Z"}
    created = msgspec.json.decode(
        ENGINE.create_tournament(
            msgspec.json.encode(config).decode(),
            msgspec.json.encode(ACTOR).decode(),
        ),
        type=Tournament,
    )
    for field, value in SAMPLE_CONFIG.items():
        assert msgspec.to_builtins(getattr(created, field)) == value, field


def test_create_defaults_decklists_mode_to_all():
    assert CreateTournamentRequest(name="Default Event").decklists_mode == "All"
    created = msgspec.json.decode(
        ENGINE.create_tournament(
            msgspec.json.encode(
                {"name": "Default Event", "uid": "t-def", "now": "2026-01-01T00:00:00Z"}
            ).decode(),
            msgspec.json.encode(ACTOR).decode(),
        ),
        type=Tournament,
    )
    assert created.decklists_mode == "All"


_ACTION_ANY_VALUE = {
    "round",
    "table",
    "table1",
    "seat1",
    "table2",
    "seat2",
    "seat",
    "toss",
    "non_competing",
    "waitlisted",
    "seed_order",
    "player_uids",
    "config",
    "deck",
    "deck_index",
    "attribution",
    "private",
    "multideck",
    "exclude_drawn",
    "count",
    "seed",
    "winner",
    "players",
    "reported_player_count",
    "promos",
}


def test_every_action_field_is_classified():
    assert not (_ACTION_TRUTHY_ONLY & _ACTION_ANY_VALUE)
    assert _ACTION_TRUTHY_ONLY | _ACTION_ANY_VALUE == set(
        TournamentActionRequest.__struct_fields__
    ) - {"type"}


ENGINE_SRC = Path(__file__).resolve().parents[2] / "engine" / "src"

_SERVER_SUPPLIED_ARGS = {"vekn_id", "waitlist_past_cap"}


def _engine_action_args() -> set[str]:
    model = (ENGINE_SRC / "model.rs").read_text()
    arg_mod = model[model.index("pub mod arg {") :]
    arg_mod = arg_mod[: arg_mod.index("\n}")]
    consts = dict(re.findall(r'pub const (\w+): &str = "(\w+)";', arg_mod))
    parsing = (ENGINE_SRC / "tournament" / "parsing.rs").read_text()
    from_json = parsing[parsing.index("pub fn from_json(value: &JsonValue)") :]
    reads = set(re.findall(r"\bvalue\[arg::(\w+)\]", from_json))
    assert len(reads) > 30, reads
    return {consts[name] for name in reads}


def test_every_engine_action_arg_reaches_the_engine():
    fields = set(TournamentActionRequest.__struct_fields__)
    args = _engine_action_args()
    assert args - _SERVER_SUPPLIED_ARGS - fields == set()
    assert not _SERVER_SUPPLIED_ARGS & fields
