# Board

A list designed to shrink. **The goal is zero.** Completion is deletion — there is
no closed state, no archive; git history is the record and `git blame` knows a
line's age.

**Order is priority.** Ranking rules, applied top to bottom when two unrelated
lines compete:

1. user-reported defects
2. correctness
3. blocking work and useful refactorings
4. polish
5. new capability

**Hard limit: 15 lines.** Adding a sixteenth forces a drop or a promotion to the
docs. **No waiting state**: work that waits on a date or an outside trigger is in
[WATCH.md](WATCH.md), and returns through `/intake` when its trigger fires.

**Every line must be completable** — if "done" cannot be stated, it is a subject:
promote it to a [docs](docs/index.md) page and delete the line. Context lives in
the docs; asks live here. Bulky context for an in-flight line goes in
`board/<slug>.md`, deleted with the line.

An accepted line is committed on its own at intake; its deletion rides the commit
that completes it.

- Hide next-round and check-in prompts in the tournament action bar once all active players hit `max_rounds` (`ActionBar.svelte:145-149`, `:237`, `:273-277`, `:294`, `:332-334`; reported by a Prince after a 3-round event with a top-5 tie in gh-97). Done when a `Waiting` tournament whose active players are all capped at `max_rounds` omits the disabled `Start Round` button, the "Need at least 4 checked-in players" hint, and the "Check in for next round" copy, hides `Reset check-in` whenever `checkedInCount === 0`, keeps top-5 tie resolution / `Start Finals` unobstructed, all five locales carry any new copy, and checks pass (no doc changes owed).
- Classify and backfill the platform field on past online tournaments from their titles, venues, and descriptions (defaulting pre-2025 events with no clue to Lackey and reviewing 2025+ clue-less or ambiguous events with the owner) and recompute online ratings. Done when every live historical online tournament on production carries its reviewed platform value, projections and online ratings are refreshed, and no standing doc changes are owed.
- Filter country dropdowns alphabetically for non-IC users on event/league creation (countries with an NC or Prince, plus any already-set country when editing) and on all list filters (tournaments, rankings, members, leagues — countries with an NC/Prince or entries in that view, preserving any active selection), while keeping the full 252-country alphabetical list on profile editing/assignment (`ProfileIdentity.svelte:185`, `User.svelte:394`) and for IC everywhere (`geonames.ts:17`, all 10 `getSortedCountries` `<select>` sites; reported on Android mobile in gh-95). Done when non-IC users see a single filtered alphabetical list on event/league creation and every country filter, profile forms and IC keep all 252 ISO countries, checks pass, and `docs/design.md` records the country list rule.
