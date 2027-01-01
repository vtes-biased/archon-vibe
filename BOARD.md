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

- Show withdrawn private decks as private instead of "No deck" in the organizer Players tab once a tournament finishes (`PlayersTab.svelte:205-225`, `:805`, `:868-878`, `backend/src/decks.py:194-209`, `docs/tournaments.md:736`; reported on a finished `decklist_required` event in gh-101). Done when an organizer viewing a finished tournament sees a "Private" indicator (not "No deck") for any player whose non-winning private deck was withdrawn, those players are excluded from the Missing deck filter and offered no dead Upload button, deck contents stay withheld and `public`/`member`/`api` projections leak nothing (including the winner's private flag), all five locales are updated, checks pass, and `docs/tournaments.md` and `docs/sync.md` are updated.
- Clarify manual toss direction and allow re-editing a saved toss before finals start (`PlayersTab.svelte:426`, `:753-768`, `ActionBar.svelte:212`, `:294`; reported by a Prince who inverted 1 vs 2 and couldn't fix it in gh-103). Show an unmistakable inline hint when editing toss in `PlayersTab.svelte` ("Higher number gets the better seed (e.g. 2 beats 1)"), keep `Edit toss` accessible in the action bar's More menu whenever `Waiting` has score-tied top-5 candidates (`finalsQual.tied_uids.length > 0`) even after ties are resolved, and gate `editingToss` auto-close on `tiedUids.size === 0` rather than `!finalsQual.has_ties`. Done when the hint renders during toss editing in all five locales, an organizer can re-open and fix a saved toss before starting finals, checks pass, and `docs/design.md` notes the post-resolution More-menu entry.
- Add a "Newly added" sort option alongside "Soonest first" in the `/tournaments` filter drawer for upcoming events, ordering by UUIDv7 creation timestamp descending (`db.ts:1013`, `:1055`, `tournaments/+page.svelte:700-780`, mirrored in the URL query string per `docs/design.md:375`; reported by an NC in gh-99). Done when upcoming tournaments in both All and Agenda views can be sorted newest-added first (non-v7 legacy UIDs sorting after v7s), URL state restores the sort, all five locales carry the labels, checks pass, and `docs/product.md` notes the sort option.
- Upgrade deck comments and add a separate Markdown tournament report with a winner nudge (`DeckDisplay.svelte:259-299`, `PlayerDecksSection.svelte:208-214`, `backend/src/models.py:831`, `backend/src/twda.py:340`; reported by a Judge in gh-100). Add a `report` field on `DeckObject` (Markdown-rendered in Archon and excluded from TWDA exports while `comments` continues going to TWDA with Markdown rendering in Archon), expand the comment/report editor in `DeckDisplay.svelte` with clear TWDA vs Archon guidance, and nudge a finished tournament's winner when their deck has no comments or report yet. Done when `DeckObject` carries `report` across engine/backend/frontend/projections, `DeckDisplay` edits and renders both fields cleanly with Markdown, TWDA exports only `comments` (tested), winners see the post-finish nudge, all five locales are updated, checks pass, and `docs/product.md`, `docs/vekn.md`, and `docs/public-api.md` are updated.
- Allow organizers to override `finals.seed_order` by extending `AlterSeating` with an optional `seed_order` field on finals (`engine/src/tournament/mod.rs:1774-1820`, `scoring.rs:179`, `FinalsTab.svelte:64`, `:172`; filed in gh-102). Validate `seed_order` as a permutation of the 5 finalists when present, rescore finals GW/TP and recompute `winner`, `standings`, ratings, wins, deck publication, and TWDA when `Finished`, and surface the seed-order reorder behind an explicit override toggle with a prominent warning in `FinalsTab.svelte`. Done when `AlterSeating` handles optional `seed_order` across online and offline paths without changing behavior when omitted, rescoring/post-finish effects update winner/ratings/TWDA on a finished event, `FinalsTab` exposes the guarded reorder UI in all five locales, checks and unit tests pass, and `docs/tournaments.md` documents the `AlterSeating` extension.
- Add an optional "best N events" setting to leagues so each player's standings sum only their top N tournament results across RTP, Score, and GP (`engine/src/league.rs:22`, `backend/src/models.py:494`, `routes/leagues.py`, `leagues/new/+page.svelte`, `leagues/[uid]/+page.svelte`; requested for Czechia's best-3-of-6 league in gh-104). Rank per-player tournament results by the league's existing mode comparator (`(gw, vp, tp)` for Score; `(points, gw, vp, tp)` for RTP/GP), sum the top N when set (null/0 = all), preserve total attended count, expose the optional setting in league create/edit and on the league header/standings summary, and carry it through projections and public API schemas. Done when `compute_league_standings` handles `best_n` across all three modes with unit tests, the UI creates/edits/displays it in all five locales, checks and contract tests pass, and `docs/product.md`, `docs/architecture.md`, and `docs/public-api.md` are updated.
