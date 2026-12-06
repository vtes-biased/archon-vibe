# Community links rework

Doc-impact: `docs/architecture.md` (link model, one site one owner, moderation),
`docs/design.md` (Community page, link editor, tile), `docs/public-api.md`
(`community-links` fields), `docs/hazards.md` if the pin model's double storage
changes, messages in all 5 locales.

## The take (the owner's asks, pushed one step further)

1. **Three kinds, named Community, Content, Personal** — in the UI, the stored
   `placement` values (`community`, `content`, `personal`, replacing `channel`
   and `profile`) and the code alike, one migration over the stored links. The
   editor asks the kind first, as the shared segmented toggle, always visible (no
   Change button, no repeated "A …" wording); the type list then offers only
   the types that kind can take.
2. **Content is Read or Watch & listen.** The engine table drops the `social`
   media kind; a social platform (Facebook, Instagram, X, Bluesky, Reddit) is a
   Community or a Personal link, never Content, refused by the backend and not
   offered by the editor. Production holds no social-type content link today.
3. **No note.** The field leaves the model (no production link carries one), the
   tile's second line falls back to the platform alone.
4. **A Community link lists zero or more countries.** None means worldwide or
   online. It shows in every listed country's scene; a worldwide one shows under
   a **Worldwide** entry of the country switcher, a scene of its own. Moderation
   keys off the listed countries: an NC of any of them (IC anywhere); a worldwide
   link is IC's alone. A national pin is held per country — an NC pins it in
   their own country's scene only — and the global pin stays IC's.
5. **Public API changes in place:** `placement` answers the new names and
   `countries` replaces `country`. The API has no minor version — `/v1` is its
   only one — so the change ships in `/v1`, stated in `docs/public-api.md` and in
   the release's changelog line. Primogen's community-links reader adapts in the
   same window.
6. **One site, one owner, closer:** `link_key()` folds a Discord invite's
   addresses (`discord.gg/X`, `discord.com/invite/X`, `discordapp.com/invite/X`)
   into one key — production held the official Discord twice under two of them.
7. **Page:** the "Start here" heading goes; the global pins sit in one
   highlighted band at the top, the upcoming-tournaments call to action (the
   page's one crimson CTA, today inside Start here) kept with it. The country
   switcher — search and the Worldwide entry — moves into the scene header beside
   the country name, replacing the Other countries section below the cities.
8. **The official Discord and r/VTES are worldwide.** The migration lists them
   with no country; today they carry FR, which lets France's NC hide them. A
   Community link carries no languages: the editor never showed the field for a
   channel yet resubmitted it, so the stray `fr` on both reached only the public
   API. The migration clears it.
