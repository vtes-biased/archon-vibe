# Public API

A read-only HTTP API over Archon's organizational data, for third parties. It is
a **separate Litestar app in the same wheel**
(`backend/src/public_api/`, `uvicorn backend.src.public_api.main:app`), running as
its own process on its own subdomain, serving the `api` projection
([sync](sync.md#access-levels)) and nothing else.

It publishes **VEKN IDs, never names** — the projection carries no member name,
contact or avatar, and a player without a VEKN ID has no row at all. **A city
only for officials**: an IC, NC, Prince, Rulemonger, Judge or Sheriff, so an
organizer can find the judges and organizers near an event. That is a property
of the column, not a filter this app applies
([principles](principles.md#product)). Card data stays krcg's.

**Sanctions are absent from the column, with one exception outside it**: the
member lookup answers an app token a member's suspensions and probations in
force, so a site signing members in through the VEKN forum's login bridge can
suspend a banned member everywhere without waiting for that member's next login.
Only the level and end date go out — no reason, no issuer, no other level — read
from `"full"` and spliced onto the member's `"api"` row in SQL; the sanction's own
`api` column stays NULL, so no stream or export ever carries one.

## Endpoints

Every route is `GET` under `/v1`. **A single object comes back as JSON; a
collection streams JSON Lines** (`application/x-ndjson`) — there is no other
shape, so no route needs a judgment call about which it is. Every body is the
stored `api` column verbatim: rows are never deserialized, so a projection change
reaches consumers with no code change here.

| Route | Returns |
|---|---|
| `/v1/tournaments` | stream; filters `country`, `start_after`, `start_before` |
| `/v1/tournaments/{code_or_uid}` | one tournament, by short event code (case-insensitive) or uid |
| `/v1/leagues` | stream |
| `/v1/leagues/{uid}` | one league |
| `/v1/users/{uid_or_vekn_id}` | one member, by either identifier; to an app token, plus `sanctions` |
| `/v1/decks` | stream of published decks; `tournament` |
| `/v1/users` | stream of members, each carrying all four ratings; `country`, `category`, `tournament` |
| `/v1/community-links` | stream, one line per link |
| `/v1/export` | the whole corpus as the generated `api.jsonl.gz` snapshot, rebuilt within 15 minutes of any change |

Two extensions wait until someone asks. League standings need engine compute, or a
promo-stock-style reprojection of the league on tournament save. A static mirror of
the export on `static.krcg.org` would give the krcg ecosystem an entry point.

## The stream

```
{"type":"header","generated_at":"2026-08-22T15:04:05.123456"}
{"type":"tournament","data":{ … }}
{"type":"eof","count":1}
```

**This is the app's own wire format**, not a second one: the line kinds are
`/snapshot`'s — `header`, one per object type, `eof` — and `/v1/export` *is* that
file, at the api level. Two differences, both deliberate. `/snapshot`'s header
carries the snapshot format `version` a PWA client refuses a file on; here the
`/v1` prefix is the version, so a live header carries only `generated_at`. And an
[SSE](sync.md#the-sse-endpoint) frame carries a per-frame `ts` because a live
connection advances a cursor on every event, and a stream here has no cursor to
advance at all.

**No pagination** ([principles](principles.md#architecture)): a consumer reads as far as
it wants and closes the connection. That is the whole answer to "give me the ten
most recent" — every stream is ordered, so read ten lines and hang up. Handlers
batch
internally on a keyset and release the pooled connection between batches, so a
slow reader never pins one of two; that keyset never reaches the client. Each
batch query is `asyncio.shield`ed, because a reader hanging up mid-stream — the
documented way to take a top-N — otherwise cancels a query in flight and the pool
discards a connection it cannot roll back.

**A batch is 250 rows, sized by weight rather than count.** A tournament row
averages ~7 KB, so the batch is what a concurrent reader costs in memory while it
is suspended at a `yield` — under 2 MB each, against a box sized for the app
([dev](dev.md#deployment)). A slow or throttled reader is therefore cheap: it
holds one batch and no connection.

`generated_at` on the **header** is when the read started, and the **`eof`**
trailer is load-bearing: a chunked response that dies mid-flight is
indistinguishable from a short one until the trailer is missing, and the consumer
has written rows by then.

**A member is addressable by uid as well as by VEKN id**, and that is
load-bearing rather than a convenience. A tournament's `players`, `standings` and
`winner` carry `user_uid`, so without the uid lookup a consumer that wants to
attribute a single result has to stream all eighteen thousand members and build
its own map. The lookup is what makes the bulk read unnecessary, which is the
only thing that actually discourages it.

`/v1/users` therefore serves the whole membership, and its filters exist so that
the targeted read is always the easy one. `category` narrows to the members
carrying a rating in it; `tournament` narrows to the roster of one event, so a
result set is one call rather than one per player.

**Every filter is served by an index, so the API can never crowd out the app**
that shares its database: a filter that walked the type dropping rows would let a
third party choose that load for us, and a sparse one reads the whole type to fill
a batch. `country` rides `(country, uid)` indexes and each rating `category` a
partial index on `uid`, filter and stream order at once; the `start` bounds an
index on the start text. The planner reads no statistics off a partial index's
expression, so `objects_api_filter_stats` measures them — without it a bound
matching a handful of events is priced as a third of the corpus and walks it all.
There is no `format` or `state` filter: each splits the corpus into a few large
classes no index reads cheaper than the stream itself. An unknown query parameter
is ignored, not refused, so a filter the API does not have returns the whole
stream.
`tournament` runs the cheap direction of the relation: one primary-key read of
the event, then a primary-key read per player it names, about ninety buffers for
a thirteen-player event. The expensive direction, every event a given member
played, would need an index over each tournament's player array, and nothing
asks for it.

**Streams order by `uid` descending, not by `modified_at`**, and the two reasons
compound. A uid is a uuid7, so descending is newest-created first, which is the
order that makes reading the first N lines worth anything. And a uid never
changes, so **a row cannot move while a consumer is reading it**: it is emitted
exactly once, in a position fixed before the read began. Ordering on
`modified_at` gave neither — a row written mid-read jumped the cursor and was
duplicated or skipped depending on the direction.

Creation order is not event order, and the doc says so: a decade-old tournament
imported last week sorts as new. `start_after`/`start_before` are how you select
by when the event happened.

**Only live, visible objects are ever served** — nothing soft-deleted, nothing
unpublished — and there is deliberately **no modified-date filter**. A `since`
parameter advertises incremental diffing, and diffing needs the deletions this
API does not serve, so a consumer would build a copy that silently accumulates
rows that no longer exist. Refusing the filter refuses the trap; ordering on an
immutable key removes the last thing that made the filter look plausible.

This API is not for keeping a copy of the data in step. Third parties are expected
to build something different on top of it, not to reproduce the app: **stream it
all, and stream it all again to refresh** — that is the entire freshness model, and
`/v1/export` makes the whole corpus one gzipped pass. Filters that narrow by a
stable attribute (a tournament's country or dates, a deck's tournament) are fine;
they answer a question rather than resume a sync.

**A stream is still not a snapshot**, but the immutable sort key bounds what can
go wrong: no row is ever duplicated. A row written between two batches is served
in whichever version the batch that reaches it finds, and a row *created* mid-read
sorts above the cursor and is simply not in this read. Holding one transaction
open for the length of a client read is the actual hazard on a two-connection
pool: do not "fix" this with a held transaction.

`start_after`/`start_before` compare ISO-8601 text carrying no offset, so each
tournament is bounded in its own local time and a bare date bounds at midnight.

A league's `start` and `finish` are calendar dates, `YYYY-MM-DD`, the finish day
inclusive — never a datetime, unlike a tournament's. Its optional `best_n`
(positive integer, or `null` when all events count) is published verbatim on the
`League` payload so external standings calculators can apply the same top-N cap.

`/v1/export` is the pre-generated snapshot file rather than a live stream, so a
full read costs one pass and arrives gzipped — the same file the app's own
`/snapshot` serves at its levels.

Three places the response is not the column verbatim, all deliberate:
**`community-links` resolves each link's `placement`** (`community`, `content`,
`personal`) to the type's default when absent — each link carries `countries`
(empty = worldwide/online for a community link) and `pinned_countries` rather
than a single `country` or `note`, an in-place `/v1` change since the API has no
minor version — and **withholds a link a moderator hid or that has stopped
answering** — the app's own clients filter those client-side and a third party
has no way to know it should — the member lookup **splices `sanctions` onto the
row** for an app token, and lookups and filters **match on the indexed `"full"`
expressions** (event code, VEKN id, a deck's tournament, country, start, rating
category) with `type` written as a literal, because that is where the partial
indexes are. Only `"api"` is ever returned, save that splice.

## Auth

**Bearer token required; there is no anonymous read.** Two token types are
accepted and answered identically, save a member's `sanctions`, which only the
daemon token reads. A third party's **daemon token** — the
`client_credentials` grant's `oauth_client` JWT
([access](access.md#the-daemon-grant)) — is the intended one: it carries a
`client_id` and `api:read`, has no row anywhere, and is checked against the
client's `active` flag and its still holding `api:read`, which are the whole of
its revocation. A **user's
`oauth_access` token** is accepted beside it at any scope, checked against its
`oauth_tokens` row so a revoked token dies here too; it grants nothing extra, and
exists so a user-facing client need not mint a second identity.

Both checks run on this app's own SQL, since the isolation lint forbids the
`db_oauth` import — so `oauth_tokens` *and* `oauth_clients` now have their storage
shape asserted in two places
([hazards](hazards.md#two-implementations-of-one-gate)).

**This process verifies and cannot mint.** It holds the public half of the app's
EdDSA signing key and no private key at all, and it accepts only tokens whose
`aud` names it — `archon-api` ([access](access.md#authentication)). A first-party
session token is refused here on its audience before its type is ever read, and
nothing reachable on this host can forge one. `/oauth/token` is the app's
endpoint, merely proxied through this vhost.

**A daemon only ever types one hostname.** `/oauth/token` and
`/oauth/revoke` are the app's endpoints, not the API's, but the API's vhost
proxies them ([deployment](#deployment)) so minting, revoking and reading share
one authority. The minting flow itself is a member account plus the DEV role an
IC grants, then a self-registered client: the reference page states that rather
than telling a reader to ask us.

**A login client types the app's hostname instead**, for the whole
authorization-code flow. Only those two endpoints are proxied here, so
`/oauth/authorize` and `/oauth/userinfo` exist on the app alone — and the
member's browser has to reach the consent screen there in any case, which makes
the app's hostname the one a login client already has. So is everything a
`event:run` token writes: the tournament routes, its scoped stream and
`/sanctions` are not proxied here at all. An app that signs members in *and*
reads `/v1` legitimately types both.

`/docs`, `/openapi.json`, `/llms.txt` and `/robots.txt` are open. The owner's
"no anonymous" decision was about the data; a reference page or discovery file
nobody can read before registering is a barrier to the consumers the API exists
for. `/llms.txt` and `/robots.txt` are served from the canonical files in
`frontend/static/`, bundled into the backend wheel via `force-include` and loaded
through `importlib.resources` so both hosts serve the same content.

## Documentation

`/docs` is a [Scalar](https://scalar.com) reference over the app's own OpenAPI
document. Litestar generates the paths, parameters and docstrings from the routes;
pass-through handlers return a raw `Response`, so it derives no response schema
worth publishing, and each route carries its own in `opt["responses"]`, which
**replaces** the generated responses when `/openapi.json` renders. `schemas.py` builds the components with `msgspec.json.schema_components()` over
the **real Structs**, pruned by the very field sets `access_levels` projects with
(`USER_API_FIELDS`, `TOURNAMENT_API_EXCLUDE`, …). There is no second model of the
payload. Pruning a field can orphan the struct it referenced, so the components
are reduced to what is reachable from the roots — publishing the schema of a
payload the API never emits is a promise it does not keep.

**Every example is a real row**, captured from the corpus and run through
`access_levels` at capture time, because a shape full of nulls answers no
question a consumer actually has (`examples.py`; the league is constructed, there
being none to capture).

**A field documents itself**: the meaning lives on the Struct as a
`msgspec.Meta` description — what a dict's keys are, which standard a code obeys,
what a sentinel like an empty `rank` means — and `schema_components()` carries it
into the reference, so pruning a field takes its documentation with it and the two
cannot drift. `schemas.py` adds only what is true of *this API* rather than of
the stored field — that `banner_path` and a link's `thumbnail` are relative to the API's base URL, that
`vekn_id` is the only way to address a member here — and **appends** it rather
than replacing the field's own sentence, which is what kept the two from saying
the same thing twice. Those few remain keyed by component and field name, so
**one left behind by a projection that dropped its field is a `KeyError` at
import**, not a stale sentence.

A stream's body is not one JSON document, so its response schema is a string with
a worked example, and the line union lives beside it as a `{Name}Line` component.
**Every route declares exactly one media type**: the replacement is whole, so a
stream never also advertises a JSON body it does not return — which a reader, a
generator or Scalar's preview would believe.
The line shape is spelled out in the page's own introduction as well, because it
is the first thing a consumer needs and the last place they should have to look
for it is a response schema.

The description is a **raw** string, because every shell example ends its lines
with a backslash and a normal string splices those away.

**All three grants are documented, not just the daemon one.** The introduction is
a chooser and two token errands — the app token for the Public API, Login with
Archon for a member's — with a runnable example per step, because the audience for
the flow is a third party who has no other source for it.

**The reference carries the flow and its runtime traps; policy stays here.** It is
deliberately spare — it was cut back once for reading like generated prose — and
what a reader cannot discover by making the call earns its place: that the client
secret is wanted *alongside* the PKCE verifier, that replaying a rotated refresh
token kills the lineage. What the API will and will not publish, and which routes
are first-party, are decisions about Archon rather than instructions to a
consumer: they live on this page and on [access](access.md#oauth2-provider), and
putting them in the reference too only gives them a second place to go stale.

A recipe section closes the page, for the deck-archive and statistics apps this
API exists for: `/v1/decks` and `/v1/export`, and the publication contract they
turn on — a deck is served only once its event is Finished, only as far as
`decklists_mode` allows, never once its owner or an organizer marked it private
— the winner's excepted — and a reopen withdraws it, so an absence is a
correction in progress or a player's choice rather than a deletion
([architecture](architecture.md#cards-and-decks)). A deck's owner is its
`user_uid` — kept on the winner's deck regardless of attribution, kept on a
finalist's deck unless `Anonymous`, and always withheld on a non-finalist's
deck, so a consumer keys an unlinked deck on its own uid — and its `attribution`
is a typed credit whose free-text name never reaches this level: members only.
Published decks carry both `comments` and `report` as Markdown strings (the
latter is Archon-only and excluded from TWDA exports).

**The reference is two APIs, split by `x-tagGroups`.** A reader arrives at a
chooser — read-only data on the API host, or writing to one event on the app host
— and the two stand as separate top-level groups, each with its own endpoints
listed. One page carrying only `/v1` operations left the member-token surface as
prose a reader had to already know to look for, which is the failure this
structure answers. `/oauth/userinfo` is listed there too, being the one endpoint a
member's token reaches whether or not it names an event. Mode-specific material lives in each group's tag description,
where Scalar gives it no sub-navigation; only what both modes need — the token
errand, the scope weights — stays in the introduction, whose headings do get it.

**The Member API group documents the app's endpoints, not this API's.**
Each path item carries its own `servers`, so a generated client targets the app
rather than the API, and none of them reuses a `/v1` component: the action answers
with the organizer-level tournament, not the pruned api projection this page
publishes elsewhere. That listing *is* the published boundary, so
`check_event_run_coverage.py` asserts it equals what `_oauth_allows` admits, in
both directions — a new tournament sub-route fails the build until the reference
names it or the allowlist bars it. The same check pairs every documented request
body with the app model it is named after and requires the same field set: those
schemas are hand-copied, the isolation line forbidding the import that would
generate them, so nothing but that pairing keeps them honest.

**The action endpoint publishes every type it accepts, one schema each.** A
discriminated union on `type` means a reader picks `SetScore` and sees the four
fields `SetScore` takes, where the single model behind them all can only offer the
union of everything. It is published against three authorities rather than one:
`TournamentEvent::from_json` decides which types exist, the app's request model
decides which fields can reach one, and the same lint asserts both — an action the
engine grows lands in `_ACTIONS` or in `_UNDOCUMENTED_ACTIONS` with a reason, never
nowhere. Four sit in that second list today: `ReopenTournament` is barred for a
third-party token, `UploadDeck` and `UpdateDeck` are spellings of `UpsertDeck`, and
`ViewDeck` only logs an organizer opening a decklist in the app. Publishing the
vocabulary does bind it — that is the point, and the lint is what makes the binding
survive an engine change ([access](access.md#event-access-is-per-event)).

**The state machine is published with it, and the apply arms are its authority.**
`_ACTION_STATES` gives every action the states that accept it and the state it
leads to, and `_PLAYER_ACTIONS` says which ones a member who is not the organizer
may send; the reference generates its state-by-state listing from both rather than
naming forty actions twice. `check_event_run_coverage.py` walks the `apply` arms in
`tournament/mod.rs` for the same two facts — the `require_state` family and the
negative state chains for the gate, `require_organizer` for the actor — and fails
on any disagreement. Five arms gate on something the walk cannot read (an online
event's parallel rounds, the `require_can_edit_results` trio, `SetNonCompeting`'s
finals check); they are excused by name with the reason, which is the list to
re-read by hand when those arms change.

**Every answer carries an example, and the examples are real documents.** They are
constructed in `public_api/examples.py` and `test_public_api.py` decodes each back
into the model it claims to be, so a model change that outdates one fails the
build rather than publishing a shape the app never sends. The tournament document
is one object reused across the eight endpoints that answer with it, and the
stream's example is the frame sequence a connection actually receives, catch-up
frames and live ones both.

`test_public_api.py` holds both halves: a maximal object of each type is projected
through `compute_api` and its key set must equal the documented properties, and
the app itself must answer `405` to every write and `401` to every `/v1` read
without a token.

## Deployment

A second systemd unit off the **backend's own wheel and venv** — nothing is
installed for it — on its own vhost at `api.<domain>`. The unit is `PartOf` the
backend's, so the deploy that restarts the app for a new wheel restarts this
process too; without that it would serve yesterday's code. Its port is held by
its own socket unit, like the app's, so that restart queues requests rather than
refusing them ([dev](dev.md#deployment)). Its environment is
derived from the app's rather than repeated: `JWT_PUBLIC_KEYS` off the app's (or no token it is handed ever
verifies), one `DATABASE_URL`, one `SNAPSHOT_DIR` (or `/v1/export` has no file),
and the app's `ENVIRONMENT` — without which its key guard reads `"development"`
([hazards](hazards.md#two-implementations-of-one-gate)).

**Reads are throttled per client, in the API process; everything else on the
vhost.** The budgets are keyed on the `client_id` the bearer token carries, daemon
and member tokens alike, so a consumer spreading its sync over many addresses gets
the same budget as one, and clients behind one NAT are not throttled as one. Only
the process that verified the token can key on it: nginx's `limit_req` runs before
anything could verify one, and a key read off an unverified token is forgeable.
Where there is no token — `/oauth/token`, `/oauth/revoke`, `/docs` — nginx keys on
the address. The app refuses; it never paces a stream, which would hold server
resources longer to achieve what refusal does for free.

**What is throttled is repetition, not size.** One full corpus read runs at full
speed — "stream it all again" *is* the refresh model, so slowing a single read
punishes exactly the usage this API is designed around. There is deliberately no
`limit_rate`. What is limited is pulling the corpus over and over in a tight
window.

| Limit | Value | Sized by |
|---|---|---|
| app, per client, on the six streaming routes | `20r/m burst=10`, nginx's `nodelay` semantics | outbound traffic: a whole refresh is five streams and ~7 MB gzipped (tournaments 5.3, users 1.1, decks 0.6, the rest rounding error), so 20r/m is four refreshes a minute, ~28 MB/min or 3.7 Mbit/s sustained per client. The burst must clear a whole refresh or a legitimate one breaks halfway; ten leaves room for two |
| app, per client, on every `/v1` route | `600r/m burst=100` | single-row lookups; a client resolving a page of event codes bursts legitimately. A stream spends from it too, which is noise at this rate |
| nginx `limit_req` per address on `/v1/` | `rate=3000r/m burst=500 nodelay` | a ceiling on traffic that reaches no budget above — a 401 still costs an Ed25519 verify. Five clients' lookup budgets, so clients sharing an address are not throttled as one |
| nginx `limit_req` per address on `/docs`, `/openapi.json`, `/llms.txt`, `/robots.txt`, banners and link previews | `rate=600r/m burst=100 nodelay` | no token; generous because a page of banners or link previews bursts legitimately |
| nginx `limit_conn` per address | 16 | a suspended stream holds one buffered batch (~1.8 MB) and **no** connection, so concurrency queues on the pool rather than exhausting it. Sixteen is ~29 MB and an eight-deep queue |
| nginx `limit_req` per address on the proxied `/oauth/token` and `/oauth/revoke` | `rate=30r/m burst=5 nodelay` | each runs an Argon2 verify of the client secret, so the cost is CPU on the app's box rather than outbound traffic here, and a client mints one token an hour. The generous read zone would let an address spend 600 Argon2 verifies a minute guessing a secret |
| status | 429, with `Retry-After` from the app | nginx defaults to 503, which reads as "outage, retry" rather than "slow down"; `limit_req_status` and `limit_conn_status` set it |

The app's budgets are in-process memory, so a restart resets them and the process
enforces one uvicorn worker: its lifespan takes an exclusive lock on a file in the
unit's private `/tmp`, a second worker fails startup on it, and uvicorn stops the
whole process rather than serve on doubled budgets. A streaming route is one that
declares the stream budget itself — **a new streaming route must declare it** or it
is throttled as a lookup ([access](access.md#deployment-gate)).

Four locations are proxied to the **app** rather than the API process:
`/oauth/token` and `/oauth/revoke`, so minting, revoking and reading share a
hostname, the tournament banner path, so `banner_path` resolves, and the link
preview path, so a community link's `thumbnail` does. All four
keep the app's path verbatim; a rewrite here would be a second place to change
when any of them moves.

The zones are `limit_req_zone`/`limit_conn_zone` and so live in a `conf.d` file —
they are http-context directives and cannot go in the server block. The vhost
also sets `gzip_types application/x-ndjson` with `gzip_proxied any` — the streams
are the bulk of the outbound traffic and nginx skips proxied responses by default; the list
carries `text/plain` and `application/vnd.oai.openapi+json`, Litestar's type for `/openapi.json` — and
`proxy_buffering off`, or a reader taking the first N lines waits for the whole
corpus, which is the documented top-N idiom.

The figures are sized against the corpus of the day they were set (8249
tournaments at ~7 KB): substantial growth moves the outbound-traffic budget, and the rate
should be re-derived rather than inherited.

## Isolation

The app never calls the API, and the API never runs the app. Three layers:

1. **Structural** — its own subdomain, its own process, its own small pool
   (`PUBLIC_API_DB_POOL_MAX_SIZE`, default 2) sized so it cannot starve the app's,
   under a 2-second `statement_timeout` of its own
   (`PUBLIC_API_STATEMENT_TIMEOUT_MS`) so a query nobody waits for cannot hold a
   slot of two. Every query is index-backed, and even a broad date bound answers a
   batch in about 100 ms, so the timeout only ever cuts off a regression.
   The frontend has no environment variable pointing at it.
2. **`scripts/check_public_api_isolation.py`**, wired into `mise run lint`,
   `mise run lint-check` **and** `ci.yml` — nothing under `frontend/` may name the API,
   nothing under `backend/src/` outside the package may import it, and the package
   may import only `models`, `access_levels`, `jwt_config`, `snapshots` and
   `request_log` (log masking and the request ID) from the app. `..db` is excluded on purpose: its pool is a global the app's `init_db()`
   fills, so reaching for it here would hand third-party reads the app's write
   helpers over a pool nothing in this process opens.
3. **The route-table test** above, so the surface cannot grow a write.

`..models` pulls the PyO3 engine in transitively, and that is accepted: the
documented schemas are derived from the real Structs, and the alternative is a
parallel set of doc-models that drifts. Nothing in the package calls the engine —
that is what the lint holds.

## Running it

```bash
mise run dev-api    # :8001, against the dev database; mise run dev-stop stops it too
```

`/v1/export` serves the `api.jsonl.gz` the app's snapshot generator writes, so the
API process must see the same `SNAPSHOT_DIR`.
