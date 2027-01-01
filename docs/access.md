# Access

Who may do what. This is *authorization* — a separate axis from the *visibility*
levels in [sync](sync.md#access-levels), which compute what each viewer receives
from the same roles.

Every authorization rule lives once, as data, in `engine/src/permissions.rs`:
`CAPABILITIES` (what each authority takes) and `ROLE_APPOINTMENTS` (who may grant
each role). **A matrix change edits a row there and nowhere else.** The backend
(`permissions.py`, a thin marshalling adapter with no logic, each route keeping its
own 403 detail), the frontend (`lib/engine.ts`, UX-only) and the Discord bot are
all callers. **No role literal
outside the engine may decide access**, and the backend remains the authoritative
enforcement point — checks run at both layers.

## Capabilities

Scope: **global** = anywhere; **own country** = the actor's `country` equals the
target's or the resource's, and the actor must have one; **organizer** = the actor
is listed on the tournament or league. IC holds every capability globally and is
omitted from the rows below.

| Capability | Who, besides IC |
|---|---|
| `sponsor_member`, `create_tournament` | NC, Prince — global (a visiting official can sponsor abroad) |
| `edit_member_profile` | NC — own country; the member themselves |
| `manage_vekn`, `mark_deceased` | NC — own country |
| `list_non_member` | NC, Prince — own country (the user's country; a countryless one, any NC or Prince) |
| `export_members` | NC, Prince — global |
| `merge_accounts` | NC — own country (same-country or countryless VEKN-less, roleless duplicate into a same-country member holding no elevated role: `IC`, `NC`, `Ethics`, `Rulemonger`, `PTC`, `DEV`) |
| `delete_member`, `anonymize_member`, `delete_finished_tournament`, `force_unlock_tournament`, `manage_promos`, `run_admin_sync`, `promote_link_global`, `set_archival_results` | nobody |
| `moderate_link`, `promote_link_national` | NC — own country |
| `add_link_for_member` | NC, Prince — own country (the member's) |
| `organize_tournament` | NC — own country; explicit organizer |
| `manage_leagues` | NC, Prince — global (create a league; the creator is its organizer) |
| `edit_league` | NC — own country; league organizer (needed on a Meta-League too, to nest a league under it) |
| `issue_restricted_sanction`, `lift_restricted_sanction`, `modify_sanction`, `delete_any_sanction` | Ethics — global |
| `issue_tournament_sanction` | Ethics — global; tournament organizer |
| `lift_tournament_sanction` | Rulemonger — global; NC — the tournament's country |
| `delete_organizer_sanction` | tournament organizer, while the tournament is unfinished |
| `view_sanction_reason` | Ethics, Rulemonger — global; NC — the tournament's country; tournament organizer; the sanctioned member |
| `record_promo_intake`, `view_full_promo_ledger` | NC — global (the inventory chain is not country-scoped) |
| `manage_oauth_clients` | DEV — global |
| `manage_nda` | PTC — global (request, upload, view and download playtest NDA records) |

`moderate_link` and `promote_link_national` scope on a **community** link's
listed `countries` — an NC of any listed country moderates it, while a
worldwide link (empty `countries`) is IC's alone. National pins are held per
country in `pinned_countries`: an NC pins or unpins a link in their own
country's scene only, including any non-hidden content link, while moderating a
content or personal link keys off its owner's country
([architecture](architecture.md#community-links)).

`set_archival_results` is IC-only rather than organizer, because the rows it
applies to have no real organizer: a TWDA reconstruction has none at all, and an
import's is whatever upstream claimed. Invalidation authority is IC's anyway (9.4).

Correcting a mistaken identity in an event (`ReplacePlayer`) is the organizer's,
not account surgery like a merge: it moves only what the organizer can already re-enter by
hand on a Finished event, and it never touches either member's account.

`list_non_member` is a display rule, not a sync one: every user still reaches
every member, and a non-member's profile link and the organizer's add-player search
stay open, so an official sponsoring abroad still finds them. The members directory
lists only users holding a VEKN ID; the officials' "No VEKN" toggle swaps that for
the non-members the viewer holds this capability over, and a name search lists them
beside the members, marked No VEKN with a Sponsor link to their profile. A
countryless one is in no official's country — signup collects none — so every NC
and Prince holds it, or a Prince could not find a new player to sponsor.

`export_members` is display-only too: the CSV is the filtered directory as the
viewer's device holds it, so its contact columns carry exactly what the viewer's
[sync level](sync.md#access-levels) delivered — every member for IC, the NC's own
country, and elsewhere only the contacts NCs and Princes publish. Its sanction
column names the suspensions and probations currently barring registration.

Two rows carry a security rationale. `merge_accounts` restricts an NC to merging a
same-country or countryless VEKN-less, roleless duplicate into a same-country member
holding no elevated role (`IC`, `NC`, `Ethics`, `Rulemonger`, `PTC`, `DEV`) — a merge
**unions both accounts' roles** and migrates logins, so requiring a roleless duplicate
prevents landing a role through a shell account and barring elevated survivors prevents
an NC from taking over a governance account. `sponsor_member` is a single capability
covering both minting the member and issuing the VEKN ID — splitting them invited
the two halves to drift.

`manage_vekn` also covers correcting or clearing a member's recorded sponsor. It
is not `sponsor_member`: sponsoring abroad is open to a visiting Prince, but
rewriting who co-opted a member is the record-keeping of the member's own country.

**Appointments** — NC grants **Prince** in their own country; PTC grants **PT**;
**Judge** and **Sheriff** are nobody's — the [judge directory
sync](vekn.md#judge-directory) writes them, and a hand grant would be undone by its
next run; everything else is IC's. **A target
must hold a `vekn_id` to hold any role**, and **granting PT requires an NDA on
record** ([architecture](architecture.md#nda-records)) — a grant, not a hold: a
target already holding PT is being revoked, so grandfathered holders (role
predates the NDA workflow) keep the role and stay revocable. The NDA fact lives
off `User`, so callers pass it into `can_change_role` explicitly (`has_nda` on
the target context, absent = false).

Rules carrying a precondition the table cannot express keep a resolver beside it:
sanction level, tournament state, a target's own roles (`can_change_country`,
`can_merge_accounts`), the target's NDA record (PT), and the `open_to_country_princes`
league flag.

**Every write of an existing member's roles goes through `accounts.save_member`**,
which resyncs the member when their access fingerprint moved and re-pushes their
Discord Linked Roles when the pushed metadata moved — Discord has no periodic
reconcile. A merge or a detach carries the Discord token to the account the human
keeps and re-pushes from there. Creation writes roles plainly: a new uid has no
session and no token. A script's resync reaches nobody, since sessions live in the
app process; its member catches up at the next connect handshake.

## Authentication

Every method issues JWT access/refresh token pairs — short-lived access,
longer-lived refresh. OAuth tokens are a separate `oauth_access` type with scope
restrictions.

**No frontend code builds an `Authorization` header except `authorizedFetch`**,
which attaches the bearer and, on a 401, refreshes once and retries — the recovery
a member needs when the app has sat open past the access token's life. Two calls
stand outside it and must: the refresh request, which posts the refresh token in
the body and cannot lean on the wrapper it exists to repair, and the magic-link
request, which attaches the bearer only when linking an address to a signed-in
account. The sync transport authenticates by query parameter instead
([sync](sync.md#credentials)) and is a separate door on purpose.

**Tokens are signed asymmetrically — EdDSA (Ed25519), never a shared secret.**
The app holds the private half and is the only process that can mint; every
verifier, the [public API](public-api.md#auth) included, holds public keys only,
so the internet-facing read service cannot forge a first-party session for
anyone. Both processes refuse to boot outside development on the keypair
`jwt_config.py` derives from a seed of its own — an unconfigured key is a
*working*, publicly-known key, so that guard is the whole of the separation
([hazards](hazards.md#two-implementations-of-one-gate)).

Every token names the surface it is for in `aud` — `archon` for the app,
`archon-api` for the public API, both for an `oauth_access` token, which is
attribution on either — and carries its signing key's `kid`, a digest of the
public half. A verifier holds a set keyed on `kid`, so a rotation is: hand the app
a new private key and leave the retiring public one in `JWT_PUBLIC_KEYS` until the
last token signed with it has expired. Dropping it instead is how every live
session is invalidated on purpose.

| Method | Notes | Key files |
|---|---|---|
| Email + password | login, and change from the profile — `POST /auth/me/password` rewrites the credential on the session alone; no route creates the credential but the magic link, so every new email login proves its address | `routes/auth/email_password.py`, `routes/auth/profile.py` |
| Magic link | signup, password reset, invite; the link stays valid until the password is actually set, not merely verified | `email_service.py` |
| WebAuthn / passkeys | FIDO2; four endpoints — `register/{options,verify}` to add to an existing authenticated account, and `create/{options,verify}` unauthenticated to create a new user | `passkeys.svelte.ts` |
| Discord OAuth | `GET /auth/discord/authorize` (`?link=true` attaches the Discord ID to the authenticated user) → callback; login matches by Discord ID, then by the Discord email when verified (see [the email of record](#the-email-of-record)), or creates a user; every sign-in stores that verified email and the Discord username on the Discord auth method | `routes/auth/discord.py` |
| GitHub OAuth | **link-only**, not a login method; stores `github_login`/`github_id` on User (full-only), used to @-mention a reporter on their feedback issue | `routes/auth/github.py` |

**Password, passkey and Discord login honour `/login?redirect=<path>`** (magic
link never returns to `/login` and drops it) — same-origin paths only
(open-redirect guard), checked in the login page's `successTarget()` and
again at the Discord authorize entry point, which carries the path through the
OAuth state and back onto the callback's `/login` URL. The consent page sends
its own path and query there, so a third-party OAuth login — the Discord bot's
`login_hint=discord` links included — resumes the authorization after login.

**A member holds any number of passkeys and Discord logins**, listed on the profile
with Add and Link always offered. `DELETE /auth/me/methods/{uid}` removes one;
an email login is not removable, and **the last remaining method is refused
server-side** ([hazards](hazards.md#consumers-that-must-move-together)).

**`discord_id` and `contact_discord` name the Discord last signed in with**, set
together at every Discord sign-in, and a merge
takes both from the same side. Removing that Discord re-points both at the
remaining Discord login used most recently, or clears them; a login recorded before
usernames were stored leaves `contact_discord` empty until its next sign-in. The
Linked Roles token records the Discord it was minted for and is dropped with it, so
a remaining Discord pushes no roles until it signs in.

**`/login?mode=signup` opens the signup tab**; the page otherwise starts on login,
so a "sign up" link without it lands the reader on the wrong one.

**Magic-link lifetimes are per purpose**: 15 minutes for signup and password
reset, 7 days for an invite — its recipient did not ask for the email and has no
reason to be watching their inbox. Clicking any of them mints a separate
10-minute window to submit the password.

**The landing page keeps the token in its URL until the password is set**, the
client half of the rule the server already keeps: verifying does not consume the
`magic:` token, so a page that reloads before the form is submitted re-verifies
and mints a fresh window. Scrubbing it on verify instead strands that reload on
"Link invalid" — and a reload there is not hypothetical
([hazards](hazards.md#deploy)).

**A password change needs the session, not the current password.** The link is
how an address is *verified*, so a member with no email credential still sets
their first password by link; changing an existing one is a session-only
act. Demanding the old password would guard one door while
`passkey_register_options` beside it mints a permanent credential on the same
bare session, and refresh tokens are stateless, so neither route evicts another
session.

An expired or already-used link routes to `/login?recover=1`, the reset form under
wording that fits someone who has never had a password. That is the invited
member's way back in: a member created with an email address carries a contact
address and no login of any kind, and the `reset` purpose creates the login on
exactly that basis. A one-click resend is not buildable — an expired transient
token is gone from storage, so the server cannot recover the address to resend
to, and for the same reason the page cannot tell which purpose the dead link
served. That is why its copy names the signup tab for the one case a reset
cannot serve: a signup link that expired before any account existed.

### The email of record

`contact_email` is the account's address of record, not an address the member
chose to publish — its name reads the other way round. It is what the account
merge carries to the survivor, what a `reset`, a magic-link signup or a first
Discord login with that verified address lands on when the account has never had
a login, and where the invite is sent. It becomes a published
address for exactly two roles: an NC's or Prince's row carries it into the member
projection in plaintext and into the public one base64-cloaked, a harvester
speed-bump rather than access control. Every other member's reaches only the
holder and full-access readers, and no `api` projection carries it at all. It is
not what `profile:email` hands a client either: that is a *verified* address,
because the client keys accounts on it.

**An NC or Prince keeps at least one channel** — the address of record, a phone,
or a linked Discord login (`discord_id`). `PATCH /auth/me` refuses a clear and
`DELETE /auth/me/methods/{uid}` refuses unlinking the last Discord when it would
leave none; a role holder who already has none is not blocked, only warned on the
profile, which also nudges a holder of a single non-Discord channel towards Discord.
Every other member is told their contact reaches only them, IC and their country's
NC.

**Case is folded at the lookup for the address of record and the Discord
email.** Both are compared `LOWER()` on both sides in SQL, so a row keeps whatever
case its writer supplied and no caller has to think about it. An email **auth
method's** `identifier` is lowercase by database constraint instead, and
`get_auth_method_by_identifier` folds the address it is handed.

**A member is found by address in three places, in order**: a verified email login's
address, the verified email Discord last reported for a linked Discord login, then
the address of record — the last only on an account that has never had a login.
The Discord email is kept on the auth method, never projected, so a member who
first signed in by Discord gets that account back from a magic-link signup, a
registration import or door-dedup with the same address. A deleted account matches
none of them. The address of record is self-editable and never verified, so
letting it claim an activated account would hand a stranger's first login to
whoever typed their address into a profile.

A `+tag` subaddress is deliberately not canonicalized: this is the address we
actually send mail to, so folding `a+vtes@x.com` to
`a@x.com` would aim that mail at a mailbox the member may not own, and would
turn two distinct people into one 409 at the door.

## OAuth2 provider

A full RFC 6749 / RFC 7636 (PKCE) implementation for third-party API access.

`/oauth/token` takes the RFC's `application/x-www-form-urlencoded` body or a JSON
body with the same keys, whichever the client sends. The JSON form came first and
the Discord bot still uses it; the form encoding is what every third-party OAuth
library reaches for, so refusing it made the endpoint non-compliant for exactly
the audience the daemon grant exists to serve.

`/oauth/authorize` answers with `{"redirect_url": …}` on every path that ends in a
navigation — consent already on file, approval, denial — and never with a 302. The
consent page holds a Bearer token, so it reaches the endpoint through `fetch`, and a
fetch cannot read `Location` off a redirect: `redirect: "manual"` yields an opaque
response whose header list is empty. While the auto-approve path returned a 302 the
page navigated to the empty string, which reloads the consent page, which calls
`/authorize` again — a returning user looped forever instead of reaching the app.

Endpoints `/oauth/{authorize,token,revoke,userinfo}`; `GET /oauth/consents` lists
authorized apps; `DELETE /oauth/consents/{client_id}` revokes consent and
immediately revokes live tokens for that client, across every event it holds; and
client CRUD plus secret regeneration under `/oauth/clients` (IC or DEV). The five
`/oauth/clients` routes are **first-party session only** like the consent
endpoints, rejecting OAuth tokens with 403 — the role gate alone would let an app
a DEV or IC member signed in with `profile:read` deactivate that member's clients
and read a regenerated `client_secret` out of the response.

`POST /oauth/revoke` (RFC 7009) is how a client hands a pair back without sending
the user to their profile page. It takes the token itself rather than a jti, and
revokes the **whole rotation lineage** it belongs to — either half kills the other,
and a rotated chain dies with it. Expiry is not verified on the way in, so an
expired access token still names the live refresh sibling handed back with it.
Past client authentication every answer is 200 — unknown, malformed, expired or
another client's token alike — so the endpoint is no oracle for which tokens
exist; only a bad client secret (401) and a missing `token` (400) fail. Consent
survives: revoking tokens is not revoking the grant, which is
`DELETE /oauth/consents/{client_id}`.

Scopes: `profile:read` (limited to `/oauth/*`), `profile:email` (the same
plus the member's verified address) and `event:run` (one named tournament, or
identity only when it names none — below) delegate a *user's* authority;
`api:read` delegates nobody's and is refused at `/authorize` for that reason — it
is the daemon grant's scope and only that, and the only audience for a member's
standing suspensions and probations outside the app
([public-api](public-api.md)). What a client learns about the member
and what it may do as them are separate axes, so `profile:email` includes
`profile:read` but sits under no `event:run`: an app that runs events gets no
address unless it also asks for one. Both `/authorize` verbs refuse a scope the
client was not registered with — the consent page is not a way around
registration.

**An owner edits a client's scopes and redirect URIs** (`PATCH
/oauth/clients/{client_id}`) under the registration rules, but not its name.
Removing a scope takes it back from every member at once: it is stripped from
each consent — a consent left empty, or naming an event without `event:run`, is
deleted, since it can never match an authorize request again — and every token
carrying it is revoked, which kills whole lineages because a lineage keeps one
scope set. Both are needed: a refresh re-issues the
token's own scopes, and a kept consent would re-grant the scope with no page
shown. The code and refresh grants also refuse a scope or redirect URI the client
no longer holds, closing the window of a code or refresh in flight across the
edit, and the public API refuses a daemon token once its client drops `api:read`.
A deactivated client leaves its owner's list but keeps its row, which members'
consents and token records still name.

**`profile:email` is registered with a purpose.** Registering it requires a
statement of what the client does with the address, and the consent page shows it
under the scope. An edit cannot reword it while the client holds the scope, since
members consented to that wording; dropping the scope clears it. `/oauth/userinfo` then adds `email`: the address of a verified
email login, else the verified address Discord last reported for a linked Discord
login, and absent when there is neither — never [the address of
record](#the-email-of-record).

### Event access is per event

**`event:run` is granted for exactly one tournament.** The authorize
request carries `tournament=<uid>` beside the scope, the consent page names the
event to the user, and the grant is stored and keyed on the triple
**(client, user, tournament)** — a returning user gets a one-click approve for
each new event and never a silent cross-event auto-approve.

**A request naming no tournament is not refused — it yields an identity-only
token.** That token carries `event:run` with no `tournament` claim, answers
`/oauth/userinfo`, and reaches no event at all, its holder's own included: the
middleware treats a missing claim exactly as it treats a missing scope. It is how
an app that runs events signs a member in before there is an event to name. There
is no unscoped regime for *running* one.

The tournament rides the JWT as its **own `tournament` claim, never as a member
of `scope`** — the scope string round-trips through the `OAuthScope` enum on
refresh, and a uid is not an enum member.

**A grant dies with its event.** `/authorize` refuses a `Finished` tournament and
refresh refuses one too, so the relationship ends structurally rather than by
anyone remembering to revoke. Within the last access token's hour the actor could
otherwise revive the event, so `ReopenTournament` is barred for OAuth actors;
every other action the engine already state-gates.

`DELETE /oauth/consents/{client_id}` revokes the app, meaning **every** event it
was granted; `GET /oauth/consents` answers one row per event, and the profile
page folds them into one card per app.

**`/oauth/authorize` is first-party session only**, both verbs, like the consent
endpoints and for the same reason: `/oauth/*` is otherwise reachable with a
scoped token, so a client could POST its own approval for a second event and key
itself a consent no one ever saw a page for.

#### The allowlist

Enforcement is an **allowlist**, in `middleware/auth.py`: a route added anywhere
else in the app is refused until it is named here.

| Reachable | |
|---|---|
| `/oauth/*` | the grant's own lifecycle |
| `/api/tournaments/<the token's uid>/…` | minus the barred sub-routes below |
| `POST /sanctions` | body `tournament_uid` must equal the token's — a path gate cannot see a body, so the match is in the handler |
| `GET /sanctions/reference` | engine-owned, public anyway |
| `/stream?tournament=<the token's uid>` | the scoped stream, [sync](sync.md#the-sse-endpoint) |

Everything else 403s — `/snapshot` and the unscoped `/stream` above all, which
would hand a third party the granting organizer's whole corpus, private decks
included. `POST /vekn/claim` matters as much: it answers with a **first-party**
token pair for the merged uid, so reaching it turns a delegated grant into a
full session.

**Barred inside the token's own tournament**, whatever the user may do: delete,
`organizers` add/remove, the offline-lock family (`go-offline`,
`go-online`, `force-takeover`, `force-unlock`, `sync-offline`), and the two bulk
door routes `qr-checkin` and `archon-import`. These are the infrastructure of
owning an event, not of running one — and the door routes admit a roster wholesale
rather than a player at a time, which a delegated app has no business doing.

`GET /api/tournaments/{uid}/decks` is the delegated read a play platform needs
once a round starts — [sync](sync.md#delegated-third-party-reads).

**This allowlist is published**: the public API reference lists what it admits as
the Member API endpoints, so widening or narrowing it changes a third
party's documented boundary. `check_event_run_coverage.py` fails the build when
the two disagree, which is what keeps the reference from quietly lying
([public-api](public-api.md#documentation)).

Security: PKCE S256 required, Argon2-hashed client secrets, refresh-token rotation
with a revocation chain, single-use authorization codes, consent persistence, a
`revoked` flag on access tokens honored by the auth middleware, and the asymmetric
signing above — a daemon token is verifiable on the API and mintable only by the
app. The two proxied endpoints that run an Argon2 verify per request,
`/oauth/token` and `/oauth/revoke`, carry their own rate-limit zone on the API's
vhost rather than the generic read one ([public-api](public-api.md#deployment)).

### The daemon grant

`grant_type=client_credentials` on the same `/oauth/token`, for a third party with
no user to act for. The client authenticates with its own secret and gets a
one-hour `oauth_client` JWT carrying `client_id` and `api:read` — and **no
`oauth_tokens` row**, deliberately: that record's `user_uid` is non-optional and
the app's middleware unconditionally resolves a User from a token, so the type
never touches either. The main app rejects an `oauth_client` token by
construction — it knows two token types and this is neither — and the
[public API](public-api.md#auth) accepts it, checking that the client is `active`
and still holds `api:read`, which is therefore the whole of revocation. There is
no refresh token: mint another.

A client registered for `api:read` alone needs no `redirect_uri`, since it never
sends a browser anywhere. The public API also accepts a user's `oauth_access`
token, at any scope and with the same answer — a user token is attribution, not a
different permission.

## VEKN identity

A `vekn_id` is what makes someone a member rather than a visitor: it is the gate
for the `member` access level, for holding any role, and for tournament
participation ([domain](domain/tournament-rules.md#eligibility-and-materials)).

A uid carrying a `vekn_id` is **never re-keyed and never soft-deleted** — the
immovable-uid invariant, which `soft_delete_user` enforces by refusing. Claim,
sponsor, link, abandon, force-abandon, merge and detach are all
[architecture](architecture.md#account-surgery). A link that would displace a
holder sharing an address with the target is refused and sent to Merge Accounts, so
Link VEKN ID never moves one person's logins between their own accounts.

## Deployment gate

Production nginx proxies **only an allowlist of path prefixes** to the backend:
`/api`, `/auth`, `/oauth`, `/vekn`, `/sanctions`, `/admin`, `/snapshot`, `/stream`,
plus the legacy `/tournament/<uid>/display.html` redirect.
A new route under an existing prefix is fine; **a new top-level segment 404s in
production while passing dev CORS and tests**.

The public API's vhost is a second, tighter allowlist of the same kind. A new
streaming route passes it under `/v1/`, but must declare the stream budget or it is
throttled as a single-row lookup — [public-api](public-api.md#deployment).
