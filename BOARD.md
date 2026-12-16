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

- **Make the top-5 tie blocker unmistakable and actionable before finals**: replace the muted tie sentence in the tournament action bar with a warning notice carrying Random toss (one-tap resolution from any tab) and Edit toss (jumps to the Players tab in standings sort with toss inputs open), drop the duplicate idle toss buttons from the Players tab, and mark all tied qualifying candidates (including ties extending past 5th) in the pre-finals preview. Done when an organizer ending a preliminary round with top-5 ties sees the boxed warning and can resolve ties without hunting across tabs, the Organizer Guide and all five locales match, `mise run lint` and the tournament E2E pass, and the console standing decisions in `docs/design.md` are updated.
