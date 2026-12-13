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

- Sort promo picker dropdowns alphabetically by name (currently UUID order in `PromosDistributedEditor.svelte:46-69` and `RaffleSection.svelte:53-58`, and release-date order in `PromoLedgerList.svelte:93`; reported by an NC on Android mobile who gave up recording distributed promos, gh-93). Done when the tournament distribution editor, raffle prize picker and ledger promo filter list options with `localeCompare` like `RecordMovementModal.svelte:29`; no docs change.
- Allow a registered player to self-unregister while a tournament is in Planned state and keep Drop Out reachable alongside Scan QR during Waiting (`engine/src/tournament/mod.rs:610` and `PlayerView.svelte:332-345` gate `Unregister` on `Registration` only, stranding players on the roster after Back to planning or pre-registration adds; and `PlayerView.svelte:416-442` hides `Drop Out` behind the `Scan QR` branch for in-person `Registered` players in `Waiting`; reported by a player on Android mobile, gh-94). Done when the engine accepts `Unregister` in `Planned` as well as `Registration` (still barring external `registration_url`), `PlayerView` renders `Unregister` in `Planned` and renders `Drop Out` alongside `Scan QR` for in-person `Registered` players in `Waiting`, `check_event_run_coverage` passes with the updated public API state map, an engine test pins `Planned` unregister, and `docs/tournaments.md` updates its state machine and Who may do what tables.
- Rework community links: three kinds named Community, Content and Personal chosen in the editor without a Change button, no note, a Community link listing zero (worldwide) or several countries with per-country national pins, content limited to Read and Watch & listen, one Discord server recognised under any of its invite addresses, and a Community page with no Start here heading, the global pins in a highlighted band and the country switcher (with Worldwide) in the scene header. Done when the shape in `board/community-links-rework.md` holds and the docs it names are updated.
- Polish the member profile: personal links under their own "Social" heading on the profile and the public member page, the "sponsored by" line under contact info dropped (the VEKN section shows the sponsor), and the VEKN section down to fewer dividers, Anonymize and Deceased sharing its last row and Change/Clear sponsor as icon buttons with their labels. Done when `docs/design.md` (Member profile) describes the new layout.
- Replace the one-by-one promo dropdown loop in tournament distribution (`PromosDistributedEditor.svelte`) and inventory movements (`RecordMovementModal.svelte`) with a searchable, alphabetical, stock-first multi-select picker view feeding a compact quantity list (gh-93, reported by an NC on Android mobile). In `RecordMovementModal`, move Kind and recipient/holder above the promos; for assignment, distribution and tournament reporting, list promos the source holder currently holds first with remaining counts and the rest of the eligible catalog below (always included by search so imprecise or unrecorded stock never blocks); ticking several promos and confirming adds them in one pass (batch auto-save on Add in `PromosDistributedEditor`, batch submit in `RecordMovementModal`) into a compact list showing only picked promos with quantity inputs and remove controls. Done when both editors use this multi-select picker flow with 44px touch targets and no nested scroller, unrecorded stock remains selectable, and `docs/design.md` updates its "A repeated row beats a row per candidate" rule to describe the picker-plus-compact-list pattern.
