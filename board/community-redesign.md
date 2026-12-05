# Community tab redesign

Design canvas (owner-approved, round 2): https://claude.ai/artifact/VpQXVY9YZ1DpWEfbq8JmqM
— boards "v2 — desktop", "v2 — phone, mobile first", "Duplicates and link names",
"Curate mode".

The link model it rests on has landed: per-link `placement` (channel / content /
profile), detection, one owner per site, moves, filing for a member, required
names ([architecture](../docs/architecture.md#community-links)).

## Decided with the owner

- **No subtitles or double titles** anywhere on the page.
- **Start here** (short title): VTES Discord "The main community hangout"; r/VTES
  "New to the game? Ask here"; a tournaments card "[N] tournaments coming up",
  pushing register and calendar sync, not "find a table".
- **Local scene**: for a player, the nearest Prince within a radius first (city
  coordinates), falling back to the NC; NC first for Princes and ICs. A "Set your
  city" hint when the city is unknown, like the country hint. "Other cities"
  chips to visit another scene, not a list of Princes.
- **City field label**: "Nearest city", all five locales.
- **Other countries**: top 3 chips plus an "All" search.
- **Content**: one title "Content"; segmented All / Watch & listen / Read /
  Social; a language button. Compact rows on mobile, cover cards on desktop — no
  toggle. Mobile first.
- **Curate mode** for officials: suggestions to pin.
- **Thumbnails**: server-cached `og:image` through `link_preview.py` into a
  binary-asset side table; styled platform fallback for missing images and
  offline.
