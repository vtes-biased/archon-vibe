<script lang="ts">
  import { toUserMessage } from '#lib/errors.ts';
  import type { OnlinePlatform, Tournament } from "#lib/types.ts";
  import { tournamentAction } from "#lib/tournament-actions.ts";
  import TournamentFields, { type TournamentFieldValues } from "#lib/components/TournamentFields.svelte";
  import TableRoomsEditor from "./TableRoomsEditor.svelte";
  import { RefreshCw, Check } from "@lucide/svelte";
  import * as m from '#lib/paraglide/messages.js';
  import { OFFICIAL_DISCORD_INVITE, OFFICIAL_DISCORD_VENUE } from "#lib/tournament-utils.ts";

  let {
    tournament = $bindable(),
  }: {
    tournament: Tournament;
  } = $props();

  let saving = $state(false);
  let error = $state<string | null>(null);
  // Transient saved-confirmation for the sticky chip (auto-save has no submit
  // button, so without it a successful save is silent).
  let savedFlash = $state(false);
  let savedTimer: ReturnType<typeof setTimeout> | undefined;
  function flashSaved() {
    savedFlash = true;
    clearTimeout(savedTimer);
    savedTimer = setTimeout(() => (savedFlash = false), 2000);
  }

  // Stash location fields when toggling online mode, so we can restore on toggle-back
  let stashedPhysical = $state<{ country: string; city: string; city_geoname_id: number | null; venue: string; venue_url: string; address: string; map_url: string } | null>(null);
  // A location change the engine/backend would refuse without a city or platform waits for that pick.
  let pendingLocation = $state<Record<string, any> | null>(null);
  let stashedOnline = $state<{ platform: OnlinePlatform | ""; venue: string; venue_url: string } | null>(null);

  let fieldValues = $state<TournamentFieldValues>({
    name: tournament.name,
    format: tournament.format,
    rank: tournament.rank,
    open_rounds: tournament.open_rounds ?? false,
    max_rounds: (tournament.max_rounds ?? 0),
    max_players: (tournament.max_players ?? 0),
    self_organized_rounds: tournament.self_organized_rounds ?? false,
    online: tournament.online,
    platform: tournament.platform ?? "",
    country: tournament.country ?? "",
    city: tournament.city ?? "",
    city_geoname_id: tournament.city_geoname_id ?? null,
    venue: tournament.venue ?? "",
    venue_url: tournament.venue_url ?? "",
    address: tournament.address ?? "",
    map_url: tournament.map_url ?? "",
    registration_url: tournament.registration_url ?? "",
    start: tournament.start ? tournament.start.slice(0, 16) : "",
    finish: tournament.finish ? tournament.finish.slice(0, 16) : "",
    timezone: tournament.timezone,
    description: tournament.description ?? "",
    standings_mode: tournament.standings_mode ?? "Private",
    decklists_mode: tournament.decklists_mode ?? "Winner",
    proxies: tournament.proxies ?? false,
    multideck: tournament.multideck ?? false,
    decklist_required: tournament.decklist_required ?? false,
    league_uid: tournament.league_uid ?? "",
    round_time: tournament.round_time ?? 0,
    finals_time: tournament.finals_time ?? 0,
  });

  // Sync from tournament when it changes externally (but not while user is editing)
  $effect(() => {
    const t = tournament;
    const activeId = document.activeElement?.id ?? "";
    if (!activeId.startsWith("cfg-")) {
      fieldValues = {
        name: t.name,
        format: t.format,
        rank: t.rank,
        open_rounds: t.open_rounds ?? false,
        max_rounds: (t.max_rounds ?? 0),
        max_players: (t.max_players ?? 0),
        self_organized_rounds: t.self_organized_rounds ?? false,
        online: t.online,
        platform: t.platform ?? "",
        country: t.country ?? "",
        city: t.city ?? "",
        city_geoname_id: t.city_geoname_id ?? null,
        venue: t.venue ?? "",
        venue_url: t.venue_url ?? "",
        address: t.address ?? "",
        map_url: t.map_url ?? "",
        registration_url: t.registration_url ?? "",
        start: t.start ? t.start.slice(0, 16) : "",
        finish: t.finish ? t.finish.slice(0, 16) : "",
        timezone: t.timezone,
        description: t.description ?? "",
        standings_mode: t.standings_mode ?? "Private",
        decklists_mode: t.decklists_mode ?? "Winner",
        proxies: t.proxies ?? false,
        multideck: t.multideck ?? false,
        decklist_required: t.decklist_required ?? false,
        league_uid: t.league_uid ?? "",
        round_time: t.round_time ?? 0,
        finals_time: t.finals_time ?? 0,
      };
    }
  });

  async function save(field: string, value: any) {
    saving = true;
    error = null;
    try {
      tournament = await tournamentAction(tournament.uid, 'UpdateConfig', { config: { [field]: value } });
      flashSaved();
    } catch (e) {
      error = toUserMessage(e, m.config_error_save());
    } finally {
      saving = false;
    }
  }

  async function saveMultiple(fields: Record<string, any>) {
    saving = true;
    error = null;
    try {
      tournament = await tournamentAction(tournament.uid, 'UpdateConfig', { config: fields });
      flashSaved();
    } catch (e) {
      error = toUserMessage(e, m.config_error_save());
    } finally {
      saving = false;
    }
  }

  const started = $derived(
    tournament.state === "Waiting" || tournament.state === "Playing" || tournament.state === "Finished"
  );
  const disabledFields = $derived.by(() => {
    const s = new Set<string>();
    if (started) { s.add("open_rounds"); s.add("max_rounds"); }
    if ((tournament.rounds?.length ?? 0) > 0 || tournament.finals) s.add("multideck");
    return s;
  });

  let debounceTimer: ReturnType<typeof setTimeout> | undefined;
  function debouncedSave(field: string, value: any) {
    clearTimeout(debounceTimer);
    debounceTimer = setTimeout(() => save(field, value), 500);
  }

  const debouncedFields = new Set(["name", "venue", "venue_url", "address", "map_url", "registration_url", "description"]);

  function handleFieldChange(field: string, value: any) {
    if (field === "open_rounds") {
      // Toggling open_rounds also coerces max_rounds + self_organized_rounds
      // (see TournamentFields.handleOpenRoundsToggle) — persist all three together.
      saveMultiple({
        open_rounds: value,
        max_rounds: fieldValues.max_rounds,
        self_organized_rounds: fieldValues.self_organized_rounds,
      });
      return;
    }
    if (field === "online") {
      handleToggleOnline(value);
      return;
    }
    if (field === "platform") {
      if (!value) return;
      const fields: Record<string, any> = { ...(pendingLocation ?? {}), platform: value };
      if (value === "Unsanctioned" && tournament.rank) fields.rank = "";
      pendingLocation = null;
      saveMultiple(fields);
      return;
    }
    if (field === "country") {
      pendingLocation = { ...(pendingLocation ?? {}), country: value || null };
      return;
    }
    if (field === "city_geoname_id") {
      const fields = { ...(pendingLocation ?? {}), city_geoname_id: value };
      pendingLocation = null;
      saveMultiple(fields);
      return;
    }
    if (field === "rank" && value) {
      // Selecting a rank also clears proxies/multideck (see TournamentFields
      // rank onchange) — persist together, or the rank-only save hits the
      // engine's rank-legality gate against stale flags.
      saveMultiple({ rank: value, proxies: false, multideck: false });
      return;
    }
    const saveValue = (field === "country" || field === "start" || field === "finish" || field === "league_uid")
      ? (value || null)
      : value;
    if (debouncedFields.has(field)) {
      debouncedSave(field, saveValue);
    } else {
      save(field, saveValue);
    }
  }

  async function handleToggleOnline(checked: boolean) {
    if (checked) {
      pendingLocation = null;
      stashedPhysical = {
        country: tournament.country ?? "",
        city: tournament.city ?? "",
        city_geoname_id: tournament.city_geoname_id ?? null,
        venue: tournament.venue ?? "",
        venue_url: tournament.venue_url ?? "",
        address: tournament.address ?? "",
        map_url: tournament.map_url ?? "",
      };
      const restored = stashedOnline ?? { platform: "" as OnlinePlatform | "", venue: OFFICIAL_DISCORD_VENUE, venue_url: OFFICIAL_DISCORD_INVITE };
      stashedOnline = null;
      const fields: Record<string, any> = {
        online: true,
        proxies: false,
        country: null,
        address: "",
        map_url: "",
        venue: restored.venue,
        venue_url: restored.venue_url,
      };
      fieldValues.platform = restored.platform;
      fieldValues.venue = restored.venue;
      fieldValues.venue_url = restored.venue_url;
      fieldValues.proxies = false;
      if (restored.platform) {
        if (restored.platform === "Unsanctioned" && tournament.rank) {
          fields.rank = "";
          fieldValues.rank = "";
        }
        await saveMultiple({ ...fields, platform: restored.platform });
      } else {
        pendingLocation = fields;
      }
    } else {
      pendingLocation = null;
      stashedOnline = {
        platform: tournament.platform ?? "",
        venue: tournament.venue ?? "",
        venue_url: tournament.venue_url ?? "",
      };
      const restored = stashedPhysical ?? { country: "", city: "", city_geoname_id: null, venue: "", venue_url: "", address: "", map_url: "" };
      stashedPhysical = null;
      const fields = {
        online: false,
        platform: null,
        country: restored.country || null,
        venue: restored.venue,
        venue_url: restored.venue_url,
        address: restored.address,
        map_url: restored.map_url,
      };
      fieldValues.platform = "";
      fieldValues.country = restored.country;
      fieldValues.city = restored.city;
      fieldValues.city_geoname_id = restored.city_geoname_id;
      if (restored.city_geoname_id) {
        await saveMultiple({ ...fields, city_geoname_id: restored.city_geoname_id });
      } else {
        pendingLocation = fields;
      }
    }
  }
</script>

{#snippet venueExtra()}
  <TableRoomsEditor
    tournamentUid={tournament.uid}
    numbering={tournament}
    onupdate={(t) => { tournament = t; }}
  />
{/snippet}

<!-- space-y-4 matches the gap between the sections themselves, so the form's
     sections and the section around it (organizers) sit on one rhythm. -->
<div class="space-y-4">
  {#if error}
    <div class="bg-accent-soft/20 border border-accent-soft-border rounded-lg p-3">
      <p class="text-link-soft text-sm">{error}</p>
    </div>
  {/if}

    <div class="space-y-4">
      <TournamentFields
        bind:values={fieldValues}
        onchange={handleFieldChange}
        onvenueselect={(fields) => {
          if (fields.city_geoname_id) {
            fields = { ...(pendingLocation ?? {}), ...fields };
            pendingLocation = null;
          }
          saveMultiple(fields);
        }}
        {disabledFields}
        idPrefix="cfg"
        {venueExtra}
      />
    </div>

    <!-- Sticky resolves against the scrollport, not the shell's padding box: it
         must clear the bottom nav (z-40) or the nav paints over it. -->
    {#if saving || savedFlash}
      <div class="sticky bottom-[calc(1rem+var(--spacing-navbar))] sm:bottom-[calc(1rem+var(--spacing-safe-b))] flex justify-end pointer-events-none">
        <div class="bg-surface-card border border-line rounded-full shadow px-3 py-1.5 text-xs text-ink-muted flex items-center gap-1.5">
          {#if saving}
            <RefreshCw class="w-3 h-3 animate-spin" aria-hidden="true" />
            {m.config_saving()}
          {:else}
            <Check class="w-3 h-3 text-info" aria-hidden="true" />
            {m.config_saved()}
          {/if}
        </div>
      </div>
    {/if}
</div>
