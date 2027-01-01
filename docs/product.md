# Product

Archon is an offline-first PWA for running VTES tournaments and managing VEKN
membership. It replaces a legacy spreadsheet-based system with a mobile-friendly
tool that works in venues with poor connectivity.

**Core value**: an organizer can run a full event from their phone with no
internet, and results sync when connectivity returns.

**Out of scope by choice**: card rulings, a rules engine for the card game
itself, replacing the rulebook, and money handling beyond a payment status — see
[principles](principles.md#product). Organizational data is published to third parties,
read-only and under VEKN IDs rather than names; a member's verified email reaches
only an OAuth client the member consents to give it to.

## Who uses it

**Organizer / judge** (primary). A Prince, NC or IC running anything from an
8-player local event to a 100+ player continental championship, on a phone, under
time pressure, sometimes while playing. Organizers and judges have identical
permissions inside a tournament; an event can have several organizers, all equal,
with no head-organizer distinction. Pain points the app exists to remove: manual
seating calculation, VP validation errors, slow check-in, re-entering data when
the connection drops.

**Player**. A VEKN member on a phone: register, check in (including by QR), see
their table and seat each round, report their own table's VPs, watch standings,
upload a deck, view rating and history.

**VEKN officials**. NC manages Princes and national organized play; IC/Admin runs
the global organization. NC and IC implicitly act as organizers on tournaments in
their country; a Prince does not — it is a city-level role without that
oversight. Judge-call broadcasts reach the explicit tournament organizers only,
since they are the ones physically present.

VEKN judge certifications (Judge, Sheriff, Rulemonger)
are profile titles. They appear on member profiles and grant no extra power in
tournament management. Judge and Sheriff follow the VTES Exams judge directory
([vekn](vekn.md#judge-directory)); Rulemonger is appointed in the app.

Who may do what: [access](access.md).

## Capabilities

**Auth and accounts** — email+password, magic link (signup / reset / invite),
passkeys, Discord OAuth plus Linked Roles, GitHub link (link-only, used to
@-mention a reporter on their feedback issue), JWT sessions with refresh.

**Members** — profiles with contact and socials, avatar upload, VEKN ID
claim/sponsor/link/abandon/force-abandon, a play record of the events played — with win rate (wins / events), GW and VP
per game, filterable by rating category and to the trailing 18 months — followed
by the events the member organised (any state, VEKN-synced ones included, shown
to members since organisers are member-level data), the role
set (IC, NC, Prince, Judge, Sheriff, Rulemonger, Ethics, PTC, Playtester,
DEV), playtest NDA click-to-sign with sealed-PDF records gating the PT role and
retrievable by the member from
their own Account tab, account merge (IC globally; NC for own-country duplicate cleanup), cooptation tracking with the
sponsor correctable by IC or the member's NC, privacy-filtered directory of VEKN
members (non-members only to the officials of their country, or to any official
when they have none,
[access](access.md)) showing a viewer with a VEKN ID each member's last-active date — their latest
finished event played or organised, which the public projection does not carry —
with a filter for officials to those with none in the
trailing 18 months, and a CSV export of the filtered list, date included, for
officials, in-memoriam flag for deceased members,
IC-only irreversible anonymization of a VEKN member, who then reads "Anonymized
member" wherever a name appears.

**Tournaments** — full config, the Planned→Registration→Waiting→Playing→Finished
state machine with reopen, registration and check-in, simulated-annealing seating
over nine priorities including staggered seatings for impossible player counts,
VP entry with oust-order validation, automatic GW/TP, judge override, standings,
finals qualification and toss, seating edits, round and tournament reopen/cancel,
delete, roster CSV export carrying each player's name, VEKN id, country and
region. The tournaments page leads, for an organizer, with a warning listing their
events with rounds played and never finished whose declared Finish, or Start when
none is declared, is two or more days ago, each linking to the event to finish it;
a scored final left open finishes by itself a week later. Details: [tournaments](tournaments.md).

**Open rounds** — a non-VEKN house format gaining traction online: each player
plays up to `max_rounds` rounds of a continuously-run pool, so the event may run
more total rounds than any player plays. Optionally self-organized, where players
seat their own 4–5 pod. Never rated.

**Decks** — the card database in IndexedDB; upload by paste (local, offline),
deckbuilder URL (VDB / VTESDecks / Amaranth, backend-proxied, online only) or QR;
Rust parse and validation; Markdown-rendered comments shown under the deck's name
(filled from the deckbuilder's description on link import, noise stripped per
[vekn](vekn.md#outbound), and written to the TWDA entry) plus a separate
Markdown-rendered tournament report shown below the decklist in Archon and
excluded from TWDA exports — both editable by the owner and by an organizer
wherever they may replace the deck, with a post-finish nudge for the winner when
their deck has neither yet; a
typed designer credit the owner alone moves, whose anonymous setting withholds the
owner too; a private flag, the owner's or an organizer's, that holds a submitted
deck out of publication, the winner's excepted; a log of which organizer opened
which player's decklist during the event, shown to the organizers and to the
deck's owner; decklist-required enforcement with override; multideck decks stamped
with the round they were played in and locked by that stamp; post-tournament
upload; visibility by `decklists_mode`; automatic TWDA pull request on finish.

**Sanctions** — event-level (Caution, Warning, Standings Adjustment,
Disqualification) and VEKN-wide (Suspension, Probation, Ban), with Judges Guide v2
categories and escalation hints. Rules and visibility:
[tournaments](tournaments.md#sanctions).

**Leagues** — league and meta-league, standings modes RTP / Score / GP, an
optional **best N events** cap so each player's standings sum only their top N
tournament results while preserving their total events attended (unset counts
all events), tournament association by league editors or by same-country Princes
when the league opts in, auto-updating standings, organizer Finish action, and a
**league final**: organizers seat the top five of the standings on the league page — the
organizer orders tied players — and enter its result, scored like a tournament
final with seeds from league rank. A finished league crowns that final's winner
Champion, or the standings leader (co-champions on a tie) when no final was
played; the final leaves the standings themselves untouched. A league's start and
finish are plain calendar dates, read against the viewer's own today: the finish
day is the league's last day and already shows it finished, and Finish stamps the
organiser's local today, so the button goes at once whatever the time zone.

**Ratings and Hall of Fame** — server-side rating from the best 8 tournaments in
a trailing 18 months, rating points in finished standings, a rankings page per
rating category with a country filter, narrowed to a city once a country is
picked, where tied members share a rank and the next rank skips past them (1, 2,
2, 4, tied rows by name), and a Hall of Fame, ranked the same way, for five wins
that would have made the TWDA with the winning deck on record
([the rule](tournaments.md#configuration)), stated on the page. A member profile
shows each rating total with the member's worldwide rank in that category — their
row on the rankings page with no country filter — and lists every finished event
the member played — newest first, whatever its age or rating eligibility, with date, country and final place, wins and finals marked and
counted, and the wins behind the Hall of Fame count flagged — each folding open to
its decklist on record. A decklist reaches a profile
only once its tournament is Finished, and to anyone but its owner only once that
event published it *and* it names its owner; your own also lists the events you
won with no decklist attached. The formula and the
standing warning about vekn.net's stored value are [domain](domain/vekn.md#ratings).

**Live-event surfaces** — shared round timer (online only, one global clock,
per-table extra time, client-side countdown), organizer announcements, call for
judge, raffle draws with an optional promo prize, promo catalog and distribution
reporting with an inventory ledger, table rooms, QR check-in, printable seating.

**Web Push** (opt-in) — seating on round start, announcements, judge calls to
organizers, and organizers told when their event finished automatically. iOS requires Add-to-Home-Screen first. Discord-bot notifications serve
online events where Discord is the venue; Web Push serves in-person events. A
dual-audience user may get both for the same event — deliberate, no dedup.

**Social and discovery** — shareable finished-tournament text,
Open Graph crawler stubs for tournaments, leagues, help pages, and the site root, iCal feeds (personal,
country, global), agenda matching with the member's own hide and add overrides,
Upcoming and Past tabs over the list for members (Upcoming holds events dated
today or later plus in-progress ones started within the last two days, sortable
soonest first or newly added; Past holds finished and older unfinished events,
newest first), list
filters including an "and above" rank ladder (league events, then
National, then Continental championships), a start-date window, several
countries at once, and online events included, excluded or alone — a choice
remembered per device like the agenda view, the URL winning.

**Help and feedback** — in-app rulebook, VEKN tournament rules, Judges Guide v2,
Code of Ethics, and player/organizer guides; members with a VEKN ID can
file bug/feature/question reports that become GitHub issues carrying the VEKN ID
only, never name, email or Discord. The form opens from the side rail on any page
and from the top of the Help page — the phone's way in, its bottom bar having no
room — and the issue names the page the member was on, the one they came from when
filed from Help.

## Product behaviors

The rules themselves live in [domain](domain/tournament-rules.md); how the app
implements them, and where it differs, is [tournaments](tournaments.md). What
follows is the app's own behavior, chosen rather than inherited.

**The front door names the app before it filters it.** `/` is a landing page for a
signed-out visitor — what Archon is, and the two ways in: create an account, or
browse events without one. A visitor who already has a session goes straight to the
tournament list. Shape and the decisions behind it: [design](design.md#landing).

**Tournament creation starts from the event, not the fields.** `/tournaments/new`
asks where it is played, which platform (`JOL`, `Lackey`, `Succubus Club`, or
`Unsanctioned`) when
online, what kind of event it is, where the games happen or what happens at the
door, and the deck rules — then hands over the ordinary configuration form
prefilled for that archetype, followed by the steps that need a tournament to
exist first. The plain form stays one click away. Online event pages and list
rows show the platform alongside Online, and `Unsanctioned` events display the
unranked reason immediately. The long-running
open-round archetype is an **open series**, never a league: `/leagues` is a
different object. **There is no payment-tracking flag** — per-player payment
status is always present, and "paid or free" only steers the guidance, so a stored
flag would buy nothing but a hidden column.

**Rounds in parallel is the async-platform archetype.** Every round is live at
once and the same player sits in all of them, because a single round on a
play-by-email platform runs for weeks. It is not `open_rounds` — that flag is the
house format, and parallel seating has never needed it — and it leaves the round
timer off, a clock being meaningless over that span. Starting the next round
merely because a table finished early is possible and is not how the feature is
used.

**The door stays open mid-round.** Check-in is allowed while a round is
`Playing` and enrolls a never-registered player, though on an event with a
registration link only the organizer's check-in does that (below); it records
presence, never seats. Whether a late arrival joins a short table now or waits
is the organizer's call — **the app has no default and must not decide**.
Mechanics and edge cases: [tournaments](tournaments.md#player-states).

**A registration link replaces Archon's sign-up.** An organizer who sells entry
on a ticketing platform sets `registration_url`, and the app then takes no sign-ups
of its own: the engine refuses `Register` and self-`Unregister` on that event, so
the web button, the bot's `/register` and the API close together and the player is
shown the link instead. The organizer's CSV import is how the roster fills, and
the organizer's walk-in check-in stays open — that is how a latecomer, or a row
the import could not match, still gets in, while self-check-in stops enrolling a
stranger who never paid. Nothing is prefilled from the wizard's "collected in
advance, somewhere else" answer: the link is a per-event fact the organizer
supplies, and the wizard only names the field. The same link is what tells the
console the paid list will arrive as a file, so the CSV import — always in the
tools sheet — also stands on the action bar for as long as registration is open.

**The cap never refuses a registration.** Past the venue cap a sign-up lands on a
waitlist instead — barred from check-in until an organizer promotes it — and the
app never reorders that queue itself: it shows registration order and payment
status side by side and the organizer decides, because paid-but-waitlisted against
unpaid-but-registered is venue policy, not arithmetic.
Mechanics: [tournaments](tournaments.md#player-states).

**Decklist vs check-in** — when decklists are required, a player without one is
warned at check-in and the organizer may override and check them in anyway.

**Post-tournament deck corrections** are the owner's: once an event is finished a
player may add, replace, correct or delete any of their own decks, and the record —
publication, the Hall of Fame, the archive — follows the correction.

**Online tournament player display** (frontend only): nickname is the primary
label, with the real name abbreviated to first word plus initials alongside the
VEKN id in parentheses. With no nickname the abbreviation is primary. The
organizer roster keeps the full real name. In-person tournaments show real name
and VEKN id only — the nickname is never shown.

**City names a community, not a street address.** On both member profiles and
in-person events, the city field identifies the local play community — usually
the nearest large city — so organizers and the IC can gauge community size and
turnout. That is why the picker offers only larger cities (GeoNames entries
above 15,000 population); an event's exact location belongs in Address. **A
city is picked from that list, never typed**: leaving the field without picking
keeps nothing, and the field tells a member whose town is missing to pick the
nearest larger one. The backend refuses a member or event save naming a city
without its GeoNames id and takes the name from the id, since everything
downstream is keyed on the id — the Community page's nearest-Prince lookup
among them.

**Visibility during an ongoing event** is organizer-set: standings Private /
Cutoff / Top 10 / Public, decklists Winner / Finalists / All applied only after
finish. These are display defaults, not access boundaries — see
[sync](sync.md#what-members-actually-receive). A deck's private flag is the
access boundary the mode is not: it keeps the deck from everyone but its
organizers, and once the event is finished from them too, the winner's excepted.

## Reference material

The domain the product operates in is compiled into
[domain/](domain/tournament-rules.md) — the game, the tournament rules, judging,
and the VEKN organization — each claim citing its source.

Those sources are the official documents in `reference/`: tournament rules, Judges
Guide v1 and v2, Code of Ethics, the complete VTES rules, game-term translations,
and the rulebook PDFs. They are external artifacts, not ours to edit. The frontend
serves its own help pages from `frontend/src/lib/help-content/`.
