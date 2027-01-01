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


## Reclassify the existing Succubus Club events

**Gated on the commit that added this section** (`git log -1 --format=%h
-S'Reclassify the existing Succubus Club events' -- docs/post-deploy.md`),
which added `Succubus Club` as a sanctioned `OnlinePlatform`. Running earlier
fails in the deployed engine.

Preview against production (dry run — lists matching `Unsanctioned` online
events, including **13736** `"Succubus Club"`
`01a2048f-20c0-710d-a58b-4efa7bf3e1af` and **1DVP9D** `"New Years Blood 2027"`
`01a2a472-2601-7110-99ef-224b49d0b085`, plus any newer `Unsanctioned` online
event naming Succubus Club):

    ssh archon.vekn.net "sudo -u archon bash -c 'set -a; . /etc/archon/archon-backend.env; set +a; \
      /opt/archon/backend/.venv/bin/python /opt/archon/backend/scripts/reclassify_succubus_club.py'"

Verify the same script on beta first (`deploy@57.129.110.107`, user
`new_archon`, `/etc/new_archon/new-archon-backend.env`,
`/opt/new_archon/backend/.venv/bin/python`), then apply on production with
`--apply`:

    ssh archon.vekn.net "sudo -u archon bash -c 'set -a; . /etc/archon/archon-backend.env; set +a; \
      /opt/archon/backend/.venv/bin/python /opt/archon/backend/scripts/reclassify_succubus_club.py --apply'"

The script updates each matched tournament through the engine's `UpdateConfig`,
recomputes online ratings and runs `maybe_submit_twda` for finished ones, and
regenerates snapshots. It worked when a re-run without `--apply` reports zero
events, `13736` and `1DVP9D` show `Online · Succubus Club`, `13736` carries
online ratings and its TWDA status moved off `unranked`. **Owes afterwards**:
delete `backend/scripts/reclassify_succubus_club.py`, its test in
`backend/tests/test_ratings.py`, and this section in the same commit.
