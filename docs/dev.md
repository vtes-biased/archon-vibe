# Development

## Prerequisites

[mise](https://mise.jdx.dev) and Docker or OrbStack: `mise install` sets up every
tool `mise.toml` names, at the versions `mise.lock` records; `mise run update` moves
both. CI jobs install their tools with `jdx/mise-action` from the same `mise.lock`,
each only the ones it needs; two builds bring their own toolchain instead, the
engine wheel (`PyO3/maturin-action`'s stable Rust) and the e2e stack
(`backend/Dockerfile`'s `rust:slim` + `python:3.14-slim`, and
`frontend/Dockerfile.test`'s `rust:slim` + `node:24-slim` images). Python comes from `.python-version`, which deploy reads too, and stays
at the default Python of production's Ubuntu LTS, not the newest release (beta's
Debian is not the reference);
deploy installs that version through uv, never the distro's own interpreter. Two places
cannot read the file and repeat the version: `backend/Dockerfile`'s base image and
the `-i` of the wheel build in `.github/workflows/release-artifacts.yml`.

```bash
mise run update    # upgrade the mise tools and every dependency, build the engine
mise run dev       # database + backend + frontend
mise run dev-stop
```

Frontend on `:5173`, backend on `:8000`, PostgreSQL on `:5433`.

## Tasks

Every repo command is a mise task: one-liners in `mise.toml`, scripts under
`mise-tasks/`. `mise tasks` lists them with their descriptions; arguments after
the task name reach the task (`mise run test-backend -k sanctions`).

| Task | Does |
|---|---|
| `dev`, `dev-stop`, `dev-reset` | start, stop, wipe the local stack |
| `dev-api` | the public API on `:8001`, which `dev` does not start |
| `dev-ic-account` | the fixed dev IC account (below) |
| `test` | parallel engine (`fmt`/`clippy`/`test`), Python lint + `gates`, `test-backend`, and frontend type check |
| `test-backend` | skip-if-fresh PyO3 build, pytest against the dev `db`, then `index-drift` ([testing](testing.md)) |
| `test-e2e`, `test-smoke` | the isolated Playwright stack, the production-build smoke test |
| `lint`, `lint-check`, `gates` | auto-fix then gates, check then gates, the gates alone ([below](#lint-gates)) |
| `update`, `deps-check` | upgrade tools and dependencies, report what would move |
| `hooks` | install the pre-commit hook |
| `cards`, `build-geonames` | refresh card data, rebuild the GeoNames tables |
| `jwt-keys`, `vapid-keys` | generate a per-environment keypair ([configuration](#configuration)) |
| `release` | stamp the changelog and push a tag ([release order](#the-release-order)) |
| `deploy-beta`, `deploy-prod`, `setup-prod`, `upgrade-prod`, `reboot-prod`, `add-admin-prod` | pyinfra runs ([deployment](#deployment)) |
| `rehearsal-machine` | the OrbStack machine an OS upgrade is rehearsed on ([deployment](#deployment)) |
| `clean` | remove build artifacts |

## The dev IC account

`mise run dev-ic-account` creates one fixed account in the dev database —
`dev-ic@example.com` / `DevIC!2026`, VEKN ID `9998001`, role IC — so members
management can be exercised signed in. The dev dump carries the owner's own login
and nothing else, so without it there is no second way in. It is idempotent by
no-op: the account already being there ends the run, so roles edited in the UI
survive a re-run, and it refuses rather than adopt a VEKN ID it did not create.

The dev dump also strips members' phones and Discord links, so any count of
contact channels has to come from production.

**A dev login is never an app feature.** No sign-in-as button, no seeded-credentials
banner, no backend endpoint — anything the app can reach in dev, it can reach in
production, so the affordance is a script the repository ships and production never
runs.

The checked-in password is acceptable only because the script refuses every
`DATABASE_URL` but the compose default, and that refusal runs **before** `init_db`,
which would otherwise apply the schema to whatever it was pointed at. The VEKN ID
sits at `9998001` deliberately — outside the e2e cleanup's reach
([testing](testing.md)).

## Lint gates

`mise run lint` auto-fixes formatting, then runs the checks nothing can fix for you;
`mise run lint-check` is the read-only half. `mise run test` ensures the PyO3
extension is fresh once (skipping `maturin develop` when `engine/src`,
`engine/Cargo.toml` and `engine/Cargo.lock` are older than the installed `.so`)
and then runs its four legs in parallel — Rust (`fmt`/`clippy`/`test`), Python
lint + `gates`, `test-backend`, and frontend type check — so `engine/target`
never contends and `model-drift` / `event-run-coverage` see the built engine.
`mise run gates` executes all eleven checks in one Python process
(`scripts/run_gates.py`, which also accepts a subset of gate names for CI);
each gate also keeps its own `mise run <gate>` task:

- `mise run permission-drift` — a role literal used to gate outside the engine's
  capability table.
- `mise run comment-blocks` — a contiguous comment block over three lines, in every
  tracked `.py`, `.rs`, `.ts`, `.svelte`, `.html`, `.css` and `.j2` file
  ([principles](principles.md#code)).
  `#`, `//`, `///`, `/* … */` and `<!-- … -->` all count, so the ceiling is not a
  question of which one the narration is written in. Two things it does not see:
  TypeScript's `/// <reference>`, which is compiler input rather than prose, and
  Python docstrings, which are strings. Nor does it see a block split by a blank
  line. Those are the reviewer's comment pass to delete, not the gate's.
- `mise run dark-variant` — Tailwind's `dark:` variant anywhere under `frontend/`,
  which tracks the OS preference rather than the app's theme
  ([design](design.md#palette)). A `dark:` followed by a space is an object key
  or a type annotation and passes.
- `mise run fold-grammar` — a chevron or a native `<details>` drawn outside
  `FoldableSection`, the app's one disclosure shell ([design](design.md#patterns)).
  A rotating chevron fails outright: it was the second idiom and has no exception.
  Every other file that draws one is listed in the script with its reason, and the
  two kinds differ: a **fold** that cannot be a section is also stated on the
  design page and the two move together, while an **arrow, reorder control or
  guide mockup** is not a fold and is listed in the script alone. The gate also
  fails on a listed file that has stopped drawing one, so the list cannot outlive
  what it excuses.
- `mise run locale-parity` — a message catalog whose keys disagree with the base
  locale's, in either direction ([i18n](i18n.md)). Paraglide resolves a missing
  key by falling back to the base locale, so an untranslated string ships as
  English with nothing failing; a key outliving its base entry is the same drift
  reversed. The locale list comes from the inlang project settings, so a sixth
  locale is covered without touching the gate.
- `mise run public-api-isolation` — the app naming the public API, or the API
  importing the app's machinery ([public-api](public-api.md#isolation)). It runs
  in CI too, unlike the three gates above it.
- `mise run event-run-coverage` — the public API's Member API section and the app's
  `event:run` allowlist disagreeing ([public-api](public-api.md#documentation)).
  It imports both apps, so it runs locally only.
- `mise run migration-pairing` — a stored-value migration with no proof section in
  [post-deploy](post-deploy.md), or a section proving an entry that no longer
  exists ([architecture](architecture.md#stored-value-migrations)). Nothing in
  the tree records that an entry ran, so the section is the only proof it reached
  a database, and the pairing is what makes the entry die in the commit that
  retires it. It parses `migrations.py` with `ast` rather than importing it —
  importing would pull in the engine — and fails when that parse stops matching,
  which is what keeps an empty result from passing everything in silence. It runs
  in CI, on the lint job.
- `mise run model-drift` — `models.py`, `types.ts` and the engine disagreeing on a
  field name or an enum value ([sync](sync.md#adding-a-new-object-type)). Nothing
  generates one from another. It compares names and values, not types: `datetime`
  is `string` over the wire and every optional spelling differs, so types would be
  noise. A shape that genuinely belongs to one side is listed in the script with
  its reason, which is also what keeps a parse that stopped matching from passing
  everything in silence. The engine leg reads `engine/src/model.rs`, where every
  stored field name the engine touches is a const in a module named for its model,
  so `player::STATE` is checked against `Player` alone — a rename is caught even
  when the old name survives on another model. It then parses the engine with
  tree-sitter and fails on a field name written any other way: indexed by literal,
  an object-literal key in either the `"k" =>` or the bare `k:` form, a `has_key`
  or `remove` argument, or an entry in a list a loop then indexes by — the shapes
  that let a key hide, since a macro body is one token tree and `has_key` is a
  call. It reads each `field == "literal"` against the enum the field's type
  names, including `matches!` arms and the allowed-values list `validate_enum`
  takes. Test modules are outside the sweep, so `tests.rs` keeps raw keys. A last
  leg compares `access_levels`' owner-only `User` set with the list
  `auth.svelte.ts` carries forward over its own sync frame
  ([hazards](hazards.md)), failing too when either stops parsing. In CI
  it rides the backend job, not the lint one: `models.py` instantiates `PyEngine`
  at import, so it needs the built engine.

- `mise run help-mockups` — a help-guide "screenshot" that hand-rolls a `Button` or
  `Badge`, or hard-codes a live UI label ([i18n](i18n.md#guide-mockups)). The
  guides draw the console in miniature so the prose can point at it; nothing
  recomputes those drawings when the real screen moves. It bans the class
  signatures a primitive owns, so a control has to go through the component that
  draws it for real, and it bans any literal that matches an `en.json` value,
  because that literal is a copy of a live label. Sample data — a player name, a
  clock face, a VEKN ID — never appears in the catalog, so the label rule does not
  see it; the few that collide are listed in the script with their reason. The
  label rule also covers the creation wizard's guidance panel, which draws no
  console but names the same live controls.
- `mise run function-imports` — an import inside a function body anywhere under
  `backend/`. It hides a reference from module load, so a rename breaks only when
  the function runs, often inside a try/except that swallows it; an import cycle is
  resolved by moving the shared code instead. The only exceptions are libraries
  over 5MB resident and needed under once a week, listed in the script with their
  measurement — today the NDA's PDF generator — and a listed one that stops
  importing in-function fails too. It runs in CI, on the lint job.

In dev only the **database** runs in Docker; backend and frontend run natively. The
compose file is **not** production-hardened — default password, dev/test layout.
Its `test` profile backs `mise run test-e2e` ([testing](testing.md)).

## Deployment

Real deployment is **wheels plus systemd**, both environments deployed with
**pyinfra** from `deploy/`. There is no Docker production path. Production runs **Ubuntu 26.04 LTS** on a 945 MB single-core VPS with a
24 GB disk, which is why the connection pool is small and bulk table loads are
forbidden ([architecture](architecture.md#database-access)).

Production's system is `deploy/setup.py` (`mise run setup-prod`), which calls
[server-setup](https://github.com/lionel-panhaleux/server-setup)'s library with
the box's own parameters: PostgreSQL 17 from PGDG, the journal capped at 256 MB
and **one month**, the privacy policy's promise that server logs are kept only
briefly, and **no fail2ban** — it holds ~70 MB, and sshd refuses passwords
anyway. Every uv call runs `--no-cache`,
so a deploy leaves no build cache behind. PostgreSQL is sized to the pools that actually connect — 20 slots against
the app's 8 and the public API's 2, leaving the superuser reserve of 3 and
headroom for pg_dump and ad-hoc psql — not to a client count the box never sees.

**Production commits with `synchronous_commit=off`**, because the provider's volume
has spells of 50–280 ms per operation ([hazards](hazards.md#deploy)) and a request
should not wait one out on a WAL flush. It costs at most the last ~600 ms of commits
(three times `wal_writer_delay`) on a server or operating-system crash, never
consistency, and that is an accepted trade: the owner's call, not an oversight.
Beta's box belongs to server-setup and keeps the default.

**Production reads ahead 1 MB on `xvda`**, against the kernel's 128 KB, for the same
disk: every operation it can skip is one that cannot land in a slow spell, and the
snapshot pass is the reader meant to gain. It gains little: the provider's volume
caps a request at 128 KB (`max_sectors_kb`, not ours to change), so a 1 MB
read-ahead is split back into 128 KB reads ([sync](sync.md#snapshots)). `setup.py`
installs it as a udev rule, so `add` carries it across a reboot and `change` applies
it on the run that writes the rule. Beta stays at 128 KB.

**The backend's resident size is its jobs' peak, not its idle footprint.** glibc
keeps freed heap, so whatever a job materializes would stay resident until the
daily `RuntimeMaxSec` restart. Two defences: a scheduler listener calls
`malloc_trim(0)` after every job — the 15-minute snapshot check makes that at most
a quarter-hour's lag for a peak outside the scheduler, such as a deck import — and
every scheduled job streams or holds a narrow projection: a `vekn_id → uid` map
rather than 19k decoded users, the archive decoded into only the fields the TWDA
sync reads, rating tournaments by cursor and users in batches. Nothing large stays
cached between passes either: the TWDA sync builds the ~45 MB city index only on
a run that has a city to fill (a create or a location edit reads the city list
once to name the city from its id),
krcg's ~75 MB card DB is dropped once the Amaranth id map is read off it, and
fpdf is imported on the first NDA render (idle, 34 MB). Measured on beta at
production corpus size (36.7k objects): imports 103 MB, the rating recompute
+44 MB, the TWDA fetch +22 MB. `MALLOC_ARENA_MAX=2` changes nothing — measured
under concurrent load, the event loop allocates from one thread.

**Production's memory, settled** (v1.2.3, a full member and tournament sync run):
the backend holds ~200 MB with ~6 MB swapped, where the job peaks used to leave
~300 MB resident and ~120 MB swapped. Beside it PostgreSQL holds ~350 MB — the
96 MB of `shared_buffers` plus file cache the kernel reclaims — nginx ~60 MB, the
bot ~35 MB and Fluent Bit ~25 MB, leaving ~420 MB available and ~75 MB of swap in
use. The memory-stall alert is what watches for a regression.

Because the backend ships as an installed wheel, **bundled data files must load
through `importlib.resources`**, never `Path(__file__)`
([principles](principles.md#dependencies-and-data)).

**Beta runs on frankfurt, a server-setup box**: that repo's inventory owns
its system (packages, postgres cluster, backups, Alloy, nginx's default
server). Production stays out of that inventory — it is commissioned work for
BCP, with its own keys, backup bucket and healthchecks. `deploy/` imports
`server_setup` (the `deploy` dependency group, pinned to a tag). `mise run
deploy-beta` and `mise run deploy-prod` show every change, then ask; `--dry` only shows, `RELEASE_TAG`
pins a release and `BUILD_DIR` deploys a local build (a `frontend-dist/`
directory there is packed in place of the release tarball). `deploy/deploy.py`
derives every path, unit and database from the environment's `name` in
`deploy/group_data/`, which holds what differs between environments. A service
restarts only when its wheel, requirements, env file or units changed — the public
API runs from the backend's venv, so it restarts with the backend's; the venv
install and the frontend swap compare a marker on the box with the hash of what
is deployed, so re-running a deploy that failed halfway finishes it. A venv is
`uv pip sync`ed to its requirements, never merely installed over, so a dependency
the lock drops leaves the box. The backend,
public-API and bot env files single-quote every value, so they load cleanly in bash
(`set -a; . <file>`) as well as in systemd; the deploy refuses a value holding a
single quote, which neither can escape inside one. Every release
wheel carries the release tag as its version — hatch-vcs for the backend and the bot,
CI stamping `engine/Cargo.toml` for the engine. The wheels and the frontend
tarball are replaced in place through `put_binary`, which keeps them out of
`--diff`; rolling back is redeploying an earlier `RELEASE_TAG`. A
certificate renews through `/var/www/certbot`. The backend's ops scripts are
copied from the working tree, not from the release being deployed. The app,
public API and bot connect to the database by peer auth over the socket, as
the OS user that owns it: the role has no password.

The vhosts send `Strict-Transport-Security: max-age=31536000` (this host only,
no `includeSubDomains`), a year-long promise every browser keeps, and pass the
client address as `X-Forwarded-For`.

Each environment's secrets are `deploy/secrets/<env>.sops.yaml` and the files
under `deploy/secrets/<env>/`, encrypted with sops to the SSH keys
`deploy/.sops.yaml` names; identifiers stay readable beside the secret they pair
with. Edit with `sops secrets/prod.sops.yaml` from `deploy/`; a key other than
`~/.ssh/id_ed25519` goes in `SOPS_AGE_SSH_PRIVATE_KEY_FILE`. Beta's are the
owner's and the fleet's `deploy` key; production's add `id_archon` and each BCP
developer. A new recipient is added to `.sops.yaml` by someone who already
decrypts, who then runs `sops updatekeys` on every production file.

**Production's logs are in the VEKN Grafana Cloud stack** (vtesbiased), shipped
from the journal by Fluent Bit rather than Alloy: ~23 MB with logs and metrics
against Alloy's ~73 MB, under a 40 MB systemd cap. It sends logs with
the labels beta's Alloy sends to the personal stack (`unit`, `tag`, `level`,
`host`), so a query carries over: `{host="archon.vekn.net", unit="archon-backend.service"}`
in Explore on the Loki datasource. A first start ships no backlog, and a cursor in
`/var/lib/fluent-bit` keeps a restart from sending anything twice. That cursor is
written with `db.sync off`, since the default fsyncs it on every flush
([hazards](hazards.md#deploy)). A failed push is retried 15 times, 10 s to 60 s
apart with jitter — at least 2½ minutes, about 8 on average — so a Grafana Cloud
hiccup delays a batch rather than dropping it. Retries hold the journal input at
its 5 MB buffer, which pauses reading with the cursor in place; metric chunks are
a few kB a minute, well under the cap. A filesystem buffer would survive longer
outages but fsyncs on a timer, which this disk cannot afford. A Fluent Bit crash
loses nothing, but a power loss can corrupt `journal.db` and stop log shipping;
deleting it recovers, skipping the outage's lines. On the box, `journalctl -t
archon` still reads the same lines.

**Production reports its health to the same stack as metrics**, through the same
Fluent Bit and the same token, which carries metrics write. Everything is scraped
every 60 s and labelled like beta's Alloy (`job="integrations/node_exporter"`,
`cluster="archon"`, `instance="archon.vekn.net"`), so Grafana's stock Linux node
dashboards render the host: CPU, memory, swap, disk, network and load under
node_exporter's names; the systemd state, restarts and start time of the archon
units, nginx, PostgreSQL and Fluent Bit; and Fluent Bit's own record and error
counters, where a failing log shipment shows. A `fluent-bit-units` loop writes a
textfile every 15 s with the host's CPU, memory and I/O pressure and, per unit, its
cgroup memory, swap, CPU and memory stall as `archon_unit_*{unit=…}` — per unit
rather than per process, since the backend and the public API are both `uvicorn`
and every PostgreSQL connection is a new pid. Beside them go each unit's disk I/O:
`archon_unit_io_read_bytes_total`, `archon_unit_io_written_bytes_total`,
`archon_unit_io_reads_total`, `archon_unit_io_writes_total` and
`archon_unit_io_stalled_seconds_total` (full stall). They need the
cgroup `io` controller, which `setup.py` turns on with `DefaultIOAccounting=yes`
and a `daemon-reexec` — a plain reload reads the setting but leaves running units
without it. Page-cache writeback is charged to the unit that dirtied the page, so
PostgreSQL's checkpoints land on PostgreSQL. The nightly `postgres-backup.service`
is tracked while it runs, but Fluent Bit scrapes every 60 s: a run under two
minutes leaves at most one point and no rate. The loop is capped at 10 MB.

**PostgreSQL logs to the journal through syslog** (`log_destination`, set by
server-setup's conf.d: Debian's cluster wrapper otherwise sends it to a file under
`/var/log/postgresql` Fluent Bit never reads), so its lines reach Loki as
`unit="postgresql@17-main.service"`. `syslog_split_messages` is off: journald
takes long lines, and a slow statement over ~900 bytes would otherwise arrive as
several. The same conf.d logs statements over a
second, lock waits, autovacuum runs over a second, checkpoints, DDL and temp files
over 10 MB, with the prefix `[%p] %q%a %u@%d `, which names the
connection's application — `archon-backend` or `archon-public-api`, set on each
pool and suffixed with `/<request id>` while a request holds the connection, and
`pg_dump` for the backup, on prod and beta alike. Syslog shifts PostgreSQL's severities down one step, so its `ERROR` lines
carry `level="warning"` and a plain `LOG` line `info`. Its internal statistics
are not reported: Fluent Bit cannot query it.

**Every request carries nginx's `$request_id`** — 32 hex characters, last on
nginx's access line, passed upstream as `X-Request-ID`. The backend and the public
API prefix every log line a request produces with `[<id>]` (minting one when the
header is missing or malformed, as in dev), and the pool tags the connection with
it on checkout, so one Loki query for the ID returns the nginx line, the app's
lines and any slow statement or error PostgreSQL logged for it. **Credentials in a
URL are masked to `***`**: the `token`, `code` and `state` query values, in nginx's
request and referer (the `<env>_masked` log format, `conf.d`) and in every backend
log line. nginx's error log has no format and quotes the raw request and upstream
URL, so on production Fluent Bit's `journal.lua` masks the same values before
shipping, and beta's Alloy, server-setup's, runs the same rule; the journal on
the box keeps them.

**`deploy/grafana.py prod` owns production's Grafana side**, applied with a
service-account token (Editor) as `GRAFANA_TOKEN`, and `DISCORD_WEBHOOK` only to
change the contact point. It lays out, in the stack's Archon folder, the **Archon
production** dashboard — health at a glance, CPU, memory, network and disk with
throughput, operations and stall per unit, units (Fluent Bit left out of every
panel: only the alerts watch it), and the logs filtered by unit, level and free
text, where a user's uid finds their SSE connections and any error naming them —
beside Node Exporter Full, and the
alert rules sent to the `archon-discord` contact point: a unit failed or inactive
for 3 minutes, more than 3 restarts in 30 minutes, under 10 % of memory available
for 10 minutes, memory fully stalled over 10 % of the time, a log or metric batch
dropped after its last retry, and the host silent for 10 minutes. Fluent Bit pushes
its failure counter only when it moves, a single sample `increase()` never sees, so
that rule reads a lone sample's value or the spread of several. A rule whose query
fails keeps its last state: Grafana Cloud's own evaluation errors notify nobody,
and a host truly gone trips the silent-host rule. Each rule names its receiver, so the
stack's shared notification policy is never touched, and provisioned rules are
read-only in the UI — a change goes through the script.

**`deploy/grafana.py beta` lays the same dashboard on beta**, as **Archon beta** in
the personal stack's Archon Beta folder, with `GRAFANA_TOKEN=$GRAFANA_TOKEN_CODEX`;
`prod` is the other argument. Beta's box is `frankfurt` in the shared server-setup
fleet, whose Alloy ships the systemd collector and, from a textfile loop, the
per-unit cgroup usage as `systemd_unit_*` — the names server-setup owns, where
production's loop writes `archon_unit_*`. The alerts and Node Exporter Full are
left out there. Its panels and logs are scoped to the `new-archon-*` units, nginx
and PostgreSQL, the box's other tenants left out.

**Production access is per developer.** Each has their own sudo account
(`mise run add-admin-prod <name> <pubkey> <an existing admin>`) and a
`Host archon.vekn.net` block with their `User` and `IdentityFile` in
`~/.ssh/config`, which pyinfra reads — the inventory names no user. The owner's
is `lpanhaleux`, beside the `deploy` account; `ubuntu`, the image's, takes no key
of ours. Kernel reboots are never
automatic: tournaments run in every timezone, so `setup-prod` warns when one is
pending and a person picks the moment to run `mise run reboot-prod`.

**A release upgrade is `CONFIRM=1 mise run upgrade-prod`**, after a VPS snapshot,
`setup-prod` and `reboot-prod`, and from a connection that will not drop:
`do-release-upgrade` refuses to start while a reboot is pending, which the play's
own `dist-upgrade` leaves whenever it installs a kernel, and it runs inside the
play's ssh session, where a drop kills it halfway. The upgrader disables the
codename-keyed repos (PGDG, Fluent Bit), and its own reboot checks no unit, so it
is followed by `setup-prod` (which re-points them), `deploy-prod` (the vhosts for
the new nginx), `FORCE=1 mise run reboot-prod`, and a second `setup-prod` that
must show nothing to change. The box comes back with **new ssh host keys**: check
the fingerprint on the provider console before replacing its line in
`deploy/known_hosts`.

**An OS upgrade is rehearsed on an OrbStack machine**, since beta runs Debian and
belongs to server-setup. `mise run rehearsal-machine [codename]` builds
`archon-rehearsal` from production's own `setup.py` and `deploy.py`, through the
`rehearsal` stage in `deploy/`: throwaway secrets, so its backups, health checks,
Fluent Bit, mail, push and bot all fail authentication instead of reaching anything
real, and a beta dump for data. Then the release upgrade, from `deploy/`:
`CONFIRM=1 uv run --frozen --group deploy pyinfra inventory.py upgrade.py --limit rehearsal -y`,
then the same steps as on production, and the smoke test. It covers
apt, the PostgreSQL cluster, nginx and the units, not the kernel. What the
container itself breaks is not a finding: the PostgreSQL generator (the script
enables the cluster's unit), `systemd-timesyncd`, `systemd-resolved` (so the
network wait fails), the bot without a token, and pyinfra's reconnect after a
reboot.

Three services and three vhosts per environment: the app, the Discord bot, and the
**public read API**, which installs nothing of its own — it runs a second uvicorn
off the backend's wheel and venv, is `PartOf` the backend unit so a wheel restart
reaches it, and owns the only vhost carrying rate limits
([public-api](public-api.md#deployment)).

**Backend restarts are gapless.** The app and the public API take their port from
a systemd socket unit of the same name (`<unit>-backend.socket`,
`<unit>-public-api.socket`) and uvicorn serves the inherited fd (`--fd 3`), so
across a deploy, a reboot or the daily `RuntimeMaxSec` restart the kernel queues
connections instead of refusing them: a request landing in a restart waits the
drain and startup — a few seconds, 3 s more on an automatic restart — rather than
being refused ([hazards](hazards.md#deploy) keeps the one reset left). Both services order themselves after the running PostgreSQL cluster unit
(`postgresql@<version>-main.service`), which the deploy reads off the box and refuses to
guess when there is not exactly one; `postgresql.service` is a `/bin/true`
placeholder that orders nothing. A deploy that finds a socket inactive, or its unit
changed, rebinds it — stop the service, restart the socket, start the service —
since a running socket keeps the fd it bound; that restart is the one step that
refuses connections, and only then.

Nothing auto-deploys, and there is no public version endpoint — never sniff the app
for a version.

The `new.` hostnames the parallel run used — `new.archon.vekn.net` and
`new.archon.krcg.org` — still resolve, with no vhost and no certificate behind
them. That is deliberate: the A records are kept as the affordance for standing a
future major version beside the live one, so a resolving name with nothing serving
it is the expected state, not a leftover to clean up.

### Environment identity

One release artifact is deployed to both hosts, so nothing about the environment
can be baked at build time. It is resolved at **runtime from the hostname** —
`archon.krcg.org` is beta, `archon.vekn.net` production — in the three runtimes
that each need it independently, because none can read another's answer: the
`app.html` head script (which resolves before first paint, since the manifest is
read at install time, and publishes the answer as `documentElement.dataset.env`
for the app to read), `src/service-worker/index.ts` off its own `location.hostname`, and
`og.py` off the host the crawler reached. Anywhere else, read `dataset.env`
rather than re-deriving. The feedback route is the exception: it reads the
backend's `ENVIRONMENT`, which the deploy sets per host, to mark a beta issue with
an `Environment: beta` line and the `beta` label. What each surface then shows is
[design](design.md#beta-identity).

Beta's identity assets ship in the same artifact under `-beta` names —
`manifest-beta.webmanifest`, `favicon-beta.svg`, `icon-{192,512}-beta.png`,
`apple-touch-icon-beta.png` — and production never requests them. The icons are
generated from `favicon-beta.svg` onto the `#2A2520` ground; they are committed
assets, not a build step.

The paths browsers and crawlers request without being told are real files in
`frontend/static/`, so nginx serves them instead of logging an `open() failed`
404 or answering the SPA fallback: `favicon.ico` (16/32/48 from `favicon.svg`),
`apple-touch-icon-precomposed.png` (a copy of `apple-touch-icon.png`),
`robots.txt` (everything allowed), `llms.txt` (LLM discovery index pointing to
the API reference, official V:TES rules and companion KRCG ecosystem) and
`.well-known/assetlinks.json` (`[]`, no Android app claims the domain). They name
production on both hosts, and `llms.txt` and `robots.txt` are also bundled into
the backend wheel so the public API host serves the same files
([public-api](public-api.md#auth)).

Social crawlers reach an og stub through the nginx UA-split, which covers the bare
`/`, the tournament, short-link, league and help paths — and only those; every
other route previews from `app.html`'s static tags, which name production on both
hosts. `/` proxies to the backend's `/og/site` rather than preserving the URI,
because the backend's own `/` is the health check.

### Backups

server-setup's `postgres_backups`, to the `archon-db-backups` bucket on
production. Beta's database is excluded from its box's cluster backup: beta is
reseeded at will. Daily a systemd timer dumps every
non-template database in the cluster except `postgres` itself (`pg_dump -F c`,
one file per DB) plus the cluster globals — login roles and password hashes,
without which a full-cluster restore has no roles to connect as — into
`/var/backups/postgres`, kept locally for 7 days. Each dump is also pushed
off-box with restic to S3, one repository per database plus one for globals;
remote retention is 7 daily, 4 weekly and 12 monthly snapshots, applied with
`restic forget --group-by host` — the default `host,paths` grouping would put
each timestamp-named dump in a group of its own and keep everything forever.
Weekly a second timer proves the per-database backups
restorable: `restic check` decodes a 10% sample of each database's repo, then
the latest snapshot is restored round-trip into a throwaway database that must
come back with user tables — the globals repo gets no such check. Both timers
carry a healthchecks.io dead-man's switch that alerts by *absence* of the
success ping. A restic repository belongs to its database: one that is dropped
or excluded leaves a repo nothing prunes, which the backup run surfaces as a
journald warning for manual deletion.

### The release order

Every release starts with `mise run update` and `mise run test` so nothing ships
on stale dependencies (`mise run release` gates on `mise run deps-check`, with
`ALLOW_STALE_DEPS=1` for emergencies).

The changeset is written **before** the tag, not after the deploy. `/changeset`
appends a `## Unreleased` block to `CHANGELOG.md`; `mise run release` rewrites that
heading to the tag it is cutting plus today's date, commits it, pushes the branch
and only then tags. The tag therefore contains its own entry, so the frontend
bundle CI builds from it carries the notes for the version it *is* — that is the
whole point, and stamping afterwards would put every entry one release behind the
build that shows it ([architecture](architecture.md#whats-new)). A missing
`## Unreleased` section only nudges: a release with nothing user-facing is
legitimate.

Once CI has published the release artifacts, deploy to beta first
(`mise run deploy-beta`) and verify everything works there before deploying to
production (`mise run deploy-prod`).

`/post-deploy` runs after the deploy. It first works
[post-deploy](post-deploy.md) — the actions the deployed commits have just made
safe, a one-time script run being the usual shape — and then closes the feedback
issues the same deploy made live. Only the issue half holds no state: an open
issue, the commit whose `Reported in #N.` names it and `git tag --contains` are
enough to say whether a fix is live, while a script run leaves nothing behind to
derive from and so has to be written down when it is written.

Production nginx proxies only an allowlist of top-level path prefixes to the backend
([access](access.md#deployment-gate)), and its templates own the Open Graph
crawler UA list ([architecture](architecture.md#reports-and-social-sharing)).

## Configuration

Copy `.env.example` to `.env`. **Local dev works with no `.env` at all** — every
variable has a sensible default. Production requires explicit configuration.

**Core** — `DATABASE_URL`; `JWT_PRIVATE_KEY` and `JWT_PUBLIC_KEYS` (`mise run
jwt-keys`, one pair per environment, both deploy secrets —
[access](access.md#authentication)); `ENVIRONMENT`, which anything but
`development` makes those two mandatory, and whose `beta` marks feedback issues;
`FRONTEND_URL`, the public frontend origin used for OAuth redirects, calendar links
and error pages; `API_BASE_URL`, the backend's view of its *own* public address for
URLs it generates; `VITE_API_URL`, the frontend's view of where to reach the
backend, baked at build time and safely empty behind a same-domain reverse proxy;
and `SNAPSHOT_DIR`, which **must be a persistent path in production** — the `/tmp`
default is cleared on reboot.

**Auth** — WebAuthn needs `WEBAUTHN_RP_ID`, `WEBAUTHN_RP_NAME` and
`WEBAUTHN_ORIGIN`, which must exactly match what the browser sees. Discord OAuth
needs `DISCORD_CLIENTID`, `DISCORD_SECRET` and `DISCORD_REDIRECT_URI`, plus
`DISCORD_BOT_TOKEN` from the **same application** for Linked Roles
([discord](discord.md)). GitHub OAuth profile linking needs
`GITHUB_OAUTH_CLIENT_ID`, `GITHUB_OAUTH_SECRET` and
`GITHUB_OAUTH_REDIRECT_URI`. Magic links need the `MAIL_*` SMTP set.

**External syncs** — `JUDGE_SYNC_ENABLED` ([vekn](vekn.md#feature-flags)).

**Community link checks** — `LINK_CHECKS_ENABLED`, on unless `false`
([architecture](architecture.md#community-links)).

**In-app feedback** — `FEEDBACK_GITHUB_CLIENT_ID`, `FEEDBACK_GITHUB_PRIVATE_KEY`
and `FEEDBACK_GITHUB_INSTALLATION_ID` (a dedicated GitHub App with `Issues:write`
on `vtes-biased/archon-vibe`; any unset returns 503).

**Web Push** — `VAPID_PRIVATE_KEY`, `VAPID_PUBLIC_KEY`, `VAPID_SUBJECT`; generate
with `mise run vapid-keys`. The private key is a deploy secret. The
public key is served at runtime, never baked into the build
([architecture](architecture.md#web-push)).

**TWDA auto-PR** — `TWDA_GITHUB_CLIENT_ID`, `TWDA_GITHUB_PRIVATE_KEY` (a file path or
inline PEM), `TWDA_GITHUB_INSTALLATION_ID`, `TWDA_GITHUB_FORK_INSTALLATION_ID`,
`TWDA_GITHUB_FORK_OWNER`. **One App, installed twice**, because GitHub App
permissions are repository-wide and the archive will not grant write: the
**fork installation** (`vtes-biased/TWD`) is asked for Contents read-and-write and
holds every write — the fork sync, the branch, the deck commit — while the
**archive installation** (`GiottoVerducci/TWD`) is asked for Pull requests
read-and-write and nothing else. The App *declares* both permissions because the
fork needs Contents, but an installation holds only what its owner approved: the
archive's approved Pull requests alone, which is exactly why the old
both-at-once token request was refused. The per-request `permissions` narrowing is
what keeps us from ever asking it for more. No webhook on either. The private key and client
id are shared; only the two installation ids differ, and both are sops secrets.
**The fork must stay public** — the archive's token has no access to it and can
only reference a public head. **The PR request must decline maintainer
modification** (`maintainer_can_modify: false`): GitHub turns it on by default for
a cross-repository pull request, and the archive's installation cannot grant edit
rights on a fork it cannot see, so the default is refused with a 422. With any of
the five unset the feature is silently skipped.

Secrets and PII never enter the repository — the repo is public and CI publishes
wheels as release assets ([principles](principles.md#dependencies-and-data)).

## Library documentation

Fetch current docs through the Context7 MCP server rather than answering from
memory. Chosen for the best combination of snippet count and benchmark score:

| Library | Context7 ID |
|---|---|
| Svelte 5 | `/websites/svelte_dev` |
| Vite | `/vitejs/vite` |
| TypeScript | `/websites/typescriptlang` |
| Tailwind CSS v4 | `/websites/tailwindcss` |
| Playwright | `/websites/devdocs_io_playwright` |
| Litestar | `/websites/litestar_dev` |
| msgspec | `/jcrist/msgspec` |
| psycopg 3 | `/websites/psycopg_psycopg3` |
| pytest | `/pytest-dev/pytest` |
| PyO3 | `/pyo3/pyo3` |
| wasm-bindgen | `/rustwasm/wasm-bindgen` |
| MDN (IndexedDB, Service Workers, Web APIs) | `/mdn/content` |

Claude Code's own features — skills, agents, hooks, settings — are documented at
`https://code.claude.com/docs`.

## Repository layout

```
engine/     Rust core — the single source of business logic
backend/    Litestar service
frontend/   Svelte PWA
bot/        Discord tournament bot (separate process)
deploy/     pyinfra deploy (beta and production)
reference/  official VEKN and VTES documents (external, not ours to edit)
scripts/    build and data tooling
docs/       the docs
board/      elaborated context for in-flight board lines
```

`BOARD.md` holds the work owed now. `WATCH.md` beside it holds the work that waits:
dated checks, recurring checks and externally gated asks, each with its trigger,
how to check it and what each outcome does. `/watch-check` reads it, and a fired
item goes through `/intake`.

`README.md` is the public front door and `CHANGELOG.md` the human record of what
shipped; both stay at the repository root. `CHANGELOG.md` is also shipped content —
the frontend bundles it and the app renders it
([architecture](architecture.md#whats-new)).
