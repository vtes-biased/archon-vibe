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

- Refuse a deck holding a card outside the V5 card pool in a V5 event, instead of warning: the off-set card becomes a validation error and the upload, by player or organizer, is refused the way a Storyline event refuses any deck; other validation errors keep today's store-and-warn. Done when uploading a deck with an off-set card to a V5 event is refused naming the cards, the deck view shows it as an error, the TWDA submission skips an already-stored one as `no_deck`, and `docs/architecture.md`'s deck-validation paragraph and the deck-upload rules in `docs/tournaments.md` say so. Context in `board/v5-deck-refusal.md`.
- Publish the region on a TWDA place line the way the archive does: always for a US event (`Metairie (LA), USA`, the form of all 981 US entries), and in any other country for the cities the shipped city data already tells apart by a full region name (`Dallas (Texas)` → `Dallas (TX), USA`, `Campinas (Sao Paulo)` → `Campinas (SP), Brazil`), the region as its ISO 3166-2 abbreviation, carried into the shipped city data. Done when those exports read so and parse back through krcg with that place, a city with a unique name outside the US is unchanged, the city pickers keep their full-name disambiguation, and the header paragraph in `docs/vekn.md` and the country-as-a-name note in `docs/hazards.md` state the rule. Context in `board/twda-place-region.md`.
- Once the link model is live, curate production's community links through the editor: mark personal profiles (vtesdecks users, personal Instagram/X) as profile links, retype the vtesdecks and urbanarcanegames links filed as Discord, untag VTES Discord and r/VTES from `fr`, and move each of the three shared sites (forum.vekn.de, vtes.es, ec27.vtes.de) to one owner. Done when no two members list one site and no personal profile shows on the Community tab.
