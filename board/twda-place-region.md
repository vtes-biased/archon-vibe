Doc-impact: `docs/vekn.md` header paragraph ("the archive's `City, Country`"),
`docs/hazards.md` "The TWDA export publishes the country as a name" (the US country
reads `USA`).

## The archive's convention (krcg `twda.json`, read 2026-12-05)

Places with a parenthesised region, by country (with region / total):

| Country | With region | Total | Labels seen |
|---|---|---|---|
| USA | 981 | 981 | postal codes |
| Brazil | 351 | 839 | CE, PB, PR, RJ, ES, MG, SP |
| Canada | 90 | 96 | QC, ON, AB, MB, NS |
| Australia | 5 | 113 | NS, QL |
| Italy | 6 | 229 | province (Tn, Mo, FI) |

Inbound reading already maps `usa` to `US`.

## Data

`backend/scripts/build_geonames.py` groups same-name cities per country and folds
the full region name into the name itself — `Dallas (Texas)`, `Campinas (Sao
Paulo)`, 1473 cities, 689 of them US — falling back to the admin2 name when admin1
does not separate them. That name is what the pickers (event and profile share
`CityAutocomplete`) show and what `Tournament.city` stores, so today such an event
would publish `Dallas (Texas), United States`. The build then drops every admin
code, so the shipped `backend/src/data/geonames/cities.json` holds no region for a
unique name (Metairie) and no abbreviation for a suffixed one. Events already
stored with a suffixed name resolve through `city_geoname_id`, not by parsing the
name. GeoNames admin1 codes are postal for the US only;
Canada and Brazil use numbers (`CA.10` = Quebec), so other countries need an
ISO 3166-2 mapping — pick the source at ship and look up its current docs.
