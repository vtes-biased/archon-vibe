# Hazards

Non-local traps: behavior not evident from reading the code where it lives. These
are what [KISS](principles.md#code) means here — read this before touching the
subsystems named.

Hazards that belong to one subsystem are stated where that subsystem is
documented; this page carries the cross-cutting ones and indexes the rest.

## Fields silently dropped

**A hand-rebuilt `User` or `Sanction` drops every field its author did not
enumerate** — prefer `msgspec.structs.replace`. These sites carry a field list of
their own: go-online's server-wins re-pull, the detach split's two clear-lists,
the anonymize wipe, the member projection denylist, the api projection's three (a User allowlist and
a Tournament and a Player denylist), `/action`'s copy into `event_data` and the
tournament config set. Each derives what it can from the model it mirrors and
asserts the judgement that remains exhaustive against the struct, so a new field
fails a test instead of leaking — [testing](testing.md#traps) names the guards.

**A device snapshot restores what a server-side sweep scrubbed.** go-online and
sync-offline overwrite a tournament's `players` and `announcements` with the
device's copy, which can predate an anonymization and carry the Discord
`display_name` and `author_name` the sweep cleared. Both run
`accounts.scrub_anonymized_copies` before saving; a new copy of a member's name on a
tournament must be scrubbed there too, or the next go-online republishes it.

**An offline deck can be a member-level copy or a withdrawn stub.** Once an event
finishes, its organizers hold the winner's private deck without `private` or
`views` and every other private deck as a content-less withdrawn stub (`cards: {}`),
and go-online saves each offline deck over the stored one
([sync](sync.md#offline-lifecycle)): a new field a device can hold at a lower
level or cleared in `compute_deck_withdrawn` must merge there too, or the push
erases it.

**A new action argument must be declared on `TournamentActionRequest`.** `/action`
derives `event_data` from that model, so a key reaches the Rust `TournamentEvent`
exactly when it is declared there — a `msgspec.Struct` drops any other key a
client sends, with no error, and the engine then refuses the action or reads the
argument as absent. Two arguments are absent on purpose:
the server injects `vekn_id` from the resolved user *after* the copy, and declaring
it would reopen the fabricated-id hole; `waitlist_past_cap` is set only by the
bulk register.

**The engine round-trips the whole tournament document**, so do not give it owned
structs. `process_tournament_event` parses the JSON, mutates it in place and dumps
all of it back, and both callers persist that output — `msgspec.convert` on the
backend, `saveTournament` on the frontend. Anything the engine deserialized into a
struct would lose every field the struct does not declare, and msgspec refills a
defaulted field from its default, so the loss would be silent exactly where it is
most likely. That is why field names are consts over `JsonValue`
([dev](dev.md#lint-gates)) rather than serde types.

**A projection change only affects rows written afterwards**, and neither the
access-version handshake nor any test can catch the missing backfill — see
[sync](sync.md#access-levels) for the re-save script and
[testing](testing.md#traps) for why no test covers it.

**A store with a projection has two writers to satisfy, not one.** `db.ts` keeps a
memory-resident map over `tournaments` and over `users`
([sync](sync.md#the-list-projections)), and every save, batch save, delete and
clear in that file patches it. That is why the hooks sit there rather than in the
sync manager: `saveTournament` has nine callers outside `db.ts` and SSE is only one
of them, so a projection fed off the stream alone goes stale on every optimistic
local mutation. A new path that reaches either store without those helpers leaves
the lists stale and **nothing fails** — the row is right in IndexedDB and wrong on
screen.

**A `users` row can have no `name`, whatever the `User` type says.** The public
level's links-only row — a non-official with community links — carries only
uid, country, roles and links ([sync](sync.md#access-levels)), and an anonymous
visitor or a VEKN-less member is served exactly that level. A name read off a raw
row (`localeCompare`, `searchTokens`, the engine's `foldAscii`) throws a
`TypeError` there and nowhere a named viewer looks. `db.ts` `buildEntry` folds the
absence to `''`, so a `UserListItem` is always safe; a new reader of whole `User`
rows is not, and beta, whose link-holders are all officials, does not reproduce it.

**Our country rows are ISO codes; the corpora we compare them against are names.**
Every write path normalises through `geonames.stored_country`, so a stored value is
a two-letter code, vekn.net's `XX` unknown-venue placeholder, or nothing. The
legacy dumps, vekn.net and the TWDA archive all quote country *names*, so a
cross-corpus comparison goes through **`geonames.country_key`**, never through
`normalize_country` directly: the resolver returns `None` for a spelling it does
not know (`Czechia`, `South Korea`, `UK`), and treating that as "no country
declared" makes every unknown value equal to every other and **disables the
caller's guard**. `country_key` compares such values as themselves, so an
unrecognised spelling narrows the candidates instead. `normalize_country` is for
resolving a code out of a name, where `None` legitimately means "says nothing" —
the TWDA's `Online`. Which function a caller wants turns on whether it is a
**guard** or a **tie-break**: `find_same_event_tournaments` lets
`migrate_from_archon.py --merge` merge a legacy archon row into its single survivor,
so an unknown spelling must narrow; `reconcile_twda.py` only
ever breaks ties and discards a filter that would empty the candidate set, so there
`XX` and `Online` must both stay open, and switching it to `country_key` would
silently drop the `XX` rows' true matches.

**The TWDA export publishes the country as a name**, expanded back out of the
stored code in `twda.py` — except the US, which reads `USA` as in all 981 of the
archive's US entries. The archive's `place` line is permanent and
its convention is `City (REGION), Country`, so exporting the raw field, or the
city picker's full-name `Dallas (Texas)`, would regress the published corpus with
no way to take it back.

**Rebuilding the GeoNames tables is a data migration.** `build-geonames` pulls the
current dump, which drops and renames cities between runs (143 and 249 against
the shipped tables in December 2026), and a stored `city_geoname_id` that no
longer resolves makes the event's next config edit a 422. A change to the city
data's shape is applied to the shipped `cities.json` by geoname id instead.
A stored city, event or member, is the table's name for its id copied when it
was picked, never a typed one, so a renamed city reaches a stored row only when
that city is picked again. A member save resending an unchanged id keeps the
stored pair unchecked: the member editor resends it on every edit, and checking
it would refuse a nickname change over a stale or mismatched id.

**Dropping NFD combining marks is not an ASCII fold.** ł, ø, æ, ß and friends
decompose to themselves, so a mark-dropping pass leaves a non-ASCII letter
behind — `Paweł` normalizes to `pawe` where an alphanumeric filter eats it, and
to `paweł` where one does not. Either way the accent-free `Pawel` never matches.
The one map that fixes it is `engine/src/cards.rs` `fold_ascii`, pinned by a CI
guard asserting every shipped card name normalizes to pure ASCII, and exported
both ways — `foldAscii` to WASM, `PyEngine.fold_ascii` to Python. Fold through it,
never a hand-written NFD loop: a hand-rolled one in `reconcile_twda.py` was
silently reconstructing six Polish events as duplicates. It lowercases the letters
it maps (`Ł` → `l`) while leaving decomposed ones cased (`É` → `E`), so callers
comparing folded strings must lowercase after it, not rely on it.

## Two implementations of one gate

**A new engine create gate rejects offline tournaments already created under the
old rule.** `create_tournament` is the sole producer on every path
([architecture](architecture.md#event-system)), and the offline-created insert
runs it at `go-online`/`sync-offline` — long after the device minted the row. A
gate added today therefore wedges an event created yesterday: the organizer must
edit the offending field offline before the sync is accepted. Gate on what a
config edit can still fix.

**Authorization runs at two layers** — the REST endpoint and the engine — with the
decision single-sourced in Rust. Frontend wrappers are UX-only and fail closed
([access](access.md)).

**A frontend figure the backend also computes must call the same Rust binding with
the same inputs**, and must match the backend's *inclusion filter* as well as its
formula ([principles](principles.md#product)).

**The bot's round-timer reminders duplicate the frontend countdown formula** —
the schedule computation and `TimerDisplay.svelte` must stay in lockstep
([discord](discord.md#the-sse-listener)).

**Token revocation is checked in two places.** How a token or a client is
stored, revoked or deactivated lives in `db_oauth.py` and is re-read with its own
SQL in `backend/src/public_api/auth.py`
([public-api](public-api.md#isolation) forbids the import); `test_public_api.py`
revokes and deactivates through the app and reads through the API.

**The public API verifies JWTs and must never be able to sign one.** Its unit
holds `JWT_PUBLIC_KEYS` and no private key ([access](access.md#authentication)) —
handing it `JWT_PRIVATE_KEY` silently restores the forge the split exists to
close. Its environment must also carry `ENVIRONMENT`, because an unconfigured key
is a *working*, publicly-known one: a process reading the default `"development"`
boots on it instead of refusing. Both sides come from the app's `backend_env` in
the inventories, which is the only thing keeping them in step.

**Every JWT decode goes through `jwt_config.decode`**, which picks the key by the
token's `kid` and pins the `aud` to the calling surface. A hand-rolled
`jwt.decode` skips both: it would accept the other surface's tokens, and any key
in the set rather than the one the token names.

**An OAuth token is admitted at three doors, and only one runs the allowlist.**
`get_current_user` (`middleware/auth.py`) holds the whole gate
([access](access.md#the-allowlist)). `_resolve_user_from_token` (`main.py`) backs
the `token=` query parameter on `/stream` and `/snapshot` and runs none of it, so
it accepts first-party `access` tokens *only* — widening it reopens the unscoped
corpus around the allowlist. `require_api_token`
(`public_api/auth.py`) accepts a user's `oauth_access` token at any scope on
purpose: the public API serves published data, so a token there is attribution,
not authority, and a tournament-scoped one is no narrower.

**A player's rounds-played count is not a deck coordinate.** `DeckObject.round` is the tournament's
own round index, stamped at seating — the same coordinate as
`Sanction.round_number` and the delegated deck read's `round` field, `len(rounds)`
meaning the finals ([tournaments](tournaments.md#engine-event-catalog)). Deriving it from the
count instead is what a soft-cancel corrupts: the count skips `Cancelled`, so
every later value shifts by one and a deck answers for a round it was not played
in.

**The engine's decks payload is built twice** — `build_decks_json` and `buildDecksPayload` — and the engine refuses an entry missing `public`, `winner`, `finalist` or `private`; the frontend fills a withheld `private` from `winner`, which holds only while the member projection publishes no private deck but the winner's ([sync](sync.md#access-levels)).

## Renames and references

**Reassigning object references** — sanctions, decks, cooptation on merge or
detach, or a tournament's `ReplacePlayer` — **must return `BroadcastData` and broadcast**, or other clients stay stale until
their next snapshot resync. Preserve that in any new merge-like flow.

**`finals.seed_order` holds player user_uids**, easily missed in a per-player UID
remap. `remap_player_uids` in the engine is the one list of where an event names a
player: a new player-uid field lands there, or `ReplacePlayer` leaves the wrong
member behind in it.

**Svelte 5 `$props()`**: props must be listed in the destructure, not merely in the
type annotation.

## Consumers that must move together

**The DQ signal is two signals** — `player.state == "Disqualified"` **or** an active
disqualification sanction. Audit every consumer for the combined signal, and make
any DQ create, lift or delete recompute standings. A **producer** owes both halves:
historical VEKN imports carry an imported `dq` on the standings row *and* the player
state, because the rating path reads the state and the placement path reads the row. The
sanction half is **scoped to its own event**, and only the payload's producer can
scope it: the engine matches a DQ on user and level alone, so any list handed to it
that carries another tournament's DQ zeroes that player here too.

**The players array's order is the registration order**, and nothing enforces it.
`Register` appends, `Unregister` uses `array_remove`, the CSV import appends in file
order and go-online resolves a `TEMP-` player by rewriting identity in place rather
than position — so the order is real, and the roster's registration-order sort and
the organizer's promote-from-the-waitlist decision both read it. There is no
timestamp to fall back on: any path that rebuilds the array rather than mutating it
in place silently reorders the queue, and nothing fails.

**A link's hide lives twice**: in its `moderation` and, by `link_key()`, in
`hidden_links`, which is what brings a deleted and re-added link back hidden. A path
that creates a link reads `get_hidden_link_keys` into `build_link`; a path that
saves one calls `record_hides` after the save, the owner's own save also handing it
the links it removed. A new save path that skips either half lets an owner shed a
hide by re-adding the link.

**Production's alerts and dashboards read names Fluent Bit mints.** The rules and
panels in `deploy/grafana.py` match the `instance` and systemd `name` labels, the
`archon_unit_*` metrics of the `fluent-bit-units` loop and the Loki `host`, `unit`
and `level` labels, all set in the Fluent Bit config and the loop. Five of the six
rules treat no data as fine, so a rename on the Fluent Bit side silences them
rather than firing — only the silent-host rule notices, and only a change to
`instance`. A rename there lands with the same rename in `deploy/grafana.py`,
re-applied.

**Proxy players are excluded-but-not-zeroed**, the inverse of DQ. Consumers
iterating standings unfiltered — league scoring among them —
leak proxy scores. Filter on `disqualified || non_competing`.

**No-show is the third excluded class, and it is derived, not stored.**
`compute_final_standings` stamps `no_show` from the score; nothing writes it to the
sheet, so a consumer filtering `disqualified || non_competing` over stored rows
never sees it. Every consumer of a **placement** must take all three:
`_final_positions` in `ratings.py`, `final_place` in `league.rs` — where a tail rank
*is* GP points, so league scoring skips the class outright alongside DQ and proxy —
and the frontend, which derives them once as `StandingEntry.unplaced` in
`computeStandings`. A rank rendered off the raw flags puts a number
on a no-show.
The atom has two readings and they are **not** interchangeable. `players_with_rounds`'
round-less branch in `engine/src/ratings.rs` answers *was this row in the field that
played* — `disqualified || scored`, because a DQ'd row is stored zeroed yet counts
toward the 8-player rating threshold (A.2). Its hand-written twins,
`_players_with_rounds` in `backend/src/ratings.py` and `playedPlayerUids` in
`frontend/src/lib/tournament-utils.ts`, answer *did this player play* and stay on the
score alone, since a DQ'd player earns no entry anyway. They
are further allowed to disagree — a scoreless finalist places 2nd yet never counts as
having played — but tune one and look at the others.
The **daily recompute collects the roster, not the scorers**
(`recompute_all_ratings`): a player whose row went to zero is no longer found by
either reading, and the entry they already hold would never be taken back.

**The finalist bonus rides the placement row.** `compute_final_standings` stamps
`finalist_position` beside `rank`, and it is the only source — `ratings.py` reads it
off `_final_positions`, `league.rs` off the same map it takes `final_place` from,
and the frontend off `StandingEntry.finalist_position`. The three used to derive it
apart and each was wrong on the shape the others handled: a summary import (finalist
flags, no finals table) cost its runners-up the bonus their own rating page gave
them, and a winner carrying no finalist flag scored as an also-ran in league.
Reaching for `tournament.finals` or the raw `finalist` flag to score a bonus
re-opens it. Rank and position are deliberately not the same answer: a sheet naming
a winner but flagging no finalist places that winner 1st and stamps 0, because
nothing there evidences a final. `final_played` is that one test, and the +1
tournament-win GW in `compute_rating_vp_gw` and `league.rs` is gated on it too —
a winner credit is a credit either way. `ranking_eligibility` does not require a
final at all: a ≥8-player no-final event still rates for participation, VP and
preliminary GW, with only the winner/finalist bonus and +1 GW withheld.

**Standings count by table, not by round.** A finished table scores while its round
is still running — the raffle pools depend on it, reading
`compute_preliminary_standings` live rather than `tournament.standings` so a
mid-round draw sees the tables already done. Anything that gates scoring on the
round finishing breaks them.

**A VP sheet is judged by enumeration, not by walking the ring.** The ring walk
cannot close behind a player who withdrew, so it refuses legal withdrawal endings;
`check_table_vps` decides on the enumerated set of reachable results and keeps the
walk only to name the offending seat. Anything that "simplifies" the check back to
the walk silently blocks real score entry.

**A table's state is decided on change, never re-judged on recompute.** That is
deliberate, not an oversight: `backend/scripts/migrate_from_archon.py` copies legacy
per-seat VPs without validating them (only the file-import path in
`archon_import.py` validates), so a recompute that re-ran `check_table_vps` over
stored history would silently drop every table our checker happens to reject out of
the standings and the rating. Anything that starts re-deriving state centrally
inherits that, and the corpus has never been surveyed.

**Scoring reads `Finished`; "who played" reads seats.** `compute_preliminary_standings`
and `compute_rating_vp_gw` both skip a table that is not `Finished`, but
`players_with_rounds` counts every seat in every table — a player who sat at a
table that never finished did play, even though nothing they did scores. The two
answer different questions and diverge on purpose; a force-finished tournament with
an abandoned round is where you see it.

**The SA −1 VP has three consumers**: preliminary standings, the rating path, and
`SetScore`. All must share the one effective-round resolver or VP, GW and TP
silently diverge. The resolver anchors only on a **finished** table — the ones the
standings score, so a cancelled or still-live seat cannot hold an SA — and its
redirect can land later than the stored round.

**League RTP and global RTP use different bases.** League points use prelim-only
standings VP/GW; the global rating uses totals including finals. Verify the
`points` field, not just the displayed GW/VP.

**"How many players" is two questions, and the wrong one is easy to reach for.**
`players_with_rounds` answers *who played*; `attested_player_count` answers *how
big the field was*. Both live in `engine/src/ratings.rs` and are exported over
PyO3 and WASM — every count now comes from there, so a rule change lands once.
What still has hand-written twins is the played-player **set**
(`ratings.py` `_players_with_rounds`, `tournament-utils.ts` `playedPlayerUids`),
because callers need the uids, not a number. Those are enumeration; the rule is
not in them. `TWDA_MIN_PLAYERS` lives in `db.py` and is shared by the two floors
that use it, the TWDA submitter's and the Hall of Fame's; both read
`attested_player_count`, as does the published TWDA header's player line. A
seats-only count scores every rounds-less import and every reconstruction at 0,
and the registered roster counts no-shows.

**A reconstruction is kept out of the TWDA submitter by name, never by its count.**
Its event code *is* the archive's own file key on 1118 rows, so a submission would
open a pull request overwriting the very archive file it was rebuilt from. The
`reconstructed` skip on `external_ids['twda']` stops it, ahead of the `no_rounds`
skip — keep them apart, because a rounds-less import may one day earn a header
and a reconstruction never may ([vekn](vekn.md#outbound)).

**The Hall of Fame predicate and `ranking_eligibility` disagree on purpose.** 10
players and the winner's deck on record, against 8 players:
they are different questions and a unification "fixing" the inconsistency
silently rewrites who is in the Hall of Fame. `user.wins` is likewise no longer a
by-product of the rating recompute — that coupling is what made membership turn
on the unrelated coincidence of having played a rated event, so a historic winner
was invisible. `recompute_wins` enumerates from the tournaments; its optional
user set narrows the rewrite, never the rule. Any new path that finishes,
un-finishes or deletes a tournament has to call it alongside the rating recompute,
or a fresh win waits for the nightly pass. On a Finished event the action route's
post-finish branch re-derives the winners' wins whenever the winner or a winner's
deck moved, reading the winner and the deck ops rather than
`_RATING_IRRELEVANT_ACTIONS`, which answers for ratings only.

`len(rounds) == 0` is not "no results", and never measures field size. Every
pre-2014 import is rounds-less while carrying a full scored result sheet, so the
rounds-less branch of `players_with_rounds` already returns a real number for the
whole historic corpus. Measuring `len(rounds)` and reading it as a count has
already produced one confidently wrong conclusion about the archive.

**`external_ids['twda']` means *reconstructed from the archive*, not *linked to
it*.** Six unrelated decisions read it that way, from the Hall of Fame's
no-attestation grandfather to the TWDA submitter's skip, so an event we already held
that the archive also describes carries `twda_entry` instead —
[vekn](vekn.md#inbound) enumerates them.

**The legacy merge recognises a deck only by its own uid.** `migrate_from_archon.py
--merge` derives a deck's uid from the tournament, the old player and the round,
and matches on nothing else, so a winner's deck the TWDA attach already wrote gets
a second copy beside it, and the tournament page lists both because the snapshot
loader keeps every row. The attach is the safe direction: it skips a winner who
holds any deck there. A `--merge` rerun from a restored dump recreates a missing
uuid5 copy and still never sees a uuid7 one, which is why a duplicate is resolved
by keeping the uuid5 copy.

**`player_count` is a taken name.** `engine/src/league.rs` reads
`tournament["player_count"]` from a **caller-synthesized** summary object, not from
the Tournament model. A `player_count` field on `Tournament` would make real
tournament JSON silently satisfy that read with different semantics — which is why
the attested size is stored as `reported_player_count`. Name any further count
field the same way.

**Resolving a member from an address is `db.get_user_by_email`**, which folds
case for every source ([access](access.md#the-email-of-record)). A reader that
queries one source directly misses members the others would find, and one that
reads `contact_email` directly skips the never-activated gate, letting whoever
typed an address into their profile claim its owner's login.

**Deleting a member's last auth method reopens their account to strangers.** With
none, a VEKN record reads as unclaimed to `POST /vekn/claim` and
`get_user_by_email` matches its unverified address of record. The removal route
counts and deletes under `FOR UPDATE` on the member's rows
(`db.delete_auth_method_unless_last`), so two concurrent removals cannot both
pass; `anonymize_user` deletes them all on purpose. Any further deleter must count.

**A new full-access branch in `entitled_level` wires only the live path.** A
non-country, non-own-object full grant must also be added to the overlay frames, or
a resync re-delivers the lower projection ([sync](sync.md#access-entitlement)).

**A write that moves a tournament across `Finished`, or a deck's `private` flag
after it, must push organizers their decks.** The organizer stamp changes
without any projection column retracting, so `broadcast_precomputed` sends the
organizer nothing and their copy of a private deck survives. The action route and
go-online call `withdraw_private_decks` or `push_decks`, and so does the archon
import, which finishes an event outside the engine; a new
writer of either fact has to as well ([sync](sync.md#targeted-overlay-invalidation-no-resync)).

**Every broadcast deck write goes through `save_deck`**, which stamps the frame's `org_uids`.
A deck saved any other way and broadcast deletes the organizer's copy
([sync](sync.md#broadcast-and-backpressure)).

**Adding a precomputed access column** is warranted only when projection *content*
must vary by **consumer class**. A new viewer level inside the app does not
qualify — collapse onto an existing column and shrink the lower one. `api` did:
its readers are third parties who get no app client, no SSE stream and a
name-free row ([sync](sync.md#access-levels)). The base64 contact obfuscation is
a harvester speed-bump, not access control.

## Concurrency and connections

**Never start a DB-touching task inside a transaction** — the full connection
discipline is [architecture](architecture.md#database-access), and the ambient
connection raises if reached from another task.

**The pool is autocommit**, so a multi-statement write needing consistency must
take an explicit transaction. The object-delete and purge paths are the fixed
exemplar; don't re-fix them.

**Web Push VAPID, backwards from intuition**: the claims dict **is** mutated per
send, so each send needs a fresh one; the Vapid instance is **not**, so it is safe
to share across threads.

**The sync resync branch reconnects with no delay.** Route any resync reconnect
through the backoff, or a persistent cause spins a full-speed clear-and-reconnect
loop ([sync](sync.md#resync)).

**A pooled query cancelled mid-flight costs the pool its connection.** A client
hang-up cancels the awaiting task; psycopg cannot roll back a connection still
`ACTIVE`, so the pool discards it and pays a fresh Postgres connect — against
production's eight slots, on the endpoint every client hits on every reconnect.
Run every pooled read on a hang-up-exposed path under `asyncio.shield`, acquire
and release inside the shielded coroutine; the stream path and the public API's
`_fetch` are the exemplars, and a new read on either must join them
([sync](sync.md#streaming)).

**A cursorless stream connect is answered with `resync` only while a snapshot
file exists** — `/snapshot` 503s without one, and the client would loop
connect → resync → 503 → reconnect, worse than the corpus stream the directive
replaces. The corpus-stream fallback is deliberately confined to the cursorless
case: an av-mismatched client can only converge through `/snapshot`, whose
response header is the fingerprint's sole transport, so "simplifying" the two
branches together would corpus-stream a mismatched client on every reconnect
forever ([sync](sync.md#snapshots)).

## Cards and decks

**The card model has three name fields plus variants**, all four being parser
lookup keys, with distinct roles: printed (display), unique (text export), full
(the image filename is the normalized full name).

**Card sets are display *names*, not codes**, so a prefix test like
`starts_with("V5")` against a set field matches nothing.

**The deck parser's count-strip and prefix match miscount count-less lines** —
card names ending in digits or containing a slash are the failure cases. The fix is
exact-key gating, not a looser regex.

**An argument handed to the engine permanently sizes its linear memory at roughly
nine times the argument's JSON.** The card catalog measures 1.72MB and takes the
WASM instance from 1.3MB to 17.4MB — 9.36× — and it stays there: WebAssembly memory
grows and never shrinks, so replacing the catalog with a one-card one leaves the
17.4MB. That is why the catalog is handed over once
([architecture](architecture.md#cards-and-decks)) rather than per call, and why the
frontend builds a new card map only for a new catalog URL — an identical catalog
re-handed still costs the growth. Any new bulk argument to the engine sets a
high-water mark for the tab's lifetime.

**The card catalog must stay out of the precache, and nothing fails if it comes
back.** It is a build asset, so `$app/manifest`'s `immutable` lists it, and the
service worker filters it out by file name. Rename the emitted file and every
first visit silently downloads 208KB gzipped at worker install, deck page or not,
and every device keeps a second copy in Cache Storage beside the IndexedDB one
([sync](sync.md#frontend-storage)).

## Rounds and the bot

**Round lifecycle**: `RestoreRound` can re-derive to fully Finished; the finals are
not in `rounds`; the timer is online-only. Check these when reviewing any
round-lifecycle hook.

**The bot's active-table detection tags "finals" on seating truthiness, not
completion**, so consumers that should stop at completion — the timer reminders —
over-trigger. There is no top-level table result to gate on; gate on the pending
predicate instead.

**On the bot's live path the tournament frame precedes participant identity
frames**, so reconcile logic using the name cache for a just-added organizer or
player is one message stale. Catch-up is safe
([sync](sync.md#the-sse-endpoint)).

**A finalist is still seated in the last preliminary round**, so a per-player
lookup on the bot checks the finals table before `rounds[-1]`. The engine
addresses the finals as round index `len(rounds)`, table 0, and accepts a
non-organizer score on a closed prelim table, so a lookup that scans `rounds`
first sends a finals `/report` to the prelim table and silently rewrites it.

## Ratings and migration

**The ratings no-change guard converges only if its denormalized inputs are
stable** — the entry's embedded tournament name and its date fallback chain. A
flip-flopping name or a both-null date makes the daily job re-save forever.

**Dropping VEKN-less members is not reference-free.** Measured: dropping the 142
VEKN-less members orphans 9 references — 4 players and 5 seats — across 3 finished
tournaments, because legacy archon never enforced a VEKN id at registration.

**The `vekn_id` unique index spans tombstones**, so a tombstone holding a number
would crash a seed insert that `deleted_at`-filtered lookups clear. None can be
written: `soft_delete_user` refuses a VEKN-bearing member.

**`authState.user` adopts its own sync frame, minus the owner-only fields.** The
signed-in user's row arrives over SSE like anyone else's, and every other surface
reads that synced copy — so auth adopts it wholesale rather than merging field by
field, and carries the owner-only fields forward because no projection holds them
(`mise run model-drift` pins that list to `access_levels`), then re-reads `/auth/me` —
on **any** bump of the own row, a rating recompute or judge sync as much as an
agenda edit, since only the re-read brings in a change made on another device.

The adoption is what makes a second writer on a `User` field safe: `PATCH
/auth/me` replaces the **whole** `community_links` array, so an owner saving from
a stale copy would silently revert a moderator's edit. For the same reason an
editing surface must derive from the live user rather than snapshot it at mount —
`ProfileContact` does, deliberately, against the general rule that a modal captures
its item at open time.

## Outbound fetches

**The server fetches addresses members typed** — a link's title for the editor
(`GET /auth/me/link-title`), a content link's preview image after a save, and every
link's health check — and nowhere else; every other outbound call names a hard-coded host. `link_preview.py`
refuses any non-global address in the resolver aiohttp connects through, so the
address checked is the address connected to and a DNS rebind has no second
resolution to slip into; a literal IP skips resolvers, so the URL check refuses
those itself. Every redirect hop is re-checked, no cookie is kept between hops (with
one, YouTube's consent redirect never returns), the page read stops at 2 MB —
YouTube declares its title and image in the body, 900 KB in — and each exchange
at 5 s, a check's at 15 s. Title, image and save-time check fetches are member-gated and charged to one per-user quota, as
`feedback.py` does for the other member-triggered outbound call; the image is
fetched only for a link newly content and the check only for a new address, so
resaving a profile fetches nothing. The check never reads the body. Anything else
that comes to fetch a user-supplied URL goes through that module instead of
growing its own guard.

**A stranger's image is decoded on the server.** The preview image is read whole
only up to 5 MB, opened by Pillow restricted to JPEG, PNG, WebP and GIF, refused
past 25 megapixels from its header before any pixel is decoded, and re-encoded as
a small WebP in a worker thread, so nothing of the original file but its pixels is
ever served. Widening the format list or serving the fetched bytes as they came
is what this entry exists to stop.

**`link_preview.py` builds its own `aiohttp.ClientSession` per fetch and must
keep doing so** — it is the one caller exempt from the shared outbound session
([architecture](architecture.md#outbound-http)). The guard is the session's own
connector — its vetting resolver, no DNS cache — with `allow_redirects=False` so
every hop is re-checked; the shared session carries neither. A session created and
closed inside the fetch also means an empty connection pool on every call, one that
never mixes member-supplied hosts with the first-party ones. Folding it into the shared
session to "finish the job" is the mistake this entry exists to stop.

## Browser events

**A drag that ends outside a dialog clicks its backdrop.** A press inside the panel
released on the backdrop fires `click` on their common ancestor, the backdrop, and
its `onclick` closes the dialog — a text selection or a resize handle let go a few
pixels too far loses the form. `dialogPanel` swallows that click in the capture
phase; a modal that does not take the action has the trap again.

## Deploy

**The boot auto-reload fires on every device the first time it opens after a
deploy, so a page must not discard anything it still needs.** `maybeAutoApply`
applies a waiting service worker without a banner click, inside a 120s window
from boot, and reloads. Its `sw_auto_applied` guard lives in `sessionStorage`,
which a freshly-opened tab starts empty — the state every device is in right
after a deploy — so the first reload is never suppressed. A page that scrubs its
own URL before its work completes therefore strands itself on that reload:
`/verify-email` did exactly this, clearing the magic token the instant verify
returned and coming back to "Link invalid" with no password form. Anything a
page needs across an unannounced reload must survive in the URL or in storage
until it is actually spent.

**A deploy keeps exactly one previous build's chunks.** A tab still running the
old build lazy-loads content-hashed `_app/immutable` files the new dist does not
have, and once any tab applies the new service worker, the old precache is gone
for every tab. So the swap keeps the replaced dist as `dist.prev`, and the vhost
falls back to it for an `/_app/immutable/` miss. A tab two deploys behind still
gets a 404. For a route node SvelteKit recovers on its own: its version check turns
the failed navigation into a full-page load of the target, and a failed hover
preload is dropped. So `reloadOnStaleChunk` stands down for route nodes and their
CSS, which no other lazy import carries, and covers every other lazy import,
reloading once onto the current build on `vite:preloadError`, at most once a
minute and never while offline. Safari's error names no URL, so a stale hover
preload there reloads the current page instead. Unlike `maybeAutoApply`, it
ignores the offline lock: a missing chunk has already broken the page.

**Production's disk turns latency-bound in spells, so a steady sync write saturates
it.** The provider's volume answers in 50–280 ms per operation instead of 1–5 ms
(`sar -d` on the box), reliably from about 00:00 to 04:00 UTC and at other hours too,
at no load. About 2 synchronous writes a second go unnoticed there; 12–15 keep it
70–97 % busy with PostgreSQL queued behind them. A daemon or loop on production must
not fsync on a timer — why Fluent Bit's cursor runs with `db.sync off`
([dev](dev.md)). Reads pay the same way: a snapshot pass over out-of-line projections
took 12 s warm and 615 s at worst, and in the row it still makes 2,804 device reads
cold, 7.9 s on an idle disk and minutes in a spell ([sync](sync.md#snapshots)).

**`SET STORAGE` moves nothing already written, and a new database setting never
reaches a row by itself.** Existing values stay where they are until the table is
rewritten, so a column can read `m` in `pg_attribute` while the corpus sits in TOAST.
`VACUUM FULL objects` is that rewrite, under an exclusive lock, and it fails on the
database's own 5 s `lock_timeout` and 15 s `statement_timeout` unless both are 0 for
the session. On production it held that lock 105 s on an idle disk, against 4.7 s on
beta, and every request touching `objects` failed meanwhile: an outage to schedule.

**Running out of file descriptors truncates responses mid-body — it does not
refuse connects.** Measured in the local EC rehearsal at macOS's 256-fd
default: 26 of 200 snapshot downloads cut mid-body (`TransferEncodingError` on
the client) with nothing logged server-side. Per process, a 200-seat cold
connect costs the backend one socket per client — plus a snapshot fd each on
the no-accel fallback path — and nginx, which terminates every client
connection, opens the upstream pair and holds the accel-served snapshot fd,
roughly twice that, so systemd's default 1024 soft cap leaves under 2×
headroom with nothing failing loudly as it nears. The backend and public-API
unit templates pin `LimitNOFILE=65536`; nginx's own cap, and any new unit
serving streams or file responses, must be checked the same way.

**nginx buffering must stay off wherever `/snapshot` bytes still transit the
proxy.** In production the ordinary body takes the accel path — nginx serves
the file itself — but the proxied `/snapshot` location still carries
`download=1`, whose zip re-envelope streams through Python, and the no-accel
fallback. With nginx's default `proxy_buffering`, each proxied response —
~13MB gzip per member client — is spooled at whatever pace the client reads:
a 200-client cold connect through the proxy measured **2.5GB** of nginx
cgroup memory on beta, every proxy temp file page-cached and the disk I/O per
snapshot multiplied; on production's few hundred spare MB that surge evicts
the database's working set at the exact moment a room cold-connects. The
app vhost template renders `proxy_buffering off` into the `/snapshot`
location — a new nginx location that proxies a streamed file must do the
same.

**A room-sized cold connect is nginx's burst on the accel path and Python's
on the app's own** (measured 2026-08-26, 200 member snapshot downloads on
beta): accel-served, the backend's cgroup stays flat — 304MB before, 314MB
after — and nginx peaks at 514MB for the first seconds before decaying to
30MB with the last download, the surplus being kernel TCP send-buffer memory
absorbing client-speed backpressure on the one remaining hop plus the
snapshot file's page cache charged to nginx's cgroup — both reclaimable under
pressure, unlike Python heap. The same burst through the app's streaming path
peaks the backend at 735MB. TCP autotuning shrinks those
buffers when memory is short, so a tight box should serve the same burst
slower rather than bigger — still an assumption, not a measurement: nothing
has run this burst on the 945MB single-core production box, and a production
room cold-connecting en masse remains the one shape of this load unobserved.
Devices that synced before the event skip it entirely — they reconnect with
cursors, which beta served in under a second at 200 clients.

**A scheduled job whose period reaches a day never fires.** The backend unit sets
`RuntimeMaxSec=1d` and APScheduler 3.x fires an `IntervalTrigger` at start + N,
not immediately. Registration happens seconds into startup, so systemd's kill
always precedes the first fire of a 24-hour job: it is not a race a quieter
restart schedule wins. What survives is a `CronTrigger` at a fixed hour, a period
comfortably under the day, or an explicit `asyncio.create_task` kick at startup —
so **register a daily job as a `CronTrigger` with an explicit `timezone`**, since
nothing sets one on the servers and a bare `hour=` is a claim about a machine
setting. A restart takes seconds and there is no jobstore, so the cron hour the
drifting restart happens to land on loses that day's run; every one of these jobs
is idempotent, which is why that is tolerable rather than something to build
around.

**An HTTP unit behind nginx takes its port from a socket unit, not from
uvicorn.** The app's and the public API's ports belong to `<unit>-backend.socket`
and `<unit>-public-api.socket`; the services only inherit them. Three things
follow. `systemctl stop` on the service no longer takes it down — the next
connection starts it again — so stopping for real means stopping the `.socket`
too. Restarting the `.socket` is the one operation that refuses connections, and a
running socket keeps the fd it bound, so the deploy restarts it only when its unit
changed. And
uvicorn wraps the inherited fd as `AF_UNIX`, so asyncio never sets `TCP_NODELAY`
on accepted connections: the socket unit's `NoDelay=true` is what keeps small SSE
writes off Nagle's delay, and a new socket-activated unit needs it too.

**The public API runs one uvicorn worker, enforced.** Its per-client throttle
budgets are process memory; a second worker fails its startup on a lock file and
uvicorn stops the whole process — [public-api](public-api.md#deployment).

**A request accepted at the SIGTERM instant can still 502.** uvicorn's shutdown
closes every connection with no request cycle yet, and one accepted in the same
loop tick already holds nginx's unread request, so the close sends a reset —
measured on beta at about one request every few restarts under 25 req/s. The
socket unit cannot help: the connection has left its queue. Draining accepted
connections first means overriding uvicorn's `Server.shutdown`, a non-public
method, so it is left open until uvicorn grows a public drain hook or the app
leaves uvicorn.

**Production nginx proxies only an allowlist of top-level prefixes.** A new route
under an existing prefix is fine; a new top-level segment 404s in production while
passing dev CORS and the test suite ([access](access.md#deployment-gate)).

**The service worker answers every same-origin navigation with the precached SPA
shell**, except a path nginx proxies to the backend: the OAuth authorize and
callback flows, the `.ics` calendar feeds, the legacy display redirect. It reads
those from `deploy/routes.json`, the file nginx is rendered from, so a new
backend prefix or proxied regex goes there and nowhere else. A backend path
hardcoded outside it gets the in-app 404 on every device that has opened the app
before — Discord login included — while `curl` shows the route working.

**A superseded PostgreSQL cluster left enabled steals 5432 at the next boot**, and
nothing in the stack can tell you it happened. Both clusters are configured for
5432; whichever systemd starts first wins and the other dies on *could not create
any TCP/IP sockets*. `DATABASE_URL` is a unix socket with **no port in it**, so the
backend silently reaches whatever cluster is there — on 2026-08-24 that was the
PG16 cluster the 16→17 migration had left on disk as a rollback path and never
disabled, holding an empty `archon` shell that an early `database-prod` run had
created in the wrong cluster. The play that rebooted the box reported `failed=0`.
Two rules follow: **`pg_dropcluster` a superseded cluster** rather than trusting it
to stay stopped, since only removal survives a reboot; and never read a 200 from
`/` as proof the database is up — nginx serves the SPA shell without touching it.
`mise run reboot-prod` waits for `systemctl is-system-running` after the reboot and
fails listing the units that did not come back, which is what turns this shape
into a red run.

**An apt upgrade can install a *new* PostgreSQL major beside the pinned one.**
`setup-prod` runs `apt dist-upgrade`, which kernel metapackages need to pull a new
`linux-image-*`, and the same mechanism lets the unversioned
`postgresql` metapackage — which always depends on PGDG's newest — drag in the
next major, whose postinst then wants a cluster of its own. Installing only
versioned `postgresql-<N>` packages is not enough; the metapackage must be absent,
which `deploy/setup.py` enforces.

**A `ClientTimeout` breach raises `asyncio.TimeoutError`, not an
`aiohttp.ClientError`**, so `except aiohttp.ClientError` misses timeouts on every
external-proxy route — feedback, TWDA, web push.

**`EXPLAIN` the `DECLARE … CURSOR FOR`, not the bare `SELECT`** — a named cursor is
costed with `cursor_tuple_fraction` and can report a different scan than the one
that runs ([sync](sync.md#streaming)).

**A stored-value migration that raises takes the backend down**, and that is the
chosen behaviour, not an oversight — half-migrated serving restores the outage
the mechanism removes ([architecture](architecture.md#stored-value-migrations)).
The way out is forward, not back: the per-row transactions commit as they go, so
once a row has moved the previous build cannot decode it either. Three things
follow. An entry lands only after being run against a **copy of production
data**, not just CI: the bot's lightbulb v2→v3 migration crash-looped
69 times in production while CI stayed green ([testing](testing.md#traps)).
Its [post-deploy](post-deploy.md) section is deleted only once **every**
long-lived database answers 0 — beta included; prod-only proof strands beta on
the old values with nothing left in the tree to re-apply. And the row count must
be bounded, tens to low thousands: a pre-serve migration extends deploy downtime
by its own runtime, so a corpus-scale rewrite stays a post-deploy script. It is
the only thing besides the schema load allowed ahead of serving, and its guard runs
on the relaxed batch timeout — under the 30s request guard a cold-cache scan
would fail startup rather than slow it.

**Changing an existing index in the schema file needs an explicit `DROP INDEX IF
EXISTS` of the old name.** The file is applied at every startup with `CREATE …
IF NOT EXISTS`, which is a no-op for any name a live database already holds: the
edited definition takes effect on fresh databases only while production keeps
the old one. **`mise run index-drift`** catches it: it applies the previous release's
schema then the current one to a scratch database, the current one alone to
another, and fails on any index the two disagree on — an edit without its drop, or
a removed index left behind. It runs in CI on the backend job and in
`mise run test-backend`. The consent index stayed keyed on (user, client)
in production for as long as it took a member to run the Discord bot on a second
event. Give the replacement a **new name** so the drop is a one-time no-op and
the create stays idempotent rather than rebuilding the index on every start.

**An index whose build reads the tournament corpus never goes in `schema.sql`.**
The schema load runs before serving, under the database's 15 s `statement_timeout`,
and a plain `CREATE INDEX` blocks writes to `objects` while it builds. The cold
read of the 25 MB finished-tournament corpus alone took 6.4 s on an idle disk in
November 2026, and a disk spell multiplies that. Such an index goes in
`schema_concurrent.sql`, which a boot task applies after serving starts, statement
by statement, `CONCURRENTLY` and untimed; the reader runs without it until it lands.
A concurrent build cut short — a restart mid-build — leaves an invalid index that
`IF NOT EXISTS` would skip forever, so the task drops an invalid one of the same
name first. `mise run index-drift` applies both files.

**A backend-first deploy is safe by design**: an unknown snapshot type is counted
toward the `eof` total and ignored. Do not "fix" that by counting only recognised
types ([sync](sync.md#adding-a-new-object-type)).

**An already-installed beta PWA keeps the production icon and name until it is
reinstalled.** The manifest is read at install time, so resolving beta's identity
before first paint reaches new installs only; every phone that installed beta
before this shipped still shows a crimson mark reading "Archon" on the home
screen. Everything served rather than installed — the rail chip, push
notifications, link previews — still reads beta correctly.
There is no way to re-prompt an install from the page, so this is recorded, not
solved — a beta user reporting two identical icons is asked to reinstall
([design](design.md#beta-identity)).
