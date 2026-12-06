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

- Curate production's community links through the editor: set 7302829's vtesdecks blog as a personal profile, untag VTES Discord and r/VTES from `fr`, settle vtes.es and ec27.vtes.de (and forum.vekn.de if a hidden copy remains in Germany's hidden list) by moving the spare copy to its keeper, and hide 9710003's copy of the official Discord. Done when no two members list one site and no personal profile shows on the Community tab.
- Make a city a pick from the list, never free text, on the member profile, the member editor and tournament setup: leaving the field without a picked suggestion keeps nothing, the field says to pick the nearest larger city (only cities over 15,000 are offered), and a member save carrying a city without its GeoNames id is refused, the name taken from the id as tournaments already do. A typed city also defeats the nearest-Prince lookup. Hand the owner a production listing of members holding a city with no id, to map or clear. Done when no path can save an unpicked city, the listing is settled, and `docs/architecture.md` (member identity) and `docs/hazards.md` (the GeoNames entry) state the rule.
- Give the segmented pill toggle one shared component, as `TabStrip` is for tab strips, owning its look and accessibility, and move every hand-rolled one onto it (Community content filter, `/rankings`, `/users`, the tournament page, the players tab and whatever else the audit finds). Done when no surface hand-rolls a pill toggle and `docs/design.md` names the component beside `TabStrip`.
- Rework community links: three kinds named Community, Content and Personal chosen in the editor without a Change button, no note, a Community link listing zero (worldwide) or several countries with per-country national pins, content limited to Read and Watch & listen, one Discord server recognised under any of its invite addresses, and a Community page with no Start here heading, the global pins in a highlighted band and the country switcher (with Worldwide) in the scene header. Done when the shape in `board/community-links-rework.md` holds and the docs it names are updated.
- Polish the member profile: personal links under their own "Social" heading on the profile and the public member page, the "sponsored by" line under contact info dropped (the VEKN section shows the sponsor), and the VEKN section down to fewer dividers, Anonymize and Deceased sharing its last row and Change/Clear sponsor as icon buttons with their labels. Done when `docs/design.md` (Member profile) describes the new layout.
