<script lang="ts">
  import { getFilteredTournaments, getUserListItems, type UserListItem } from "#lib/db.ts";
  import { syncManager } from "#lib/sync.ts";
  import { getAuthState, updateProfile } from "#lib/stores/auth.svelte.ts";
  import { getCountries } from "#lib/geonames.ts";
  import { COUNTRY_LANGUAGE } from "#lib/data/country-language.ts";
  import { apiRequest } from "#lib/api.ts";
  import { toUserMessage } from "#lib/errors.ts";
  import { showToast } from "#lib/stores/toast.svelte.ts";
  import { canModerateLink, canPromoteLinkNational, getCommunityLinkReference, isOfficial, linkPlacement } from "#lib/engine.ts";
  import { getLocale } from "#lib/paraglide/runtime.js";
  import type { CommunityLink, LinkMedia } from "#lib/types.ts";
  import CommunityLinkTile from "./CommunityLinkTile.svelte";
  import CommunityCountryCard from "./CommunityCountryCard.svelte";
  import CommunityScene from "./CommunityScene.svelte";
  import CommunityContentPool from "./CommunityContentPool.svelte";
  import CommunityLinkEditor from "./CommunityLinkEditor.svelte";
  import { CalendarDays, ChevronRight, Users } from "@lucide/svelte";
  import * as m from '#lib/paraglide/messages.js';

  // Sponsor mode (?sponsor=1): the visitor came to find an official to sponsor them for a VEKN ID —
  // show only the officials, pre-filtered to their country, with an explicit contact CTA.
  let { sponsorMode = false, adding = $bindable(false) }:
    { sponsorMode?: boolean; adding?: boolean } = $props();

  interface LinkEntry { user: UserListItem; link: CommunityLink }

  const WORLDWIDE = "worldwide";
  const auth = $derived(getAuthState());
  const countries = getCountries();

  let allUsersWithLinks = $state<UserListItem[]>([]);
  let officials = $state<UserListItem[]>([]);
  let loaded = $state(false);
  let loadError = $state<string | null>(null);
  let pickedScene = $state<string | null>(null);
  let upcoming = $state(0);
  // Sponsor mode only: codes whose expansion differs from the default (own open).
  let toggledCards = $state<Set<string>>(new Set());
  let selectedLanguages = $state<string[]>([]);
  let selectedMedia = $state<LinkMedia | null>(null);
  let editing = $state<LinkEntry | null>(null);

  const reference = $derived(getCommunityLinkReference());
  // Reading the reactive engine accessors keeps these recomputing once WASM lands.
  const canModerate = (country: string | null) => canModerateLink(auth.user, country).allowed;
  const canPromoteNational = (country: string | null) => canPromoteLinkNational(auth.user, country).allowed;
  const isOwn = (e: LinkEntry) => e.user.uid === auth.user?.uid;
  const ownCountry = $derived(auth.user?.country ?? null);
  const canModerateEntry = (e: LinkEntry) => {
    if (linkPlacement(e.link) === "community") {
      const listed = e.link.countries ?? [];
      return listed.length > 0 ? listed.some(c => canModerate(c)) : canModerate(null);
    }
    return canModerate(e.user.country ?? null);
  };
  const canPinContent = (e: LinkEntry) =>
    !e.link.moderation && linkPlacement(e.link) === "content" && canPromoteNational(ownCountry);
  let curating = $state(false);
  const canEdit = (e: LinkEntry) =>
    isOwn(e) || (curating && (canModerateEntry(e) || canPinContent(e)));

  const entries = $derived.by(() => {
    const all: LinkEntry[] = [];
    for (const user of allUsersWithLinks) {
      for (const link of user.community_links || []) {
        if (link.moderation === "hidden" || link.unreachable_since || linkPlacement(link) === "personal") continue;
        all.push({ user, link });
      }
    }
    return all;
  });
  const hiddenLinks = $derived.by(() => {
    const all: LinkEntry[] = [];
    for (const user of allUsersWithLinks) {
      for (const link of user.community_links || []) {
        const entry = { user, link };
        const off = link.moderation === "hidden" || !!link.unreachable_since;
        if (off && linkPlacement(link) !== "personal" && canModerateEntry(entry)) all.push(entry);
      }
    }
    return all;
  });

  const globalLinks = $derived(entries.filter(e => e.link.moderation === "global"));
  const nonGlobal = $derived(entries.filter(e => e.link.moderation !== "global"));
  const communityLinks = $derived(nonGlobal.filter(e => linkPlacement(e.link) === "community"));
  const allContentLinks = $derived(nonGlobal.filter(e => linkPlacement(e.link) === "content"));

  const officialsByCountry = $derived.by(() => {
    const grouped = new Map<string, UserListItem[]>();
    for (const official of officials) {
      const code = official.country || "??";
      if (!grouped.has(code)) grouped.set(code, []);
      grouped.get(code)!.push(official);
    }
    for (const list of grouped.values()) {
      list.sort((a, b) => {
        const aNC = a.roles?.includes("NC") ? 0 : 1;
        const bNC = b.roles?.includes("NC") ? 0 : 1;
        if (aNC !== bNC) return aNC - bNC;
        return (a.city || "").localeCompare(b.city || "");
      });
    }
    return grouped;
  });

  // Officials carry contact info — gate it behind sign-in so it isn't shown directly to
  // logged-out visitors; the public projection still ships the data, this is a display-only gate.
  const showOfficials = $derived(auth.isAuthenticated);

  function sceneFor(code: string) {
    if (code === WORLDWIDE) {
      return {
        code: WORLDWIDE,
        name: m.community_worldwide(),
        pinned: [] as LinkEntry[],
        groups: communityLinks.filter(e => !(e.link.countries?.length)),
        hidden: hiddenLinks.filter(e => linkPlacement(e.link) === "community" && !(e.link.countries?.length)),
        officials: [] as UserListItem[],
      };
    }
    const isPinnedHere = (e: LinkEntry) => !!e.link.pinned_countries?.includes(code);
    return {
      code,
      name: countries[code]?.name || code,
      pinned: nonGlobal.filter(isPinnedHere),
      groups: communityLinks.filter(e => !!e.link.countries?.includes(code) && !isPinnedHere(e)),
      hidden: hiddenLinks.filter(e =>
        linkPlacement(e.link) === "community"
          ? !!e.link.countries?.includes(code)
          : e.user.country === code
      ),
      officials: officialsByCountry.get(code) || [],
    };
  }

  const knownCountries = $derived.by(() => {
    const codes = new Set<string>(officialsByCountry.keys());
    for (const e of nonGlobal) {
      for (const c of e.link.countries ?? []) codes.add(c);
      for (const c of e.link.pinned_countries ?? []) codes.add(c);
    }
    codes.delete("??");
    return [...codes]
      .map(code => ({ code, name: countries[code]?.name || code }))
      .sort((a, b) => a.name.localeCompare(b.name));
  });

  const sponsorCards = $derived.by(() => {
    if (!sponsorMode) return [];
    const own = ownCountry && officialsByCountry.has(ownCountry) ? [ownCountry] : null;
    return (own ?? [...officialsByCountry.keys()].sort((a, b) =>
      (countries[a]?.name || a).localeCompare(countries[b]?.name || b)
    )).map(sceneFor);
  });

  const sceneCode = $derived(pickedScene ?? ownCountry ?? WORLDWIDE);
  const scene = $derived(sceneFor(sceneCode));
  const reader = $derived(auth.user as UserListItem | null);
  const readerLeads = $derived(isOfficial(auth.user));
  const canCurateScene = $derived(
    sceneCode === WORLDWIDE ? canModerate(null) : canPromoteNational(sceneCode)
  );
  const suggestions = $derived.by(() => {
    if (sceneCode === WORLDWIDE || !canPromoteNational(sceneCode)) return [];
    const local = [
      ...communityLinks.filter(e => e.link.countries?.includes(sceneCode) && !e.link.pinned_countries?.includes(sceneCode)),
      ...allContentLinks.filter(e => e.user.country === sceneCode && !e.link.pinned_countries?.includes(sceneCode)),
    ];
    return local.slice(0, 3);
  });

  const topCountries = $derived.by(() => {
    const weight = new Map<string, number>();
    const add = (code: string | null) => {
      if (code && code !== sceneCode && code !== ownCountry) weight.set(code, (weight.get(code) ?? 0) + 1);
    };
    for (const e of nonGlobal) {
      for (const c of e.link.countries ?? []) add(c);
      for (const c of e.link.pinned_countries ?? []) add(c);
    }
    for (const o of officials) add(o.country);
    return [...weight.entries()].sort((a, b) => b[1] - a[1]).slice(0, 3).map(([code]) => code);
  });

  const contentLinks = $derived(
    sceneCode === WORLDWIDE
      ? allContentLinks
      : allContentLinks.filter(e => !e.link.pinned_countries?.includes(sceneCode))
  );

  const poolLanguages = $derived.by(() => {
    const langs = new Set<string>();
    for (const e of allContentLinks) for (const lang of e.link.languages || []) langs.add(lang);
    return [...langs].sort();
  });

  const poolItems = $derived.by(() => {
    const items = contentLinks.filter(e => {
      if (selectedMedia && reference.media[e.link.type] !== selectedMedia) return false;
      const languages = e.link.languages || [];
      // A language-less link predates the requirement: it shows under every filter.
      if (selectedLanguages.length && languages.length) {
        return languages.some(l => selectedLanguages.includes(l));
      }
      return true;
    });
    return items.sort((a, b) => {
      const aOff = a.user.roles?.some(r => r === "IC" || r === "NC" || r === "Prince") ? 0 : 1;
      const bOff = b.user.roles?.some(r => r === "IC" || r === "NC" || r === "Prince") ? 0 : 1;
      if (aOff !== bOff) return aOff - bOff;
      return a.user.name.localeCompare(b.user.name);
    });
  });

  const ownLinks = $derived(auth.user?.community_links ?? []);

  async function loadData() {
    try {
      const country = auth.user?.country;
      upcoming = (await getFilteredTournaments({ tab: "upcoming", countries: country ? [country] : undefined }, 0, 1)).total;
      const allUsers = await getUserListItems();
      allUsersWithLinks = allUsers.filter(u => !u.deleted_at && u.community_links?.length);
      // Officials directory: NC/Prince reachable by contact info — independent of
      // community_links (an official with an email but no link must still show).
      officials = allUsers.filter(u =>
        !u.deleted_at &&
        u.roles?.some(r => r === "NC" || r === "Prince") &&
        (u.contact_email || u.discord_id || u.contact_phone)
      );
      loadError = null;
    } catch (e) {
      loadError = toUserMessage(e, m.community_error_load());
      console.error("Error loading community:", e);
    } finally {
      loaded = true;
    }
  }

  const isExpanded = (code: string) => (code === ownCountry) !== toggledCards.has(code);

  function toggleCard(code: string) {
    const next = new Set(toggledCards);
    if (next.has(code)) next.delete(code);
    else next.add(code);
    toggledCards = next;
  }

  function toggleLanguage(lang: string) {
    selectedLanguages = selectedLanguages.includes(lang)
      ? selectedLanguages.filter(l => l !== lang)
      : [...selectedLanguages, lang];
  }

  async function saveLink(
    link: CommunityLink,
    state: string | null,
    pinnedCountries: string[] | null,
    newOwner: { uid: string } | null,
    previousUrl: string | null,
  ): Promise<boolean> {
    const entry = editing;
    const payload = {
      ...link,
      ...(state !== null ? { state } : {}),
      ...(pinnedCountries !== null ? { pinned_countries: pinnedCountries } : {}),
    };
    if (!entry && newOwner) {
      try {
        await apiRequest(`/api/users/${newOwner.uid}/community-links`, {
          method: "POST",
          body: JSON.stringify(payload),
        });
        await loadData();
        return true;
      } catch (e: any) {
        showToast({ type: "error", message: e.detail || m.profile_save_error() });
        return false;
      }
    }
    if (entry && !isOwn(entry)) {
      try {
        await apiRequest(`/api/users/${entry.user.uid}/community-link-moderation`, {
          method: "PATCH",
          body: JSON.stringify({ ...payload, url: previousUrl, owner_uid: newOwner?.uid }),
        });
        await loadData();
        return true;
      } catch (e: any) {
        showToast({ type: "error", message: e.detail || m.community_moderation_failed() });
        return false;
      }
    }
    const links = previousUrl
      ? ownLinks.map(l => (l.url === previousUrl ? payload : l))
      : [...ownLinks, payload];
    const ok = await updateProfile({ community_links: links });
    if (!ok) showToast({ type: "error", message: m.profile_save_error() });
    return ok;
  }

  async function pinInCountry(entry: LinkEntry, country: string) {
    const nextPins = [...new Set([...(entry.link.pinned_countries ?? []), country])].sort();
    if (isOwn(entry)) {
      const links = ownLinks.map(l => (l.url === entry.link.url ? { ...l, pinned_countries: nextPins } : l));
      if (!(await updateProfile({ community_links: links }))) {
        showToast({ type: "error", message: m.profile_save_error() });
      }
      return;
    }
    try {
      await apiRequest(`/api/users/${entry.user.uid}/community-link-moderation`, {
        method: "PATCH",
        body: JSON.stringify({ url: entry.link.url, pinned_countries: nextPins }),
      });
      await loadData();
    } catch (e: any) {
      showToast({ type: "error", message: e.detail || m.community_moderation_failed() });
    }
  }

  async function unhide(entry: LinkEntry) {
    if (isOwn(entry)) {
      const links = ownLinks.map(l => (l.url === entry.link.url ? { ...l, state: "none" } : l));
      if (!(await updateProfile({ community_links: links }))) {
        showToast({ type: "error", message: m.profile_save_error() });
      }
      return;
    }
    try {
      await apiRequest(`/api/users/${entry.user.uid}/community-link-moderation`, {
        method: "PATCH",
        body: JSON.stringify({ url: entry.link.url, state: "none" }),
      });
      await loadData();
    } catch (e: any) {
      showToast({ type: "error", message: e.detail || m.community_moderation_failed() });
    }
  }

  let languageSeeded = false;
  $effect(() => {
    if (languageSeeded || poolLanguages.length === 0 || auth.isLoading) return;
    languageSeeded = true;
    const spoken = new Set([getLocale(), COUNTRY_LANGUAGE[ownCountry ?? ""]]);
    selectedLanguages = poolLanguages.filter(l => spoken.has(l));
  });

  $effect(() => {
    loadData();
    const handler = (event: { type: string }) => {
      if (event.type === "user" || event.type === "sync_complete") loadData();
    };
    syncManager.addEventListener(handler);
    return () => syncManager.removeEventListener(handler);
  });
</script>

{#if !loaded}
  <div class="text-center py-8 text-ink-muted">{m.common_loading()}</div>
{:else if loadError}
  <div class="text-center py-8 text-ink-muted">{loadError}</div>
{:else}
  {#if sponsorMode && auth.isAuthenticated}
    <div class="p-4 mb-6 rounded-lg border text-sm banner-info">
      {m.community_sponsor_cta()}
    </div>
  {/if}

  {#if !auth.isAuthenticated}
    <div class="p-4 mb-6 rounded-lg bg-surface-muted border border-line-strong text-sm text-ink">
      {m.community_login_prompt()}
      <a href="/login" class="underline text-link hover:text-link-soft ml-1">{m.community_sign_in()}</a>
    </div>
  {/if}

  {#if auth.isAuthenticated && !ownCountry}
    <div class="p-4 mb-6 rounded-lg border text-sm banner-warn">
      {m.community_set_country_prompt()}
      <a href="/profile" class="underline hover:text-warn ml-1">{m.community_go_to_profile()}</a>
    </div>
  {/if}

  {#if sponsorMode}
    <div class="mb-8 space-y-2">
      {#each sponsorCards as card (card.code)}
        <CommunityCountryCard
          code={card.code}
          name={card.name}
          officials={card.officials}
          isOwnCountry={card.code === ownCountry}
          expanded={isExpanded(card.code)}
          {showOfficials}
          onToggle={() => toggleCard(card.code)}
        />
      {/each}
    </div>
  {:else}
    {#if globalLinks.length > 0 || upcoming > 0}
      <section class="@container mb-8 rounded-xl border border-accent-soft-border bg-accent-soft/25 p-3 sm:p-4" aria-label={m.community_scope_global()}>
        {#if globalLinks.length > 0}
          <div class="grid grid-cols-1 @sm:grid-cols-2 @3xl:grid-cols-3 gap-2">
            {#each globalLinks as entry (entry.user.uid + entry.link.url)}
              <CommunityLinkTile link={entry.link} ownerName={entry.user.name}
                onEdit={canEdit(entry) ? () => { editing = entry; } : undefined} />
            {/each}
          </div>
        {/if}
        {#if upcoming > 0}
          {@const country = ownCountry ? countries[ownCountry]?.name : null}
          <a href="/tournaments" class="{globalLinks.length > 0 ? 'mt-2' : ''} flex items-center gap-3 p-3 min-h-14 rounded-lg bg-accent-strong text-white hover:opacity-90 transition-opacity">
            <CalendarDays class="w-6 h-6 shrink-0" />
            <span class="flex-1 min-w-0 flex flex-col">
              <strong class="text-sm font-semibold">
                {country
                  ? (upcoming === 1 ? m.community_tournaments_in_one({ count: "1", country }) : m.community_tournaments_in_many({ count: String(upcoming), country }))
                  : (upcoming === 1 ? m.community_tournaments_one({ count: "1" }) : m.community_tournaments_many({ count: String(upcoming) }))}
              </strong>
              <span class="text-sm opacity-90">{m.community_tournaments_hint()}</span>
            </span>
            <ChevronRight class="w-5 h-5 shrink-0" />
          </a>
        {/if}
      </section>
    {/if}

    {#key scene.code}
      <CommunityScene
        code={scene.code}
        name={scene.name}
        pinned={scene.pinned}
        groups={scene.groups}
        hidden={scene.hidden}
        officials={scene.officials}
        {suggestions}
        {reader}
        {readerLeads}
        visiting={scene.code !== ownCountry}
        {showOfficials}
        canCurate={canCurateScene}
        {curating}
        {knownCountries}
        {topCountries}
        {ownCountry}
        {canEdit}
        onEdit={(entry) => { editing = entry; }}
        onPin={(entry) => pinInCountry(entry, scene.code)}
        onUnhide={unhide}
        onSelectScene={(code) => { pickedScene = code === ownCountry ? null : code; }}
        onCurate={() => { curating = !curating; }}
      />
    {/key}

    <CommunityContentPool
      items={poolItems}
      languages={poolLanguages}
      mediaKinds={reference.mediaKinds}
      {selectedLanguages}
      {selectedMedia}
      {canEdit}
      onToggleLanguage={toggleLanguage}
      onSelectMedia={(kind) => { selectedMedia = kind; }}
      onClearFilters={() => { selectedLanguages = []; selectedMedia = null; }}
      onEdit={(entry) => { editing = entry; }}
    />
  {/if}

  {#if sponsorMode && sponsorCards.length === 0}
    <div class="text-center py-12">
      <Users class="mx-auto h-12 w-12 text-ink-faint mb-4" />
      <h3 class="text-lg font-medium text-ink-strong mb-2">{m.community_no_officials()}</h3>
      <p class="text-ink-muted">{m.community_no_officials_hint()}</p>
    </div>
  {/if}

  {#if adding || editing}
    <CommunityLinkEditor
      link={editing?.link ?? null}
      owner={editing ? editing.user : null}
      canEditUrl={!editing || isOwn(editing)}
      takenUrls={editing && !isOwn(editing) ? [] : ownLinks.map(l => l.url)}
      defaultLanguage={COUNTRY_LANGUAGE[ownCountry ?? ""] || getLocale()}
      onclose={() => { adding = false; editing = null; }}
      onsave={saveLink}
    />
  {/if}
{/if}
