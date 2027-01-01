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

- Add a required platform field (JOL, Lackey, or Unsanctioned) to online tournaments — cleared for in-person events, editable in the creation wizard and configuration form, shown on event pages, published through projections and the public API — and exclude Unsanctioned events from online rankings, TWDA submission, and championship ranks. Done when the engine enforces the field and eligibility rule across online and offline paths, the UI and all five locales show the platform and unranked reason, all checks and contract tests pass, and `docs/domain/vekn.md`, `docs/tournaments.md`, `docs/product.md`, `docs/sync.md`, and `docs/vekn.md` are updated.
- Classify and backfill the platform field on past online tournaments from their titles, venues, and descriptions (defaulting pre-2025 events with no clue to Lackey and reviewing 2025+ clue-less or ambiguous events with the owner) and recompute online ratings. Done when every live historical online tournament on production carries its reviewed platform value, projections and online ratings are refreshed, and no standing doc changes are owed.
- Filter country dropdowns alphabetically for non-IC users on event/league creation (countries with an NC or Prince, plus any already-set country when editing) and on all list filters (tournaments, rankings, members, leagues — countries with an NC/Prince or entries in that view, preserving any active selection), while keeping the full 252-country alphabetical list on profile editing/assignment (`ProfileIdentity.svelte:185`, `User.svelte:394`) and for IC everywhere (`geonames.ts:17`, all 10 `getSortedCountries` `<select>` sites; reported on Android mobile in gh-95). Done when non-IC users see a single filtered alphabetical list on event/league creation and every country filter, profile forms and IC keep all 252 ISO countries, checks pass, and `docs/design.md` records the country list rule.
