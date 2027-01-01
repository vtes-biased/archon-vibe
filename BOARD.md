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

- Add Succubus Club as a sanctioned online tournament platform alongside JOL and Lackey, updating the VEKN online-sanctioning policy and parking a post-deploy action to reclassify the two existing Succubus Club events (13736 and 1DVP9D) from Unsanctioned so ratings and TWDA submission catch up. Done when Succubus Club is selectable as a sanctioned platform across creation, editing, display and all five locales, engine and backend tests cover it, docs/domain/vekn.md, docs/product.md, docs/tournaments.md and docs/post-deploy.md are updated, and mise run test and mise run lint-check pass.
- Upgrade frontend TypeScript from 6 to 7 (now supported by `@sveltejs/kit` 3.7.1 and `svelte-check` 4.8.2), fixing any type or config breakages. Done when `npm ls` is clean, `mise run test` passes on TypeScript 7, and doc-impact is verified none (tooling version bump only).
