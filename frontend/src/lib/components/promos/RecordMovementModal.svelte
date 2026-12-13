<script lang="ts">
  import { dialogPanel } from "#lib/actions/dialog.ts";
  import type { Promo, PromoLedgerKind } from "#lib/types.ts";
  import type { UserListItem } from "#lib/db.ts";
  import { createPromoLedgerEntries } from "#lib/api.ts";
  import { getAuthState } from "#lib/stores/auth.svelte.ts";
  import { getCountryFlag } from "#lib/geonames.ts";
  import Button from "#lib/components/Button.svelte";
  import SegmentedToggle from "#lib/components/SegmentedToggle.svelte";
  import UserPicker from "#lib/components/UserPicker.svelte";
  import PromoPicker from "./PromoPicker.svelte";
  import { Plus, X } from "@lucide/svelte";
  import * as m from '#lib/paraglide/messages.js';

  let {
    promos,
    canManagePromo = false,
    onclose,
    onrecorded,
  }: {
    promos: Promo[];
    canManagePromo?: boolean;
    onclose: () => void;
    onrecorded: () => void;
  } = $props();

  const auth = $derived(getAuthState());

  let kind = $state<PromoLedgerKind>("assignment");
  let rows = $state<{ promo_uid: string; qty: number | null; touched: boolean }[]>([]);
  let picking = $state(false);
  let dialogEl: HTMLDivElement | undefined;
  let note = $state("");
  let toUser = $state<UserListItem | null>(null);
  // IC only: null = self (the server default).
  let fromUser = $state<UserListItem | null>(null);

  // Local today (toISOString would shift the date near midnight).
  const now = new Date();
  let happenedAt = $state(
    `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')}`
  );

  let saving = $state(false);

  const promoByUid = $derived(new Map(promos.map((p) => [p.uid, p])));
  const sourceUid = $derived(canManagePromo && fromUser ? fromUser.uid : auth.user?.uid ?? "");
  const pickerStock = $derived.by((): Record<string, number> | null => {
    if (kind === "intake" || !sourceUid) return null;
    const map: Record<string, number> = {};
    for (const p of promos) {
      const rem = p.holdings?.[sourceUid]?.remaining;
      if (rem !== undefined && rem > 0) map[p.uid] = rem;
    }
    return map;
  });

  function validQty(qty: number | null): boolean {
    return qty !== null && Number.isInteger(qty) && qty !== 0;
  }

  const hasInvalidRow = $derived(rows.some((r) => !validQty(r.qty)));
  const flagRows = $derived(rows.some((r) => r.touched && !validQty(r.qty)));
  const canSubmit = $derived(
    rows.length > 0 &&
      !hasInvalidRow &&
      !!happenedAt &&
      (kind !== "assignment" || !!toUser) &&
      !saving
  );

  const kinds: PromoLedgerKind[] = ["intake", "assignment", "distribution"];
  const kindLabels: Record<PromoLedgerKind, () => string> = {
    intake: m.promo_ledger_kind_intake,
    assignment: m.promo_ledger_kind_assignment,
    distribution: m.promo_ledger_kind_distribution,
  };
  const submitLabels: Record<PromoLedgerKind, () => string> = {
    intake: m.promo_movement_submit_intake,
    assignment: m.promo_movement_submit_assignment,
    distribution: m.promo_movement_submit_distribution,
  };

  async function submit() {
    if (!canSubmit) return;
    saving = true;
    try {
      await createPromoLedgerEntries({
        kind,
        lines: rows.map((r) => ({ promo_uid: r.promo_uid, qty: r.qty! })),
        to_uid: kind === "assignment" ? toUser!.uid : undefined,
        from_uid: canManagePromo && fromUser ? fromUser.uid : undefined,
        note: note.trim() || undefined,
        // Local noon → stable calendar date in every timezone.
        happened_at: new Date(`${happenedAt}T12:00:00`).toISOString(),
      });
      onrecorded();
      onclose();
    } catch {
      // Error toast shown by apiRequest
    } finally {
      saving = false;
    }
  }

  function closePicker() {
    picking = false;
    dialogEl?.focus();
  }

  function requestClose() {
    if (picking) {
      closePicker();
      return;
    }
    if (!saving) onclose();
  }

  function handlePick(promoUids: string[]) {
    closePicker();
    if (promoUids.length === 0) return;
    const existing = new Set(rows.map((r) => r.promo_uid));
    const added = promoUids
      .filter((uid) => !existing.has(uid))
      .map((uid) => ({ promo_uid: uid, qty: 1, touched: false }));
    if (added.length > 0) rows = [...rows, ...added];
  }

  function removeRow(uid: string) {
    rows = rows.filter((r) => r.promo_uid !== uid);
  }

  function focusOnMount(node: HTMLElement) {
    const input = node.querySelector<HTMLElement>("select, input, textarea");
    (input ?? node).focus();
  }

  const inputClass =
    'w-full px-3 py-2 min-h-[44px] text-sm border border-line-strong rounded-lg bg-surface-card text-ink-bright focus:ring-2 focus:ring-accent focus:border-transparent';
</script>

{#snippet userChip(user: UserListItem, onclear: () => void)}
  <span class="inline-flex items-center gap-1.5 px-3 py-1.5 bg-surface-hover rounded-lg text-sm text-ink-strong">
    {#if user.country}
      <span>{getCountryFlag(user.country)}</span>
    {/if}
    {user.name}
    {#if user.vekn_id}
      <span class="text-ink-faint">#{user.vekn_id}</span>
    {/if}
    <!-- 44px tap target padded out; negative margin keeps the chip compact -->
    <button
      type="button"
      onclick={onclear}
      class="ml-0 -m-2.5 p-2.5 min-w-[44px] min-h-[44px] inline-flex items-center justify-center text-ink-faint hover:text-link transition-colors"
      aria-label={m.common_delete()}
    >
      <X class="w-3.5 h-3.5" aria-hidden="true" />
    </button>
  </span>
{/snippet}

<div
  role="presentation"
  class="fixed inset-0 z-50 bg-black/50 backdrop-blur-sm sm:flex sm:items-center sm:justify-center sm:p-4"
  onclick={(e) => { e.stopPropagation(); if (e.target === e.currentTarget) requestClose(); }}
>
  <div
    bind:this={dialogEl}
    role="dialog"
    aria-modal="true"
    aria-labelledby={picking ? "promo-picker-title" : "promo-movement-title"}
    tabindex="-1"
    use:dialogPanel={requestClose}
    use:focusOnMount
    onkeydown={(e) => e.stopPropagation()}
    class="bg-surface-card flex flex-col overflow-hidden w-full h-full pt-safe-t pb-safe-b sm:pt-0 sm:pb-0 sm:h-auto sm:max-h-[85dvh] sm:max-w-md sm:rounded-lg sm:border sm:border-line sm:shadow-xl"
  >
    {#if picking}
      <PromoPicker
        {promos}
        excludeUids={rows.map((r) => r.promo_uid)}
        stock={pickerStock}
        onconfirm={handlePick}
        oncancel={closePicker}
      />
    {:else}
      <div class="shrink-0 p-6 border-b border-line">
        <h2 id="promo-movement-title" class="text-xl font-medium text-ink-strong">{m.promo_movement_title()}</h2>
      </div>

      <form novalidate onsubmit={(e) => { e.preventDefault(); submit(); }} class="flex-auto min-h-0 overflow-y-auto p-6 space-y-4">
        <SegmentedToggle options={kinds.map(k => ({ id: k, label: kindLabels[k]() }))} bind:active={kind} label={m.promo_movement_title()} block />

        {#if kind === "assignment"}
          <!-- The effective source can't be the recipient: a self-assignment nets
               to zero in the recompute (intake covers self-crediting). -->
          <div>
            <span class="block text-sm text-ink-muted mb-1">{m.promo_movement_to_label()} *</span>
            {#if toUser}
              {@render userChip(toUser, () => (toUser = null))}
            {:else}
              <UserPicker
                onselect={(u) => (toUser = u)}
                excludeUids={auth.user ? [fromUser?.uid ?? auth.user.uid] : []}
              />
            {/if}
          </div>
        {/if}

        {#if canManagePromo}
          <!-- from_uid doubles as the receiving holder for intakes -->
          <div>
            <span class="block text-sm text-ink-muted mb-1">
              {kind === "intake" ? m.promo_movement_received_by_label() : m.promo_movement_from_label()}
            </span>
            {#if fromUser}
              {@render userChip(fromUser, () => (fromUser = null))}
            {:else if auth.user}
              <p class="text-sm text-ink mb-2">
                {kind === "intake"
                  ? m.promo_movement_received_by_self({ name: auth.user.name })
                  : m.promo_movement_from_self({ name: auth.user.name })}
              </p>
              <UserPicker
                onselect={(u) => (fromUser = u)}
                excludeUids={toUser ? [auth.user.uid, toUser.uid] : [auth.user.uid]}
              />
            {/if}
          </div>
        {/if}

        <div>
          <span class="block text-sm text-ink-muted mb-1">{m.promo_movement_quantities_label()} *</span>
          {#if rows.length > 0}
            <div class="space-y-2 mb-2">
              {#each rows as row (row.promo_uid)}
                <div class="flex items-center gap-2">
                  <span class="flex-1 min-w-0 text-sm text-ink-bright leading-snug">
                    {promoByUid.get(row.promo_uid)?.name ?? row.promo_uid}
                  </span>
                  <input
                    type="number"
                    step="1"
                    bind:value={row.qty}
                    oninput={() => (row.touched = true)}
                    aria-label={m.promo_movement_qty_label()}
                    class="w-16 shrink-0 px-2 text-center min-h-[44px] text-sm border rounded-lg bg-surface-card text-ink-bright focus:ring-2 focus:ring-accent focus:border-transparent {!row.touched || validQty(row.qty) ? 'border-line-strong' : 'border-warn'}"
                  />
                  <button
                    type="button"
                    onclick={() => removeRow(row.promo_uid)}
                    class="min-w-[44px] min-h-[44px] shrink-0 inline-flex items-center justify-center text-ink-faint hover:text-link transition-colors"
                    aria-label={m.promos_remove()}
                  >
                    <X class="w-4 h-4" aria-hidden="true" />
                  </button>
                </div>
              {/each}
            </div>
          {/if}
          {#if flagRows}
            <p class="mt-1 text-xs text-warn">{m.promo_movement_row_hint()}</p>
          {/if}
          {#if rows.length > 0}
            <p class="mt-1 text-xs text-ink-faint">{m.promo_movement_qty_hint()}</p>
          {/if}
          <button
            type="button"
            onclick={() => (picking = true)}
            disabled={rows.length >= promos.length}
            class="mt-1 inline-flex items-center gap-1 min-h-[44px] text-sm text-ink-muted hover:text-ink-strong transition-colors disabled:opacity-40"
          >
            <Plus class="w-4 h-4" aria-hidden="true" />
            {m.promos_add()}
          </button>
        </div>

        <div>
          <label for="movement-date" class="block text-sm text-ink-muted mb-1">{m.promo_movement_date_label()}</label>
          <input id="movement-date" type="date" bind:value={happenedAt} class={inputClass} />
        </div>

        <div>
          <label for="movement-note" class="block text-sm text-ink-muted mb-1">{m.promo_movement_note_label()}</label>
          <input id="movement-note" type="text" bind:value={note} maxlength="500" class={inputClass} />
        </div>

        <div class="flex gap-2 pt-2">
          <Button type="submit" variant="primary" size="lg" class="flex-1 min-h-[44px]" loading={saving} disabled={!canSubmit}>
            {submitLabels[kind]()}
          </Button>
          <Button variant="secondary" size="lg" class="min-h-[44px]" disabled={saving} onclick={requestClose}>
            {m.common_cancel()}
          </Button>
        </div>
      </form>
    {/if}
  </div>
</div>
