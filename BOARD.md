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

- Speed up the isolated Playwright E2E stack and release workflow by replacing full-LTO Rust/WASM builds in test images with a fast non-LTO profile (leaving release artifact builds untouched), enabling BuildKit and GitHub Actions layer caching for the test containers, and switching repetitive user-page specs to pre-navigation auth while keeping one test on the post-navigation full-level resync path. Done when `mise run test-e2e` passes all specs with full coverage intact, CI E2E build-and-run time drops by at least half on warm cache (target 90 seconds or less, down from ~4 minutes), and `docs/testing.md` is updated (`board/fast-e2e-stack.md`).
