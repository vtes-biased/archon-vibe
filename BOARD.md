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

- Classify and backfill the platform field on past online tournaments from their titles, venues, and descriptions (defaulting pre-2025 events with no clue to Lackey and reviewing 2025+ clue-less or ambiguous events with the owner) and recompute online ratings. Done when every live historical online tournament on production carries its reviewed platform value, projections and online ratings are refreshed, and no standing doc changes are owed.
- Add a "Newly added" sort option alongside "Soonest first" in the `/tournaments` filter drawer for upcoming events, ordering by UUIDv7 creation timestamp descending (`db.ts:1013`, `:1055`, `tournaments/+page.svelte:700-780`, mirrored in the URL query string per `docs/design.md:375`; reported by an NC in gh-99). Done when upcoming tournaments in both All and Agenda views can be sorted newest-added first (non-v7 legacy UIDs sorting after v7s), URL state restores the sort, all five locales carry the labels, checks pass, and `docs/product.md` notes the sort option.
- Upgrade deck comments and add a separate Markdown tournament report with a winner nudge (`DeckDisplay.svelte:259-299`, `PlayerDecksSection.svelte:208-214`, `backend/src/models.py:831`, `backend/src/twda.py:340`; reported by a Judge in gh-100). Add a `report` field on `DeckObject` (Markdown-rendered in Archon and excluded from TWDA exports while `comments` continues going to TWDA with Markdown rendering in Archon), expand the comment/report editor in `DeckDisplay.svelte` with clear TWDA vs Archon guidance, and nudge a finished tournament's winner when their deck has no comments or report yet. Done when `DeckObject` carries `report` across engine/backend/frontend/projections, `DeckDisplay` edits and renders both fields cleanly with Markdown, TWDA exports only `comments` (tested), winners see the post-finish nudge, all five locales are updated, checks pass, and `docs/product.md`, `docs/vekn.md`, and `docs/public-api.md` are updated.
