#!/usr/bin/env python3
"""Build script to fetch and process GeoNames data.

Downloads country and major city data from GeoNames and generates
static JSON files for use in the application.

Countries: ISO codes, names, and other basic info
Cities: GeoNames IDs for cities with population > 15,000

Usage:
    mise run build-geonames
"""

import json
import zipfile
from pathlib import Path
from urllib.request import urlretrieve

import pycountry
from archon_engine import PyEngine

_engine = PyEngine()


def download_and_extract(url: str, output_dir: Path) -> Path:
    """Download and extract a GeoNames data file."""
    filename = url.split("/")[-1]
    zip_path = output_dir / filename

    print(f"Downloading {filename}...")
    urlretrieve(url, zip_path)

    if filename.endswith(".zip"):
        print(f"Extracting {filename}...")
        with zipfile.ZipFile(zip_path, "r") as zip_ref:
            zip_ref.extractall(output_dir)
        txt_filename = filename.replace(".zip", ".txt")
        zip_path.unlink()
        return output_dir / txt_filename

    return zip_path


def build_countries_data(data_dir: Path, output_dir: Path) -> None:
    """Build countries JSON from GeoNames countryInfo.txt."""
    country_file = data_dir / "countryInfo.txt"

    if not country_file.exists():
        url = "http://download.geonames.org/export/dump/countryInfo.txt"
        print("Downloading countryInfo.txt...")
        urlretrieve(url, country_file)

    # Official UN/ISO 3166-1 names — GeoNames uses informal ones, which are
    # politically sensitive for a few (Taiwan, Korea, Macedonia...).
    name_overrides = {
        "BO": "Bolivia, Plurinational State of",
        "CZ": "Czech Republic",
        "IR": "Iran, Islamic Republic of",
        "KP": "Korea, Democratic People's Republic of",
        "KR": "Korea, Republic of",
        "LA": "Lao People's Democratic Republic",
        "MD": "Moldova, Republic of",
        "MK": "North Macedonia, Republic of",
        "NL": "Netherlands",
        "RU": "Russian Federation",
        "SY": "Syrian Arab Republic",
        "TW": "China, Republic of (Taiwan)",
        "TZ": "Tanzania, United Republic of",
        "VE": "Venezuela, Bolivarian Republic of",
        "VN": "Viet Nam",
    }

    countries = {}

    print("Processing countries data...")
    with open(country_file, encoding="utf-8") as f:
        for line in f:
            if line.startswith("#") or not line.strip():
                continue

            parts = line.strip().split("\t")
            if len(parts) < 5:
                continue

            iso_code = parts[0]  # ISO-3166 2-letter code
            iso3 = parts[1]  # ISO-3166 3-letter code
            name = parts[4]  # Country name
            capital = parts[5] if len(parts) > 5 else ""
            continent = parts[8] if len(parts) > 8 else ""

            if iso_code in name_overrides:
                name = name_overrides[iso_code]

            countries[iso_code] = {
                "iso_code": iso_code,
                "iso3": iso3,
                "name": name,
                "capital": capital,
                "continent": continent,
            }

    output_file = output_dir / "countries.json"
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(countries, f, ensure_ascii=False, indent=2)

    print(f"✓ Created {output_file} with {len(countries)} countries")


def load_admin_codes(
    data_dir: Path,
) -> tuple[dict[str, str], dict[str, str], dict[str, int]]:
    """Load admin1 and admin2 code mappings to human-readable names.

    Returns:
        (admin1_names, admin2_names, admin1_geoname_ids) where keys are
        "CC.Admin1" format
    """
    admin1_file = data_dir / "admin1CodesASCII.txt"
    admin2_file = data_dir / "admin2Codes.txt"

    if not admin1_file.exists():
        url = "http://download.geonames.org/export/dump/admin1CodesASCII.txt"
        print("Downloading admin1CodesASCII.txt...")
        urlretrieve(url, admin1_file)

    if not admin2_file.exists():
        url = "http://download.geonames.org/export/dump/admin2Codes.txt"
        print("Downloading admin2Codes.txt...")
        urlretrieve(url, admin2_file)

    admin1_names = {}
    admin2_names = {}
    admin1_geoname_ids = {}

    # Parse admin1 codes (format: CC.Admin1Code\tName\tAsciiName\tGeonameId)
    with open(admin1_file, encoding="utf-8") as f:
        for line in f:
            parts = line.strip().split("\t")
            if len(parts) >= 2:
                code = parts[0]  # e.g., "US.NY"
                name = parts[2] if len(parts) >= 3 else parts[1]  # Prefer ASCII name
                admin1_names[code] = name
                if len(parts) >= 4:
                    admin1_geoname_ids[code] = int(parts[3])

    # Parse admin2 codes (format: CC.Admin1.Admin2\tName\tAsciiName\tGeonameId)
    with open(admin2_file, encoding="utf-8") as f:
        for line in f:
            parts = line.strip().split("\t")
            if len(parts) >= 2:
                code = parts[0]  # e.g., "US.NY.001"
                name = parts[2] if len(parts) >= 3 else parts[1]  # Prefer ASCII name
                admin2_names[code] = name

    return admin1_names, admin2_names, admin1_geoname_ids


def load_region_codes(
    data_dir: Path, admin1_geoname_ids: dict[str, int]
) -> dict[str, str]:
    """ISO 3166-2 region code per admin1 key: `US.TX` -> `TX`, `BR.27` -> `SP`.

    The name check matters: GeoNames abbreviates Moscow Oblast `MO`, which ISO
    gives Mordovia.
    """

    def fold(name: str) -> str:
        return _engine.fold_ascii(name).lower()

    codes = {}
    by_country: dict[str, dict[int, str]] = {}
    for key, geoname_id in admin1_geoname_ids.items():
        country_code, admin1_code = key.split(".", 1)
        if country_code == "US":
            if pycountry.subdivisions.get(code=f"US-{admin1_code}"):
                codes[key] = admin1_code
        else:
            by_country.setdefault(country_code, {})[geoname_id] = key

    for country_code, keys in by_country.items():
        alt_file = data_dir / "alternatenames" / f"{country_code}.txt"
        if not alt_file.exists():
            alt_file.parent.mkdir(exist_ok=True)
            download_and_extract(
                "http://download.geonames.org/export/dump/alternatenames/"
                f"{country_code}.zip",
                alt_file.parent,
            )
        abbrs: dict[str, set[str]] = {}
        names: dict[str, set[str]] = {}
        with open(alt_file, encoding="utf-8") as f:
            for line in f:
                parts = line.rstrip("\n").split("\t")
                key = keys.get(int(parts[1]))
                if not key:
                    continue
                if parts[2] == "abbr":
                    abbrs.setdefault(key, set()).add(parts[3])
                elif parts[2] not in ("post", "link", "wkdt", "iata", "icao", "faac"):
                    names.setdefault(key, set()).add(fold(parts[3]))
        for key, candidates in abbrs.items():
            accepted = set()
            for abbr in candidates:
                subdivision = pycountry.subdivisions.get(code=f"{country_code}-{abbr}")
                if subdivision and any(
                    a.startswith(b) or b.startswith(a)
                    for a in (fold(n.strip()) for n in subdivision.name.split(";"))
                    for b in names.get(key, ())
                ):
                    accepted.add(abbr)
            if len(accepted) == 1:
                codes[key] = accepted.pop()
    return codes


def build_cities_data(data_dir: Path, output_dir: Path) -> None:
    """Build cities JSON from GeoNames cities15000.txt.

    Uses cities with population > 15,000 to keep the file manageable
    while still covering all major cities.

    Filters out city subdivisions (PPLX, PPLA5, etc.) and de-duplicates
    cities within the same country using admin zones for disambiguation.
    """
    txt_file = data_dir / "cities15000.txt"

    if not txt_file.exists():
        url = "http://download.geonames.org/export/dump/cities15000.zip"
        txt_file = download_and_extract(url, data_dir)

    excluded_feature_codes = {
        "PPLX",  # Section of populated place (e.g., Paris arrondissements, Dubai Marina)
        "PPLA5",  # Fifth-order administrative division capital
        "PPLA4",  # Fourth-order administrative division capital
        "PPLQ",  # Abandoned populated place
        "PPLH",  # Historical populated place
    }

    admin1_names, admin2_names, admin1_geoname_ids = load_admin_codes(data_dir)

    cities_by_country = {}

    print("Processing cities data...")
    with open(txt_file, encoding="utf-8") as f:
        for line in f:
            parts = line.strip().split("\t")
            if len(parts) < 15:
                continue

            feature_code = parts[7]

            if feature_code in excluded_feature_codes:
                continue

            geoname_id = int(parts[0])
            name = parts[1]
            ascii_name = parts[2]
            country_code = parts[8]
            admin1_code = parts[10]  # State/region code
            admin2_code = parts[11]  # County/district code
            admin3_code = parts[12]  # Municipality code
            admin4_code = parts[13]  # Neighborhood code
            latitude = float(parts[4])
            longitude = float(parts[5])
            population = int(parts[14]) if parts[14] else 0

            city_data = {
                "geoname_id": geoname_id,
                "name": name,
                "ascii_name": ascii_name,
                "country_code": country_code,
                "admin1_code": admin1_code,
                "admin2_code": admin2_code,
                "admin3_code": admin3_code,
                "admin4_code": admin4_code,
                "latitude": latitude,
                "longitude": longitude,
                "population": population,
            }

            if country_code not in cities_by_country:
                cities_by_country[country_code] = []
            cities_by_country[country_code].append(city_data)

    cities = []
    for country_code, country_cities in cities_by_country.items():
        name_groups = {}
        for city in country_cities:
            name_key = city["ascii_name"].lower()
            if name_key not in name_groups:
                name_groups[name_key] = []
            name_groups[name_key].append(city)

        for group in name_groups.values():
            if len(group) == 1:
                cities.append(group[0])
            else:
                # Sort by population descending: dedup-by-coordinate below keeps
                # the first city seen at each spot, so the larger one survives.
                group.sort(key=lambda x: x["population"], reverse=True)

                seen_coords = set()
                for city in group:
                    coord_key = (
                        round(city["latitude"], 2),
                        round(city["longitude"], 2),
                    )

                    if coord_key in seen_coords:
                        continue
                    seen_coords.add(coord_key)

                    if len(group) > 1:
                        # Prefer admin1; fall back to admin2 when admin1 doesn't
                        # disambiguate. admin3 has no standard name mapping.
                        admin_suffix = None
                        if city["admin1_code"]:
                            same_admin1 = [
                                c
                                for c in group
                                if c["admin1_code"] == city["admin1_code"]
                            ]
                            if len(same_admin1) == 1:
                                admin1_key = f"{country_code}.{city['admin1_code']}"
                                admin_suffix = admin1_names.get(
                                    admin1_key, city["admin1_code"]
                                )
                                city["admin1_suffixed"] = True
                            elif city["admin2_code"]:
                                admin2_key = f"{country_code}.{city['admin1_code']}.{city['admin2_code']}"
                                admin_suffix = admin2_names.get(
                                    admin2_key, city["admin2_code"]
                                )

                        if admin_suffix:
                            city["name"] = f"{city['name']} ({admin_suffix})"

                    cities.append(city)

    def takes_region(city: dict) -> bool:
        return city["country_code"] == "US" or city.get("admin1_suffixed", False)

    region_keys = {
        f"{c['country_code']}.{c['admin1_code']}" for c in cities if takes_region(c)
    }
    region_codes = load_region_codes(
        data_dir,
        {k: admin1_geoname_ids[k] for k in region_keys if k in admin1_geoname_ids},
    )
    for city in cities:
        if takes_region(city):
            region = region_codes.get(f"{city['country_code']}.{city['admin1_code']}")
            if region:
                city["region"] = region
        city.pop("admin1_suffixed", None)
        city.pop("admin1_code", None)
        city.pop("admin2_code", None)
        city.pop("admin3_code", None)
        city.pop("admin4_code", None)

    cities.sort(key=lambda x: x["population"], reverse=True)

    output_file = output_dir / "cities.json"
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(cities, f, ensure_ascii=False, indent=2)

    print(f"✓ Created {output_file} with {len(cities)} cities")


def main() -> None:
    backend_dir = Path(__file__).parent.parent
    data_dir = backend_dir / "data" / "geonames_raw"  # Raw downloads (not in package)
    output_dir = (
        backend_dir / "src" / "data" / "geonames"
    )  # Processed data (in package)

    data_dir.mkdir(parents=True, exist_ok=True)
    output_dir.mkdir(parents=True, exist_ok=True)

    print("=" * 60)
    print("Building GeoNames data files")
    print("=" * 60)

    build_countries_data(data_dir, output_dir)
    build_cities_data(data_dir, output_dir)

    print("=" * 60)
    print("✓ Build complete!")
    print(f"  Output directory: {output_dir}")
    print("=" * 60)


if __name__ == "__main__":
    main()
