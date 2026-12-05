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

Board changes ride the commit that earns them.

- Redesign the Community tab link sections (Global, Country cards, Content pool) into a compact responsive tile grid with server-side cached `og:image` thumbnails (fetched through the SSRF-guarded link preview module into a binary-asset side table, with a styled platform fallback for missing images and offline mode), preserving 44×44 px touch targets and light/dark parity. Done when all three sections render as compact grids in both themes on mobile and desktop, existing links are backfilled or lazily cached without broken images, `mise run test` passes, and `docs/design.md`, `docs/architecture.md`, `docs/hazards.md` and `docs/sync.md` are updated.
