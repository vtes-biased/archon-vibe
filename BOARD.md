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

- Once the link model is live, curate production's community links through the editor: mark personal profiles (vtesdecks users, personal Instagram/X) as profile links, retype the vtesdecks and urbanarcanegames links filed as Discord, untag VTES Discord and r/VTES from `fr`, and move each of the three shared sites (forum.vekn.de, vtes.es, ec27.vtes.de) to one owner. Done when no two members list one site and no personal profile shows on the Community tab.
