# Post-deploy — what a production deploy unlocks

Actions that only become safe once a specific commit is live on production. The
board holds no waiting state and a subsystem page is no place for a runbook, so
they park here: one `##` section per item, **completion is deletion**, and an
empty page is the normal state.

`/post-deploy` runs them, ahead of the feedback issues it closes. Unlike the work
waiting in [`WATCH.md`](../WATCH.md), a fired trigger here does
**not** go back through `/intake`: that trigger fires every release, and an item
reaches this page only after passing review, so the one decision left is
the owner's go/no-go.

**An item belongs here only if `/post-deploy` could execute it with nothing but
that go/no-go.** Work carrying judgment — reviewing a dedup's output, diffing Hall
of Fame membership either side of a backfill — stays a board line that happens to
have a production step. Without that boundary this page becomes a second board.

A section whose first line is **Migration** followed by a slug is the standing
proof of an entry in `backend/src/migrations.py`
([architecture](architecture.md#stored-value-migrations)). It has nothing to
run — the entry rewrote the rows before the process served — but its queries are
the only record that the rewrite reached a given database, so it is deleted only
once **every** long-lived one answers 0, and the entry it names dies in the same
commit. `mise run migration-pairing` fails on either half outliving the other.

**Every item names the commit that gates it**, so `git tag --contains <sha>`
answers whether a given deploy has made it actionable — the same check
`/post-deploy` already runs against a feedback issue's fix. An item states what
gates it and why, what to run, what proves it worked, and what it owes afterwards:
people to tell, and the docs text that dies with it.


## Pick or clear every member's typed city

**Migration** `member-city-picked`

**Gated on the commit that added this section** (`git log -1 --format=%h
-S'member-city-picked' -- docs/post-deploy.md`), which made a member's city a
GeoNames pick. The lifespan migration gives each member holding a city without an
id the matching city of their country, and clears it otherwise — countryless
members included, by the owner's call. Production held 69 such rows in December
2026: 11 match, 58 clear.

Verify on beta (`-d new_archon`) and production (`-d archon`):

    sudo -u postgres psql -d archon -c "SELECT count(*) FROM objects WHERE type = 'user' AND coalesce(\"full\"->>'city', '') <> '' AND \"full\"->>'city_geoname_id' IS NULL"

It worked when both answer `0`. **Owes afterwards**: delete the
`member-city-picked` entry from `backend/src/migrations.py` and this section in the
same commit.


## Rework stored community links

**Migration** `rework-community-links`

**Gated on the commit that added this section** (`git log -1 --format=%h
-S'rework-community-links' -- docs/post-deploy.md`), which renamed placements
to `community`/`content`/`personal`, replaced `country` and `moderation:
"national"` with `countries` and per-country `pinned_countries`, dropped
`note`, cleared stray languages on non-content links, and set the official
Discord and r/VTES worldwide (no country).

Verify on beta (`-d new_archon`) and production (`-d archon`):

    sudo -u postgres psql -d archon -c "SELECT count(*) FROM objects WHERE type = 'user' AND \"full\"->'community_links' <> '[]'::jsonb AND EXISTS (SELECT 1 FROM jsonb_array_elements(\"full\"->'community_links') el WHERE el ? 'country' OR el ? 'note' OR NOT (el ? 'countries') OR NOT (el ? 'pinned_countries') OR el->>'placement' IS NULL OR el->>'placement' IN ('channel', 'profile') OR el->>'moderation' = 'national' OR (el->>'placement' <> 'content' AND coalesce(el->'languages', '[]'::jsonb) <> '[]'::jsonb))"

It worked when both answer `0`. **Owes afterwards**: delete the
`rework-community-links` entry from `backend/src/migrations.py` and this section
in the same commit.
