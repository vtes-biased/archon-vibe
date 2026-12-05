# Link health

Doc-impact: `docs/architecture.md` (community links: the failure date stored on the
link, the check job and its per-platform rules), `docs/hazards.md` (outbound fetches:
the checker goes through `link_preview.py` and its guards), `docs/design.md` (the
Curate marker, the owner's profile note), `docs/public-api.md` (whether an
unreachable link is served, and under which field), plus the player and official
guide texts in five locales.

## The owner's requirement

No grace period: a link that does not work is frustrating and the app must keep
users from hitting one. Signal at once, take it off the Community tab at once.
Recovery is automatic, which is what makes acting on one failure safe.

## What a dead link looks like (probed 2026-12-05)

- **Discord**: a dead invite page (`discord.gg/vtes`) answers **200** with the generic
  title "Discord - Group Chat That's All Fun & Games" — indistinguishable from a live
  one by fetching it. The public invite API is unambiguous:
  `GET https://discord.com/api/v10/invites/{code}` → **404**
  `{"message": "Unknown Invite", "code": 10006}`, no auth needed. `vtes` and
  `vtes-france` (both used in the e2e seed) are dead today.
- **Facebook** answers a bot with a **302** to its login wall; **Reddit** answers our
  fetcher **403**; Instagram and X wall similarly; WhatsApp invite pages are generic.
  None of these can be judged — never mark them.
- **Websites, blogs, YouTube**: a vanished domain fails DNS, a removed page or
  channel answers 404/410. YouTube's channel page needs the cookie-free fetch
  `link_preview.py` already does (its consent redirect loops otherwise).

## Classification

- Definitive, hide at once: 404, 410, DNS name not found, Discord `Unknown Invite`.
- Ambiguous, one retry within the same check, then hide: timeout, 5xx, connection
  refused or reset.
- Anything else, including 401/403/429 and login-wall redirects: treated as alive.

## Notes

- A few dozen links: a six-hourly pass is cheap. It can share the scheduler with
  the nightly thumbnail job but not its cadence.
- At save time the editor can say at once that an address does not answer; the
  title lookup already fetches it.
- The failure date is server-written, like `thumbnail`: an owner's resave must keep
  it, exactly as `build_link` keeps `prior.thumbnail`.
