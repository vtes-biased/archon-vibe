<script lang="ts">
  import { untrack } from "svelte";
  import { getAllLeagues, getOfficialCountryCodes } from "#lib/db.ts";
  import { syncManager } from "#lib/sync.ts";
  import { getCountries, filterCountries, getCountryFlag } from "#lib/geonames.ts";
  import { seesAllCountries } from "#lib/roles.ts";
  import { getAuthState } from "#lib/stores/auth.svelte.ts";
  import { canManageLeagues } from "#lib/engine.ts";
  import { formatCalendarDate, localToday, normalizeSearch } from "#lib/utils.ts";
  import type { League, LeagueStandingsMode } from "#lib/types.ts";
  import { Loader2, FlagTriangleRight, Plus } from "@lucide/svelte";
  import Badge from "#lib/components/Badge.svelte";
  import Button from "#lib/components/Button.svelte";
  import * as m from '#lib/paraglide/messages.js';

  let leagues = $state<League[]>([]);
  let metaLeagueNames = $state<Record<string, string>>({});
  let loaded = $state(false);

  let searchQuery = $state("");
  let selectedCountry = $state<string>("all");
  let showPast = $state(false);

  const countries = getCountries();
  const auth = $derived(getAuthState());
  const canCreate = $derived(canManageLeagues(auth.user).allowed);
  let officialCountries = $state<Set<string>>(new Set());
  let viewCountryCodes = $state<Set<string>>(new Set());
  const sortedCountries = $derived(
    filterCountries(
      seesAllCountries(auth.user) ? null : [...officialCountries, ...viewCountryCodes],
      [selectedCountry === "all" ? null : selectedCountry],
    )
  );
  // Logged-out viewers never see past leagues; the toggle is hidden for them, so a
  // stale showPast=true (toggled on before logout) must not leak through filter or copy.
  const effectiveShowPast = $derived(showPast && auth.isAuthenticated);

  function standingsModeLabel(mode: LeagueStandingsMode): string {
    switch (mode) {
      case "RTP": return m.league_standings_rtp();
      case "Score": return m.league_standings_score();
      case "GP": return m.league_standings_gp();
      default: return mode;
    }
  }

  function formatDateRange(league: League): string {
    if (!league.start) return "—";
    const start = formatCalendarDate(league.start);
    return `${start} – ${league.finish ? formatCalendarDate(league.finish) : m.league_ongoing()}`;
  }

  function isActive(league: League): boolean {
    return !league.finish || league.finish > localToday();
  }

  async function loadLeagues() {
    try {
      let [all, official] = await Promise.all([getAllLeagues(), getOfficialCountryCodes()]);
      officialCountries = official;
      // Resolve parent meta-league names from the full (unfiltered) set
      const byUid = new Map(all.filter(l => !l.deleted_at).map(l => [l.uid, l.name]));
      const metaMap: Record<string, string> = {};
      for (const l of all) {
        if (!l.deleted_at && l.parent_uid && byUid.has(l.parent_uid)) metaMap[l.uid] = byUid.get(l.parent_uid)!;
      }
      metaLeagueNames = metaMap;
      all = all.filter(l => !l.deleted_at);
      if (!effectiveShowPast) {
        all = all.filter(l => isActive(l));
      }
      viewCountryCodes = new Set(all.map(l => l.country).filter((c): c is string => !!c));
      if (selectedCountry !== "all") {
        all = all.filter(l => !l.country || l.country === selectedCountry);
      }
      if (searchQuery.trim()) {
        const q = normalizeSearch(searchQuery.trim());
        all = all.filter(l => normalizeSearch(l.name).includes(q));
      }
      all.sort((a, b) => {
        const da = a.start || a.modified;
        const db_ = b.start || b.modified;
        return db_.localeCompare(da);
      });
      leagues = all;
    } finally {
      loaded = true;
    }
  }

  $effect(() => {
    const _s = searchQuery;
    const _c = selectedCountry;
    const _p = showPast;
    const _a = auth.isAuthenticated;
    untrack(() => loadLeagues());
  });

  $effect(() => {
    const handleSyncEvent = (event: { type: string }) => {
      if (event.type === "league" || event.type === "user" || event.type === "sync_complete") {
        loadLeagues();
      }
    };
    syncManager.addEventListener(handleSyncEvent);
    return () => syncManager.removeEventListener(handleSyncEvent);
  });
</script>

<svelte:head>
  <title>{m.leagues_title()} - Archon</title>
</svelte:head>

<div class="p-4 sm:p-8">
  <div class="max-w-6xl mx-auto">
    <div class="flex items-center justify-between mb-6">
      <h1 class="text-3xl font-semibold text-accent">{m.leagues_title()}</h1>

      {#if canCreate}
        <Button variant="create" size="lg" href="/leagues/new">
          <Plus class="w-4 h-4" aria-hidden="true" />
          {m.league_new_btn()}
        </Button>
      {/if}
    </div>

    <div class="bg-surface-card rounded-lg shadow p-4 mb-6 border border-line">
      <div class="flex flex-wrap gap-4 items-end">
        <div class="flex-1 min-w-[200px]">
          <label for="search" class="block text-sm font-medium text-ink-muted mb-1">{m.common_search()}</label>
          <input
            id="search"
            type="text"
            bind:value={searchQuery}
            placeholder={m.league_search_placeholder()}
            class="w-full px-3 py-2 border border-line-strong rounded-lg bg-surface-card text-ink-bright placeholder:text-ink-faint"
          />
        </div>

        <div class="min-w-[180px]">
          <label for="country-filter" class="block text-sm font-medium text-ink-muted mb-1">{m.common_country()}</label>
          <select
            id="country-filter"
            bind:value={selectedCountry}
            class="w-full px-3 py-2 border border-line-strong rounded-lg bg-surface-card text-ink-bright"
          >
            <option value="all">{m.league_all_countries()}</option>
            {#each sortedCountries as country}
              <option value={country.iso_code}>{country.name} {getCountryFlag(country.iso_code)}</option>
            {/each}
          </select>
        </div>

        {#if auth.isAuthenticated}
          <div class="flex items-center gap-3 pb-1">
            <label class="inline-flex items-center gap-2 cursor-pointer">
              <input type="checkbox" bind:checked={showPast} class="sr-only peer" />
              <div class="relative w-11 h-6 bg-surface-active rounded-full peer-checked:bg-accent-strong transition-colors">
                <div class="absolute top-0.5 left-0.5 w-5 h-5 bg-white rounded-full transition-transform" class:translate-x-5={showPast}></div>
              </div>
              <span class="text-sm text-ink">{m.league_show_past()}</span>
            </label>
          </div>
        {/if}
      </div>
    </div>

    {#if leagues.length > 0}
      <div class="bg-surface-card rounded-lg shadow overflow-hidden border border-line">
        <div class="hidden sm:grid sm:grid-cols-12 gap-4 px-6 py-3 bg-surface-muted text-sm font-medium text-ink border-b border-line-strong">
          <div class="col-span-5">{m.common_name()}</div>
          <div class="col-span-3">{m.league_col_dates()}</div>
          <div class="col-span-2">{m.common_country()}</div>
          <div class="col-span-2">{m.league_col_standings()}</div>
        </div>

        <div class="divide-y divide-line">
          {#each leagues as league (league.uid)}
            <a
              href="/leagues/{league.uid}"
              class="block px-6 py-4 hover:bg-surface-muted/50 transition-colors"
            >
              <div class="sm:hidden space-y-2">
                <div class="flex items-start justify-between">
                  <div>
                    <div class="font-semibold text-ink-strong">{league.name}</div>
                    <div class="text-sm text-ink-muted mt-1">
                      {formatDateRange(league)}
                    </div>
                  </div>
                  <Badge kind="status" tone={isActive(league) ? "info" : "slate"}>
                    {isActive(league) ? m.league_status_active() : m.league_status_finished()}
                  </Badge>
                </div>
                <div class="flex gap-2 text-xs text-ink-faint">
                  <span>{standingsModeLabel(league.standings_mode)}</span>
                  {#if league.format}
                    <span>· {league.format}</span>
                  {/if}
                  {#if league.country}
                    <span>· {getCountryFlag(league.country)}</span>
                  {/if}
                  {#if league.kind === "Meta-League"}
                    <span>· {m.league_meta_badge()}</span>
                  {/if}
                  {#if metaLeagueNames[league.uid]}
                    <span class="text-warn/80" title={m.league_kind_meta()}>· {metaLeagueNames[league.uid]}</span>
                  {/if}
                </div>
              </div>

              <div class="hidden sm:grid sm:grid-cols-12 gap-4 items-center">
                <div class="col-span-5">
                  <div class="font-semibold text-ink-strong">
                    {league.name}
                    {#if league.kind === "Meta-League"}
                      <span class="ml-2"><Badge tone="amethyst">{m.league_meta_badge()}</Badge></span>
                    {/if}
                    {#if metaLeagueNames[league.uid]}
                      <span class="ml-2"><Badge tone="amethyst" truncate title={m.league_kind_meta()}>{metaLeagueNames[league.uid]}</Badge></span>
                    {/if}
                  </div>
                  {#if league.format}
                    <div class="text-xs text-ink-faint">{league.format}</div>
                  {/if}
                </div>
                <div class="col-span-3 text-sm text-ink-muted">
                  {formatDateRange(league)}
                </div>
                <div class="col-span-2 text-sm text-ink-muted">
                  {#if league.country}
                    {getCountryFlag(league.country)} {countries[league.country]?.name || league.country}
                  {:else}
                    {m.league_worldwide()}
                  {/if}
                </div>
                <div class="col-span-2 text-sm text-ink-muted">
                  {standingsModeLabel(league.standings_mode)}
                </div>
              </div>
            </a>
          {/each}
        </div>
      </div>

      <div class="mt-4 text-sm text-ink-muted">
        {m.league_total_count({ count: String(leagues.length) })}
      </div>
    {:else if !loaded}
      <div class="text-center py-12">
        <div class="text-ink-faint mb-4">
          <Loader2 class="mx-auto h-12 w-12 animate-spin" />
        </div>
        <h3 class="text-lg font-medium text-ink-strong mb-2">{m.common_loading()}</h3>
        <p class="text-ink-muted">{m.league_loading_hint()}</p>
      </div>
    {:else}
      <div class="text-center py-12">
        <div class="text-ink-faint mb-4">
          <FlagTriangleRight class="mx-auto h-12 w-12" />
        </div>
        <h3 class="text-lg font-medium text-ink-strong mb-2">{m.league_no_results()}</h3>
        <p class="text-ink-muted">
          {#if searchQuery.trim() || selectedCountry !== "all"}
            {m.league_adjust_filters()}
          {:else if !effectiveShowPast}
            {m.league_no_active()}
          {:else}
            {m.league_none_yet()}
          {/if}
        </p>
      </div>
    {/if}
  </div>
</div>
