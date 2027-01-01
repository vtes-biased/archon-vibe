import json

import msgspec

from ..access_levels import (
    API_SYNC_FIELDS,
    DECK_API_EXCLUDE,
    DECK_ATTRIBUTION_API_EXCLUDE,
    PLAYER_API_EXCLUDE,
    TOURNAMENT_API_EXCLUDE,
    USER_API_CITY_ROLES,
    USER_API_FIELDS,
)
from ..models import DeckObject, League, Role, Tournament, User
from .examples import COMMUNITY_LINK_ENTRY, DECK, LEAGUE, TOURNAMENT, USER

EXAMPLES = {
    "Tournament": TOURNAMENT,
    "User": USER,
    "UserLookup": {**USER, "sanctions": []},
    "League": LEAGUE,
    "DeckObject": DECK,
    "CommunityLinkEntry": COMMUNITY_LINK_ENTRY,
}

_REF = "#/components/schemas/{name}"


def _drop(schema: dict, fields: set[str]) -> None:
    for name in fields:
        schema.get("properties", {}).pop(name, None)
    if "required" in schema:
        schema["required"] = [r for r in schema["required"] if r not in fields]


def _keep(schema: dict, fields: set[str]) -> None:
    _drop(schema, set(schema.get("properties", {})) - fields)


_STREAM_LINES = {
    "StreamHeader": {
        "type": "object",
        "description": "First line. `generated_at` is when the read started.",
        "properties": {
            "type": {"const": "header"},
            "generated_at": {"type": "string"},
        },
        "required": ["type", "generated_at"],
    },
    "StreamEof": {
        "type": "object",
        "description": (
            "Last line. Its absence means the response was cut short, so read it "
            "before trusting what came before."
        ),
        "properties": {"type": {"const": "eof"}, "count": {"type": "integer"}},
        "required": ["type", "count"],
    },
}


def _line(name: str) -> dict:
    return {
        "oneOf": [
            {"$ref": _REF.format(name="StreamHeader")},
            {
                "type": "object",
                "properties": {
                    "type": {"type": "string"},
                    "data": {"$ref": _REF.format(name=name)},
                },
                "required": ["type", "data"],
            },
            {"$ref": _REF.format(name="StreamEof")},
        ]
    }


def _referenced(node, components: dict[str, dict], seen: set[str]) -> None:
    if isinstance(node, dict):
        target = node.get("$ref")
        if isinstance(target, str):
            name = target.rsplit("/", 1)[-1]
            if name not in seen:
                seen.add(name)
                _referenced(components[name], components, seen)
        for value in node.values():
            _referenced(value, components, seen)
    elif isinstance(node, list):
        for value in node:
            _referenced(value, components, seen)


# Appended to what the model already says, never replacing it: what is left here
# is true of this API rather than of the stored field. A missing key — or a field
# with no description of its own — is a KeyError at import.
_CITY_NOTE = "Only for " + ", ".join(r for r in Role if r in USER_API_CITY_ROLES) + "."

_API_NOTES = {
    "Tournament": {
        "banner_path": "Append it to this API's base URL.",
        "event_code": "Usable in place of the uid on this API's routes.",
    },
    "User": {
        "vekn_id": "The only way to address a member here: this API publishes no "
        "names.",
        "city": _CITY_NOTE,
        "city_geoname_id": _CITY_NOTE,
    },
    "DeckObject": {
        "user_uid": "Kept on the winner's deck, kept on a finalist's unless "
        "Anonymous, and withheld on non-finalists.",
    },
    "CommunityLink": {"thumbnail": "Append it to this API's base URL."},
}


def _build() -> dict[str, dict]:
    _, components = msgspec.json.schema_components(
        (Tournament, User, League, DeckObject), ref_template=_REF
    )
    _drop(components["Tournament"], TOURNAMENT_API_EXCLUDE)
    _drop(components["Player"], PLAYER_API_EXCLUDE)
    _keep(components["User"], USER_API_FIELDS)
    _drop(components["League"], API_SYNC_FIELDS)
    _drop(components["DeckObject"], DECK_API_EXCLUDE)
    _drop(components["DeckAttribution"], DECK_ATTRIBUTION_API_EXCLUDE)
    components["DeckObject"]["required"] = [
        r for r in components["DeckObject"].get("required", []) if r != "user_uid"
    ]
    components["CommunityLinkEntry"] = {
        "type": "object",
        "description": "One member's link. Its `placement` is resolved to the link "
        "type's default when absent.",
        "properties": {
            "vekn_id": {"type": "string"},
            "link": {"$ref": _REF.format(name="CommunityLink")},
        },
        "required": ["vekn_id", "link"],
    }
    components["MemberSanction"] = {
        "type": "object",
        "description": "A suspension or probation in force: not lifted, not expired.",
        "properties": {
            "level": {"enum": ["suspension", "probation"]},
            "expires_at": {
                "type": ["string", "null"],
                "format": "date-time",
                "description": "UTC. Null is a ban: a suspension with no end.",
            },
        },
        "required": ["level", "expires_at"],
        "example": {"level": "suspension", "expires_at": None},
    }
    components["UserLookup"] = {
        "allOf": [
            {"$ref": _REF.format(name="User")},
            {
                "type": "object",
                "properties": {
                    "sanctions": {
                        "type": "array",
                        "items": {"$ref": _REF.format(name="MemberSanction")},
                        "description": "Present for an app token only, never "
                        "for a member's.",
                    }
                },
            },
        ]
    }
    for name, fields in _API_NOTES.items():
        properties = components[name]["properties"]
        for field, note in fields.items():
            properties[field]["description"] += " " + note
    for name, example in EXAMPLES.items():
        components[name]["example"] = example
    components.update(_STREAM_LINES)
    roots = {"Tournament", "User", "League", "DeckObject", "CommunityLinkEntry"}
    for name in list(roots):
        components[f"{name}Line"] = _line(name)
    roots |= {f"{name}Line" for name in roots} | {"UserLookup"}
    reachable = set(roots)
    for name in roots:
        _referenced(components[name], components, reachable)
    return {name: components[name] for name in sorted(reachable)}


COMPONENTS = _build()


NDJSON = "application/x-ndjson"


def ref(name: str) -> dict:
    return {"$ref": _REF.format(name=name)}


def responds(name: str) -> dict:
    return {
        "200": {
            "description": "The stored object",
            "content": {
                "application/json": {
                    "schema": ref(name),
                    "example": EXAMPLES[name],
                }
            },
        }
    }


def streams(name: str, line_type: str) -> dict:
    """The example is a string: Scalar renders nothing from a bare `oneOf`."""
    data = json.dumps(EXAMPLES[name], separators=(",", ":"), ensure_ascii=False)
    rows = [
        '{"type":"header","generated_at":"2026-08-22T15:04:05.123456"}',
        f'{{"type":"{line_type}","data":{data}}}',
        '{"type":"eof","count":1}',
    ]
    return {
        "200": {
            "description": "One JSON object per line",
            "content": {
                NDJSON: {
                    "schema": {
                        "type": "string",
                        "contentMediaType": NDJSON,
                        "description": (
                            "Newline-delimited, not a JSON array. Each line "
                            f"is a {name}Line."
                        ),
                    },
                    "examples": {
                        "stream": {
                            "summary": f"A {line_type} stream",
                            "value": "\n".join(rows),
                        }
                    },
                }
            },
        }
    }
