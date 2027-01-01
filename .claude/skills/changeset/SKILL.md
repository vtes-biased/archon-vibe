---
name: changeset
description: Write the changelog entry for what is about to ship, before `mise run release` cuts the tag. Use when asked to write release notes, prepare a changelog entry, or say what is going out in the next release.
---

# Changeset

One job: **say what is about to ship**. Runs *before* `mise run release`, never after a
deploy — the task stamps the entry with the tag it cuts, so the tag carries its
own notes, and the frontend bundle CI builds from that tag is what shows them in
the app's "what's new" modal. Written afterwards, an entry is one release late.

Before cutting the release, always run `mise run update` and `mise run test`
first so releases never ship on stale dependencies (`mise run release` enforces
this via `deps-check`).

Telling the people who reported the bugs is the other half, and it belongs after
the deploy: `/post-deploy`.

## The span

The changelog is its own anchor — there is no marker file. The newest **stamped**
heading is the last point that was written up:

```sh
last=$(grep -m1 -oE '^## v[0-9]+\.[0-9]+\.[0-9]+' CHANGELOG.md | cut -d' ' -f2)
git log "$last"..HEAD --stat --format='%h %s%n%b'
```

Skip `BOARD.md`-only intake commits — their subjects look like shipped features
until `--stat` shows no code changed.

An `## Unreleased` section already at the top means notes were written and the
release was never cut. Rewrite that block from the same anchor — do not append a
second one.

## The changeset

**Only the most important user-experience changes make the list.** The reader is a
VTES player or organizer opening a "what's new" popup — not a contributor reading
release diffs. Ask of every candidate: *would a typical player or organizer want
to be interrupted with this?*

| Include | Drop |
|---|---|
| Major new capability or workflow | Refactors, dead-code removal, renames |
| Broad, noticeable UX or behaviour shift | Docs, CI, deps, tests, formatting, bookkeeping |
| A fix for a bug that broke a core flow widely | Narrow or single-reporter bugfixes (`/post-deploy` tells the reporter) |
| Notable speed improvement | Minor polish, chrome, copy tweaks, niche role/edge-case guards |

### How long it is

**Hard cap: 5 lines.** Five is a ceiling, never a target — 1 to 3 lines is typical,
and 0 is right for a maintenance or bugfix release. When more than five candidates
exist, rank by user-experience impact and cut everything below the line. Never
cram unrelated changes into one sentence to dodge the cap.

**One scope, one line.** Every change to the same surface or flow collapses into a
single line, however many commits and however many separate improvements went
into it: "Winning decks sent to the TWDA are cleaner and follow the archive's own
format" is the whole of five commits on import cleanup, the header, the comment
and the place gate. "The Community page has been reworked: easier to curate,
clearer display for all links" is the whole of a five-commit restructure.

**A line another line covers is dropped.** "Historic results have been reconciled"
already says what the fix to old vekn.net sheets did — the narrower line goes.

Every pass over this file has ended in a cut, never an addition. Before showing
the draft, make that cut yourself: a line the owner misses costs one message; lines
they have to merge or delete are the work done twice.

### How a line reads

One sentence, around twenty words, one clause of substance. Then stop.

- **No rationale tail.** Not "…, so nothing can render from a half-loaded state".
  They want the change, not why it was worth making.
- **No enumeration.** A line listing three surfaces is three lines badly merged,
  or one line trying too hard. Name the surface, not its parts.
- **"Fixed X" is a complete line.** A defect nobody needs to understand does not
  earn an explanation: "Fixed event display for logged-out visitors."
- **Name the symptom they saw, not the mechanism.** "not replaced by the vekn.net
  Antarctica venue anymore", not "kept when vekn.net has no venue to match it
  against". Name a precondition where it decides whether the line is about them:
  "in a multiple-active-rounds tournament".
- **Never name an internal state.** "left stuck in Invalid", "a half-loaded
  engine", "stored the same way everywhere" — a symptom that cannot be stated
  without one is a symptom nobody saw, so it is not a line.
- **Product language.** No commit hashes, no file paths, no internal references, no
  internal component names. "Ratings on a tournament page now match your profile",
  not "bind compute_rating_vp_gw to WASM".

### What is never a line

- A fix for a bug introduced in the same range — it never shipped broken.
- **Narrow bugfixes and edge-case tweaks**, even user-reported ones (`Reported in #`
  tracks who to thank in `/post-deploy`, not what earns a slot in everyone's popup).
  Only a defect that broke a core flow for a broad audience earns a line.
- The changelog modal itself, or anything else about how these notes reach a
  reader.
- A correctness fix whose wrong answer never reached a screen.

### Shape

**A flat list. No headings, no sections.** A short list needs no signposting, and a
heading invites padding the thin section out to earn itself.

Order by user-experience impact, most noticeable change first, with bulk corpus
updates last (or folded into the feature line they belong to). Commit order means
nothing to the reader.

Say **tournament**, not "event". Both words are in the app; this file uses the one
the reader came for.

If nothing user-facing shipped, say exactly that — do not pad it out.

**Entries stay English.** The modal's shell is translated, the entries are not
(`docs/i18n.md`) — do not write a translated variant.

## Write it

To `CHANGELOG.md` at the repo root, directly under the marker comment, headed
`## Unreleased` — no version, no date, because `mise run release` supplies both from
the tag it is cutting:

```markdown
## Unreleased

- Ratings shown on a tournament page now match the ones on your profile.
- The TWDA has been fully added, and the Hall of Fame recomputed based on it.
```

An unstamped heading carries no version, so the app skips it: notes awaiting a tag
never reach a user.

Show it in chat too. That file is the record — the GitHub Releases are not one:
`--generate-notes` lists merged PRs and this repo commits straight to main, so
their bodies are just a compare link.

Publishing it **anywhere else** (Discord, release notes) is the owner's call:
draft on request, never post unasked.

Commit it on its own. No board reference in the message.
