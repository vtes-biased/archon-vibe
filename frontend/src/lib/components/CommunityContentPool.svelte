<script lang="ts">
  import CommunityLinkTile from "./CommunityLinkTile.svelte";
  import { LANGUAGE_NAMES } from "#lib/data/languages.ts";
  import type { CommunityLink, LinkMedia } from "#lib/types.ts";
  import type { UserListItem } from "#lib/db.ts";
  import { Languages } from "@lucide/svelte";
  import * as m from '#lib/paraglide/messages.js';

  interface LinkEntry { user: UserListItem; link: CommunityLink }

  interface Props {
    items: LinkEntry[];
    languages: string[];
    mediaKinds: LinkMedia[];
    selectedLanguages: string[];
    selectedMedia: LinkMedia | null;
    canEdit: (entry: LinkEntry) => boolean;
    onToggleLanguage: (lang: string) => void;
    onSelectMedia: (kind: LinkMedia | null) => void;
    onClearFilters: () => void;
    onEdit: (entry: LinkEntry) => void;
  }
  let {
    items, languages, mediaKinds, selectedLanguages, selectedMedia, canEdit,
    onToggleLanguage, onSelectMedia, onClearFilters, onEdit,
  }: Props = $props();

  const SHOWN = 6;
  let showAll = $state(false);
  let pickingLanguages = $state(false);

  const filtered = $derived(selectedLanguages.length > 0 || selectedMedia !== null);
  const languageSummary = $derived(
    selectedLanguages.length === 0
      ? m.community_all_languages()
      : selectedLanguages.map(l => LANGUAGE_NAMES[l] ?? l).join(", ")
  );

  const MEDIA_LABEL: Record<LinkMedia, () => string> = {
    watch: m.community_media_watch,
    read: m.community_media_read,
    social: m.community_media_social,
  };

  const segment = (active: boolean) =>
    `flex-1 min-h-11 px-3 rounded-md text-sm font-medium whitespace-nowrap transition-colors ${
      active ? "bg-surface-card text-ink-strong shadow-sm" : "text-ink-muted hover:text-ink-bright"
    }`;
  const languageChip = (active: boolean) =>
    `px-3 min-h-11 rounded-full text-sm transition-colors ${
      active ? "bg-accent-strong text-white" : "bg-surface-hover text-ink hover:bg-surface-active"
    }`;
  const who = (entry: LinkEntry) =>
    [entry.user.name, ...(entry.link.languages ?? []).map(l => l.toUpperCase())].join(" · ");
</script>

<section class="@container mb-8" aria-labelledby="content-title">
  <div class="flex items-center justify-between gap-3 mb-3">
    <h2 id="content-title" class="text-lg font-medium text-ink-strong">{m.community_section_content()}</h2>
    {#if languages.length > 0}
      <button type="button" onclick={() => { pickingLanguages = !pickingLanguages; }} aria-expanded={pickingLanguages}
        aria-label="{m.community_languages()}: {languageSummary}"
        class="inline-flex items-center gap-1.5 min-h-11 px-3 max-w-[60%] rounded-full text-sm text-ink hover:bg-surface-hover transition-colors">
        <Languages class="w-4 h-4 shrink-0" />
        <span class="truncate">{languageSummary}</span>
      </button>
    {/if}
  </div>

  {#if pickingLanguages}
    <div class="flex flex-wrap gap-2 mb-3">
      {#each languages as lang (lang)}
        <button type="button" onclick={() => onToggleLanguage(lang)} aria-pressed={selectedLanguages.includes(lang)}
          class={languageChip(selectedLanguages.includes(lang))}>{LANGUAGE_NAMES[lang] ?? lang}</button>
      {/each}
    </div>
  {/if}

  <div class="flex gap-1 p-1 mb-3 rounded-lg bg-surface-hover overflow-x-auto" role="group" aria-label={m.community_section_content()}>
    <button type="button" onclick={() => onSelectMedia(null)} aria-pressed={selectedMedia === null} class={segment(selectedMedia === null)}>{m.community_filter_all()}</button>
    {#each mediaKinds as kind}
      <button type="button" onclick={() => onSelectMedia(kind)} aria-pressed={selectedMedia === kind} class={segment(selectedMedia === kind)}>{MEDIA_LABEL[kind]()}</button>
    {/each}
  </div>

  {#if items.length > 0}
    <div class="grid grid-cols-1 @xl:grid-cols-2 @3xl:grid-cols-3 gap-2 @xl:gap-3">
      {#each (showAll ? items : items.slice(0, SHOWN)) as entry (entry.user.uid + entry.link.url)}
        <CommunityLinkTile link={entry.link} ownerName={entry.user.name} detail={who(entry)} cover
          onEdit={canEdit(entry) ? () => onEdit(entry) : undefined} />
      {/each}
    </div>
    {#if !showAll && items.length > SHOWN}
      <button type="button" onclick={() => { showAll = true; }} class="mt-2 min-h-11 text-sm text-link hover:text-link-soft">
        {m.community_show_all({ count: String(items.length) })}
      </button>
    {/if}
  {:else if filtered}
    <div class="text-center py-6 text-ink-muted text-sm space-y-2">
      <p>{m.community_no_content_filtered()}</p>
      <button type="button" onclick={onClearFilters} class="min-h-11 text-link hover:text-link-soft transition-colors">
        {m.filters_clear()}
      </button>
    </div>
  {:else}
    <div class="text-center py-6 text-ink-muted text-sm">{m.community_no_content()}</div>
  {/if}
</section>
