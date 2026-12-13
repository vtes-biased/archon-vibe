<script lang="ts">
  import { dialogPanel } from "#lib/actions/dialog.ts";
  import type { Tournament, Promo, PromoDistribution } from "#lib/types.ts";
  import { getAllPromos, getUser } from "#lib/db.ts";
  import { syncManager } from "#lib/sync.ts";
  import { tournamentAction } from "#lib/tournament-actions.ts";
  import { getAuthState } from "#lib/stores/auth.svelte.ts";
  import { showToast } from "#lib/stores/toast.svelte.ts";
  import PromoPicker from "#lib/components/promos/PromoPicker.svelte";
  import { Plus, X } from "@lucide/svelte";
  import * as m from '#lib/paraglide/messages.js';

  let {
    tournament,
    onupdate,
  }: {
    tournament: Tournament;
    onupdate: (tournament: Tournament) => void;
  } = $props();

  // svelte-ignore state_referenced_locally
  const initial = tournament.promos_distributed ?? [];
  let rows = $state<PromoDistribution[]>(initial.map(r => ({ ...r })));
  // svelte-ignore state_referenced_locally
  let stockSource = $state(
    tournament.promo_stock_source_uid || getAuthState().user?.uid || ""
  );

  let catalog = $state<Promo[]>([]);
  let ownStock = $state<Record<string, number>>({});
  let organizerNames = $state<Record<string, string>>({});
  let picking = $state(false);

  async function loadPromoData() {
    catalog = (await getAllPromos()).filter(p => !p.deleted_at);
    const uid = getAuthState().user?.uid;
    ownStock = uid ? ((await getUser(uid))?.promo_stock ?? {}) : {};
  }

  $effect(() => {
    loadPromoData();
    const handler = (event: { type: string }) => {
      if (event.type === "promo" || event.type === "user" || event.type === "sync_complete") {
        loadPromoData();
      }
    };
    syncManager.addEventListener(handler);
    return () => syncManager.removeEventListener(handler);
  });

  const organizers = $derived(tournament.organizers_uids ?? []);
  $effect(() => {
    for (const uid of organizers) {
      if (!(uid in organizerNames)) {
        getUser(uid).then(u => {
          if (u) organizerNames = { ...organizerNames, [uid]: u.name };
        });
      }
    }
  });

  const promoByUid = $derived(new Map(catalog.map(p => [p.uid, p])));
  const eligible = $derived(
    catalog
      .filter(p =>
        p.active
        && (p.allowed_ranks.length === 0 || p.allowed_ranks.includes(tournament.rank))
        && (p.league_uids.length === 0
          || (!!tournament.league_uid && p.league_uids.includes(tournament.league_uid)))
      )
      .sort((a, b) => a.name.localeCompare(b.name))
  );
  // Never filter silently: say how many active promos the gating hides.
  const hiddenByGating = $derived(
    catalog.filter(p => p.active).length - eligible.length
  );
  const availableCount = $derived(
    eligible.filter(p => !rows.some(r => r.promo_uid === p.uid)).length
  );

  // IC/NC receive Promo.holdings for every holder; plain organizers fall back to
  // their own User.promo_stock when reporting against themselves.
  const sourceStock = $derived.by((): Record<string, number> => {
    if (!stockSource) return {};
    const isSelf = stockSource === getAuthState().user?.uid;
    const map: Record<string, number> = {};
    for (const p of eligible) {
      const rem = p.holdings?.[stockSource]?.remaining ?? (isSelf ? ownStock[p.uid] : undefined);
      if (rem !== undefined && rem > 0) map[p.uid] = rem;
    }
    return map;
  });

  function validQty(qty: number): boolean {
    return Number.isInteger(qty) && qty >= 1;
  }

  // Cleared qty binds to null; suspend saving and warn instead of silently no-oping.
  const hasInvalidRow = $derived(rows.some(r => !validQty(r.qty)));

  const negativeStockNames = $derived(
    stockSource === getAuthState().user?.uid
      ? rows
          .filter(r => r.promo_uid && (ownStock[r.promo_uid] ?? 0) < 0)
          .map(r => promoByUid.get(r.promo_uid)?.name ?? r.promo_uid)
      : []
  );

  let dismissedHints = $state<Set<string>>(new Set());
  const raffleHints = $derived.by(() => {
    const totals = new Map<string, number>();
    for (const d of tournament.raffles ?? []) {
      if (d.prize_promo_uid) {
        totals.set(d.prize_promo_uid, (totals.get(d.prize_promo_uid) ?? 0) + d.winners.length);
      }
    }
    return [...totals]
      .filter(([uid]) => !rows.some(r => r.promo_uid === uid) && !dismissedHints.has(uid))
      .map(([uid, qty]) => ({ uid, qty, name: promoByUid.get(uid)?.name ?? uid }));
  });

  function applyHint(hint: { uid: string; qty: number }) {
    rows = [...rows, { promo_uid: hint.uid, qty: hint.qty }];
    save();
  }

  let saving = $state(false);

  async function save() {
    if (hasInvalidRow) return;
    saving = true;
    try {
      const updated = await tournamentAction(tournament.uid, 'ReportPromos', {
        promos: rows.map(r => ({ promo_uid: r.promo_uid, qty: r.qty })),
        stock_source_uid: stockSource || undefined,
      });
      onupdate(updated);
    } catch {
      showToast({ type: "error", message: m.promos_error_save() });
    } finally {
      saving = false;
    }
  }

  function handlePick(promoUids: string[]) {
    picking = false;
    if (promoUids.length === 0) return;
    const existing = new Set(rows.map(r => r.promo_uid));
    const added = promoUids
      .filter(uid => !existing.has(uid))
      .map(uid => ({ promo_uid: uid, qty: 1 }));
    if (added.length === 0) return;
    rows = [...rows, ...added];
    save();
  }

  function removeRow(uid: string) {
    rows = rows.filter(r => r.promo_uid !== uid);
    save();
  }
</script>

<div>
  {#if organizers.length > 1}
    <div class="mb-3">
      <label class="block text-xs text-ink-faint mb-1" for="promo-stock-source">{m.promos_stock_source()}</label>
      <select
        id="promo-stock-source"
        bind:value={stockSource}
        onchange={() => { if (rows.length > 0) save(); }}
        class="w-full px-2 py-1 min-h-[44px] text-sm bg-surface-muted border border-line-strong rounded text-ink-strong focus:border-accent-strong-hover focus:outline-none"
      >
        {#each organizers as uid}
          <option value={uid}>{organizerNames[uid] ?? m.rankings_unknown_player()}</option>
        {/each}
      </select>
      <p class="text-xs text-ink-faint mt-1">{m.promos_stock_source_hint()}</p>
    </div>
  {/if}

  {#each raffleHints as hint (hint.uid)}
    <div class="flex items-center gap-2 mb-2 text-xs text-ink-muted">
      <span class="flex-1 min-w-0">{m.promos_raffled_hint({ count: String(hint.qty), name: hint.name })}</span>
      <button type="button" onclick={() => applyHint(hint)} disabled={saving}
        class="text-link hover:underline min-h-[44px] px-1 shrink-0">{m.promos_raffled_add()}</button>
      <button type="button" onclick={() => { dismissedHints = new Set([...dismissedHints, hint.uid]); }}
        class="min-w-[44px] min-h-[44px] shrink-0 flex items-center justify-center text-ink-faint hover:text-ink-strong transition-colors"
        aria-label={m.promos_raffled_dismiss()}
      ><X class="w-4 h-4" aria-hidden="true" /></button>
    </div>
  {/each}

  {#if rows.length > 0}
    <div class="space-y-2 mb-3">
      {#each rows as row (row.promo_uid)}
        <div class="flex items-center gap-2">
          <span class="flex-1 min-w-0 text-sm text-ink-strong leading-snug">
            {promoByUid.get(row.promo_uid)?.name ?? row.promo_uid}
          </span>
          <input
            type="number"
            step="1"
            inputmode="numeric"
            bind:value={row.qty}
            onchange={() => save()}
            min={1}
            max={999}
            aria-label={m.promos_qty()}
            class="w-16 shrink-0 px-2 py-1 min-h-[44px] text-sm bg-surface-muted border rounded text-ink-strong text-center focus:border-accent-strong-hover focus:outline-none {validQty(row.qty) ? 'border-line-strong' : 'border-warn'}"
          />
          <button
            type="button"
            onclick={() => removeRow(row.promo_uid)}
            disabled={saving}
            class="min-w-[44px] min-h-[44px] shrink-0 flex items-center justify-center text-ink-faint hover:text-link transition-colors"
            aria-label={m.promos_remove()}
          ><X class="w-4 h-4" aria-hidden="true" /></button>
        </div>
      {/each}
    </div>
    {#if hasInvalidRow}
      <p class="text-xs text-warn mb-2">{m.promos_validation_hint()}</p>
    {/if}
    {#if negativeStockNames.length > 0}
      <p class="text-xs text-warn mb-2">{m.promos_negative_stock({ names: negativeStockNames.join(", ") })}</p>
    {/if}
    <p class="text-xs text-ink-faint mb-2">{m.promos_hint()}</p>
  {:else}
    <p class="text-xs text-ink-faint mb-2">{m.promos_empty_state()}</p>
  {/if}
  {#if hiddenByGating > 0}
    <p class="text-xs text-ink-faint mb-2">{m.promos_hidden_by_gating({ count: String(hiddenByGating) })}</p>
  {/if}

  <button
    type="button"
    onclick={() => (picking = true)}
    disabled={saving || availableCount === 0}
    class="flex items-center gap-1 min-h-[44px] text-sm text-ink-muted hover:text-ink-strong transition-colors disabled:opacity-40"
  >
    <Plus class="w-4 h-4" aria-hidden="true" />
    {m.promos_add()}
  </button>
</div>

{#if picking}
  <div
    role="presentation"
    class="fixed inset-0 z-[60] bg-black/50 backdrop-blur-sm sm:flex sm:items-center sm:justify-center sm:p-4"
    onclick={(e) => { e.stopPropagation(); if (e.target === e.currentTarget) picking = false; }}
  >
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="promo-picker-title"
      tabindex="-1"
      use:dialogPanel={() => (picking = false)}
      onkeydown={(e) => e.stopPropagation()}
      class="bg-surface-card flex flex-col overflow-hidden w-full h-full pt-safe-t pb-safe-b sm:pt-0 sm:pb-0 sm:h-auto sm:max-h-[85dvh] sm:max-w-md sm:rounded-lg sm:border sm:border-line sm:shadow-xl"
    >
      <PromoPicker
        promos={eligible}
        excludeUids={rows.map(r => r.promo_uid)}
        stock={sourceStock}
        onconfirm={handlePick}
        oncancel={() => (picking = false)}
      />
    </div>
  </div>
{/if}
