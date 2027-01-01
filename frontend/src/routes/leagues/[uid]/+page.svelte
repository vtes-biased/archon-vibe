<script lang="ts">
  import { toUserMessage } from '#lib/errors.ts';
  import { page } from "$app/state";
  import { goto } from "$app/navigation";
  import { getLeague, getTournament, getTournamentListItems, getAllLeagues, getOfficialCountryCodes, sortUpcomingFirst, type TournamentListItem } from "#lib/db.ts";
  import { updateLeague, deleteLeagueApi, addLeagueOrganizer, removeLeagueOrganizer, setLeagueFinal, clearLeagueFinal } from "#lib/api.ts";
  import { syncManager } from "#lib/sync.ts";
  import { getCountries, filterCountries, getCountryFlag } from "#lib/geonames.ts";
  import { seesAllCountries } from "#lib/roles.ts";
  import { getAuthState } from "#lib/stores/auth.svelte.ts";
  import { isBrowserOnline } from "#lib/stores/connectivity.svelte.ts";
  import { getUser } from "#lib/db.ts";
  import type { League, Tournament, LeagueStandingsMode } from "#lib/types.ts";
  import { attestedPlayerCount, canEditLeague, canLinkTournamentToLeague, checkTableVpsSync, computeLeagueStandings, isOrganizer as engineIsOrganizer } from "#lib/engine.ts";
  import { vpIssueText } from "#lib/vpIssue.ts";
  import { tournamentAction } from "#lib/tournament-actions.ts";
  import { translateTournamentState, getStateTone, vpOptions } from "#lib/tournament-utils.ts";
  import { formatCalendarDate, formatGwTp, formatScore, localToday } from "#lib/utils.ts";
  import OrganizerManager from "#lib/components/OrganizerManager.svelte";
  import FoldableDescription from "#lib/components/FoldableDescription.svelte";
  import VpInput from "#lib/components/VpInput.svelte";
  import Button from '#lib/components/Button.svelte';
  import Badge from '#lib/components/Badge.svelte';
  import TabStrip from "#lib/components/TabStrip.svelte";
  import { Loader2, CircleAlert, ArrowLeft, Pencil, Trash2, Plus, X, Trophy, Calendar, Crown, Flag, ListOrdered, FlagTriangleRight, ChevronUp, ChevronDown, TriangleAlert } from "@lucide/svelte";
  import * as m from '#lib/paraglide/messages.js';

  const uid = $derived(page.params.uid);

  // Per-league .ics feed; webcal:// opens the OS calendar subscribe dialog.
  const leagueWebcalUrl = $derived.by(() => {
    const base = (import.meta.env.VITE_API_URL || window.location.origin).replace(/^https?:\/\//, "webcal://");
    return `${base}/api/calendar/tournaments.ics?league=${uid}`;
  });
  const countries = getCountries();
  const auth = $derived(getAuthState());
  let officialCountries = $state<Set<string>>(new Set());

  let league = $state<League | null>(null);
  let parentLeague = $state<{ uid: string; name: string } | null>(null);
  let leagueTournaments = $state<TournamentListItem[]>([]);
  let upcomingTournamentCount = $state(0);
  let childLeagues = $state<League[]>([]);
  let orphanLeagues = $state<League[]>([]);
  let addChildUid = $state("");
  // Add-event picker: the league page gets a linking affordance (association
  // otherwise lives only in each tournament's Config tab).
  let addEventOpen = $state(false);
  let addEventLoading = $state(false);
  let linkableTournaments = $state<TournamentListItem[]>([]);

  async function openAddEvent() {
    const all = await getTournamentListItems();
    // Create-form gating inverted: MY tournaments, league-less, format-compatible.
    linkableTournaments = all
      .filter(t =>
        !t.deleted_at &&
        !t.league_uid &&
        engineIsOrganizer(auth.user, t) &&
        (!league?.format || t.format === league.format)
      )
      .sort((a, b) => (b.start ?? "").localeCompare(a.start ?? ""));
    addEventOpen = true;
  }

  async function linkTournament(t: TournamentListItem) {
    addEventLoading = true;
    try {
      await tournamentAction(t.uid, "UpdateConfig", { config: { league_uid: uid } });
      addEventOpen = false;
      await loadLeague();
    } catch (e) {
      error = toUserMessage(e, m.league_add_event_error());
    } finally {
      addEventLoading = false;
    }
  }
  let organizerNames = $state<Record<string, string>>({});
  let loaded = $state(false);
  let editing = $state(false);
  let error = $state<string | null>(null);

  interface StandingEntry {
    user_uid: string;
    gw: number;
    vp: number;
    tp: number;
    points?: number;
    rank: number;
    tournaments_count: number;
    name?: string;
  }
  let standings = $state<StandingEntry[]>([]);
  let standingsError = $state(false);

  const isOrganizer = $derived(league ? canEditLeague(auth.user, league) : false);
  // Attach tier: organizers, plus same-country Princes when the league is open to them.
  const canAttach = $derived(league ? canLinkTournamentToLeague(auth.user, league) : false);
  let finalNames = $state<Record<string, string>>({});
  const champions = $derived.by(() => {
    const winner = league?.final?.winner;
    if (winner) return [{ user_uid: winner, name: finalNames[winner] }];
    return standings.filter(e => e.rank === 1);
  });

  let seedDraft = $state<StandingEntry[] | null>(null);
  const seedDraftHasTie = $derived(
    !!seedDraft && seedDraft.some((e, i) => i > 0 && seedDraft![i - 1]?.rank === e.rank),
  );
  let seatingDraft = $state<string[]>([]);
  let vpDraft = $state<Record<string, number>>({});
  let finalSaving = $state(false);
  let draftedFinal = "";
  const finalVps = $derived(seatingDraft.map(u => vpDraft[u] ?? 0));
  const finalVpIssue = $derived(seatingDraft.length ? checkTableVpsSync(finalVps) : null);

  $effect(() => {
    const f = league?.final;
    const key = JSON.stringify(f ?? null);
    if (key === draftedFinal) return;
    draftedFinal = key;
    seatingDraft = f ? f.seating.map(s => s.player_uid) : [];
    vpDraft = f ? Object.fromEntries(f.seating.map(s => [s.player_uid, s.result?.vp ?? 0])) : {};
  });

  function startSeeding() {
    const fifth = standings[Math.min(4, standings.length - 1)];
    if (!fifth) return;
    seedDraft = standings.filter(e => e.rank <= fifth.rank);
  }

  function moveSeed(i: number, j: number) {
    if (!seedDraft || seedDraft[i]?.rank !== seedDraft[j]?.rank) return;
    const next = [...seedDraft];
    [next[i], next[j]] = [next[j]!, next[i]!];
    seedDraft = next;
  }

  function moveSeat(i: number, j: number) {
    if (j < 0 || j >= seatingDraft.length) return;
    const next = [...seatingDraft];
    [next[i], next[j]] = [next[j]!, next[i]!];
    seatingDraft = next;
  }

  async function saveFinal(data: { seed_order: string[]; seating: string[]; vps?: number[] }) {
    if (!league) return;
    error = null;
    finalSaving = true;
    try {
      league = await setLeagueFinal(league.uid, data, { suppressErrorToast: true });
      seedDraft = null;
      await loadLeague();
    } catch (e) {
      error = toUserMessage(e, m.league_final_error());
    } finally {
      finalSaving = false;
    }
  }

  async function cancelFinal() {
    if (!league || !confirm(m.league_final_cancel_confirm())) return;
    error = null;
    try {
      league = await clearLeagueFinal(league.uid, { suppressErrorToast: true });
      await loadLeague();
    } catch (e) {
      error = toUserMessage(e, m.league_final_error());
    }
  }

  type TabId = 'leagues' | 'tournaments' | 'standings';
  let activeTab = $state<TabId>('tournaments');
  const tabs = $derived.by(() => {
    const t: { id: TabId; label: string; icon: typeof Trophy }[] = [];
    if (league?.kind === "Meta-League") {
      t.push({ id: 'leagues', label: m.league_child_leagues(), icon: FlagTriangleRight });
    }
    t.push({ id: 'tournaments', label: m.league_tournaments_heading(), icon: Trophy });
    t.push({ id: 'standings', label: m.league_col_standings(), icon: ListOrdered });
    return t;
  });

  // The Leagues tab vanishes when a child league reuses this route.
  $effect(() => {
    if (!tabs.some(t => t.id === activeTab)) activeTab = 'tournaments';
  });
  let landedUid: string | null = null;

  function standingsModeLabel(mode: LeagueStandingsMode): string {
    switch (mode) {
      case "RTP": return m.league_standings_rtp();
      case "Score": return m.league_standings_score();
      case "GP": return m.league_standings_gp();
      default: return mode;
    }
  }

  function formatDate(d: string | null): string {
    if (!d) return "—";
    try {
      return new Date(d).toLocaleDateString(undefined, { year: "numeric", month: "short", day: "numeric" });
    } catch { return d; }
  }

  function isActive(): boolean {
    if (!league) return false;
    return !league.finish || league.finish > localToday();
  }

  async function loadLeague() {
    if (!uid) return;
    const l = await getLeague(uid);
    if (!l || l.deleted_at) {
      league = null;
      loaded = true;
      return;
    }
    league = l;

    const p = l.parent_uid ? await getLeague(l.parent_uid) : undefined;
    parentLeague = p && !p.deleted_at ? { uid: p.uid, name: p.name } : null;

    const allTournaments = await getTournamentListItems();
    leagueTournaments = allTournaments.filter(t => t.league_uid === uid && !t.deleted_at);
    upcomingTournamentCount = sortUpcomingFirst(leagueTournaments);

    if (l.kind === "Meta-League") {
      const allLeagues = await getAllLeagues();
      childLeagues = allLeagues
        .filter(cl => cl.parent_uid === uid && !cl.deleted_at)
        .sort((a, b) => (a.name).localeCompare(b.name));
      orphanLeagues = allLeagues
        .filter(cl => cl.kind === "League" && !cl.parent_uid && !cl.deleted_at && cl.uid !== uid && canEditLeague(auth.user, cl))
        .sort((a, b) => (a.name).localeCompare(b.name));
      const childUids = childLeagues.map(cl => cl.uid);
      const childTournaments = allTournaments.filter(
        t => childUids.includes(t.league_uid ?? "") && !t.deleted_at
      );
      leagueTournaments = [...leagueTournaments, ...childTournaments];
      upcomingTournamentCount = sortUpcomingFirst(leagueTournaments);
    } else {
      childLeagues = [];
      orphanLeagues = [];
    }

    const names: Record<string, string> = {};
    for (const ouid of l.organizers_uids ?? []) {
      const u = await getUser(ouid);
      names[ouid] = u?.name || ouid.slice(0, 8);
    }
    organizerNames = names;

    const fnames: Record<string, string> = {};
    for (const fuid of l.final?.seed_order ?? []) {
      const u = await getUser(fuid);
      fnames[fuid] = u?.name || fuid.slice(0, 8);
    }
    finalNames = fnames;

    standingsError = false;
    const finished = await Promise.all(
      leagueTournaments.filter(t => t.state === "Finished").map(t => getTournament(t.uid)),
    );
    const finishedTournaments = finished.filter((t): t is Tournament => !!t?.standings?.length);
    if (finishedTournaments.length > 0) {
      try {
        const tournamentData = finishedTournaments.map(t => ({
          uid: t.uid,
          rank: t.rank || "",
          // Field size, same rule the global rating uses — the whole result sheet,
          // not just the seats that scored.
          player_count: attestedPlayerCount(t),
          winner: t.winner || "",
          standings: (t.standings || []).map(s => ({
            user_uid: s.user_uid,
            gw: s.gw,
            vp: s.vp,
            tp: s.tp,
            finalist: s.finalist,
            disqualified: s.disqualified,
            non_competing: s.non_competing,
          })),
          finals: t.finals?.seating?.map(s => ({
            player_uid: s.player_uid,
            gw: s.result.gw,
            vp: s.result.vp,
            tp: s.result.tp,
          })) || [],
        }));
        const result = await computeLeagueStandings(l.standings_mode, tournamentData, l.best_n);
        for (const entry of result) {
          const u = await getUser(entry.user_uid);
          (entry as StandingEntry).name = u?.name || entry.user_uid.slice(0, 8);
        }
        standings = result as StandingEntry[];
      } catch (e) {
        console.error("Failed to compute league standings:", e);
        standings = [];
        standingsError = true;
      }
    } else {
      standings = [];
    }

    // Only on arrival: a sync reload must not yank the reader off their tab.
    if (landedUid !== uid) {
      landedUid = uid;
      activeTab = standings.length > 0
        ? 'standings'
        : l.kind === "Meta-League" ? 'leagues' : 'tournaments';
    }

    loaded = true;
  }

  let editName = $state("");
  let editFormat = $state("");
  let editCountry = $state("");
  let editStart = $state("");
  let editFinish = $state("");
  let editDescription = $state("");
  let editStandingsMode = $state<LeagueStandingsMode>("RTP");
  let editBestN = $state<number | null>(null);
  let editOpenPrinces = $state(false);

  const sortedCountries = $derived(
    filterCountries(seesAllCountries(auth.user) ? null : officialCountries, [editCountry, league?.country])
  );

  $effect(() => {
    const loadOfficial = () => {
      getOfficialCountryCodes().then(c => { officialCountries = c; });
    };
    loadOfficial();
    const onSync = (event: { type: string }) => {
      if (event.type === "user" || event.type === "sync_complete") loadOfficial();
    };
    syncManager.addEventListener(onSync);
    return () => syncManager.removeEventListener(onSync);
  });

  function startEdit() {
    if (!league) return;
    editName = league.name;
    editFormat = league.format || "";
    editCountry = league.country || "";
    editStart = league.start ?? "";
    editFinish = league.finish ?? "";
    editDescription = league.description;
    editStandingsMode = league.standings_mode;
    editBestN = league.best_n ?? null;
    editOpenPrinces = league.open_to_country_princes ?? false;
    editing = true;
  }

  async function saveEdit() {
    if (!league) return;
    if (!editName.trim()) {
      error = m.tournament_new_error_name_required();
      return;
    }
    if (!editStart) {
      error = m.tournament_new_error_start_required();
      return;
    }
    if (editBestN != null && (!Number.isInteger(editBestN) || editBestN < 0)) {
      error = m.league_best_n_invalid();
      return;
    }
    error = null;
    try {
      await updateLeague(league.uid, {
        name: editName.trim(),
        format: editFormat || null,
        country: editCountry || null,
        start: editStart || null,
        finish: editFinish || null,
        description: editDescription,
        standings_mode: editStandingsMode,
        best_n: editBestN && editBestN > 0 ? editBestN : null,
        // Inert without a country — never persist it on a worldwide league.
        open_to_country_princes: editCountry ? editOpenPrinces : false,
      }, { suppressErrorToast: true });
      editing = false;
      await loadLeague();
    } catch (e) {
      error = toUserMessage(e, m.league_error_update());
    }
  }

  // Sets finish = today; trivially reversible by editing the date, so no confirm.
  async function finishLeague() {
    if (!league) return;
    error = null;
    try {
      await updateLeague(league.uid, { finish: localToday() }, { suppressErrorToast: true });
      await loadLeague();
    } catch (e) {
      error = toUserMessage(e, m.league_error_update());
    }
  }

  async function handleDelete() {
    if (!league || !confirm(m.league_delete_confirm())) return;
    try {
      await deleteLeagueApi(league.uid, { suppressErrorToast: true });
      goto("/leagues");
    } catch (e) {
      error = toUserMessage(e, m.league_error_delete());
    }
  }

  async function addChildLeague() {
    if (!addChildUid) return;
    error = null;
    try {
      await updateLeague(addChildUid, { parent_uid: uid }, { suppressErrorToast: true });
      addChildUid = "";
      await loadLeague();
    } catch (e) {
      error = toUserMessage(e, m.league_error_add_child());
    }
  }

  async function removeChildLeague(childUid: string) {
    error = null;
    try {
      await updateLeague(childUid, { parent_uid: null }, { suppressErrorToast: true });
      await loadLeague();
    } catch (e) {
      error = toUserMessage(e, m.league_error_remove_child());
    }
  }

  $effect(() => {
    const _uid = uid;
    loadLeague();
  });

  $effect(() => {
    const handleSyncEvent = (event: { type: string }) => {
      if (event.type === "league" || event.type === "tournament" || event.type === "sync_complete") {
        loadLeague();
      }
    };
    syncManager.addEventListener(handleSyncEvent);
    return () => syncManager.removeEventListener(handleSyncEvent);
  });
</script>

<svelte:head>
  <title>{league?.name || m.league_title_fallback()} - Archon</title>
</svelte:head>

<div class="p-4 sm:p-8">
  <div class="max-w-6xl mx-auto">
    {#if !loaded}
      <div class="text-center py-12">
        <Loader2 class="mx-auto h-12 w-12 animate-spin text-ink-faint" />
      </div>
    {:else if !league}
      <div class="text-center py-12">
        <CircleAlert class="mx-auto h-12 w-12 text-ink-faint mb-4" />
        <h3 class="text-lg font-medium text-ink-strong mb-2">{m.league_not_found()}</h3>
        <a href="/leagues" class="text-link hover:text-link-soft">{m.league_back_to_list()}</a>
      </div>
    {:else}
      <div class="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between mb-6">
        <div class="flex items-center gap-3">
          <a href="/leagues" class="text-ink-muted hover:text-ink-strong">
            <ArrowLeft class="w-5 h-5" />
          </a>
          <div>
            <h1 class="text-3xl font-semibold text-accent">{league.name}</h1>
            <div class="flex flex-wrap items-center gap-2 mt-1 text-sm text-ink-muted">
              <Badge kind="status" tone={isActive() ? "info" : "slate"}>
                {isActive() ? m.league_status_active() : m.league_status_finished()}
              </Badge>
              <span>{league.start ? formatCalendarDate(league.start) : "—"} – {league.finish ? formatCalendarDate(league.finish) : m.league_ongoing()}</span>
              <span>· {standingsModeLabel(league.standings_mode)}</span>
              {#if league.best_n}
                <span>· {m.league_best_n_badge({ count: String(league.best_n) })}</span>
              {/if}
              {#if league.format}
                <span>· {league.format}</span>
              {/if}
              {#if league.country}
                <span>· {getCountryFlag(league.country)} {countries[league.country]?.name || league.country}</span>
              {:else}
                <span>· {m.league_worldwide()}</span>
              {/if}
              {#if league.kind === "Meta-League"}
                <Badge tone="amethyst">{m.league_meta_badge()}</Badge>
              {/if}
              {#if parentLeague}
                <Badge kind="link" tone="amethyst" truncate
                       href="/leagues/{parentLeague.uid}" title={m.league_kind_meta()}>{parentLeague.name}</Badge>
              {/if}
            </div>
          </div>
        </div>
        {#if isOrganizer}
          <div class="flex flex-wrap gap-2">
            {#if isActive()}
              <Button variant="secondary" size="md" onclick={finishLeague}>
                <Flag class="w-4 h-4 inline -mt-0.5" /> {m.league_finish_action()}
              </Button>
            {/if}
            <Button variant="secondary" size="md" onclick={startEdit}>
              <Pencil class="w-4 h-4 inline -mt-0.5" /> {m.common_edit()}
            </Button>
            <Button variant="secondary" size="md" onclick={handleDelete}>
              <Trash2 class="w-4 h-4 inline -mt-0.5" /> {m.common_delete()}
            </Button>
          </div>
        {/if}
      </div>

      {#if error}
        <div class="bg-accent-soft/20 border border-accent-soft-border rounded-lg p-4 mb-6">
          <p class="text-link-soft">{error}</p>
        </div>
      {/if}

      {#if editing}
        <div class="bg-surface-card rounded-lg shadow p-6 border border-line mb-6 space-y-4">
          <div>
            <label for="edit-name" class="block text-sm text-ink-muted mb-1">{m.tfield_name_label()} <span class="text-link text-xs">({m.common_required()})</span></label>
            <input id="edit-name" type="text" bind:value={editName} required
              class="w-full px-3 py-2 text-sm border rounded-lg bg-surface-card text-ink-bright focus:outline-none {editName.trim() ? 'border-line-strong focus:border-line-strong' : 'border-accent-strong/50 focus:border-accent'}" />
          </div>

          <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label for="edit-mode" class="block text-sm text-ink-muted mb-1">{m.league_standings_mode_label()}</label>
              <select id="edit-mode" bind:value={editStandingsMode}
                class="w-full px-3 py-2 text-sm border border-line-strong rounded-lg bg-surface-card text-ink-bright">
                <option value="RTP">{m.league_standings_rtp_opt()}</option>
                <option value="Score">{m.league_standings_score_opt()}</option>
                <option value="GP">{m.league_standings_gp_opt()}</option>
              </select>
              <p class="mt-1 text-xs text-ink-faint">
                {editStandingsMode === "RTP" ? m.league_mode_hint_rtp() : editStandingsMode === "GP" ? m.league_mode_hint_gp() : m.league_mode_hint_score()}
              </p>
            </div>
            <div>
              <label for="edit-best-n" class="block text-sm text-ink-muted mb-1">{m.league_best_n_label()}</label>
              <input id="edit-best-n" type="number" min="1" step="1" inputmode="numeric" bind:value={editBestN}
                placeholder={m.league_best_n_placeholder()}
                class="w-full px-3 py-2 text-sm border border-line-strong rounded-lg bg-surface-card text-ink-bright placeholder:text-ink-faint" />
              <p class="mt-1 text-xs text-ink-faint">{m.league_best_n_hint()}</p>
            </div>
          </div>

          <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label for="edit-format" class="block text-sm text-ink-muted mb-1">{m.tfield_format()}</label>
              <select id="edit-format" bind:value={editFormat}
                class="w-full px-3 py-2 text-sm border border-line-strong rounded-lg bg-surface-card text-ink-bright">
                <option value="">{m.tfield_format_any()}</option>
                <option value="Standard">Standard</option>
                <option value="V5">V5</option>
                <option value="Limited">Limited</option>
                <option value="Storyline">Storyline</option>
              </select>
            </div>
            <div>
              <label for="edit-country" class="block text-sm text-ink-muted mb-1">{m.common_country()}</label>
              <select id="edit-country" bind:value={editCountry}
                class="w-full px-3 py-2 text-sm border border-line-strong rounded-lg bg-surface-card text-ink-bright">
                <option value="">{m.league_worldwide()}</option>
                {#each sortedCountries as c}
                  <option value={c.iso_code}>{c.name} {getCountryFlag(c.iso_code)}</option>
                {/each}
              </select>
            </div>
          </div>

          <div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label for="edit-start" class="block text-sm text-ink-muted mb-1">{m.tfield_start()} <span class="text-link text-xs">({m.common_required()})</span></label>
              <input id="edit-start" type="date" bind:value={editStart} required
                class="w-full px-3 py-2 text-sm border rounded-lg bg-surface-card text-ink-bright focus:outline-none {editStart ? 'border-line-strong focus:border-line-strong' : 'border-accent-strong/50 focus:border-accent'}" />
            </div>
            <div>
              <label for="edit-finish" class="block text-sm text-ink-muted mb-1">{m.tfield_finish()}</label>
              <input id="edit-finish" type="date" bind:value={editFinish}
                class="w-full px-3 py-2 text-sm border border-line-strong rounded-lg bg-surface-card text-ink-bright focus:border-line-strong focus:outline-none" />
              <p class="text-xs text-ink-faint mt-1">{m.league_finish_hint()}</p>
            </div>
          </div>

          {#if league.kind === "League" && editCountry}
            <div>
              <label class="flex items-start gap-2 text-sm text-ink-bright">
                <input type="checkbox" bind:checked={editOpenPrinces}
                  class="w-5 h-5 mt-0.5 shrink-0 rounded border-line-strong bg-surface-card text-accent focus:ring-accent" />
                <span>
                  {m.league_open_princes_label()}
                  <span class="block text-xs text-ink-faint mt-0.5">{m.league_open_princes_hint()}</span>
                </span>
              </label>
            </div>
          {/if}

          <div>
            <label for="edit-desc" class="block text-sm text-ink-muted mb-1">{m.common_description()}</label>
            <textarea id="edit-desc" bind:value={editDescription} rows={10}
              class="w-full px-3 py-2 text-sm border border-line-strong rounded-lg bg-surface-card text-ink-bright focus:border-line-strong focus:outline-none resize-y"></textarea>
          </div>

          <div class="flex gap-3 justify-end">
            <button onclick={() => editing = false} class="px-4 py-2 text-sm text-ink-muted hover:text-ink-strong">{m.common_cancel()}</button>
            <Button variant="primary" size="lg" onclick={saveEdit} disabled={!editName.trim() || !editStart}>{m.common_save()}</Button>
          </div>
        </div>
      {/if}

      <!-- Stripped from the public projection — hide, don't show it empty. -->
      {#if league.organizers_uids}
        <div class="bg-surface-card rounded-lg shadow p-4 border border-line mb-6">
          <div class="text-sm text-ink-muted mb-1">{m.league_organizers_label()}</div>
          {#if isOrganizer}
            <OrganizerManager
              organizerUids={league.organizers_uids}
              onadd={async (userUid) => { await addLeagueOrganizer(league!.uid, userUid); await loadLeague(); }}
              onremove={async (userUid) => { await removeLeagueOrganizer(league!.uid, userUid); await loadLeague(); }}
            />
          {:else}
            <div class="text-ink-strong">
              {#each league.organizers_uids as ouid}
                <span class="inline-block mr-2">{organizerNames[ouid] || "..."}</span>
              {/each}
            </div>
          {/if}
        </div>
      {/if}

      {#if league.description}
        <FoldableDescription description={league.description} title={league.name} />
      {/if}

      <TabStrip {tabs} bind:active={activeTab} />

      <div class="mt-6">
      {#if activeTab === 'leagues'}
        {#if isOrganizer && orphanLeagues.length > 0}
          <div class="flex gap-2 mb-3">
            <select bind:value={addChildUid}
              class="flex-1 px-3 py-2 border border-line-strong rounded-lg bg-surface-card text-ink-bright text-sm">
              <option value="">{m.league_add_child_placeholder()}</option>
              {#each orphanLeagues as ol (ol.uid)}
                <option value={ol.uid}>{ol.name}</option>
              {/each}
            </select>
            <Button variant="primary" size="lg" onclick={addChildLeague} disabled={!addChildUid}>
              <Plus class="w-4 h-4 inline -mt-0.5" /> {m.common_add()}
            </Button>
          </div>
        {/if}
        {#if childLeagues.length > 0}
          <div class="bg-surface-card rounded-lg shadow overflow-hidden border border-line">
            <div class="divide-y divide-line">
              {#each childLeagues as child (child.uid)}
                {@const childOver = !!child.finish && child.finish <= localToday()}
                <div class="flex items-center justify-between px-6 py-3 hover:bg-surface-muted/50 transition-colors">
                  <a href="/leagues/{child.uid}" class="flex-1 min-w-0">
                    <div class="font-semibold text-ink-strong truncate">{child.name}</div>
                    <div class="text-sm text-ink-muted flex items-center gap-2 flex-wrap">
                      {#if child.country}
                        <span>{getCountryFlag(child.country)} {countries[child.country]?.name}</span>
                      {/if}
                      <span class="px-1.5 py-0.5 rounded text-xs {childOver ? 'bg-surface-hover text-ink-muted' : 'badge-success'}">
                        {childOver ? m.league_status_finished() : m.league_status_active()}
                      </span>
                      <span class="text-xs text-ink-faint">{standingsModeLabel(child.standings_mode)}</span>
                    </div>
                  </a>
                  {#if isOrganizer}
                    <button onclick={() => removeChildLeague(child.uid)}
                      class="ml-2 min-w-[44px] min-h-[44px] flex items-center justify-center text-ink-faint hover:text-link transition-colors" title={m.league_remove_child_title()}>
                      <X class="w-4 h-4" />
                    </button>
                  {/if}
                </div>
              {/each}
            </div>
          </div>
        {:else}
          <div class="bg-surface-card rounded-lg shadow p-8 border border-line text-center">
            <p class="text-ink-muted">{m.league_no_children()}</p>
          </div>
        {/if}
      {:else if activeTab === 'tournaments'}
        <div class="flex items-center justify-end gap-2 mb-3 flex-wrap">
          {#if canAttach && league.kind === "League"}
            <Button variant="secondary" size="sm" onclick={() => (addEventOpen ? (addEventOpen = false) : openAddEvent())}>
              <Plus class="h-3 w-3" aria-hidden="true" />
              {m.league_add_event()}
            </Button>
          {/if}
          <!-- Per-league .ics feed: subscribers get this league's events only.
               Hidden offline — webcal makes the OS calendar fetch immediately. -->
          {#if isBrowserOnline()}
            <a href={leagueWebcalUrl}
               class="inline-flex items-center gap-1 px-2 py-1 text-xs rounded-lg border border-line-strong text-ink hover:bg-surface-hover/50 hover:text-ink-strong transition-colors">
              <Calendar class="h-3 w-3" aria-hidden="true" />
              {m.league_calendar_subscribe()}
            </a>
          {/if}
        </div>
        {#if addEventOpen}
          <div class="bg-surface-card rounded-lg shadow border border-line p-4 mb-3">
            {#if linkableTournaments.length > 0}
              <div class="divide-y divide-line">
                {#each linkableTournaments as t (t.uid)}
                  <button
                    onclick={() => linkTournament(t)}
                    disabled={addEventLoading}
                    class="w-full flex items-center justify-between gap-2 py-2 text-left text-sm text-ink-strong hover:text-link transition-colors disabled:opacity-50"
                  >
                    <span class="truncate">{t.name}</span>
                    <span class="text-xs text-ink-faint shrink-0">{t.start ? new Date(t.start).toLocaleDateString() : ""} · {t.format}</span>
                  </button>
                {/each}
              </div>
            {:else}
              <p class="text-sm text-ink-muted">{m.league_add_event_none()}</p>
            {/if}
          </div>
        {/if}
        {#if leagueTournaments.length > 0}
          <div class="bg-surface-card rounded-lg shadow overflow-hidden border border-line">
            <div class="divide-y divide-line">
              {#each leagueTournaments as t, i (t.uid)}
                {#if i === upcomingTournamentCount && i > 0}
                  <div class="px-6 py-2 bg-surface-muted text-xs font-medium text-ink-faint uppercase tracking-wide">
                    {m.tournaments_past_divider()}
                  </div>
                {/if}
                <a href="/tournaments/{t.uid}" class="block px-6 py-3 hover:bg-surface-muted/50 transition-colors">
                  <div class="flex items-center justify-between">
                    <div>
                      <div class="font-semibold text-ink-strong">{t.name}</div>
                      <div class="text-sm text-ink-muted">
                        {formatDate(t.start)}
                        {#if t.country}
                          · {getCountryFlag(t.country)}
                        {/if}
                        · {t.format}
                      </div>
                    </div>
                    <Badge kind="status" tone={getStateTone(t.state)}>
                      {translateTournamentState(t.state)}
                    </Badge>
                  </div>
                </a>
              {/each}
            </div>
          </div>
        {:else}
          <div class="bg-surface-card rounded-lg shadow p-8 border border-line text-center">
            <p class="text-ink-muted">{m.league_no_tournaments()}</p>
            {#if canAttach && league.kind === "League"}
              <p class="mt-2 text-sm text-ink-faint">{m.league_no_tournaments_hint()}</p>
            {/if}
          </div>
        {/if}
      {:else}
        <p class="text-sm text-ink-muted mb-3">
          <span class="font-medium text-ink">{standingsModeLabel(league.standings_mode)}</span>
          {#if league.best_n}
            <span class="font-medium text-ink">· {m.league_best_n_badge({ count: String(league.best_n) })}</span>
          {/if}
          — {league.standings_mode === "RTP" ? m.league_mode_hint_rtp() : league.standings_mode === "GP" ? m.league_mode_hint_gp() : m.league_mode_hint_score()}
          {#if league.best_n}
            {m.league_best_n_summary({ count: String(league.best_n) })}
          {/if}
          {#if league.kind === "Meta-League"}
            {m.league_meta_mode_note()}
          {/if}
        </p>
        {#if standings.length > 0}
          {#if !isActive() && champions.length > 0}
            <div class="bg-surface-card rounded-lg shadow border border-line p-4 mb-3 flex items-center gap-3">
              <Crown class="w-8 h-8 shrink-0 text-accent" aria-hidden="true" />
              <div class="min-w-0">
                <div class="text-xs uppercase tracking-wide text-ink-faint">{m.league_champion()}</div>
                <!-- No truncate: co-champions (ties) must stay visible, wrap instead -->
                <div class="text-lg font-semibold text-ink-strong">
                  {#each champions as c, i (c.user_uid)}{#if i > 0} · {/if}<a href="/users/{c.user_uid}" class="hover:text-link">{c.name}</a>{/each}
                </div>
              </div>
            </div>
          {/if}
          {#if league.final || (isOrganizer && standings.length >= 4)}
            <div class="bg-surface-card rounded-lg shadow border border-line p-4 mb-3">
              <div class="flex items-center justify-between gap-2 mb-2">
                <h2 class="text-sm font-semibold text-ink-strong">{m.league_final_heading()}</h2>
                {#if isOrganizer && league.final}
                  <Button variant="secondary" size="sm" onclick={cancelFinal}>{m.league_final_cancel()}</Button>
                {/if}
              </div>
              {#if !league.final}
                {#if seedDraft}
                  {#if seedDraftHasTie}
                    <p class="text-xs text-ink-faint mb-2">{m.league_final_tie_hint()}</p>
                  {/if}
                  <div class="divide-y divide-line">
                    {#each seedDraft as entry, i (entry.user_uid)}
                      <div class="flex items-center gap-2 py-1.5 text-sm {i >= 5 ? 'opacity-60' : ''}">
                        <span class="w-6 shrink-0 text-right text-ink-muted">{entry.rank}</span>
                        <span class="flex-1 min-w-0 truncate text-ink-strong">{entry.name}</span>
                        <span class="shrink-0 text-xs text-ink-faint">{i < 5 ? m.finals_seed({ n: String(i + 1) }) : m.league_final_not_seated()}</span>
                        {#if seedDraftHasTie}
                          <button onclick={() => moveSeed(i, i - 1)} disabled={seedDraft[i - 1]?.rank !== entry.rank}
                            class="p-2 sm:p-1 text-ink-faint hover:text-ink-strong disabled:opacity-30" aria-label={m.rooms_move_up()}>
                            <ChevronUp class="w-4 h-4" />
                          </button>
                          <button onclick={() => moveSeed(i, i + 1)} disabled={seedDraft[i + 1]?.rank !== entry.rank}
                            class="p-2 sm:p-1 text-ink-faint hover:text-ink-strong disabled:opacity-30" aria-label={m.rooms_move_down()}>
                            <ChevronDown class="w-4 h-4" />
                          </button>
                        {/if}
                      </div>
                    {/each}
                  </div>
                  <div class="flex gap-2 justify-end mt-3">
                    <Button variant="secondary" size="md" onclick={() => (seedDraft = null)}>{m.common_cancel()}</Button>
                    <Button variant="primary" size="md" loading={finalSaving} disabled={finalSaving}
                      onclick={() => { const seeds = seedDraft!.slice(0, 5).map(e => e.user_uid); saveFinal({ seed_order: seeds, seating: seeds }); }}>
                      {m.league_final_seat_confirm()}
                    </Button>
                  </div>
                {:else}
                  <p class="text-sm text-ink-muted mb-3">{m.league_final_hint()}</p>
                  <Button variant="secondary" size="md" onclick={startSeeding}>{m.league_final_seat()}</Button>
                {/if}
              {:else}
                {@const lf = league.final}
                {#if isOrganizer}
                  <p class="text-xs text-ink-faint mb-2">{m.league_final_seating_hint()}</p>
                {/if}
                <div class="divide-y divide-line">
                  {#each isOrganizer ? seatingDraft : lf.seating.map(s => s.player_uid) as puid, i (puid)}
                    {@const result = lf.seating.find(s => s.player_uid === puid)?.result}
                    <div class="py-2">
                      <div class="flex items-center justify-between gap-2 text-sm">
                        <div class="min-w-0">
                          <a href="/users/{puid}" class="text-ink-strong hover:text-link truncate">
                            {#if lf.winner === puid}<Crown class="w-4 h-4 inline -mt-0.5 text-accent" aria-label={m.league_champion()} />{/if}
                            {finalNames[puid] || "..."}
                          </a>
                          <div class="text-xs text-ink-faint">{m.finals_seed({ n: String(lf.seed_order.indexOf(puid) + 1) })}</div>
                        </div>
                        <div class="flex items-center gap-1 shrink-0">
                          {#if result}
                            <span class="text-xs text-ink-faint">{isOrganizer ? "" : `${result.vp}VP `}{formatGwTp(result.gw, result.tp)}</span>
                          {/if}
                          {#if isOrganizer}
                            <button onclick={() => moveSeat(i, i - 1)} disabled={i === 0}
                              class="p-2 sm:p-1 text-ink-faint hover:text-ink-strong disabled:opacity-30" aria-label={m.rooms_move_up()}>
                              <ChevronUp class="w-4 h-4" />
                            </button>
                            <button onclick={() => moveSeat(i, i + 1)} disabled={i === seatingDraft.length - 1}
                              class="p-2 sm:p-1 text-ink-faint hover:text-ink-strong disabled:opacity-30" aria-label={m.rooms_move_down()}>
                              <ChevronDown class="w-4 h-4" />
                            </button>
                          {/if}
                        </div>
                      </div>
                      {#if isOrganizer}
                        <div class="mt-1.5">
                          <VpInput value={vpDraft[puid] ?? 0} options={vpOptions(seatingDraft.length, false)}
                            label={finalNames[puid]} disabled={finalSaving}
                            onchange={(v) => (vpDraft = { ...vpDraft, [puid]: v })} />
                        </div>
                      {/if}
                    </div>
                  {/each}
                </div>
                {#if isOrganizer}
                  {#if finalVpIssue && finalVpIssue.code !== 'incomplete'}
                    <div class="mt-2 banner-warn border rounded-lg p-3">
                      <p class="text-xs flex items-start gap-1.5">
                        <TriangleAlert class="w-4 h-4 shrink-0" />
                        <span>{vpIssueText(finalVpIssue, seatingDraft.length)}</span>
                      </p>
                    </div>
                  {/if}
                  <div class="flex justify-end mt-3">
                    <Button variant="primary" size="md" loading={finalSaving} disabled={finalSaving || !!finalVpIssue}
                      onclick={() => saveFinal({ seed_order: lf.seed_order, seating: seatingDraft, vps: finalVps })}>
                      {m.league_final_save_result()}
                    </Button>
                  </div>
                {/if}
              {/if}
            </div>
          {/if}
          <div class="sm:hidden bg-surface-card rounded-lg shadow overflow-hidden border border-line divide-y divide-line">
            {#each standings as entry (entry.user_uid)}
              {@const isMe = entry.user_uid === auth.user?.uid}
              <div class="flex items-center gap-3 px-4 py-3 {isMe ? 'ring-1 ring-inset ring-accent/40 bg-accent-soft/10' : ''}">
                <span class="w-6 shrink-0 text-right text-sm font-medium text-ink-muted">{entry.rank}</span>
                <div class="min-w-0 flex-1">
                  <div class="flex items-center gap-1.5 min-w-0">
                    <a href="/users/{entry.user_uid}" class="truncate text-sm text-ink-strong hover:text-link">{entry.name}</a>
                    {#if isMe}<span class="shrink-0 px-1.5 py-0.5 rounded text-xs badge-slate">{m.league_standings_you()}</span>{/if}
                  </div>
                  <div class="mt-0.5 flex items-center gap-3 text-xs text-ink-faint">
                    <span class="whitespace-nowrap">{formatScore(entry.gw, entry.vp, entry.tp)}</span>
                    <span class="inline-flex items-center gap-1"><Trophy class="w-3 h-3" />{entry.tournaments_count}</span>
                  </div>
                </div>
                {#if league?.standings_mode !== "Score"}
                  <div class="shrink-0 text-right">
                    <div class="text-sm font-semibold text-ink-strong leading-tight">{entry.points}</div>
                    <div class="text-[10px] uppercase tracking-wide text-ink-faint">{league?.standings_mode === "GP" ? m.league_points_gp() : m.league_points_rtp()}</div>
                  </div>
                {/if}
              </div>
            {/each}
          </div>

          <div class="hidden sm:block bg-surface-card rounded-lg shadow overflow-hidden border border-line">
            <div class="overflow-x-auto">
              <table class="w-full text-sm">
                <thead>
                  <tr class="bg-surface-muted text-ink border-b border-line-strong">
                    <th class="px-4 py-2 text-left w-12">{m.tournament_col_rank()}</th>
                    <th class="px-4 py-2 text-left">{m.tournament_col_player()}</th>
                    {#if league?.standings_mode !== "Score"}
                      <th class="px-4 py-2 text-right">{league?.standings_mode === "GP" ? m.league_points_gp() : m.league_points_rtp()}</th>
                    {/if}
                    <th class="px-4 py-2 text-right whitespace-nowrap">{m.league_standings_score()}</th>
                    <th class="px-4 py-2 text-right">{m.league_standings_events()}</th>
                  </tr>
                </thead>
                <tbody class="divide-y divide-line">
                  {#each standings as entry (entry.user_uid)}
                    {@const isMe = entry.user_uid === auth.user?.uid}
                    <!-- Ring (box-shadow) is unreliable on <tr>: accent left border instead -->
                    <tr class="hover:bg-surface-muted/50 {isMe ? 'bg-accent-soft/10' : ''}">
                      <td class="px-4 py-2 text-ink-muted font-medium {isMe ? 'border-l-2 border-accent' : ''}">{entry.rank}</td>
                      <td class="px-4 py-2 text-ink-strong">
                        <a href="/users/{entry.user_uid}" class="hover:text-link">{entry.name}</a>
                        {#if isMe}<span class="ml-1.5 px-1.5 py-0.5 rounded text-xs badge-slate">{m.league_standings_you()}</span>{/if}
                      </td>
                      {#if league?.standings_mode !== "Score"}
                        <td class="px-4 py-2 text-right text-ink-strong font-medium">{entry.points}</td>
                      {/if}
                      <td class="px-4 py-2 text-right text-ink whitespace-nowrap">{formatScore(entry.gw, entry.vp, entry.tp)}</td>
                      <td class="px-4 py-2 text-right text-ink-muted">{entry.tournaments_count}</td>
                    </tr>
                  {/each}
                </tbody>
              </table>
            </div>
          </div>
        {:else if standingsError}
          <div class="bg-surface-card rounded-lg shadow p-8 border border-accent-soft-border/50 text-center">
            <p class="text-link-soft mb-3">{m.league_standings_error()}</p>
            <Button variant="secondary" size="lg" onclick={loadLeague}>{m.common_retry()}</Button>
          </div>
        {:else}
          <div class="bg-surface-card rounded-lg shadow p-8 border border-line text-center">
            <p class="text-ink-muted">{m.league_standings_empty()}</p>
          </div>
        {/if}
      {/if}
      </div>
    {/if}
  </div>
</div>
