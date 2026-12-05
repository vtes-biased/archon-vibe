Doc-impact: `docs/architecture.md` deck-validation paragraph ("Under V5, a card
outside that set is a warning" is reversed), `docs/tournaments.md` deck-upload rules
(beside "`DeleteDeck` carries the same Storyline refusal as the upload") and the
Format row of the configuration table.

## Today

- `engine/src/deck.rs` `validate_deck`: an off-set card under `V5` is
  `Severity::Warning` ("X is not V5-legal"); the `card.v5` flag is precomputed by
  `scripts/update_cards.py` (set allowlist plus krcg's whitelisted promos).
- Uploads are never gated on validation: `DeckUpload.svelte` saves, then renders
  the validation inline (store-and-warn). The engine's `UpsertDeck`
  (`engine/src/tournament/mod.rs`) refuses only a Storyline event
  (`FormatForbidsDecks`), and holds no card map there.

## Shape

- Only the V5 off-set check refuses. Unknown cards (a set newer than our catalog)
  and the construction minimums stay store-and-warn.
- The refusal belongs in the engine so offline and online paths agree; the action
  needs the card catalog the engine already holds after `load_cards`.
- A deck stored before the change, or a deck in an event switched to V5 after
  upload, is not rewritten: the deck view shows the error and the TWDA validation
  rule (the archived-update line) keeps it out of the archive.
