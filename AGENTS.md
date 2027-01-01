# Archon

Offline-first PWA for running VTES tournaments and managing VEKN membership.
Svelte + Litestar + PostgreSQL, with a shared Rust core compiled to WASM and PyO3.
`CLAUDE.md` is a symlink to this file.

## Three lifespans

Every artifact has exactly one. Anything you cannot assign a lifespan to is noise:
delete it.

- **Code** — permanent. The source of truth for *how*.
- **Docs** (`docs/`) — standing. The source of truth for *what is* and *what was
  decided*. Start at [`docs/index.md`](docs/index.md).
- **Task context** — ephemeral. Plans, findings, reasoning. Dies when the task
  completes. An in-flight board line may park elaborated context in
  `board/<slug>.md`, deleted with the line.

There is no third place. Not a TODO file, not a plan document, not a personal
memory store: project facts go in the right docs page, and a standing correction
goes in this file, a skill, an agent, or a hook. Claude Code's auto-memory is off
here (`.claude/settings.json`).

## The board

[`BOARD.md`](BOARD.md) is a list designed to shrink. One line per ask, completion
is deletion, position is priority, hard limit 15 lines, no waiting state —
work that waits on a date, recurs or is externally gated sits in
[`WATCH.md`](WATCH.md) with a named trigger, its evidence on the docs page that
owns the subject. Its own header carries the ranking rules. Read it before starting
anything.

## The loops

- **`/intake`** — no work reaches the board unchallenged. Conflict against a docs
  decision, completability, scope, doc-impact.
- **`/ship`** — take the top line, execute, land it as one change, spawn the reviewer.
- **`/upkeep`** — the maintenance pass: docs lint, board eviction, retrospective.

Four named procedures feed them: **`/feedback-triage`** for GitHub feedback
issues, **`/changeset`** for what is about to ship, before the tag is cut,
**`/post-deploy`** for the actions a deploy unlocks and the issues it made live,
and **`/watch-check`** for the `WATCH.md` items whose trigger fired.

**A unit of work lands as one change**: code changed, the docs pages named at
intake updated (or their absence justified), the board line deleted. Docs currency
is mechanical, not aspirational. Never leave the board longer than you found it,
minus the line you completed.

Scope grows in place — when exploration reveals adjacent necessary work sharing the
same abstraction, do it inside the task. Only genuinely separable discoveries go
back through intake.

## Working rules

The paradigms are [`docs/principles.md`](docs/principles.md) and intake and review both
check against that page. The ones that bite most often:

- **Comments are for traps only.** The docs hold the why, the code shows the how.
  No narration, no changelogs, **no TODOs** — discovered work goes through intake
  or gets done now. Code never references the docs. `mise run lint` fails on a
  comment block over three lines, and review deletes what the docs already say.
- **Locality over DRY.** Explicit greppable local code over clever wrappers.
  Similar-looking but causally unrelated code stays repeated.
- **No red builds.** Never report done over a failing build, test or lint.
- **Look it up.** Before using a library, a tool or the agent's own features,
  read its current documentation; never answer from memory. The sources are in
  [`docs/dev.md`](docs/dev.md#library-documentation) (and for Antigravity, the
  built-in `agy-customizations` / `antigravity-guide` skills or
  `https://antigravity.google/docs`).
- **Read [`docs/hazards.md`](docs/hazards.md)** before touching the subsystems it
  names. Non-local traps are the expensive kind of mistake here.
- **Tests: few, on the main nominal workflows** and the failure modes that matter,
  at boundaries, one per invariant. A niche feature may have none unless it
  regressed. Mocks are banned by default.
- **Never put a board reference in a commit message or a comment.** `#N` in a
  commit means a **GitHub issue**, and a fix for a user-reported one carries
  `Reported in #N.` — never a closing keyword, which would auto-close on push when
  the issue should close on **deploy**.

## Git

- **Trunk-based.** Work lands on `main`: a short-lived branch is fast-forwarded in
  and deleted. Commit only when asked; pushing is the owner's call.
- **Parallel sessions land on `main` mid-task.** Before writing `BOARD.md` or
  committing, re-read `git log --oneline -3`, `git status --short` and
  `git diff --cached --stat`: an index behind HEAD would revert a sibling's work.
- **Stage explicit paths, never `git add -A` or `commit -a`**, and read every `??`
  line first. Removing an ignore rule while its file was still on disk once pushed
  the beta vault password to this public repo. Check `git show --stat HEAD` before
  pushing.

## Operating the environments

- **Beta** (`deploy@57.129.110.107`) is yours to operate over ssh: restarts, env
  edits, script runs. Restore the deploy-managed state after a window.
- **Production** (`ssh archon.vekn.net`, 46.226.104.123, as `lpanhaleux`) is the
  owner's hand only for ad-hoc commands and system tasks (`setup-prod`,
  `reboot-prod`, `upgrade-prod`, `add-admin-prod`, and read-only probes): hand
  them over as text and await the output — the owner's shell history is the audit
  trail. **Production releases (`mise run deploy-prod`) and documented
  `docs/post-deploy.md` actions** are the exception: you may run them only after
  deploying and verifying the release (and the action, where applicable) on beta
  (`mise run deploy-beta`), and only with the owner's explicit approval beforehand.
- **Secret material never enters context**: no `sops -d` or `sops` edit of
  `deploy/secrets/`, no private keys, no printed tokens. Derive the answer from the
  readable identifiers and hand the command over.
- **Grafana without the MCP servers**: the shell exports `GRAFANA_TOKEN_CODEX`
  (beta, `https://codexofthedamned.grafana.net`) and `GRAFANA_TOKEN_VTESBIASED`
  (production, `https://vtesbiased.grafana.net`) for `curl -H "Authorization:
  Bearer $GRAFANA_TOKEN_…"`. Reference the variable, never its value.
- **Production public API** (`https://api.archon.vekn.net/v1`, read-only, yours to
  query): mint a daemon token from `.env`'s `PUBLIC_API_CLIENT_ID` /
  `PUBLIC_API_CLIENT_SECRET` inside one subshell — `set -a; . ./.env; set +a`, then
  `POST /oauth/token` with `grant_type=client_credentials&scope=api:read` — and use
  it as a Bearer without echoing it. Never `cat` the `.env`.

## Talking to the owner

Built for a professional owner: decisions, not narration. Interrupt only for principle
and paradigm choices (short option sets with a recommendation), irreversible or
outward-facing actions, genuine changes to product scope, and a review deadlock
after two rounds. Everything else proceeds.

- **One decision per message, recommendation first.** Number the questions and
  include every excerpt the owner needs to answer without opening a file.
- **A decision write-up ends its turn.** Text before a tool call is not shown in
  the console, so a write-up followed by `AskUserQuestion` reaches the owner as bare
  chips. Paste the code extracts, walk the failure, give the options, stop; the
  question form comes next turn, if at all.
- **Spikes and evaluations go one step at a time.** Name the smallest next step
  and do only that; a real run against a box, secrets or a design choice stops for
  the owner first.
- **Fan-out edit passes use the `mass-edit` agent**, pinned to Sonnet (Claude Code)
  or `flash` (Antigravity) with no sub-agents, never `general-purpose`/`self` with
  a model override, whose forks run on the session model.
- **The owner holds IC and Rulemonger** and can grant any role in the app. A role
  or credential fix is never routed to "an official".

## Antigravity

Skills are shared via `.agents/skills.json` -> `.claude/skills`, with
Antigravity-native subagents and hooks under `.agents/`:

- **Tool equivalents** for references in `.claude/skills/*`:
  `AskUserQuestion` -> `ask_question`, `Agent` -> `invoke_subagent`,
  `ListAgents` / `SendMessage` -> `manage_subagents` / `send_message`.
- **Subagents** (`.agents/agents/`): `reviewer` (`inherit`, read-only + shell),
  `mass-edit` (`flash`, no subagent tools), and `miner` (`flash`, read-only).
- **Hooks** (`.agents/hooks.json`): `todo-lint` blocks `TODO`/`FIXME`/`XXX`/`HACK`
  in code via `PreToolUse`; `test-diff-flag` flags touched test files via
  `PostToolUse` + `PostInvocation`.
- **Upkeep retrospective**: mine Antigravity transcripts under
  `~/.gemini/antigravity*/brain/*/.system_generated/logs/transcript.jsonl`
  alongside `~/.claude/projects/"$(pwd | tr / -)"/*.jsonl`. The `miner` agent
  understands both formats.
- **Grafana MCP** (`.agents/plugins/archon-grafana/`): enabled for this repo,
  exposing read-only (`--disable-write`) `grafana-vtesbiased` (prod) and
  `grafana-codex` (beta) servers using `$GRAFANA_TOKEN_VTESBIASED` and
  `$GRAFANA_TOKEN_CODEX` from the shell environment (no secrets in repo files).

Effort goes into the harness, not the code: the retrospective turns a repeated correction
into a standing rule.
