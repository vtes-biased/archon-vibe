<script lang="ts">
  import { onMount } from "svelte";
  import type { Promo } from "#lib/types.ts";
  import { searchTokens, matchesAllTerms } from "#lib/utils.ts";
  import Button from "#lib/components/Button.svelte";
  import { Search, X } from "@lucide/svelte";
  import * as m from '#lib/paraglide/messages.js';

  let {
    promos,
    excludeUids = [],
    stock = null,
    onconfirm,
    oncancel,
  }: {
    promos: Promo[];
    excludeUids?: string[];
    stock?: Record<string, number> | null;
    onconfirm: (promoUids: string[]) => void;
    oncancel: () => void;
  } = $props();

  let query = $state("");
  let selected = $state<Set<string>>(new Set());
  let rootEl: HTMLDivElement | undefined;

  // Focus the container rather than the search input: keeps Escape working inside
  // the dialog without popping the mobile virtual keyboard over top-of-list stock.
  onMount(() => {
    rootEl?.focus();
  });

  const excluded = $derived(new Set(excludeUids));
  const available = $derived(
    promos
      .filter((p) => !excluded.has(p.uid))
      .sort((a, b) => a.name.localeCompare(b.name))
  );
  const indexed = $derived(
    available.map((promo) => ({ promo, tokens: searchTokens(promo.name) }))
  );

  const terms = $derived(searchTokens(query));
  const filtered = $derived(
    terms.length === 0
      ? available
      : indexed.filter((item) => matchesAllTerms(item.tokens, terms)).map((item) => item.promo)
  );

  const held = $derived(
    stock ? filtered.filter((p) => (stock[p.uid] ?? 0) > 0) : []
  );
  const other = $derived(
    stock ? filtered.filter((p) => !((stock[p.uid] ?? 0) > 0)) : filtered
  );

  function toggle(uid: string) {
    const next = new Set(selected);
    if (next.has(uid)) next.delete(uid);
    else next.add(uid);
    selected = next;
  }

  function confirm() {
    if (selected.size === 0) return;
    const ordered = available.filter((p) => selected.has(p.uid)).map((p) => p.uid);
    onconfirm(ordered);
  }
</script>

{#snippet promoRow(promo: Promo, remaining?: number)}
  <label class="flex items-center gap-3 min-h-[44px] py-2 px-2 -mx-2 rounded-lg cursor-pointer hover:bg-surface-hover/50">
    <input
      type="checkbox"
      checked={selected.has(promo.uid)}
      onchange={() => toggle(promo.uid)}
      class="w-5 h-5 shrink-0 rounded border-line-strong bg-surface-card accent-accent focus:ring-accent"
    />
    <span class="flex-1 min-w-0 text-sm text-ink-bright leading-snug">{promo.name}</span>
    {#if remaining !== undefined}
      <span class="text-xs text-ink-muted shrink-0">
        {m.promo_holdings_remaining({ count: String(remaining) })}
      </span>
    {/if}
  </label>
{/snippet}

<div bind:this={rootEl} tabindex="-1" class="flex flex-col flex-auto min-h-0">
  <div class="shrink-0 p-4 border-b border-line space-y-3">
    <div class="flex items-center justify-between gap-2">
      <h2 id="promo-picker-title" class="text-lg font-medium text-ink-strong">{m.promo_picker_title()}</h2>
      <button
        type="button"
        onclick={oncancel}
        aria-label={m.common_close()}
        class="min-w-[44px] min-h-[44px] -mr-2 inline-flex items-center justify-center rounded-lg text-ink-muted hover:bg-surface-hover hover:text-ink-bright transition-colors"
      >
        <X class="w-5 h-5" aria-hidden="true" />
      </button>
    </div>

    {#if available.length > 0}
      <div class="relative">
        <Search class="w-4 h-4 text-ink-faint pointer-events-none absolute left-3 top-1/2 -translate-y-1/2" aria-hidden="true" />
        <input
          type="text"
          bind:value={query}
          placeholder={m.promo_picker_search()}
          aria-label={m.promo_picker_search()}
          class="w-full pl-9 pr-11 py-2 min-h-[44px] text-sm border border-line-strong rounded-lg bg-surface-card text-ink-bright focus:ring-2 focus:ring-accent focus:border-transparent"
        />
        {#if query}
          <button
            type="button"
            onclick={() => (query = "")}
            aria-label={m.promo_picker_clear_search()}
            class="absolute right-0 top-0 min-w-[44px] min-h-[44px] inline-flex items-center justify-center text-ink-faint hover:text-ink-strong transition-colors"
          >
            <X class="w-4 h-4" aria-hidden="true" />
          </button>
        {/if}
      </div>
    {/if}
  </div>

  <div class="flex-auto min-h-0 overflow-y-auto px-4 py-2">
    {#if available.length === 0}
      <p class="py-6 text-center text-sm text-ink-muted">{m.promo_picker_all_selected()}</p>
    {:else if filtered.length === 0}
      <div class="py-6 text-center space-y-2">
        <p class="text-sm text-ink-muted">{m.promo_picker_no_matches()}</p>
        <button
          type="button"
          onclick={() => (query = "")}
          class="min-h-[44px] px-3 text-sm text-link hover:underline"
        >
          {m.promo_picker_clear_search()}
        </button>
      </div>
    {:else if held.length > 0}
      <div>
        <h3 class="text-xs font-medium uppercase tracking-wide text-ink-muted pt-2 pb-1">
          {m.promo_picker_in_stock()}
        </h3>
        <div class="divide-y divide-line/50">
          {#each held as promo (promo.uid)}
            {@render promoRow(promo, stock?.[promo.uid])}
          {/each}
        </div>
      </div>
      {#if other.length > 0}
        <div class="mt-3 pt-2 border-t border-line">
          <h3 class="text-xs font-medium uppercase tracking-wide text-ink-muted pb-1">
            {m.promo_picker_other_promos()}
          </h3>
          <div class="divide-y divide-line/50">
            {#each other as promo (promo.uid)}
              {@render promoRow(promo)}
            {/each}
          </div>
        </div>
      {/if}
    {:else}
      <div class="divide-y divide-line/50">
        {#each other as promo (promo.uid)}
          {@render promoRow(promo)}
        {/each}
      </div>
    {/if}
  </div>

  <div class="shrink-0 p-4 border-t border-line flex gap-2">
    <Button variant="primary" size="lg" class="flex-1 min-h-[44px]" disabled={selected.size === 0} onclick={confirm}>
      {selected.size > 0 ? m.promo_picker_add_count({ count: String(selected.size) }) : m.promo_picker_add()}
    </Button>
    <Button variant="secondary" size="lg" class="min-h-[44px]" onclick={oncancel}>
      {m.common_cancel()}
    </Button>
  </div>
</div>
