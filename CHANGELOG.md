# Changelog

What changed in Archon, from a player's point of view — one line per change.
Internals, refactors and chrome are left out on purpose.

Written by the `changeset` skill before a release is cut, newest first, and
headed `## Unreleased` until `mise run release` stamps it with the tag and the date.
The app bundles this file and shows each reader the entries they have not seen, so
these are player-facing lines, not developer notes.

<!-- New entries go directly below this line. -->

## v1.8.1 — 2027-01-02

- Succubus Club is now a sanctioned online tournament platform alongside JOL and Lackey.

## v1.8.0 — 2027-01-01

- Online tournaments now carry a platform (JOL, Lackey, or Unsanctioned); unsanctioned tournaments no longer count toward online ratings or the TWDA.
- Decks now support Markdown in comments and a separate tournament report.
- Leagues can now cap standings to each player's best N tournaments.
- Upcoming tournaments can now be sorted by newly added.

## v1.7.1 — 2026-12-16

- Top-5 ties before finals now show a warning with Random toss and Edit toss directly in the tournament action bar.

## v1.7.0 — 2026-12-13

- Community links are now split into Community, Content, and Personal, with multi-country and worldwide channels and a header country switcher.
- Promo distributions and inventory movements now use a searchable, stock-first multi-select picker, with promo lists sorted alphabetically.
- Registered players can now unregister before registration opens, and Drop Out stays visible alongside Scan QR during check-in.
- The screen now stays awake while showing a tournament check-in QR code.
- Member and tournament cities are now always picked from the city list instead of typed freely.

## v1.6.5 — 2026-12-06

- A V5 tournament now refuses a deck holding cards outside the V5 set, and names them.
- Winning decks sent to the TWDA now give the region the archive's way and no longer undo its maintainers' edits.

## v1.6.4 — 2026-12-05

- A National Coordinator can now settle a site two members both list by moving it to one of them.

## v1.6.3 — 2026-12-05

- A community link that stops working now leaves the Community page until it works again, and its owner sees since when.

## v1.6.0 — 2026-12-05

- The Community page has been rebuilt: the main hangouts first, your nearest Prince or NC, and content with previews.

## v1.5.5 — 2026-12-05

- National Coordinators can now merge duplicate accounts in their country.

## v1.5.4 — 2026-11-28

- Tournaments finished without a final now crown the top preliminary player as winner, with no finalists.
- Added the new VEKN Statement on Safe and Welcoming Tournament Environments preface to the in-app Tournament Rules.

## v1.5.0 — 2026-11-28

- Archon no longer syncs tournaments or members with vekn.net, lifting the old limits on round counts and editing.
- Organizers can now replace or swap a mistakenly registered player, even after a tournament has finished.
- New tournaments now default to collecting decklists from all players.
- Organizers can now upload a missing winner's decklist directly from a finished tournament's results.
- Published non-finalist decks are no longer linked to their player on profiles or in the public API.
- Princes can now create leagues.
- Princes can now filter the Members list to see the members they sponsored.
- Member profiles now show worldwide rank beside each rating total.
- Signing up with an email address now uses a magic link instead of a password.
- Fixed forms silently refusing to submit on invalid inputs without showing an error.

## v1.4.0 — 2026-11-08

- Organizers can now cancel a round finished by mistake, and a reopened tournament returns to the round it was playing.

## v1.3.9 — 2026-11-04

- The menu now shows Sign In when you are signed out, and going offline no longer signs you out.
- Online tournaments still running after their start date are no longer flagged as never finished.
- Importing an Archon sheet now brings in the judge-overridden tables listed on its Override tab.
- Officials can now group the promo inventory by promo or by holder.
- Developers can now edit an app's scopes and redirect URIs.

## v1.3.8 — 2026-11-02

- Archon now responds faster.

## v1.3.7 — 2026-10-31

- Leagues can now play their own final and crown its winner Champion.
- Organisers are warned of the tournaments they never finished, and a scored online final left open for a week now finishes itself.
- The play record now shows win rate, game wins and VPs per game.
- The Members list shows when each member was last active, and officials can filter for inactive members.
- The feedback form now opens from every page and keeps your unsent draft.
- The feedback form now tells you how long to wait when you hit its limit.
- Tied members now share the same rank on the rankings and the Hall of Fame.
- Dragging from inside a dialog onto its backdrop no longer closes it.
- A cleared email or phone number now stays cleared on your profile.
- Members and tournaments from vekn.net now land in the right city when the same name exists in several states.
- Secrets of New York and Noites Brasileiras are in, along with the Brujah *antitribu* print-on-demand cards.
- The Anarch and Companion preconstructed decks' cards are now legal in V5, as the tournament rules list them.

## v1.3.6 — 2026-10-28

- The tournament list now has Upcoming and Past tabs.
- The tournament list and the Agenda can show online tournaments only, and remember your choice.
- The rankings can be filtered by city once a country is picked.
- A member's profile now lists the tournaments they organised.
- Officials can now find players without a VEKN ID from the Members search.
- A sanction's full description now shows on the member page.
- Organisers can now replace or delete a winner's private deck after the finish.
- Decks are now published only for players who actually played in the tournament.
- A tournament can no longer be sent back to Registration once a round has been played.
- The Discord tournament channels now show on servers that hide channels by default.
- Fixed league dates shifting by a day and Finish League doing nothing in some timezones.
- Fixed promo reports and raffle prizes failing to save.
- Fixed a tournament page briefly showing ids instead of player names.
- Imported vekn.net tournaments without rounds now show their finals score.

## v1.3.5 — 2026-10-10

- Judge and Sheriff titles now follow the VTES Exams judge directory instead of being granted by hand.
- A round-count change made on vekn.net now reaches the linked tournament.
- Fixed the Community and Members pages staying stuck on Loading.

## v1.3.4 — 2026-10-04

- Card and promo images now stay available offline after an app update.

## v1.3.3 — 2026-10-04

- You can now add and remove passkeys and Discord logins from your profile.
- Any decklist can now be copied as text, ready to paste into VDB or elsewhere.
- Community videos and other content links no longer ask for a country.

## v1.3.2 — 2026-09-29

- The tournament list's rank filter now shows tournaments at that rank and above, league tournaments included, in the calendar feeds too.
- Fixed sending feedback from the app, which failed for most players.

## v1.3.1 — 2026-09-27

- In-person tournaments now have a city, picked from a list for their country and shown on the tournament page.
- Officials can now export the filtered member list and copy members' VEKN ids.
- Archon now opens any page offline, not only the ones you had already visited.
- Winning decks sent to the TWDA now count only the players who actually played.
- Existing tournaments have had their city filled in from the TWDA, their venue and vekn.net.

## v1.3.0 — 2026-09-27

- Organizers can now download a tournament's sanctions from its Tools panel.

## v1.2.9 — 2026-09-26

- You can now search the member list by city, and each member shows their city.

## v1.2.7 — 2026-09-26

- Dropping out of a tournament now asks you to confirm first.
- Links to a tournament on the old Archon now open that tournament here.
- A tab left open while Archon is updated no longer breaks.

## v1.2.5 — 2026-09-25

- The tournament page is tidier: its details fold into one panel, and organizers edit them from a Setup tab.

## v1.2.4 — 2026-09-25

- The tournament list can now be filtered by a date range and by several countries at once.
- Your search text on the tournament and member lists is kept when you come back through the menu.
- A seated player's deck now opens from their seat in the Rounds tab.
- Your profile's tournament list shows your place out of the number of players.
- The IC and a member's NC can now correct or clear that member's sponsor.
- Tournaments created with the old Archon since 2025 no longer show up as held in Palma de Mallorca, Spain.

## v1.2.2 — 2026-09-25

- Winning decks sent to the TWDA are cleaner and follow the archive's own format.
- A pasted decklist that starts with its name, like "Vote Lock", now keeps that name.
- Help texts are shorter, and translations no longer mix up registration and check-in.
- The server now uses much less memory, for fewer slowdowns at busy moments.
- Historic results have been reconciled across vekn.net, the TWDA and Archon.

## v1.2.0 — 2026-09-22

- Your profile now lists every tournament you played, with your deck and place.
- You can hide a tournament from your agenda or add one it missed, and your calendar feed follows.
- Tournament dates now show the day of the week.
- Player names in standings link to their profile, and long names wrap instead of being cut.
- Players see the full preliminary standings as soon as the finals start.
- An official registered to play a tournament now opens it on the player view.
- Tournament announcements no longer pop up an extra notice on arrival.
- Organizers can set the first table number and choose whether each room restarts at 1.
- Organizers can search for a player to find their table and seat in the current round.
- A deck's comment now shows under its name and can be edited.
- Organizers opening your decklist are now logged, and your private deck is hidden from them once the tournament ends.
- A sanction's reason is now shown only to officials, the tournament's organizers and the sanctioned player.
- A member can now be anonymized on request.

## v1.1.7 — 2026-09-15

- Fixed QR check-in, which refused every player with "Authentication required".

## v1.1.6 — 2026-09-12

- Finish Tournament is now in the action bar after two rounds.
- vekn.net no longer reverts a tournament's name or schedule.
- Rankings now show the player count.

## v1.1.5 — 2026-09-11

- You can now change your password from your profile.
- Fixed password reset links sometimes opening on "Link invalid".
- Multiple decklist improvements.
- Various fixes on the Discord bot.
- Promo movements can now record several promos at once.

## v1.1.2 — 2026-09-02

- A disqualification now applies only to the tournament it was issued at.
- Sanctions on a profile now link to their tournament.

## v1.1.1 — 2026-09-02

- Storyline tournaments.
- New front page for signed-out visitors.
- Tournament creation wizard.
- A tournament can now link the platform that takes its registrations.
- The tournament list now filters by championship rank.
- A tournament's players list can now be exported (CSV) with players' country and region.
- When adding a player, an already registered look-alike now shows in the search.
- Fixed TWDA sync.
- A tournament that vekn.net has since removed can now be deleted by its organizer.
- (testing) Playtesters NDA in-app.
- Self-registration over a tournament's cap now joins a waitlist.
- A member's profile is now split into tabs instead of one long page.
- Fixed a number of navigation, sync, and performance issues.

## v1.0.8 — 2026-08-24

- The winner's decklist from a tournament now reaches the TWDA archive.
- Invite links now last a week, and an expired one offers a fresh link.
- A member invited by email is no longer given a second account when they play at a venue.
- A tab that loses its live connection now notices and reconnects on its own.
- The offline indicator no longer claims you are online while the connection is retrying.
- The member and tournament lists load and filter far faster.
- A member created at the tournament desk now syncs to vekn.net.
- The winner reported to vekn.net is now the player who won the final, not the top seed.
- A tournament that ended without a final no longer pays its standings leader the winner's rating points.
- A disqualification recorded on vekn.net is kept when the tournament is imported.
- A registered player who never sat is no longer ranked among the field in an imported tournament.

## v1.0.7 — 2026-08-21

- The seating editor can now add and remove players from the round.
- Announcements and other notifications now read clearly on a phone.
- Sanctions past their 18 months expire on schedule.
- The deck archive picks up new TWDA entries daily.

## v1.0.3 — 2026-08-19

- The location for an event declared in the app is kept (not replaced by the vekn.net Antarctica venue anymore)
- The new-member button is offered only to the officials who can actually submit it.
- Fixed tournament display for logged-out visitors
- Cancelling rounds in a multiple-active-rounds tournament no longer strands rounds.
- Fixed an issue that prevented resolving some tie situations for finals seeding.
- Copying a tournament's results works offline.
- The Community page has been reworked: easier to curate, clearer display for all links.
- Search finds names with accented or crossed letters: typing "Pawel" now finds "Paweł".
- Escape closes every dialog.
- Fixed display issues on an installed phone app.
- The TWDA has been fully added, and the Hall of Fame recomputed based on it.
- Every tournament now has a short link of its own — `/t/CODE`. VEKN event IDs will outlive vekn.net this way.

## v1.0.2 — 2026-08-10

Covers v1.0.0 → v1.0.2.

- The tournament organizer console has been redesigned: the immediate actions more accessible, everything else moved into the Tools sheet, and the players tab is more compact.
- Check-in stays open once a round has started, so a latecomer can be added more easily.
- Dropping a player out is reversible.
- A judge playing at a table counts as a player at that table.
- Printed seating sheets show real names.
- Round count and open rounds are set on the create form, since VEKN fixes them when the event is created.
- Judge and Judgekin ranks lost in the move to Archon v2 are restored — 64 members.
- Your rating history shows where you finished in each tournament, over how many participants.
- Judge override made more accessible in odd VP cases (eg. Life Boon).
- Fixed rating points display - it now matches the ones on the profile.
- Limited National and Continental championships count as championships
- Member and card search were too slow, they are instant now.
- 423 tournaments whose end date fell before their start date are corrected
- A migrated tournament whose results had never reached vekn.net was unstuck and pushed.

## v1.0.0 — 2026-08-07

Archon v2 replaced the original app at archon.vekn.net. Accounts, tournament
history, leagues, sanctions and ratings all carried over. Sessions did not:
**everyone needs to sign in again** — Discord login unchanged, email logins need to reset password.

**Running an event**

- Offline mode: run a whole event with no internet at the venue, and it syncs back when you reconnect.
- Seatings and scores appear on every player's phone as they happen, with push notifications — no refreshing.
- One synchronized timer across all tables.
- Players can call a judge from their table.
- Announcements pushed to every player's screen.
- Table rooms: in a multi-room venue, seatings tell players where to go.
- Staggered rounds handle 6, 7 and 11-player tournaments transparently.
- Promos and raffles: track promo distribution and draw prize winners.
- Entry fees tracked with one click per player.

**Showing off an event**

- Tournament banners and social cards, so a shared link looks right on Discord, Facebook and Reddit.
- A personal agenda, and calendar feeds anyone can subscribe to.
- Standings visibility: keep them private, show the finals cutoff score, the top 10, or go fully public between rounds.
- Decklists editable in the app and published as the winner's, all finalists' or all of them — and sent to the TWDA automatically.

**Community**

- Community tab: forums, Discord and WhatsApp groups per country, plus an officials directory.
- A Hall of Fame, and live rankings filterable by country.
- Rulebook, tournament rules and judges guide in the app, with shareable links down to a single paragraph.
- Five languages — English, French, Spanish, Portuguese, Italian — plus light and dark themes.
- Send feedback from the Help section without leaving the app.
