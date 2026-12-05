<script lang="ts">
  import CommunityLinkTile from "./CommunityLinkTile.svelte";
  import ContactChannels from "./ContactChannels.svelte";
  import { getCountryFlag, loadCities } from "#lib/geonames.ts";
  import type { CommunityLink } from "#lib/types.ts";
  import type { UserListItem } from "#lib/db.ts";
  import { ChevronRight, EyeOff, Pin, Unlink } from "@lucide/svelte";
  import * as m from '#lib/paraglide/messages.js';

  interface LinkEntry { user: UserListItem; link: CommunityLink }
  interface City { key: string; name: string; princes: UserListItem[] }

  interface Props {
    code: string;
    name: string;
    pinned: LinkEntry[];
    groups: LinkEntry[];
    hidden: LinkEntry[];
    officials: UserListItem[];
    suggestions: LinkEntry[];
    reader: UserListItem | null;
    readerLeads: boolean;
    visiting: boolean;
    showOfficials: boolean;
    canCurate: boolean;
    curating: boolean;
    canEdit: (entry: LinkEntry) => boolean;
    onEdit: (entry: LinkEntry) => void;
    onPin: (entry: LinkEntry) => void;
    onUnhide: (entry: LinkEntry) => void;
    onBack: () => void;
    onCurate: () => void;
  }
  let {
    code, name, pinned, groups, hidden, officials, suggestions, reader, readerLeads, visiting,
    showOfficials, canCurate, curating, canEdit, onEdit, onPin, onUnhide, onBack, onCurate,
  }: Props = $props();

  const NEAR_KM = 100;
  const SHOWN_LINKS = 4;
  const SHOWN_CITIES = 3;
  const since = (iso: string) =>
    new Date(iso).toLocaleString(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });

  let allLinks = $state(false);
  let allCities = $state(false);
  let chosen = $state<string | null>(null);
  let nearest = $state<string | null>(null);

  const others = $derived(officials.filter(o => o.uid !== reader?.uid));
  const coordinators = $derived(others.filter(o => o.roles?.includes("NC")));
  const princes = $derived(others.filter(o => o.roles?.includes("Prince")));
  const cityKnown = $derived(!!reader?.city_geoname_id);
  const local = $derived(!visiting && !readerLeads);
  const cities = $derived.by(() => {
    const byKey = new Map<string, City>();
    for (const prince of princes) {
      const key = prince.city_geoname_id ? String(prince.city_geoname_id) : prince.city || prince.uid;
      const city = byKey.get(key);
      if (city) city.princes.push(prince);
      else byKey.set(key, { key, name: prince.city || prince.name, princes: [prince] });
    }
    return [...byKey.values()];
  });
  const leadCity = $derived(
    cities.find(c => c.key === chosen)
      ?? (local ? cities.find(c => c.key === nearest) : undefined)
      ?? (coordinators[0] ? undefined : cities[0]),
  );
  const leads = $derived(leadCity ? leadCity.princes : coordinators.slice(0, 1));
  const otherCities = $derived(cities.filter(c => c.key !== leadCity?.key));
  const links = $derived([...pinned, ...groups]);

  $effect(() => {
    const home = reader?.city_geoname_id;
    const candidates = princes.filter(p => p.city_geoname_id);
    if (!local || !home || candidates.length === 0) { nearest = null; return; }
    let cancelled = false;
    loadCities().then((cities) => {
      if (cancelled) return;
      const at = new Map(cities.map(c => [c.geoname_id, c]));
      const origin = at.get(home);
      if (!origin) { nearest = null; return; }
      let best: { key: string; km: number } | null = null;
      for (const prince of candidates) {
        const place = at.get(prince.city_geoname_id!);
        if (!place) continue;
        const km = distanceKm(origin.latitude, origin.longitude, place.latitude, place.longitude);
        if (km <= NEAR_KM && (!best || km < best.km)) best = { key: String(prince.city_geoname_id), km };
      }
      nearest = best?.key ?? null;
    });
    return () => { cancelled = true; };
  });

  function distanceKm(lat1: number, lon1: number, lat2: number, lon2: number): number {
    const rad = Math.PI / 180;
    const a = Math.sin(((lat2 - lat1) * rad) / 2) ** 2
      + Math.cos(lat1 * rad) * Math.cos(lat2 * rad) * Math.sin(((lon2 - lon1) * rad) / 2) ** 2;
    return 12742 * Math.asin(Math.sqrt(a));
  }

  const roleLine = (official: UserListItem) =>
    official.roles?.includes("NC")
      ? m.community_role_nc()
      : official.city
        ? (local && String(official.city_geoname_id) === nearest
          ? m.community_role_prince_local({ city: official.city })
          : m.community_role_prince_of({ city: official.city }))
        : m.community_role_prince();

  const initials = (n: string) => n.split(/\s+/).slice(0, 2).map(w => w[0] ?? "").join("").toUpperCase();
  const chip = "px-3 min-h-11 rounded-full text-sm font-medium bg-surface-hover text-ink hover:bg-surface-active transition-colors";
</script>

{#snippet contact(official: UserListItem)}
  <div class="flex items-center gap-3">
    <span class="grid place-items-center w-11 h-11 shrink-0 rounded-full bg-accent-soft/40 text-link text-sm font-semibold" aria-hidden="true">{initials(official.name)}</span>
    <span class="min-w-0 flex flex-col">
      <a href="/users/{official.uid}" class="font-medium text-ink-strong hover:text-link transition-colors truncate">{official.name}</a>
      <span class="text-xs text-ink-muted">{roleLine(official)}</span>
    </span>
  </div>
  <div class="flex flex-wrap items-center gap-x-4 mt-1 text-sm">
    <ContactChannels contact={official} />
  </div>
{/snippet}

<section class="@container mb-8" aria-label={name}>
  <div class="flex items-center justify-between gap-3 mb-3">
    <h2 class="text-lg font-medium text-ink-strong">
      <span aria-hidden="true">{getCountryFlag(code)}</span> {name}
    </h2>
    <div class="flex items-center gap-1">
      {#if visiting && reader?.country}
        <button type="button" onclick={onBack} class="min-h-11 px-3 text-sm text-link hover:text-link-soft">{m.community_scene_back()}</button>
      {/if}
      {#if canCurate}
        <button type="button" onclick={onCurate} aria-pressed={curating}
          class="min-h-11 px-3 rounded-full text-sm font-medium transition-colors {curating ? 'bg-accent-strong text-white' : 'text-link hover:bg-surface-hover'}">
          {m.community_curate()}
        </button>
      {/if}
    </div>
  </div>

  {#if showOfficials && leads.length > 0}
    <div class="rounded-lg border border-line bg-surface-card p-4 mb-3">
      {#if local && !cityKnown && princes.length > 0}
        <div class="flex items-center justify-between gap-3 mb-3 p-3 rounded border text-sm banner-info">
          <span>{m.community_set_city_prompt()}</span>
          <a href="/profile" class="min-h-11 inline-flex items-center shrink-0 font-medium underline">{m.community_set_city()}</a>
        </div>
      {/if}
      {#each leads as official, i (official.uid)}
        <div class={i > 0 ? "mt-3 pt-3 border-t border-line" : ""}>{@render contact(official)}</div>
      {/each}
      {#if coordinators[0] && !leads.some(o => o.uid === coordinators[0]?.uid)}
        <a href="/users/{coordinators[0].uid}" class="mt-3 pt-3 border-t border-line flex items-center justify-between gap-2 min-h-11 text-sm text-ink hover:text-link">
          <span>{m.community_role_nc()} · <strong class="font-medium">{coordinators[0].name}</strong></span>
          <ChevronRight class="w-4 h-4 text-ink-faint" />
        </a>
      {/if}
    </div>
  {/if}

  {#if canCurate && curating && pinned.length === 0 && suggestions.length > 0}
    <div class="rounded-lg border border-dashed border-line-strong p-4 mb-3">
      <p class="text-sm font-medium text-ink-strong">{m.community_curate_empty_title({ country: name })}</p>
      <p class="text-sm text-ink-muted mb-3">{m.community_curate_empty_hint()}</p>
      <div class="space-y-2">
        {#each suggestions as entry (entry.user.uid + entry.link.url)}
          <div class="flex items-center gap-2">
            <div class="flex-1 min-w-0">
              <CommunityLinkTile link={entry.link} ownerName={entry.user.name}
                detail={m.community_shared_by({ name: entry.user.name })} />
            </div>
            <button type="button" onclick={() => onPin(entry)}
              class="inline-flex items-center gap-1 min-h-11 px-3 rounded-full text-sm font-medium bg-surface-hover text-ink hover:bg-surface-active transition-colors">
              <Pin class="w-4 h-4" /> {m.community_pin()}
            </button>
          </div>
        {/each}
      </div>
    </div>
  {/if}

  {#if links.length > 0}
    <div class="grid grid-cols-1 @sm:grid-cols-2 @3xl:grid-cols-3 gap-2">
      {#each (allLinks ? links : links.slice(0, SHOWN_LINKS)) as entry (entry.user.uid + entry.link.url)}
        <CommunityLinkTile link={entry.link} ownerName={entry.user.name}
          onEdit={canEdit(entry) ? () => onEdit(entry) : undefined} />
      {/each}
    </div>
    {#if !allLinks && links.length > SHOWN_LINKS}
      <button type="button" onclick={() => { allLinks = true; }} class="mt-2 min-h-11 text-sm text-link hover:text-link-soft">
        {m.community_show_more({ count: String(links.length - SHOWN_LINKS) })}
      </button>
    {/if}
  {/if}

  {#if links.length === 0 && !(showOfficials && leads.length > 0) && !(curating && suggestions.length > 0)}
    <p class="text-sm text-ink-muted">{m.community_scene_empty({ country: name })}</p>
  {/if}

  {#if curating && hidden.length > 0}
    <div class="mt-4">
      <p class="flex items-center gap-1.5 mb-2 text-sm text-ink-muted"><EyeOff class="w-4 h-4" /> {m.community_hidden_title()}</p>
      <div class="space-y-2">
        {#each hidden as entry (entry.user.uid + entry.link.url)}
          <div class="flex items-center gap-2">
            <div class="flex-1 min-w-0">
              <div class="opacity-60">
                <CommunityLinkTile link={entry.link} ownerName={entry.user.name}
                  onEdit={canEdit(entry) ? () => onEdit(entry) : undefined} />
              </div>
              {#if entry.link.unreachable_since}
                <p class="flex items-center gap-1.5 px-1 pt-1 text-xs text-ink-muted">
                  <Unlink class="w-3.5 h-3.5 shrink-0" /> {m.community_link_unreachable({ date: since(entry.link.unreachable_since) })}
                </p>
              {/if}
            </div>
            {#if entry.link.moderation === "hidden"}
              <button type="button" onclick={() => onUnhide(entry)}
                class="min-h-11 px-3 rounded-full text-sm font-medium bg-surface-hover text-ink hover:bg-surface-active transition-colors">
                {m.community_unhide()}
              </button>
            {/if}
          </div>
        {/each}
      </div>
    </div>
  {/if}

  {#if showOfficials && otherCities.length > 0}
    <div class="flex flex-wrap items-center gap-2 mt-4">
      <span class="w-full text-sm text-ink-muted">{m.community_other_cities({ country: name })}</span>
      {#each (allCities ? otherCities : otherCities.slice(0, SHOWN_CITIES)) as city (city.key)}
        <button type="button" onclick={() => { chosen = city.key; }} class={chip}>{city.name}</button>
      {/each}
      {#if !allCities && otherCities.length > SHOWN_CITIES}
        <button type="button" onclick={() => { allCities = true; }} class="{chip} text-link">
          {m.community_all_count({ count: String(otherCities.length) })}
        </button>
      {/if}
    </div>
  {/if}
</section>
