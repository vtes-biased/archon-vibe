<script lang="ts">
  import { toUserMessage } from '#lib/errors.ts';
  import { untrack } from "svelte";
  import { goto } from "$app/navigation";
  import User from "./User.svelte";
  import DeceasedIcon from "./DeceasedIcon.svelte";
  import { getFilteredUsers, getUserListItems, getLastActive, hasAnyUsers, userHasPastSanctions, isUserCurrentlySanctioned, getRegistrationBarringLevels } from "#lib/db.ts";
  import { getCountries, filterCountries, getCountryFlag } from "#lib/geonames.ts";
  import { getRoleTone, seesAllCountries } from "#lib/roles.ts";
  import Badge, { badgeToneClass } from "#lib/components/Badge.svelte";
  import { syncManager } from "#lib/sync.ts";
  import { getAuthState } from "#lib/stores/auth.svelte.ts";
  import { isOfficial as engineIsOfficial, canSponsorMember, canListNonMember, canExportMembers } from "#lib/engine.ts";
  import { buildCsv } from "#lib/csv.ts";
  import { downloadBlob, formatCalendarDate } from "#lib/utils.ts";
  import { eighteenMonthsAgo } from "#lib/tournament-utils.ts";
  import { showToast } from "#lib/stores/toast.svelte.ts";
  import { displayContext } from "#lib/displayContext.ts";
  import type { User as UserType, Role } from "#lib/types.ts";
  import type { UserListItem } from "#lib/db.ts";
  import Button from '#lib/components/Button.svelte';
  import { RefreshCw, Users, Plus, X, Download, Copy } from "@lucide/svelte";
  import { dialogPanel } from "#lib/actions/dialog.ts";
  import { syncQueryParams, currentParams, readPageParam, pageParam } from "#lib/url-filters.ts";
  import * as m from '#lib/paraglide/messages.js';

  let filteredUsers = $state<UserListItem[]>([]);
  let lastActive = $state.raw(new Map<string, string>());
  let error = $state<string | null>(null);
  let isOnline = $state(navigator.onLine);
  let isSyncing = $state(true);
  let hasLoadedOnce = $state(false);
  let showSyncing = $state(false);
  // Delay showing syncing spinner to avoid flash on fast IDB reads
  $effect(() => {
    if (hasLoadedOnce || !isSyncing) { showSyncing = false; return; }
    const timer = setTimeout(() => { showSyncing = true; }, 200);
    return () => clearTimeout(timer);
  });

  let showCreateForm = $state(false);

  const availableRoles: Role[] = [
    "IC",
    "NC",
    "Prince",
    "Ethics",
    "PTC",
    "PT",
    "Judge",
    "DEV",
  ];

  // Deliberately absent from the syncQueryParams call below: the officials-only sponsor, no-VEKN and inactive toggles.
  const urlParams = currentParams();
  let currentPage = $state(readPageParam() + 1);
  let pageSize = 250;
  let selectedCountry = $state<string>(urlParams.get("country") ?? "all");
  let selectedRoles = $state<Role[]>(
    (urlParams.get("roles")?.split(",").filter(r => availableRoles.includes(r as Role)) ?? []) as Role[],
  );
  let searchQuery = $state(urlParams.get("q") ?? "");
  // Mirrored to the URL only once the search debounce fires, not per keystroke.
  let debouncedSearch = $state(urlParams.get("q") ?? "");
  let filterHasPastSanctions = $state(urlParams.get("past_sanctions") === "true");
  let filterCurrentlySanctioned = $state(urlParams.get("sanctioned") === "true");
  // Official-only sponsor-management filters (coopted_by / vekn_id). 'mine' and
  // 'none' are mutually exclusive (a member either was coopted by me or by no one).
  let sponsorFilter = $state<"all" | "mine" | "none">("all");
  let filterNoVekn = $state(false);
  let filterInactive = $state(false);

  let displayRefreshTimer: ReturnType<typeof setTimeout> | undefined;
  let isLoadingUsers = false;

  // Officials receive members' contact info (full projection), so only they can search by email/Discord
  // — advertise it in the placeholder for them alone. Identity, not authority: the search is filtered by what synced.
  const isOfficial = $derived(engineIsOfficial(getAuthState().user));

  // Below member level the store carries no standings or organisers, so no date can exist.
  const seesActivity = $derived(!!getAuthState().user?.vekn_id);

  const canSponsor = $derived(canSponsorMember(getAuthState().user).allowed);
  const canExport = $derived(canExportMembers(getAuthState().user));

  async function exportMembers() {
    const [barring, days] = await Promise.all([getRegistrationBarringLevels(), getLastActive()]);
    const rows: string[][] = [
      ["name", "vekn_id", "country", "city", "roles", "sanction", "last_active", "email", "phone", "discord"],
      ...filteredUsers.map((u) => [
        u.name,
        u.vekn_id ?? "",
        u.country ? countries[u.country]?.name ?? u.country : "",
        u.city ?? "",
        u.roles.join(" "),
        (barring.get(u.uid) ?? []).join(" "),
        days.get(u.uid) ?? "",
        u.contact_email ?? "",
        u.contact_phone ?? "",
        u.contact_discord ?? "",
      ]),
    ];
    downloadBlob(new Blob([buildCsv(rows)], { type: "text/csv;charset=utf-8" }), `members-${new Date().toISOString().slice(0, 10)}.csv`);
  }

  async function copyVekn(vekn: string) {
    try {
      await navigator.clipboard.writeText(vekn);
      showToast({ type: "success", message: m.user_list_vekn_copied({ vekn }) });
    } catch {
      showToast({ type: "error", message: m.user_list_vekn_copy_failed() });
    }
  }

  function openRow(e: MouseEvent, uid: string) {
    if ((e.target as Element).closest("a, button")) return;
    if (window.getSelection()?.toString()) return;
    goto(`/users/${uid}`);
  }

  const countries = getCountries();
  let memberCountryCodes = $state<Set<string>>(new Set());
  const sortedCountries = $derived(
    filterCountries(
      seesAllCountries(getAuthState().user) ? null : memberCountryCodes,
      [selectedCountry === "all" ? null : selectedCountry],
    )
  );

  async function loadCountryOptions() {
    const all = await getUserListItems();
    const codes = new Set<string>();
    for (const u of all) if (u.country) codes.add(u.country);
    memberCountryCodes = codes;
  }

  // A page restored from the URL can point past the end — clamp once loaded, or
  // the list renders empty with no controls to get back.
  $effect(() => {
    if (!hasLoadedOnce) return;
    const last = Math.max(1, totalPages);
    if (currentPage > last) untrack(() => { currentPage = last; });
  });

  const hasFilters = $derived(
    !!searchQuery.trim() || selectedCountry !== "all" || selectedRoles.length > 0
      || filterHasPastSanctions || filterCurrentlySanctioned || sponsorFilter !== "all" || filterNoVekn || filterInactive,
  );

  // One way out of a filtered-empty list, including one the nav menu restored.
  function clearFilters() {
    searchQuery = "";
    debouncedSearch = "";
    selectedCountry = "all";
    selectedRoles = [];
    filterHasPastSanctions = false;
    filterCurrentlySanctioned = false;
    sponsorFilter = "all";
    filterNoVekn = false;
    filterInactive = false;
    currentPage = 1;
    updateDisplayContext();
    loadUsers();
  }

  $effect(() => {
    syncQueryParams({
      q: debouncedSearch.trim() || null,
      country: selectedCountry === "all" ? null : selectedCountry,
      roles: selectedRoles.length ? selectedRoles.join(",") : null,
      past_sanctions: filterHasPastSanctions ? "true" : null,
      sanctioned: filterCurrentlySanctioned ? "true" : null,
      page: pageParam(currentPage - 1),
    });
  });

  // Paginate users (filtering happens in IndexedDB query)
  let paginatedUsers = $derived.by(() => {
    const start = (currentPage - 1) * pageSize;
    const end = start + pageSize;
    return filteredUsers.slice(start, end);
  });

  let totalPages = $derived(Math.ceil(filteredUsers.length / pageSize));

  async function loadUsers() {
    if (isLoadingUsers) {
      scheduleDisplayRefresh();
      return;
    }

    isLoadingUsers = true;
    try {
      error = null;

      if (seesActivity) {
        getLastActive().then((days) => { lastActive = days; }, (e) => console.error("Error loading last active dates:", e));
      }

      const { country, roles, nameSearch, hasPastSanctions, currentlySanctioned, sponsor, noVekn, inactive } = displayContext.getFilters();
      let users = await getFilteredUsers(country, roles, nameSearch);

      if (hasPastSanctions || currentlySanctioned) {
        const sanctionChecks = await Promise.all(
          users.map(async (user) => {
            let passes = true;
            if (hasPastSanctions) {
              passes = passes && await userHasPastSanctions(user.uid);
            }
            if (currentlySanctioned) {
              passes = passes && await isUserCurrentlySanctioned(user.uid);
            }
            return { user, passes };
          })
        );
        users = sanctionChecks.filter(({ passes }) => passes).map(({ user }) => user);
      }

      if (sponsor === "mine") {
        const myUid = getAuthState().user?.uid;
        users = users.filter((u) => !!myUid && u.coopted_by === myUid);
      } else if (sponsor === "none") {
        users = users.filter((u) => !u.coopted_by);
      }
      const viewer = getAuthState().user;
      const listable = new Map<string | null, boolean>();
      users = users.filter((u) => {
        if (u.vekn_id) return !noVekn;
        if (!noVekn && !nameSearch) return false;
        const country = u.country ?? null;
        if (!listable.has(country)) listable.set(country, canListNonMember(viewer, country));
        return listable.get(country)!;
      });

      if (inactive) {
        const days = await getLastActive();
        const cutoff = eighteenMonthsAgo();
        users = users.filter((u) => (days.get(u.uid) ?? "") < cutoff);
      }

      filteredUsers = users;

      if (!hasLoadedOnce) {
        const hasData = await hasAnyUsers();
        if (hasData) {
          hasLoadedOnce = true;
        }
      }

      updatePaginationContext();
    } catch (e) {
      error = toUserMessage(e, m.user_error_load_users());
      console.error("Error loading users:", e);
    } finally {
      isLoadingUsers = false;
    }
  }


  async function handleUserCreated(_created: UserType) {
    showCreateForm = false;
    await loadUsers();
  }

  function handleCreateCancel() {
    showCreateForm = false;
  }


  function handleSyncUserUpdate(user: UserType) {
    // matchesCurrentFilters sees the NEW data, so it only catches users moving INTO the filter — a
    // displayed user edited OUT of it (e.g. country FR→DE while filtering FR) would otherwise linger stale, so also refresh if currently displayed.
    const isDisplayed = filteredUsers.some((u) => u.uid === user.uid);
    if (!isDisplayed && !displayContext.matchesCurrentFilters(user)) {
      return;
    }

    scheduleDisplayRefresh();
  }

  function scheduleDisplayRefresh() {
    if (displayRefreshTimer) {
      return;
    }

    displayRefreshTimer = setTimeout(async () => {
      displayRefreshTimer = undefined;
      await loadUsers();
    }, 100);
  }

  function toggleRole(role: Role) {
    if (selectedRoles.includes(role)) {
      selectedRoles = selectedRoles.filter((r) => r !== role);
    } else {
      selectedRoles = [...selectedRoles, role];
    }
    currentPage = 1;

    updateDisplayContext();
    loadUsers();
  }

  function handleCountryChange(e: Event) {
    const target = e.target as HTMLSelectElement;
    selectedCountry = target.value;
    currentPage = 1;

    updateDisplayContext();
    loadUsers();
  }

  function updateDisplayContext() {
    const country = selectedCountry !== "all" ? selectedCountry : undefined;
    const roles = selectedRoles.length > 0 ? selectedRoles : undefined;
    const search = searchQuery.trim() || undefined;
    displayContext.setFilters(
      country,
      roles,
      search,
      filterHasPastSanctions,
      filterCurrentlySanctioned,
      sponsorFilter !== "all" ? sponsorFilter : undefined,
      filterNoVekn,
      filterInactive
    );
  }

  function setSponsorFilter(mode: "mine" | "none") {
    sponsorFilter = sponsorFilter === mode ? "all" : mode;
    currentPage = 1;
    updateDisplayContext();
    loadUsers();
  }

  function toggleNoVekn() {
    filterNoVekn = !filterNoVekn;
    currentPage = 1;
    updateDisplayContext();
    loadUsers();
  }

  function toggleInactive() {
    filterInactive = !filterInactive;
    currentPage = 1;
    updateDisplayContext();
    loadUsers();
  }

  function toggleSanctionFilter(type: "past" | "current") {
    if (type === "past") {
      filterHasPastSanctions = !filterHasPastSanctions;
    } else {
      filterCurrentlySanctioned = !filterCurrentlySanctioned;
    }
    currentPage = 1;
    updateDisplayContext();
    loadUsers();
  }

  let searchDebounceTimer: ReturnType<typeof setTimeout> | null = null;
  function handleSearchInput() {
    if (searchDebounceTimer) clearTimeout(searchDebounceTimer);
    searchDebounceTimer = setTimeout(() => {
      debouncedSearch = searchQuery;
      currentPage = 1;
      updateDisplayContext();
      loadUsers();
    }, 200);
  }

  function goToPage(page: number) {
    if (page >= 1 && page <= totalPages) {
      currentPage = page;
      updatePaginationContext();
    }
  }

  function updatePaginationContext() {
    const start = (currentPage - 1) * pageSize;
    const end = start + pageSize;
    const visibleUsers = filteredUsers.slice(start, end);
    displayContext.setPagination(currentPage, pageSize, visibleUsers);
  }

  // SSE connection is managed by +layout.svelte — this component only listens for events
  $effect(() => {
    untrack(() => {
      updateDisplayContext();
      loadUsers();
      loadCountryOptions();
    });

    if (syncManager.isSynced) {
      isSyncing = false;
      untrack(() => scheduleDisplayRefresh());
    }

    const handleSyncEvent = (event: any) => {
      if (event.type === "user" && event.data) {
        handleSyncUserUpdate(event.data);
        loadCountryOptions();
      } else if (event.type === "tournament" && event.data?.state === "Finished") {
        scheduleDisplayRefresh();
      } else if (event.type === "sync_complete") {
        isSyncing = false;
        scheduleDisplayRefresh();
        loadCountryOptions();
      } else if (event.type === "error") {
        error = event.error || m.sync_error_generic();
        isSyncing = false;
      } else if (event.type === "disconnected") {
        isSyncing = false;
      }
    };

    syncManager.addEventListener(handleSyncEvent);

    const handleOnline = () => { isOnline = true; };
    const handleOffline = () => { isOnline = false; };

    window.addEventListener("online", handleOnline);
    window.addEventListener("offline", handleOffline);

    return () => {
      syncManager.removeEventListener(handleSyncEvent);
      window.removeEventListener("online", handleOnline);
      window.removeEventListener("offline", handleOffline);

      if (displayRefreshTimer) {
        clearTimeout(displayRefreshTimer);
      }
      if (searchDebounceTimer) {
        clearTimeout(searchDebounceTimer);
      }
    };
  });
</script>

{#snippet copyVeknButton(vekn: string)}
  <button
    type="button"
    onclick={() => copyVekn(vekn)}
    aria-label={m.user_list_copy_vekn({ vekn })}
    title={m.user_list_copy_vekn({ vekn })}
    class="p-2 -m-1 text-ink-faint hover:text-link transition-colors"
  >
    <Copy class="w-3.5 h-3.5" aria-hidden="true" />
  </button>
{/snippet}

{#snippet noVeknSponsor(uid: string)}
  <span class="flex flex-wrap items-center gap-2">
    <Badge kind="status" tone="pending">{m.user_list_filter_no_vekn()}</Badge>
    <Button variant="primary" size="sm" href="/users/{uid}">{m.vekn_sponsor()}</Button>
  </span>
{/snippet}

<div class="p-4 sm:p-8">
  <div class="max-w-6xl mx-auto">
    <div class="mb-8">
      <div class="flex items-center justify-between mb-4">
        <h1 class="text-3xl font-semibold text-accent">{m.nav_users()}</h1>

        <div class="flex items-center gap-2">
        {#if canExport && filteredUsers.length > 0}
          <Button variant="ghost" onclick={exportMembers}>
            <Download class="w-4 h-4" aria-hidden="true" />
            {m.user_list_export_csv()}
          </Button>
        {/if}
        {#if canSponsor}
          <Button
            variant="create"
            size="lg"
            onclick={() => showCreateForm = true}
            disabled={!isOnline}
          >
            <Plus class="w-4 h-4" aria-hidden="true" />
            {m.user_list_new_user()}
          </Button>
        {/if}
        </div>
      </div>

      <div class="mb-4">
        <div
          class="bg-surface-card rounded-lg shadow p-4 mb-4 border border-line"
        >
          <div class="flex flex-wrap gap-4">
            <div class="flex-1 min-w-[200px]">
              <label
                for="name-search"
                class="block text-sm font-medium text-ink-muted mb-1"
              >
                {m.common_search()}
              </label>
              <input
                id="name-search"
                type="text"
                bind:value={searchQuery}
                oninput={handleSearchInput}
                placeholder={isOfficial ? m.user_list_search_placeholder_contacts() : m.user_list_search_placeholder()}
                class="w-full px-3 py-2 border border-line-strong rounded-lg bg-surface-card text-ink-bright placeholder:text-ink-faint"
              />
            </div>
            <div class="flex-1 min-w-[200px]">
              <label
                for="country-filter"
                class="block text-sm font-medium text-ink-muted mb-1"
              >
                {m.common_country()}
              </label>
              <select
                id="country-filter"
                onchange={handleCountryChange}
                value={selectedCountry}
                class="w-full pl-3 pr-9 py-2 border border-line-strong rounded-lg bg-surface-card text-ink-bright"
              >
                <option value="all">{m.user_list_all_countries()}</option>
                {#each sortedCountries as country}
                  <option value={country.iso_code}
                    >{country.name} {getCountryFlag(country.iso_code)}</option
                  >
                {/each}
              </select>
            </div>
          </div>

          <div class="mt-4">
            <div class="block text-sm font-medium text-ink-muted mb-2">{m.common_roles()}</div>
            <div class="flex flex-wrap gap-2">
              {#each availableRoles as role}
                <button
                  onclick={() => toggleRole(role)}
                  class="px-3 min-h-[44px] inline-flex items-center rounded text-sm font-medium transition-colors {selectedRoles.includes(
                    role,
                  )
                    ? badgeToneClass(getRoleTone(role))
                    : 'bg-surface-hover text-ink-muted hover:bg-surface-active'}"
                >
                  {role}
                </button>
              {/each}
            </div>
          </div>

          <div class="mt-4">
            <div class="block text-sm font-medium text-ink-muted mb-2">{m.sanction_mgr_title()}</div>
            <div class="flex flex-wrap gap-2">
              <button
                onclick={() => toggleSanctionFilter("past")}
                class="px-3 min-h-[44px] inline-flex items-center rounded text-sm font-medium transition-colors {filterHasPastSanctions
                  ? 'bg-accent-soft/60 text-link-soft'
                  : 'bg-surface-hover text-ink-muted hover:bg-surface-active'}"
              >
                {m.user_list_filter_sanctioned()}
              </button>
              <button
                onclick={() => toggleSanctionFilter("current")}
                class="px-3 min-h-[44px] inline-flex items-center rounded text-sm font-medium transition-colors {filterCurrentlySanctioned
                  ? 'bg-accent-soft/80 text-link-soft'
                  : 'bg-surface-hover text-ink-muted hover:bg-surface-active'}"
              >
                {m.user_list_filter_active_sanction()}
              </button>
            </div>
          </div>

          {#if isOfficial}
            <div class="mt-4">
              <div class="block text-sm font-medium text-ink-muted mb-2">{m.user_list_filter_sponsor_title()}</div>
              <div class="flex flex-wrap gap-2">
                <button
                  onclick={() => setSponsorFilter("mine")}
                  aria-pressed={sponsorFilter === "mine"}
                  disabled={filterNoVekn}
                  title={filterNoVekn ? m.user_list_filter_recruits_have_vekn() : undefined}
                  class="px-3 min-h-[44px] inline-flex items-center rounded text-sm font-medium transition-colors disabled:opacity-40 disabled:cursor-not-allowed {sponsorFilter === 'mine'
                    ? 'bg-accent-soft/60 text-link-soft'
                    : 'bg-surface-hover text-ink-muted hover:bg-surface-active'}"
                >
                  {m.user_list_filter_my_recruits()}
                </button>
                <button
                  onclick={() => setSponsorFilter("none")}
                  aria-pressed={sponsorFilter === "none"}
                  class="px-3 min-h-[44px] inline-flex items-center rounded text-sm font-medium transition-colors {sponsorFilter === 'none'
                    ? 'bg-accent-soft/60 text-link-soft'
                    : 'bg-surface-hover text-ink-muted hover:bg-surface-active'}"
                >
                  {m.user_list_filter_no_sponsor()}
                </button>
                <button
                  onclick={toggleNoVekn}
                  aria-pressed={filterNoVekn}
                  disabled={sponsorFilter === "mine"}
                  title={sponsorFilter === "mine" ? m.user_list_filter_recruits_have_vekn() : undefined}
                  class="px-3 min-h-[44px] inline-flex items-center rounded text-sm font-medium transition-colors disabled:opacity-40 disabled:cursor-not-allowed {filterNoVekn
                    ? 'bg-accent-soft/60 text-link-soft'
                    : 'bg-surface-hover text-ink-muted hover:bg-surface-active'}"
                >
                  {m.user_list_filter_no_vekn()}
                </button>
              </div>
            </div>
            {#if seesActivity}
            <div class="mt-4">
              <div class="block text-sm font-medium text-ink-muted mb-2">{m.user_list_last_active()}</div>
              <div class="flex flex-wrap gap-2">
                <button
                  onclick={toggleInactive}
                  aria-pressed={filterInactive}
                  class="px-3 min-h-[44px] inline-flex items-center rounded text-sm font-medium transition-colors {filterInactive
                    ? 'bg-accent-soft/60 text-link-soft'
                    : 'bg-surface-hover text-ink-muted hover:bg-surface-active'}"
                >
                  {m.user_list_filter_inactive()}
                </button>
              </div>
            </div>
            {/if}
          {/if}
        </div>
      </div>
    </div>

    {#if error}
      <div
        class="bg-accent-soft/20 border border-accent-soft-border rounded-lg p-4 mb-6"
      >
        <p class="text-link-soft">{error}</p>
      </div>
    {/if}

    {#if filteredUsers.length > 0}
      <div
        id="users-list-container"
        class="bg-surface-card rounded-lg shadow overflow-hidden border border-line"
      >
        <div
          id="users-table-header"
          class="hidden sm:grid sm:grid-cols-12 gap-4 px-6 py-3 bg-surface-muted text-sm font-medium text-ink border-b border-line-strong"
        >
          <div id="header-name" class="col-span-3">{m.common_name()}</div>
          <div id="header-vekn-id" class="col-span-2">{m.add_player_vekn_id_label()}</div>
          <div id="header-country" class="col-span-2">{m.common_country()}</div>
          <div id="header-roles" class={seesActivity ? "col-span-3" : "col-span-5"}>{m.common_roles()}</div>
          {#if seesActivity}
            <div id="header-last-active" class="col-span-2">{m.user_list_last_active()}</div>
          {/if}
        </div>

        <div id="users-rows-container" class="divide-y divide-line">
          {#each paginatedUsers as user (user.uid)}
              <!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_static_element_interactions -->
              <div
                class="user-row px-6 py-4 hover:bg-surface-muted/50 transition-colors cursor-pointer"
                onclick={(e) => openRow(e, user.uid)}
              >
                <div class="sm:hidden space-y-2">
                  <div class="flex items-start justify-between">
                    <div>
                      <a href="/users/{user.uid}" class="user-name block font-semibold text-ink-strong">
                        <DeceasedIcon deceased={user.deceased_at} />{user.name}
                        {#if user.nickname}
                          <span class="text-sm text-ink-faint"
                            >({user.nickname})</span
                          >
                        {/if}
                      </a>
                      {#if user.vekn_id}
                        <div class="text-sm text-ink-muted mt-1 flex items-center gap-1">
                          VEKN: {user.vekn_id}
                          {@render copyVeknButton(user.vekn_id)}
                        </div>
                      {:else}
                        <div class="mt-1">{@render noVeknSponsor(user.uid)}</div>
                      {/if}
                      <div class="text-sm text-ink-muted">
                        {user.country
                          ? `${getCountryFlag(user.country)} ${countries[user.country]?.name || user.country}`
                          : m.common_na()}{user.city ? ` · ${user.city}` : ""}
                      </div>
                      {#if seesActivity && lastActive.get(user.uid)}
                        <div class="text-sm text-ink-muted">
                          {m.user_list_last_active()}: {formatCalendarDate(lastActive.get(user.uid)!)}
                        </div>
                      {/if}
                    </div>
                  </div>
                  {#if user.roles.length > 0}
                    <div class="flex flex-wrap gap-1">
                      {#each user.roles as role}
                        <Badge tone={getRoleTone(role)}>{role}</Badge>
                      {/each}
                    </div>
                  {/if}
                </div>

                <div class="hidden sm:grid sm:grid-cols-12 gap-4 items-center">
                  <div class="col-span-3">
                    <a href="/users/{user.uid}" class="user-name block font-semibold text-ink-strong">
                      <DeceasedIcon deceased={user.deceased_at} />{user.name}
                    </a>
                    {#if user.nickname}
                      <div class="text-sm text-ink-faint">
                        {user.nickname}
                      </div>
                    {/if}
                  </div>
                  <div class="col-span-2 text-sm text-ink-muted flex items-center gap-1">
                    {#if user.vekn_id}
                      {user.vekn_id}
                      {@render copyVeknButton(user.vekn_id)}
                    {:else}
                      {@render noVeknSponsor(user.uid)}
                    {/if}
                  </div>
                  <div class="col-span-2 text-sm text-ink-muted">
                    {user.country
                      ? `${getCountryFlag(user.country)} ${countries[user.country]?.name || user.country}`
                      : m.common_na()}
                    {#if user.city}
                      <div class="text-xs text-ink-faint">{user.city}</div>
                    {/if}
                  </div>
                  <div class={seesActivity ? "col-span-3" : "col-span-5"}>
                    {#if user.roles.length > 0}
                      <div class="flex flex-wrap gap-1">
                        {#each user.roles as role}
                          <Badge tone={getRoleTone(role)}>{role}</Badge>
                        {/each}
                      </div>
                    {:else}
                      <span class="text-sm text-ink-faint">—</span>
                    {/if}
                  </div>
                  {#if seesActivity}
                    <div class="col-span-2 text-sm text-ink-muted">
                      {lastActive.has(user.uid) ? formatCalendarDate(lastActive.get(user.uid)!) : "—"}
                    </div>
                  {/if}
                </div>
              </div>
          {/each}
        </div>
      </div>

      {#if totalPages > 1}
        <div class="mt-6 flex items-center justify-between">
          <div class="text-sm text-ink-muted">
            {m.user_list_showing_range({ from: ((currentPage - 1) * pageSize + 1).toString(), to: Math.min(currentPage * pageSize, filteredUsers.length).toString(), total: filteredUsers.length.toString() })}
          </div>
          <div class="flex items-center gap-2">
            <button
              onclick={() => goToPage(currentPage - 1)}
              disabled={currentPage === 1}
              class="px-3 py-1 text-sm font-medium text-ink bg-surface-card border border-line-strong rounded hover:bg-surface-hover disabled:opacity-50"
            >
              {m.common_previous()}
            </button>
            <span class="text-sm text-ink-muted">
              {m.user_list_page_info({ current: currentPage.toString(), total: totalPages.toString() })}
            </span>
            <button
              onclick={() => goToPage(currentPage + 1)}
              disabled={currentPage === totalPages}
              class="px-3 py-1 text-sm font-medium text-ink bg-surface-card border border-line-strong rounded hover:bg-surface-hover disabled:opacity-50"
            >
              {m.common_next()}
            </button>
          </div>
        </div>
      {:else}
        <div class="mt-6 text-center text-sm text-ink-muted">
          {m.user_list_showing_total({ count: filteredUsers.length.toString() })}
        </div>
      {/if}
    {/if}

    {#if !error && filteredUsers.length === 0 && (hasLoadedOnce || showSyncing)}
      <div class="text-center py-12">
        {#if showSyncing}
          <div class="text-ink-faint mb-4">
            <RefreshCw class="mx-auto h-12 w-12 animate-spin" />
          </div>
          <h3 class="text-lg font-medium text-ink-strong mb-2">{m.status_syncing()}...</h3>
          <p class="text-ink-muted">{m.user_list_loading_from_server()}</p>
        {:else}
          <div class="text-ink-faint mb-4">
            <Users class="mx-auto h-12 w-12" />
          </div>
          <h3 class="text-lg font-medium text-ink-strong mb-2">{m.user_list_no_users()}</h3>
          <p class="text-ink-muted">
            {#if hasFilters}
              {m.user_list_adjust_filters()}
            {:else}
              {m.user_list_no_users_yet()}
            {/if}
          </p>
          {#if hasFilters}
            <Button variant="secondary" size="md" class="mt-4" onclick={clearFilters}>
              {m.filters_clear()}
            </Button>
          {/if}
        {/if}
      </div>
    {/if}
  </div>
</div>

{#if showCreateForm && canSponsor}
  <!-- svelte-ignore a11y_no_noninteractive_element_interactions -->
  <div
    class="fixed inset-0 z-50 bg-black/50 backdrop-blur-sm sm:flex sm:items-center sm:justify-center sm:p-4"
    role="presentation"
    onclick={handleCreateCancel}
  >
    <!-- svelte-ignore a11y_no_noninteractive_element_interactions -->
    <div
      use:dialogPanel={handleCreateCancel}
      role="dialog"
      aria-modal="true"
      aria-labelledby="create-user-title"
      tabindex="-1"
      class="bg-surface-card w-full h-full overflow-y-auto pt-safe-t pb-safe-b sm:pt-0 sm:h-auto sm:max-h-[85dvh] sm:max-w-lg sm:rounded-lg sm:border sm:border-line sm:shadow-xl"
      onclick={(e) => e.stopPropagation()}
      onkeydown={(e) => e.stopPropagation()}
    >
      <div class="p-6 border-b border-line flex items-center justify-between gap-4">
        <h2 id="create-user-title" class="text-xl font-medium text-ink-strong">
          {m.user_list_new_user()}
        </h2>
        <button onclick={handleCreateCancel} aria-label={m.common_close()} class="p-2 text-ink-faint hover:text-link transition-colors">
          <X class="w-5 h-5" />
        </button>
      </div>

      <div class="p-6">
        <User
          inline
          mode="create"
          oncreated={handleUserCreated}
          oncancel={handleCreateCancel}
        />
      </div>
    </div>
  </div>
{/if}
