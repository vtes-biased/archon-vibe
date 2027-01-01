# Post-deploy — what a production deploy unlocks

Actions that only become safe once a specific commit is live on production. The
board holds no waiting state and a subsystem page is no place for a runbook, so
they park here: one `##` section per item, **completion is deletion**, and an
empty page is the normal state.

`/post-deploy` runs them, ahead of the feedback issues it closes. Unlike the work
waiting in [`WATCH.md`](../WATCH.md), a fired trigger here does
**not** go back through `/intake`: that trigger fires every release, and an item
reaches this page only after passing review, so the one decision left is
the owner's go/no-go.

**An item belongs here only if `/post-deploy` could execute it with nothing but
that go/no-go.** Work carrying judgment — reviewing a dedup's output, diffing Hall
of Fame membership either side of a backfill — stays a board line that happens to
have a production step. Without that boundary this page becomes a second board.

A section whose first line is **Migration** followed by a slug is the standing
proof of an entry in `backend/src/migrations.py`
([architecture](architecture.md#stored-value-migrations)). It has nothing to
run — the entry rewrote the rows before the process served — but its queries are
the only record that the rewrite reached a given database, so it is deleted only
once **every** long-lived one answers 0, and the entry it names dies in the same
commit. `mise run migration-pairing` fails on either half outliving the other.

**Every item names the commit that gates it**, so `git tag --contains <sha>`
answers whether a given deploy has made it actionable — the same check
`/post-deploy` already runs against a feedback issue's fix. An item states what
gates it and why, what to run, what proves it worked, and what it owes afterwards:
people to tell, and the docs text that dies with it.


## Backfill platform on historical online tournaments

**Migration** `online-tournament-platform`

**Gated on the commit that added this section** (`git log -1 --format=%h
-S'online-tournament-platform' -- docs/post-deploy.md`), which pairs with the
online-tournament platform field. On startup before serving, the lifespan
migration assigns every live online tournament with `platform IS NULL` its
owner-reviewed platform (`JOL`, `Lackey`, or `Unsanctioned`), rebuilds all four
projections via `save_object`, and triggers `run_rating_recompute()` when any
row changed. Production held 237 live online tournaments at review time: 11 JOL,
13 Unsanctioned (7 non-sanctioned/multi-platform + 6 Dec 2025 test events), and
213 Lackey.

Verify on beta (`-d new_archon`) and production (`-d archon`):

    sudo -u postgres psql -d archon -c "SELECT count(*) FROM objects WHERE type = 'tournament' AND deleted_at IS NULL AND (\"full\"->>'online')::boolean IS TRUE AND \"full\"->>'platform' IS NULL"

It worked when both answer `0`. **Owes afterwards**: delete the
`online-tournament-platform` entry from `backend/src/migrations.py`, its startup
rating-recompute hook in `backend/src/main.py`, `test_online_platform_migration`
in `backend/tests/test_ratings.py`, the pre-backfill `null` caveat on `platform`
in `docs/tournaments.md` and `backend/src/models.py` (`TournamentMinimal.platform`),
and this section in the same commit.
