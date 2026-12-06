"""GeoNames data utilities."""

import json
import re
from enum import StrEnum
from functools import lru_cache
from importlib.resources import files
from typing import NotRequired, TypedDict

from archon_engine import PyEngine

_engine = PyEngine()


class Continent(StrEnum):
    AF = "AF"  # Africa
    AN = "AN"  # Antarctica
    AS = "AS"  # Asia
    EU = "EU"  # Europe
    NA = "NA"  # North America
    OC = "OC"  # Oceania
    SA = "SA"  # South America


class Country(TypedDict):
    iso_code: str  # ISO-3166 2-letter code
    iso3: str  # ISO-3166 3-letter code
    name: str
    capital: str
    continent: str  # Continent code (AF, AS, EU, NA, OC, SA, AN)


class City(TypedDict):
    geoname_id: int
    name: str
    ascii_name: str
    country_code: str
    latitude: float
    longitude: float
    population: int
    region: NotRequired[str]  # ISO 3166-2 code minus its country: `TX`, `SP`


@lru_cache(maxsize=1)
def load_countries() -> dict[str, Country]:
    # files(__package__) resolves both in dev and in the wheel; a hardcoded
    # "backend.src..." path breaks post-install.
    data_file = files(__package__).joinpath("data", "geonames", "countries.json")
    return json.loads(data_file.read_text(encoding="utf-8"))


def load_cities() -> list[City]:
    """Cities are sorted by population descending."""
    data_file = files(__package__).joinpath("data", "geonames", "cities.json")
    return json.loads(data_file.read_text(encoding="utf-8"))


def get_country(iso_code: str) -> Country | None:
    countries = load_countries()
    return countries.get(iso_code.upper())


# Names GeoNames does not carry: the constituent countries of the UK, and the
# colloquial forms the TWDA's `place` field uses.
_COUNTRY_NAME_ALIASES = {
    "usa": "US",
    "england": "GB",
    "scotland": "GB",
    "wales": "GB",
    "russia": "RU",
}


@lru_cache(maxsize=1)
def _country_names() -> dict[str, str]:
    return {c["name"].lower(): c["iso_code"] for c in load_countries().values()}


def normalize_country(value: str) -> str | None:
    """An ISO country code from a code or a country name, or None.

    `Tournament.country` is meant to hold the code but holds the name on some
    rows, and external corpora quote names — normalise both sides through here
    before comparing, or the mismatches silently drop real matches.
    """
    value = (value or "").strip()
    if not value:
        return None
    if len(value) == 2:
        return value.upper() if value.upper() in load_countries() else None
    lowered = value.lower()
    return _country_names().get(lowered) or _COUNTRY_NAME_ALIASES.get(lowered)


def stored_country(value: str | None) -> str | None:
    """The shape our own rows hold: an ISO code, or nothing.

    Clients still send country *names* — an offline snapshot of a legacy row
    echoes one straight back. `XX` is the one non-ISO value that survives:
    vekn.net's unknown-venue code, held by historical imports.
    """
    value = (value or "").strip()
    if value.upper() == "XX":
        return "XX"
    return normalize_country(value)


def country_key(value: str) -> str:
    """A key for comparing two country values, one of which may be a name.

    Unresolvable values compare as themselves rather than as "unknown", so a
    country this module has never heard of still fails a comparison against a
    different one. Resolving to None instead would make every such value equal
    to every other and silently disable the caller's guard.
    """
    return normalize_country(value) or value.strip().lower()


def get_continent(country_code: str) -> str | None:
    country = get_country(country_code)
    return country["continent"] if country else None


def get_countries_on_continent(country_code: str) -> list[str]:
    continent = get_continent(country_code)
    if not continent:
        return []
    countries = load_countries()
    return [c["iso_code"] for c in countries.values() if c["continent"] == continent]


def city_by_id(geoname_id: int) -> City | None:
    return next((c for c in load_cities() if c["geoname_id"] == geoname_id), None)


def city_in(country: str | None, geoname_id: int) -> City | None:
    city = city_by_id(geoname_id)
    if not city or city["country_code"].upper() != (country or "").upper():
        return None
    return city


# Regex to strip parenthetical suffixes: "Washington (DC)" -> "Washington"
_PAREN_RE = re.compile(r"\s*\(.*\)\s*$")


def base_name(city: City) -> str:
    """The name without the ` (Region)` the build appends to tell same-name
    cities apart, which `ascii_name` never carries."""
    name = city["name"]
    if name.count("(") > city["ascii_name"].count("("):
        return name[: name.rfind(" (")]
    return name


type CityIndex = tuple[
    dict[tuple[str, str], City],
    dict[tuple[str, str], City],
    dict[tuple[str, str], City],
    dict[tuple[str, str, str], City],
]


def city_index() -> CityIndex:
    """(by_name, by_ascii, by_base) lookup dicts keyed by (country_code,
    name.lower()), and by_region keyed by (country_code, folded base name,
    region). Cities are sorted by population desc, so setdefault keeps the
    largest city per key. Never cached: it holds ~45 MB, so a caller builds it
    for one pass and lets it go."""
    by_name: dict[tuple[str, str], City] = {}
    by_ascii: dict[tuple[str, str], City] = {}
    by_base: dict[tuple[str, str], City] = {}
    by_region: dict[tuple[str, str, str], City] = {}

    for city in load_cities():
        cc = city["country_code"].upper()
        name_lower = city["name"].lower()
        ascii_lower = city["ascii_name"].lower()

        by_name.setdefault((cc, name_lower), city)
        by_ascii.setdefault((cc, ascii_lower), city)

        base = _PAREN_RE.sub("", city["name"]).strip()
        if base != city["name"]:
            by_base.setdefault((cc, base.lower()), city)

        if region := city.get("region"):
            folded = _engine.fold_ascii(base_name(city)).lower()
            by_region.setdefault((cc, folded, region), city)

    return by_name, by_ascii, by_base, by_region


def match_city(index: CityIndex, name: str, country_code: str) -> City | None:
    """Tries exact name, ASCII name, ASCII-folded, then base name (no parens),
    in that order."""
    name = name.strip()
    if not name:
        return None
    cc = country_code.upper()
    by_name, by_ascii, by_base, _ = index

    if city := by_name.get((cc, name.lower())):
        return city
    if city := by_ascii.get((cc, name.lower())):
        return city
    stripped = _engine.fold_ascii(name)
    if stripped != name:
        if city := by_ascii.get((cc, stripped.lower())):
            return city
    if city := by_base.get((cc, name.lower())):
        return city
    return None


def match_city_in(
    index: CityIndex, name: str, country_code: str, hints: list[str]
) -> City | None:
    cc = country_code.upper()
    base = name.strip().lower()
    folded = _engine.fold_ascii(name.strip()).lower()
    for hint in hints:
        hint = " ".join(hint.split())
        if (
            base
            and hint
            and (
                city := index[0].get((cc, f"{base} ({hint.lower()})"))
                or index[3].get((cc, folded, hint.upper()))
            )
        ):
            return city
    return match_city(index, name, country_code)
