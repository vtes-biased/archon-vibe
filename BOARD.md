# Board

A list designed to shrink. **The goal is zero.** Completion is deletion — there is
no closed state, no archive; git history is the record and `git blame` knows a
line's age.

**Order is priority.** Ranking rules, applied top to bottom when two unrelated
lines compete:

1. user-reported defects
2. correctness
3. blocking work and useful refactorings
4. polish
5. new capability

**Hard limit: 15 lines.** Adding a sixteenth forces a drop or a promotion to the
docs. **No waiting state**: work that waits on a date or an outside trigger is in
[WATCH.md](WATCH.md), and returns through `/intake` when its trigger fires.

**Every line must be completable** — if "done" cannot be stated, it is a subject:
promote it to a [docs](docs/index.md) page and delete the line. Context lives in
the docs; asks live here. Bulky context for an in-flight line goes in
`board/<slug>.md`, deleted with the line.

An accepted line is committed on its own at intake; its deletion rides the commit
that completes it.

- Stop the routes that require a member from masking the token's real refusal: an OAuth token outside its reach answers the middleware's 403, and an expired or revoked token its own 401, instead of a blanket 401 "Authentication required" (reported by Meia Lua's developer, whose identity-only `event:run` token got a 401 on event creation). Done when an identity-only `event:run` token creating a tournament gets 403 "This token names no event", an expired token gets 401 "Token expired", an anonymous request to a public read still answers as anonymous, and a boundary test in the OAuth tournament-scope tests pins the first case; no docs change, `docs/access.md` already states the 403.
- Upgrade production from Ubuntu 24.04 to 26.04 LTS, rehearsed first on a local OrbStack Ubuntu 24.04 machine since beta runs Debian, in a window the owner picks, PostgreSQL staying on 17: the codename-keyed apt repos (PGDG, Fluent Bit) re-pointed to `resolute`, PostgreSQL 17 the only cluster, every unit back after the reboot. Done when production reports 26.04, `mise run setup-prod` re-runs with nothing to change, `mise run reboot-prod` passes, the app and public API serve real data, and `docs/dev.md` names the release in its deployment section, says how an OS upgrade is rehearsed when beta cannot, and ties `.python-version` to production's Ubuntu LTS rather than "the servers' distro"; the plan and traps are in `board/ubuntu-26-04.md`.
- Rework community links: three kinds named Community, Content and Personal chosen in the editor without a Change button, no note, a Community link listing zero (worldwide) or several countries with per-country national pins, content limited to Read and Watch & listen, one Discord server recognised under any of its invite addresses, and a Community page with no Start here heading, the global pins in a highlighted band and the country switcher (with Worldwide) in the scene header. Done when the shape in `board/community-links-rework.md` holds and the docs it names are updated.
- Polish the member profile: personal links under their own "Social" heading on the profile and the public member page, the "sponsored by" line under contact info dropped (the VEKN section shows the sponsor), and the VEKN section down to fewer dividers, Anonymize and Deceased sharing its last row and Change/Clear sponsor as icon buttons with their labels. Done when `docs/design.md` (Member profile) describes the new layout.
