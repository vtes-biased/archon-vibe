<script lang="ts">
  import CommunityLinkIcon from "./CommunityLinkIcon.svelte";
  import { COLORS, LABELS } from "./CommunityLinkPills.svelte";
  import type { CommunityLink } from "#lib/types.ts";
  import { Pencil, Pin } from "@lucide/svelte";
  import * as m from '#lib/paraglide/messages.js';

  interface Props {
    link: CommunityLink;
    ownerName: string;
    detail?: string;
    cover?: boolean;
    onEdit?: () => void;
  }
  let { link, ownerName, detail, cover = false, onEdit }: Props = $props();

  const name = $derived(
    link.label || m.community_link_owner_label({ name: ownerName, platform: LABELS[link.type] })
  );
  const second = $derived(detail ?? (link.note || LABELS[link.type]));
  const pinned = $derived(link.moderation === "national");
</script>

<div class="relative flex {cover ? '@xl:flex-col' : ''} items-stretch rounded-lg border border-line bg-surface-card hover:border-line-strong transition-colors overflow-hidden">
  <a href={link.url} target="_blank" rel="noopener noreferrer"
    class="flex-1 min-w-0 flex {cover ? '@xl:flex-col @xl:items-stretch' : ''} items-center gap-3 p-2.5 min-h-14 focus-visible:outline-2 focus-visible:outline-accent">
    {#if cover}
      <span class="hidden @xl:grid place-items-center aspect-[1.91/1] -m-2.5 mb-0 {COLORS[link.type]}" aria-hidden="true">
        <CommunityLinkIcon type={link.type} class="w-10 h-10 opacity-80" />
      </span>
    {/if}
    <span class="{cover ? '@xl:hidden' : ''} grid place-items-center w-10 h-10 shrink-0 rounded-md {COLORS[link.type]}" aria-hidden="true">
      <CommunityLinkIcon type={link.type} class="w-5 h-5" />
    </span>
    <span class="min-w-0 flex flex-col {onEdit ? 'pr-9' : ''}">
      <span class="flex items-center gap-1 text-sm font-medium text-ink-strong">
        {#if pinned}
          <Pin class="w-3 h-3 shrink-0 text-ink-faint" aria-label={m.community_scope_national()} />
        {/if}
        <span class="truncate">{name}</span>
      </span>
      <span class="text-xs text-ink-muted truncate">{second}</span>
    </span>
  </a>
  {#if onEdit}
    <button type="button" onclick={onEdit} aria-label={m.community_edit_link()}
      class="absolute right-0 bottom-0 grid place-items-center w-11 h-11 text-ink-faint hover:text-link transition-colors">
      <Pencil class="w-4 h-4" />
    </button>
  {/if}
</div>
