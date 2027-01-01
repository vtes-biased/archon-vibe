# Design

The pinned visual direction. The gothic VTES system below *is* the brief — the
`frontend-design` skill contributes craft process and a quality floor, but its
"pick a bespoke palette, take an aesthetic risk" guidance does not apply to
surfaces inside the app; the skill defers to a pinned brief by its own rule. A
genuinely new standalone surface with no precedent here earns the skill's full
process, after which the durable decisions fold back into this page —
[the landing page](#landing) is the one surface that has run it.
**Consistency with this system beats novelty.**

## Palette

VTES / Vampire: the Masquerade inspired: gothic horror, pale and muted, dark mode
primary.

`@theme` is not colour-only — it is the general Tailwind v4 design-token registry,
and also holds the layout tokens for safe-area insets and the nav footprint (see
*Mobile first*).

Colour is expressed as **role tokens** in four families — `surface` (backgrounds),
`ink` (text), `line` (borders) and `accent` (crimson). Each token is defined
**once** in `app.css` `@theme` via CSS `light-dark(LIGHT, DARK)`, so its value
follows the element's `color-scheme` automatically. There is **no** per-shade
`html.light` override block and **no** numeric scale to hand-invert — that was the
old two-sources-of-truth bug. Use them as ordinary Tailwind utilities, opacity
modifiers included.

| Token | Light | Dark | Role |
|---|---|---|---|
| `surface` | `#F5F0E6` | `#2A2520` | page background |
| `surface-card` | `#FFFFFF` | `#1C1A1E` | cards, panels |
| `surface-muted` | `#E8E6E4` | `#3D3A37` | subtle row / overlay |
| `surface-hover` | `#D4D0CC` | `#4A4642` | interactive hover |
| `surface-active` | `#B8B2AC` | `#5A5550` | solid neutral control |
| `ink-strong` | `#5E5444` | `#FAF8F4` | headings, emphasis |
| `ink-bright` | `#4A4642` | `#D4D0CC` | bright body, labels |
| `ink` | `#5A5550` | `#B8B2AC` | default body text |
| `ink-muted` | `#6B6560` | `#9A938C` | secondary text |
| `ink-faint` | `#7D756E` | `#7D756E` | tertiary / disabled |
| `line` | `#D4D0CC` | `#4A4642` | default border, divider |
| `line-strong` | `#B8B2AC` | `#5A5550` | stronger border |
| `accent` | `#A40F2D` | `#DC143C` | brand crimson — fills, borders, rings, large display headings |
| `accent-strong` | `#880C26` | `#A40F2D` | CTA button solid |
| `accent-strong-hover` | `#960D29` | `#C41235` | CTA hover |
| `accent-soft` | `#FCE4E8` | `#6E0A1F` | accent tint background |
| `accent-soft-border` | `#F9CCD4` | `#880C26` | accent tint border |
| `link` | `#DC143C` | `#EC6B84` | links, accent text |
| `link-soft` | `#C41235` | `#F4A3B3` | light accent text on tint |
| `info` | `#1e40af` | `#60a5fa` | status — azure; info / positive |
| `warn` | `#6b21a8` | `#c084fc` | status — amethyst; pending / warning |
| `highlight` | `#86198f` | `#e879f9` | status — fuchsia; mid severity |
| `select` | `#1e40af` | `#60a5fa` | selection affordance — azure; a **purpose** token, not a status meaning |
| `select-border` | `#bfdbfe` | `#1e3a8a` | select border |
| `select-soft` | `#eff6ff` | `#1e3a8a` | select tint, always with opacity |

`accent` as body-size **text** is only ~3.5:1 on cards — AA for large text only.
Use `link` for body-size accent text. `ink-faint` is a single grey for both themes
and does not clear the 4.5:1 body floor: keep it to de-emphasised and disabled
text.

**Adding a colour**: one `--color-<role>: light-dark(LIGHT, DARK)` line in
`@theme`, AA verified in both themes. **Never** reintroduce a numeric ramp or an
`html.light` override block.

**Theme toggle**: system / light / dark, stored in `localStorage.theme` and applied
before first paint by an inline script in `app.html` to prevent a flash. The light
theme does one thing: `html.light { color-scheme: light }`.

**Tailwind's `dark:` variant does not track the theme** and must not be used. It
keys on `prefers-color-scheme`, so a theme the user picked against their OS leaves
every `dark:` utility on the wrong side — most visibly `dark:prose-invert`, which
renders dark body text on a dark card and is invisible to anyone whose OS already
agrees with their theme. Rendered markdown takes **`doc-prose`** instead, which
maps the `--tw-prose-*` variables onto the role tokens and so follows
`color-scheme` like everything else. `mise run dark-variant` holds the ban
([dev](dev.md#lint-gates)).

### Semantic classes

Standard Tailwind status colours are **off-palette**. The app uses a tight
gothic-jewel set: **blue (azure), amethyst (purple), fuchsia (magenta), crimson,
slate**. **No green, amber, teal, cyan, lime, yellow, orange, indigo or rose.**
Violet is reserved for destructive `btn-danger`. All combinations are WCAG-AA in
both themes, and each class is defined once with `light-dark()`.

| Layer | Classes | Hue mapping |
|---|---|---|
| **Status** — meaning | `badge-*`, `banner-*`, `toast-*`, `status-*`, `btn-success`/`-pending`, `dot-*`, `text-info`/`text-warn`/`text-highlight` | success and info = azure · pending and warn = amethyst · danger and error = crimson · highlight = fuchsia |
| **Categorical** — identity | `badge-blue`/`-amethyst`/`-fuchsia`/`-crimson`/`-slate` | arbitrary distinct tags; the hue is just a label |

Azure carries two jobs: status meaning above, and the `create` button variant
([Buttons](#buttons)), which reuses `btn-success` for its fill. The two never meet
on one control — status azure labels a fact (a Paid chip, an info banner), `create`
names an action.

Raw stock Tailwind colour utilities do not adapt to the theme — use role utilities
or these semantic classes, never `bg-emerald-*`-style tints.

#### The beta green

Green has exactly one sanctioned use: the **beta environment mark** — the app icon
`#00C853` on the standard `#2A2520` ground, and the `BETA` chip beside the rail
logo (`badge-beta`, `light-dark(#05603a, #6ee7b7)` on `light-dark(#ecfdf5, rgb(5 96
58 / 0.6))`). Reserving it is what makes it safe: green never appears in
production, so it can never be read as a status colour, and a design review run on
beta sees the true palette everywhere except that one deliberately foreign mark.
Recolouring the app's own accent tokens on beta was rejected for the opposite
reason — it would make beta useless for reviewing design.

When to use what: **status text tokens** for inline status text and standalone
icons where a badge would be too heavy; **status classes** for component-level
status; **selection tokens** for the seating tap-to-swap affordance only, never for
status; **categorical classes** for identity tags. `banner-*` is for info and
warning boxes and **never on a chip** — a bordered `banner-warn` span reads as a
shrunken alert box next to real badges; use a status badge.

### Beta identity

A user with both environments installed must never confuse them: results recorded
on beta never reach VEKN, and the mistake surfaces long after the event. The two
deployments are one release artifact, so the environment is resolved at runtime
from the hostname ([dev](dev.md#environment-identity)) and every identity surface
reads it — home-screen icon and name (`Archon Beta`, the name the mail and WebAuthn
configuration already use), push notification icon, the rail mark with its `BETA`
chip, and the link-preview card on the paths that have a crawler stub. A link to a
route with no stub still previews from `app.html`'s static tags, which name
production on both hosts. Below `sm` there is no rail: the home-screen icon and
name are the whole signal, which is why they carry it rather than an in-app banner.

### Badges

`Badge.svelte` owns every chip. Never hand-roll the utility string. It takes a
**kind**, which is a grammar the reader can triage on, plus a **tone**:

| Kind | Means | Looks like |
|---|---|---|
| `status` | carries meaning — tournament state, sanction severity, sync warnings | the coloured one; keep it rare per row |
| `identity` | names the thing — format, rank, role, league kind | quiet neutral, unless the hue *is* the label as with roles |
| `link` | goes somewhere | taller (32px), hover fade |
| `control` | does something | taller (32px), bordered, pressable |

The height difference is the affordance, not just the touch target: an inert label
never grows. **One row carries one meaning-bearing colour** — if everything is
coloured the eye has nothing to triage on. Tone lookups live beside their data and
return tone names, never classes, so a chip cannot drift back into raw utilities.

### Colourblind-safe severity

Every severity or status tier is a fixed colour token **plus** a shape-distinct
lucide icon **plus** a text label. Colour is reinforcement, never the sole signal.

| Tier | Token | Icon |
|---|---|---|
| Blocking | `text-link` (crimson) | `OctagonX` |
| Strong | `text-highlight` (fuchsia) | `TriangleAlert` |
| Soft | `text-warn` (amethyst) | `Info` |

The connection indicator likewise uses a distinct icon per state: `Wifi` online,
a spinning `RefreshCw` syncing (with `motion-reduce:animate-none`), `WifiOff`
offline.

### Buttons

All action buttons go through `Button.svelte`, which owns colour, size and the
disabled and loading states, so call sites pass intent rather than classes.

| Variant | Colour | Intent |
|---|---|---|
| `primary` | crimson | every affirmative action except creation — lifecycle CTAs and form/auth submits alike |
| `create` | **azure** | starting a new top-level item from a list surface, and nothing else |
| `danger` | **violet** | destructive: delete, drop, force-takeover, cancel round, finish tournament |
| `secondary` | neutral solid | neutral secondary action, bulk utilities, the More overflow trigger |
| `ghost` | neutral outline | tertiary, de-emphasised |

**One primary CTA per surface.** Crimson is the single positive colour, so a screen
shows one filled crimson button and collapses the rest into an overflow menu. A
legitimate second lifecycle choice — Start Round versus Start Finals — drops to
`secondary`, never a second `primary`.

**`create` spends its own budget, not the primary one.** A list surface shows at
most one azure create button, and it does not count against the crimson primary —
`/tournaments` legitimately carries a blue New Tournament in its header and a
crimson calendar-feed CTA in agenda view. The six create buttons are the tournament
and league headers, the community add-link, the member list, and the promo catalog
header and its gallery empty state.

**The boundary is top-level and list-shaped.** `create` opens a *new item of the
list you are looking at*; it never dresses a form submit, a row-level add, a nested
add-to-this-thing, or a state the button can toggle into — a blue button reading
Cancel is the leak this rule exists to prevent. Everything else affirmative stays
`primary`.

**A create opens a modal, unless it has a page's worth of fields and earns a
route.** Nothing expands inline: an inline form is what pushes the button into a
toggle and gives that leak somewhere to start. Tournament and league creation take
`/tournaments/new` and `/leagues/new` on field count alone; the community link, the
promo entry and the member each open a dialog.

**Danger is violet, never red.** Red and crimson are the same hue family and
collapse together even under colourblindness, so destructive actions get their own
hue. Meaning must not rest on hue alone: pair `danger` with an icon and a verb.

**Register is one button wherever the sign-up happens.** An event taking its
sign-ups on an external page (`registration_url`) shows the same primary Register
as an in-app one, an `href` Button that only adds a trailing outbound icon: the
destination changes, the player's action does not.

Props: `size`, `block`, `loading` (spinner, `aria-busy`, auto-disables),
`disabled`, `href` (renders an `<a>`, which takes neither state); extra layout
classes via `class`. Focus comes from the global `:focus-visible` ring — never add
a bespoke outline.

**Do not** route through `Button`: icon-only buttons, toggles, tabs, segmented
controls, dropdown and menu options, row- or card-wrapping buttons, text links, or
Discord brand-fill buttons. A *button-shaped* link is not an exception — pass
`href` and `Button` renders an `<a>` with the same classes, keeping cmd- and
middle-click, which `onclick={goto}` would lose.

Disabled states: `Button` owns its own. Form inputs use `disabled:opacity-50`,
icon-only and small raw buttons `disabled:opacity-40`.
`button:disabled { cursor: not-allowed }` is global — never add it inline. Cursor
affordance is global too, so a missing per-button `cursor-pointer` is not a defect.

## Typography

Hierarchy is carried by **weight contrast**, not just size — the venue is a phone
in low light or bright sun on a dark theme, where thin strokes are fatiguing.

| Role | Size | Weight | Colour |
|---|---|---|---|
| Display / wordmark | `text-4xl` | `font-light` | `text-accent` — the **only** sanctioned `font-light`, and only at `text-4xl`+ |
| Page title `h1` | `text-3xl` (`text-2xl` on tight cards) | `font-semibold` | `text-accent`, or `text-ink-strong` on a coloured surface |
| Section `h2` | `text-xl` | `font-medium` | `text-ink-strong` / `text-link` |
| Subsection `h3` | `text-lg` / `text-sm` | `font-medium`–`font-semibold` | `text-ink-strong` |
| Eyebrow / label | `text-sm` | `font-medium uppercase tracking-wide` | `text-ink-muted` |
| Body | `text-base` / `text-sm` | `font-normal` | `text-ink` |
| Secondary / meta | `text-sm` / `text-xs` | `font-normal` | `text-ink-muted` |

Never `font-light` below `text-4xl`. Page titles are `font-semibold` so they
outrank the `font-medium` heads beneath them by weight as well as size. For
`text-sm`/`text-xs` headings use `text-ink-strong` or `text-link`, never
`text-accent`.

Custom fonts "Ankha VTES" and "VTES Clans" are served from `/fonts/`.

## Mobile first

Design for touch first, then enhance for desktop.

- **44×44px minimum touch targets.** This is the recurring gap — re-check small
  icon buttons, steppers, unseat and sanction controls, VP selects, and tab
  toggles.
- **Safe areas.** `app.html` sets `viewport-fit=cover`, and `@theme` defines
  `--spacing-safe-t/-l/-r` from `env(safe-area-inset-*)`, always live.
  `--spacing-safe-b` is **0 by default** and becomes the real inset only inside
  `@media (display-mode: standalone)`: in an iOS Safari tab the bottom toolbar
  already occupies that space, and the inset flips as the toolbar collapses on
  scroll, so honouring it there would make the bottom nav change height mid-scroll.
  The contract is that **every viewport-edge-anchored surface absorbs its own
  inset** through the generated utilities — `pt-safe-t`, `pb-safe-b`, `pr-safe-r`,
  `pl-safe-l`. `--spacing-navbar` is the mobile bottom nav's **total** footprint,
  its touch row plus `--spacing-safe-b` under the same standalone gate, so anything
  stacking above the nav derives its offset from it (`h-navbar`, `bottom-navbar`)
  and never a hard-coded `bottom-14`. `--spacing-rail` is the desktop equivalent,
  rail width plus the left inset.
- **`sticky` carries its own inset.** `sticky top-*` / `bottom-*` resolve against
  the **scrollport**, not the shell's padding box, so a sticky header parks under
  the status bar and a sticky footer parks behind the bottom nav unless it adds the
  inset itself — `top-[calc(1rem+var(--spacing-safe-t))]`,
  `bottom-[calc(1rem+var(--spacing-navbar))]`.
- **Modal heights use `dvh`, never `vh`.** On iOS `vh` is the *large* viewport, so
  a `90vh` sheet outgrows the visible area while the toolbar shows. Vertically
  centred panels cap at **`85dvh`**: that puts the top edge at `7.5dvh`, the
  smallest margin that still clears `safe-area-inset-top` on a Dynamic Island
  phone. `90dvh` clips the panel header under the status bar.
- **Full height inside the shell is `.min-h-shell`, not `min-h-screen`.** The
  shell's content box is `dvh` minus the top inset and the nav, so a `100vh` child
  overflows it and centres its content low.
- **No hover-only interactions**; always a tap equivalent.
- **Tap-to-swap** in the seating editor: tap a player, then tap a seat — same table
  reorders, cross-table swaps, an open seat moves. **No drag-and-drop anywhere in
  the app.**
- **Global focus ring**: a crimson `:focus-visible` outline in `@layer base`. Form
  inputs may opt out with `focus:outline-none` **only** if they provide their own
  visible crimson indicator.
- **Navigation**: bottom nav or hamburger, not top-heavy headers. Below `sm` the
  six destinations are icon-only — labels truncate to ambiguity in `es`/`pt`, so
  the name lives in `aria-label` and `title` — and each icon must be
  shape-distinct from the other five at 24px: `/tournaments` `Trophy`, `/leagues`
  `FlagTriangleRight`, `/rankings` `ListOrdered`, `/users` `Users`, `/help`
  `BookOpen`, `/profile` `CircleUser`. Each is picked by what the other five
  already own: the award cluster is `Trophy`'s, so rankings takes the numbered
  ladder its labels name outright (*Classifiche*, *Clasificaciones*); the calendar
  family is the row date glyph on both lists and the shield family is spoken for
  by the code of ethics and judge overrides, so leagues takes the pennant clubs
  exchange (*gagliardetto*, *banderín*) rather than a season; and `User` beside community's `Users` is one shape at that size,
  so profile takes the circled bust. `/tournaments`, `/leagues` and `/profile`
  repeat their nav icon in their own empty state.
- **The sixth slot is the sign-in state.** Signed in, it is `/profile`
  `CircleUser`; signed out, it is `/login` `LogIn` labelled *Sign In* — a shape
  change, never a colour, since [green is the beta mark's](#the-beta-green). It reads the stored
  session, not `isAuthenticated`, for [the landing forward's](#landing) reason: a
  member offline stays signed in, and `/profile` tells them it needs a connection
  rather than asking them to sign in. Coming back online re-runs `initAuth()`.
- **Forms**: large inputs, no complex multi-column layouts on mobile. A form
  reveals invalid state only once the user has touched it — a pristine form that
  opens already flagging its own empty required fields reads as an error the
  user caused. A form validates in its own submit handler and shows
  the message in its error banner, never through a browser constraint bubble: the
  form carries `novalidate`, and attributes like `required` or `min` stay only as
  input hints. The banner scrolls into view when it fills, since the submit
  button sits below a long form. A constraint bubble can fail to show (a `datetime-local` `min` on
  iPad swallowed the tap with no message), and the submit then dies silently.
- **A multi-select picker feeds a compact quantity list.** Where a form takes
  quantities against several catalogue items, pick them in a dedicated
  searchable, alphabetical multi-select view (stock-first with remaining counts
  when debiting a holder, rest of the eligible catalogue below so unrecorded
  stock stays selectable, options excluding what is already picked) and render
  only the picked items in a compact list with quantity inputs and remove
  controls. Both a row-per-candidate table and a one-by-one `<select>` loop
  break down as the catalogue grows — the table nests an inner scroller, and
  the dropdown loop forces a full catalogue scroll per item on mobile. The
  promo movement and tournament distribution editors are the two instances.
- **Containers**: full width on mobile, max-width on larger screens.
- **Tables must reflow to cards** on mobile — the player table is the canonical
  case — or signal a horizontal-scroll affordance.
- Tab content padding scales (`p-3 sm:p-6`); don't use desktop padding on mobile.

Material-adjacent basics: clean card layouts with subtle shadows, crisp
typography, a 4px spacing grid, 4–8px rounded corners.

## Patterns

**Auto-save** — no explicit save buttons; changes save on input with clear feedback.
No Cancel affordance on an auto-save form: the exit action is Close or Done, and a
pending debounce is **flushed** on close, never dropped. Nor does such a form close
a section on the reader: its folds open **independently** and stay open, never as
an exclusive accordion, which would take away the feedback that is the edit's only
confirmation. Only genuinely irreversible or externally visible actions gate behind
a confirm step — plus Drop Out, reversible but silently costly when mistapped
([tournaments](tournaments.md)); its dialog names the undo.

**Success toasts** — none when the surface that fired the action, or the one it
lands on, renders the outcome: the rendered change is the confirmation, and a toast
restating it is noise. A success toast earns its place only where nothing on screen
changes — a clipboard copy, a manual resync, a
check-in fired by a QR redirect, a saved archival form — or where it carries what
the screen does not, like the go-online summary's counts or where a force-abandoned
member went.

**Unactionable match** — a member the organizer cannot act on is listed disabled
with its reason, never filtered out of the results: an empty dropdown reads as "no
such member" and invites minting a duplicate that has to be merged back later. Holds for
the add-player search and the create-and-register dedup review, and the reason wins
over any other block on the same row — already registered, then suspended. In the
add-player search an already-registered match is actionable rather than blocked:
tapping it jumps to their roster row, highlighted, clearing any filter hiding it,
and those matches rank first — the organizer typing a registered name is most often
looking for that player. Where the list is capped, actionable rows rank ahead of
blocked ones before the cap, and a "no match" branch tests for an addable match
rather than an empty list: a blocked row must never displace one the organizer can
act on, nor stand in for it.

**The first viewport shows the work.** A list surface reaches its first rows
without scrolling on a 393×852 phone: the search field and the view toggle stay in
the open, and every select folds behind a single control naming how many filters
are active. This is the console's own first-viewport rule ([the
workbench](#the-workbench)) generalized — apparatus is what moves, never the content
it filters. `/tournaments` is the only list that follows it: `/leagues` and the
`/users` member list each still open on a filter card with every select showing.

**List view state** — filters belong to the list, not the component instance, in
three layers:

- **URL query string** is canonical: every filter, the segmented-toggle tab and the
  page number mirrored by a shallow, replacing `goto`, so Back restores the exact
  view and a filtered list is shareable. Read `window.location`, never `page` —
  shallow routing leaves `page.url` behind. **A filter whose control only some
  viewers can see is excluded**: a shared link would hand everyone else a filter
  they can neither see nor clear — unless those viewers ignore the parameter, as
  logged-out visitors ignore the tournament list's members-only `tab=past`. On `/users` that is the officials-only sponsor
  and no-VEKN toggles — the sanction toggles render for every signed-in viewer and
  so are mirrored. An arrival pointer is not a filter and is neither mirrored nor
  remembered (`/users?sponsor`).
- **Nav-menu memory** — a bare link back into a list resolves, on click, to the
  view it was left in. sessionStorage, 30-minute inactivity window, so a new or
  stale tab starts clean. The free-text query is kept with the filters: a viewer
  who searched and stepped to another tab is coming back to what they were looking
  for, not starting over. Only the page number is dropped: it is a position in the
  results, not part of the view.
- **localStorage** only for true display preferences outliving the tab — the
  agenda/all toggle, the theme, and the tournament list's online filter: the one
  filter kept across visits, because a member who never plays online (or only
  does) makes that choice once, not per visit.

Because a restored filter can hide data, **every list's empty state must
distinguish "nothing matches these filters" from "nothing here yet"** and offer a
one-click Clear filters.

**Tabs come in two idioms and they are not interchangeable.** A **segmented pill
toggle** picks one of a few values for what sits under it — a list filter, a sort,
a form mode: `SegmentedToggle.svelte` owns it and no surface hand-rolls it. A few
short labels, no icons, every label always visible, so the row wraps rather than
scrolls; one look, accent fill on the pressed segment, with no per-option tone;
each segment a 44px `aria-pressed` button in a `role="group"` named by its
caption where it has one; `block` for equal segments filling the width, otherwise
it hugs its labels. Not this idiom: a multi-select chip row (content languages),
options that carry an icon, a flag or a hint (theme, language), and
independent on/off filters (the `/users` officials' toggles). A **tab strip** swaps
the panel beneath a subject that stays put: `TabStrip.svelte` owns it and no
surface hand-rolls it — icon always, the label spelled out on the **active tab only** below `sm`,
`aria-label` the full label at every width, `aria-current="page"` on the active
one, and the row scrolls rather than wraps. The active-only label is what makes
three or four tabs survive five locales at 360px; a text-shrinking fix is fragile
there, where the overflow is worse than English suggests. The strip carries the
tournament console, the member profile, the public member page and the league
page. The console is the four-tab case — Players, Rounds, Finals, and Setup, always
last.

**One fold grammar.** `FoldableSection` is the app's single disclosure shell —
muted box, chevron right closed and down open, the whole header a 44px target, a
150ms slide — and a **section** that folds uses it, inside the console and out. It
takes a `header` snippet for a count or a total, an `ontoggle` for a parent that
owns the state (an exclusive accordion, a body that loads on first open), a
`disabled` for a body that cannot be fetched, and a `level` where the header is a
heading — only the caller knows how deep it sits, so the shell renders one only
when asked. It takes no styling props: a fold that wants its own box is a fold
that has drifted. The player-facing tournament page's details are one such
section: folded, its header names the country (or Online), the state unless
Finished, and the start; open, it holds every badge and link, venue, dates,
organizers, event code and the description. It starts open only while the event is
Planned or in Registration with no round or final ever played — reopening
registration between rounds does not reopen it, except for an anonymous visitor,
whose projection carries no rounds to tell a reopened registration from a fresh one. A chevron points **right closed
and down open** everywhere — a rotating one is not an alternative and has no
exception. `mise run fold-grammar` ([dev](dev.md#lint-gates)) holds both halves.

Eight surfaces fold outside the shell, for a structural reason and not a visual
preference:

- **A list row folds in place** — the whole row is the target and the chevron
  trails a multi-part summary of the row's own subject, which a titled section
  would have to throw away: `PlayersTab`'s player card, `PlayerDecksSection`'s
  visible decks, and `CommunityCountryCard`. `RoundsTab`'s round and table headers
  fold this way too because their rows carry sibling action buttons, which cannot
  nest inside the shell's own button, and so does `PlayerRecord`'s events-played
  row, whose title is the link to the event and opens the deck from a leading
  chevron.
- **`ToolsSheet`** — the sheet's grammar is full-bleed menu rows, and a boxed
  section inside it breaks the rhythm the sheet is scanned by.
- **`FoldableDescription`** — closed, it renders the excerpt instead of hiding the
  body, so it is a preview rather than a disclosure.
- **`ScoreLegend`** — a native `<details>`: closed it is an icon, and open it
  floats over the row it sits beside rather than pushing it apart, so it is a
  legend attached to a score and not a section of the page.

**Modals** — `fixed inset-0 z-50` with backdrop blur, `role="dialog"`,
`aria-modal`, `aria-labelledby`, and `use:dialogPanel` on the panel, which closes
on Escape, focuses the panel on mount and keeps a drag that ends on the backdrop
from closing it.
Always `stopPropagation` on the backdrop, the content container and any form
inside: without it, clicking a text input inside a modal can trigger parent
handlers like collapsing the expanded list item behind it.

**Capture modal state at open time** — snapshot the item into local state when
opening from a list, so SSE sync updates cannot change the modal's data mid-edit.

Prefer a dedicated edit modal over inline action buttons for an object with several
actions: more room for fields, a cleaner list, actions grouped, and easier to
show or hide by object state.

**Scope form options by context** — sanctions opened from the user list offer only
the VEKN-wide levels, while the tournament view offers the event-level ones.

**Never render a figure we can't compute correctly** — the rule and its two
corollaries are [principles](principles.md#product). Practically: if the client lacks an
input the server-side computation uses — the viewer can't see sanctions, the row
isn't in scope, the engine binding isn't loaded — render an em dash and, where it
helps, say why.

**Player display privacy** — offline events show the real name and VEKN ID;
online events show the nickname, with the abbreviated real name and VEKN ID in
parentheses. `seatDisplay`/`seatDisplayParts` in `tournament-utils.ts` own the
rule.

**Table labels** — a table is named by the sign the player walks to: `Main Hall 3`
under a configured room, the room name alone when it holds a single table, and a
localized `Table N` when no room covers the index. Numbering starts at the event's
first table number and runs on across rooms (Main Hall ×5 then Annex ×4 puts
`Annex 6`…`Annex 9` on the wall), unless the organizer restarts it in each room,
where every room reads 1…n; a table outside any room always reads first number +
position. A missing switch reads as restart and only creation sets it on, so
events set up before it existed keep their labels without a stored-value rewrite.
The engine's `tableLabel` is the only implementation and hands back both the room
label and the number; the seating grid, player view, printed seating sheet,
judge-call banner and both Web Push bodies localize `Table N` from that number.
The Discord bot holds no room config and reads first number + position for its
messages and table channels.

**Create and edit share sections, not initial state** — a form used for both
(TournamentFields' `mode` prop) keeps the same sections but differs in what starts
expanded: creation opens what must be filled, editing opens nothing.

**A wizard fronts a form, it never replaces one.** Tournament creation asks four
archetype questions and then reveals the ordinary create form prefilled, rather
than collecting the fields itself: one submit path, one set of validations, one set
of field labels. The count is fixed at four whichever branch is taken, so it never
moves under the reader; single-choice steps advance on tap, steps carrying several
controls end in Next; and an organizer who already knows what they want skips
straight to the form, bookmarkable at `?form`. A wizard writing into the values
bypasses the field handlers that enforce their invariants, so the prefill owes them
itself — online clears proxies, dropping open rounds clears self-organized.

**Guidance names the real label, and only once.** The closing panel covers what the
app cannot automate — the Discord bot, co-organizers, table rooms, the CSV import,
offline mode, decklists, QR self-check-in, payment at the door, parallel rounds,
latecomers — and interpolates every control it names from that control's own
message key, the rule the [help mockups](i18n.md#guide-mockups) already run on. It
stays silent where the form beneath it speaks: the open-rounds warning and the
self-organized description belong to the fields.

**Country display** — flag then name in body text (`🇫🇷 France`), name then flag in
`<select>` options (`France 🇫🇷`) so browser type-ahead works.

**Country list scoping** — non-IC users see a single filtered alphabetical list
where 252 ISO entries hurt mobile selection: event and league creation/editing
dropdowns show countries with an NC or Prince (plus any already-set country when
editing), and every list filter (tournaments, rankings, members, leagues) shows
countries with an NC/Prince or entries in that view (preserving any active
selection). Profile editing and member country assignment
(`ProfileIdentity.svelte`, `User.svelte`), community-link country pickers, and IC
users everywhere keep the full 252-country alphabetical list.

**Markdown** — never `line-clamp-N` over rendered markdown HTML; derive a
plain-text excerpt from the source for a folded preview.

**Downloads are produced on the device.** The organizer's event copy renders from
local data and is handed over as a Blob — a plain navigation to a download
endpoint carries no `Authorization` header, so an authenticated one answers 401 to
every click. The account data export is the exception, because its payload is
genuinely server-side; it passes the token in the query string. A *small*
server-side file (the sealed NDA) is instead fetched with the auth header and
handed over as a Blob — query-token auth stays confined to the one snapshot
endpoint that already speaks it.

Shared helpers live in `tournament-utils.ts`; don't re-duplicate score helpers per
file.

**Scores** read in the VTES notation, `2GW7` or `7VP` (`formatScore`). The folded
Rounds seat row drops TP, being the densest row an organizer works from on a phone;
every row with room keeps it — beside a VP picker, in a round's results, in
standings.

## Landing

`/` is the signed-out front door and the PWA's `start_url`. A visitor with no
stored token gets the landing page; everyone else is forwarded to `/tournaments`,
which is where a plain login also lands them. **The rail mark points at `/`**, not
at `/tournaments`: the app's own logo is the one link that must reach the front
door.

**The forward reads the stored token, never `isAuthenticated`.** `initAuth()`
reports false whenever `/auth/me` is unreachable, so auth state would drop a
signed-in organizer onto the landing page every time they opened the installed app
offline — the one moment they are mid-event and least able to reason about it.

**The hero is the five-seat predation ring**: the shape a VTES table is, and the
thing seating computes. The alternative, a wordmark over a headline, says nothing a
newcomer cannot already read in the sentence below it.

**It renders inside the shell**, rail and bottom nav included. The nav is itself
the browse affordance, and a chrome-free variant would be the only route in the app
that escapes the shell.

**Two ways in, one primary.** Sign up is the crimson `primary` and points at
[`/login?mode=signup`](access.md#authentication). Browse events is `secondary`;
returning members get a quiet text link.

**The ring is the only bold thing.** No feature grid, no numbered steps, no
motion — the surface exists to name the app and offer the two doors, and a card row
would restate what the sentence already says.

## Community page

The Community tab reads top to bottom as a way in: a **highlighted top band**
(no heading) holding the global pins and the upcoming-tournaments card (the
page's one crimson CTA), the reader's **scene** (defaulting to **Worldwide**
when the reader has no country), then **Content**. Section titles stand alone —
no subtitle under a title, which only restated it.

**A link is a tile**: a platform-toned icon chip, its name, and the platform
under it. Tiles sit in a grid sized by **container
queries**, so a tile set in a narrow column — a guide mockup — lays out as on a
phone: one column, up to three when wide. Content tiles are rows when narrow
and **cover cards** when wide, the cover being the site's own preview image,
else the platform's tone and mark; the switch is the width, never a toggle,
because the filters already fill the bar.

**A scene leads with a person.** Its header carries the country switcher —
search plus the **Worldwide** entry and quick picks — right beside the country
name. A player sees
the Princes of the city nearest theirs first — a big city may have several, all
in the one card — and the National Coordinator one row below; a Prince, NC or
IC, who has no Prince to find, sees the NC first. Other cities are **city
chips**, one per city — three, then "All" — that swap the lead card rather than
listing every official. Lists past their first few items end in a control that
shows the rest. Edit pencils appear on the reader's own links, and on
everyone's only in **Curate** mode — toggled from the scene's header, for the
whole page — so a curator's page reads like a player's until they ask for the
tools. Hidden links show only there, dimmed at the scene's foot with an
**Unhide** beside each; their owner sees the hide on their own profile, never
through a notification, since a hide is reversible and a message would read as
a reprimand. A link that stopped answering waits in that same foot list, marked
with when it stopped and with no Unhide, since only the next good check brings
it back; its owner's profile carries the same date under the link.

**The link editor asks the kind first**, always visible as the shared segmented
toggle (**Community**, **Content**, **Personal**); the
platform list then offers only the types that kind accepts (Read and Watch &
listen platforms for Content). Community links carry a multi-country chip
picker (empty = worldwide/online) and no languages; Content links carry
languages. The editor saves an existing link as it is edited, with the URL
committed on blur so a half-typed address never drops a pin; adding a link is
the one explicit action, since nothing exists to save into until it is valid.

## Member profile

Two surfaces show one member: `/profile`, the owner's own, and `/users/[uid]`, the
public one. A top player's record — four rating categories, the events played and their decklists — runs
about 950px on a phone with the account stack another screen behind it, so both are
tabbed.

**Identity stays above the strip.** Avatar, name, nickname, VEKN ID, country, city
and roles are the page's subject, not tab content. Below it:

| Surface | Tabs |
|---|---|
| `/profile` | Profile · Play record · Account |
| `/users/[uid]` | Profile · Play record |

- **Profile** — contact details, personal links under their own **Social** heading,
  and community links; on the public page also whatever VEKN, NDA and sanction
  controls the viewer's access grants. The VEKN section groups the VEKN ID,
  sponsor (with labelled Change/Clear icon buttons) and primary actions above a
  single divider, with Anonymize and Deceased sharing its last row.
- **Play record** — ratings, then one list of the events played, each event
  carrying its decklist rather than a separate wins or deck list. The place reads
  through `RankCell`, as in the standings — the winner's trophy, a finalist's
  pill — and a win behind the Hall of Fame count carries a pill of the same kind.
  The undocumented-decklist nudge sits above the list on the viewer's own record,
  by whichever route they reached it: it is actionable by the player alone and
  reads as a reproach on anyone else's page.
  The events the member organised follow as a second list, newest first, a state
  badge marking the ones not yet finished.
- **Account** — linked accounts, authorized apps, the member's own playtest NDA
  records with a re-download of each sealed file, settings, developer,
  administration, data. The NDA block renders only when a record exists.

**A members directory row opens the profile without trapping its text.** The name
is the row's link, so cmd- and middle-click work; a click elsewhere on the row opens
the profile too, unless it ends a text selection. The VEKN ID carries a copy
button with a success toast.

**`/users/[uid]` carries a back link to the members directory**, its parent list and
— with no browser chrome — the installed app's only dependable way back to it. The
nav-menu memory is keyed on the bare `/users` path, so it holds whichever tab was
last left: the link takes it only when that is the members view, which is what
brings the filters back. Everything else falls to the link's `href`, `/users?tab=members` — a
Community or Promos memory, a stale one, a tab that never wrote one. A profile is
reachable from the Community tab too, so the link goes where its label says rather
than wherever the viewer came from. Signed-out viewers do not get it: the directory
is sign-in gated, so it would lead them to a prompt.

Two constraints the structure has to keep. An **OAuth return lands on Account**:
the Discord and GitHub link confirmations render inside that tab and are invisible
anywhere else. And the **undocumented-decklist nudge sits above the events
it names**, never below them — tabs already put it one gesture deep, which is this
structure's accepted cost. The count and the wins behind it stay together for the
same reason [tournaments](tournaments.md) states: the number is auditable rather
than asserted.

## League page

Auto-updating standings are the league's headline feature
([product](product.md#capabilities)), and an unbounded event list above them put
the Standings heading under the fold on a phone from the third event on, so
`/leagues/[uid]` is tabbed.

**Identity stays above the strip**: name, status, date range, standings mode,
format, country, meta and parent badges, the organizer actions, the organizers card
and the description fold.

| Surface | Tabs |
|---|---|
| a league | Tournaments · Standings |
| a meta-league | Child Leagues · Tournaments · Standings |

The strip **opens on Standings when the league has any**, otherwise on the first
tab — a league with no play yet would land the reader on an empty panel. The tabs
name their panels, so none repeats its name as a heading: the standings mode line
leads Standings, and the add-event and calendar-subscribe controls head
Tournaments.

## Console surfaces

The organizer console is a workbench, not a brochure. A proposed console feature
checks against three rules before adding anything:

1. **State owns the surface.** What is present, expanded and prominent is a
   function of tournament state; pre-event reference material and setup
   affordances leave the working surface during play. Placement follows:
   state-dependent, time-critical actions live in the action bar,
   state-independent ones in Tools.
2. **One button budget per surface.** A surface shows the actions of the current
   moment; everything rarer is exactly one tap deep in Tools — demoted, by
   preference, to *deleted* (another path already does the job), an *icon*
   (frequent and self-evident), or the *menu* (rare).
3. **Say it once.** A fact appears in exactly one place, at its shortest, through
   one notice component; rule citations belong in help.

The boundary rule: actions that operate on what you are looking at stay on that
surface as icons; actions that operate on the tournament go in Tools.

**No "Advanced" section.** It names a frequency, not a topic, and becomes a
dumping ground; every config field lives in the section its subject belongs to.

`InlineNotice` is the one shape for a notice — two tones, chosen by what the
reader must *do*, not by severity theatre. Config sections fold through the
app-wide [fold grammar](#patterns).

### The workbench

The console reached this shape after a phone review of a finished 8-player event
(2026-08-07/08). It had drifted because each feature was added where it was first
needed, as an inline labelled button — Raffle, promo recording, Archon import,
Share Image, Print standings. None was wrong alone; the sum was a surface where
reference material and tools outweighed the work, worst on a phone in the Finished
state, where six inline buttons buried a single line of content. Rule 2 is a
policy for *future* features, not the cleanup backlog that was worked off.

The shape it settled on: the working surface starts inside the first viewport, the
action bar sits **above** the tabs so its guidance line is visible on every tab,
nothing but the title and a short action row stands above the bar, and everything
rarer than the current moment sits one tap deep in a Tools sheet opened from the
masthead — grouped and ordered **like the event runs** (set up · at the door · wrap
up), because an event's chronology is fixed and muscle memory holds. Only which
group starts open follows state. The grouping axis is the moment you reach for a
thing, not the subsystem it belongs to: promo distribution is end-of-event, CSV
import is setup and has nothing to do with VEKN.

Standing decisions:

- **Share Image is deleted, not moved** — `backend/src/og.py` server-renders a
  per-tournament `og:image` from the banner, so pasting the link already yields a
  cover. The banner therefore matters *more*, and needs a real home.
- **The masthead is the title and one action row** — agenda, share, the view
  toggle, and the organizer's Go Offline and Tools. The live notices (errors, judge
  calls, the push opt-in, the announcement composer) and the VEKN sync warnings sit
  in the action bar instead.
- **Go Offline stays in the masthead action row** (owner, 2026-08-08: "always
  accessible and obvious") — state-dependent and time-critical, and the masthead is
  the one surface present on every tab.
- **The console shows no event details, in any state.** The organizer wrote them;
  the view toggle is the preview, showing the player's folded panel.
- **Setup is a permanent tab, standing last**, the default only while Planned. The
  details and organizers editors live there and nowhere else, so Tools holds actions
  and state-bound panels only; table rooms sit at the foot of the venue section.
- **No Start Finals CTA in an empty Finals tab.** Finishing without a final is
  legitimate ([rules §3.1.6](domain/tournament-rules.md)), so a CTA there would
  frame finals as the expected path; the action lives in the action bar, where
  state governs it.
- **Top-5 tie resolution lives in the action bar's warning notice**, not as idle
  buttons on the Players tab. When unresolved ties block finals between rounds,
  the action bar replaces its muted guidance line with a boxed warning carrying
  Random toss (one-tap resolution from any tab) and Edit toss (jumps to Players
  in standings sort with toss inputs open, an inline direction hint, and
  Save/Cancel). `Edit toss` also stays available in the Waiting action bar's More
  menu whenever score-tied top-5 candidates exist (`finalsQual.tied_uids.length >
  0`), even after ties are resolved, so an organizer can fix a saved toss before
  starting finals. The pre-finals preview lists every qualifying candidate from
  the engine, including ties extending past 5th, with tied rows marked.
- **Finished spends its primary on promo reporting**, the one state whose button
  budget was empty. The CTA deep-links into the Tools promos panel rather than
  moving the form out of it: `ReportPromos` carries no state gate and raffled
  promos feed the report from check-in on
  ([tournaments](tournaments.md#engine-event-catalog)), so Tools stays the
  any-state path while the bar names the moment.
- **Finish Tournament also stands in the action bar's More menu**, from the
  moment a Waiting tournament has two played rounds and finals become one exit
  among two rather than the only one. Same shape as the CSV import and the
  Finished promo CTA: Tools keeps the any-state path, the bar names the moment,
  and one confirmation modal lives on the page so both open it.
- **The Rounds tab finds a player through a search icon**, not a standing field:
  each match reads its table and seat in the latest round it sits in, and tapping
  it opens that round on the highlighted seat without collapsing any other.
- **Posted announcements fold with the composer**, one section the organizer
  opens to write or to re-read, its header count naming what the fold hides.
  They are what anyone came to read on the *player* banner; on the console the
  organizer wrote them, and twenty of them pushed the working surface out of the
  first viewport.
- **The screen stays on while the check-in QR is shown**, in the action bar or
  the Tools sheet, so a phone left at the door keeps showing it without being
  unlocked: a screen wake lock held while the QR is open, taken again when the
  page returns to the foreground, dropped when it closes. A browser without the
  Wake Lock API lets the screen sleep as usual.

Rejected, with the reason that killed each: **per-tab status counts** and **a
masthead reporting live round state**, both because the action bar's guidance line
already says it and rule 3 forbids the second voice; **a flat Tools dropdown**,
the hamburger trap where finding anything means reading all of it; and **Tools in
the tab row**, since it opens a sheet rather than swapping a panel and would spend
the width the redesign just recovered.

**Left open by that pass**: a simple mode for organizers who run small events and
need none of the apparatus. Nothing shipped answers it — self-organized rounds let
*players* seat their own pod in an open-rounds event, a seating mechanism rather
than a reduction of organizer apparatus, and the creation wizard prefills the
ordinary form without touching the console. Whether it is still warranted is an
open scope question, not deferred work.
