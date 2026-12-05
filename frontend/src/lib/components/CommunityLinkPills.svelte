<script module lang="ts">
  import type { CommunityLinkType } from "#lib/types.ts";

  export const LABELS: Record<CommunityLinkType, string> = {
    discord: "Discord",
    telegram: "Telegram",
    whatsapp: "WhatsApp",
    forum: "Forum",
    facebook: "Facebook",
    website: "Website",
    twitch: "Twitch",
    youtube: "YouTube",
    reddit: "Reddit",
    instagram: "Instagram",
    blog: "Blog",
    spotify: "Spotify",
    x: "X",
    bluesky: "Bluesky",
    other: "Link",
  };

  // Gothic-jewel categorical palette (blue / amethyst / fuchsia / crimson / slate) — icons carry identity
  export const COLORS: Record<CommunityLinkType, string> = {
    discord: "badge-amethyst",
    telegram: "badge-blue",
    whatsapp: "badge-blue",
    forum: "badge-slate",
    facebook: "badge-blue",
    website: "badge-slate",
    twitch: "badge-amethyst",
    youtube: "badge-crimson",
    reddit: "badge-fuchsia",
    instagram: "badge-fuchsia",
    blog: "badge-slate",
    spotify: "badge-slate",
    x: "badge-slate",
    bluesky: "badge-blue",
    other: "badge-slate",
  };
</script>

<script lang="ts">
  import type { CommunityLink } from "#lib/types.ts";
  import { ExternalLink, Pin } from "@lucide/svelte";
  import CommunityLinkIcon from "./CommunityLinkIcon.svelte";
  import * as m from '#lib/paraglide/messages.js';

  let { links, ownerName }: { links: CommunityLink[]; ownerName?: string } = $props();

  const labelOf = (link: CommunityLink) =>
    link.label || (ownerName
      ? m.community_link_owner_label({ name: ownerName, platform: LABELS[link.type] })
      : LABELS[link.type] || "Link");

  const pinTitle = (link: CommunityLink) =>
    link.moderation === "global" ? m.community_scope_global()
    : link.moderation === "national" ? m.community_scope_national()
    : null;
</script>

<div class="flex flex-wrap gap-2">
  {#each links as link}
    <a
      href={link.url}
      target="_blank"
      rel="noopener noreferrer"
      class="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg text-sm font-medium transition-opacity hover:opacity-80 min-h-[48px] {COLORS[link.type] || COLORS.other}"
    >
      {#if pinTitle(link)}
        <Pin class="w-3 h-3 shrink-0" aria-label={pinTitle(link)} />
      {/if}
      <CommunityLinkIcon type={link.type} />
      <span>{labelOf(link)}</span>
      <ExternalLink class="w-3.5 h-3.5 opacity-60" />
    </a>
  {/each}
</div>
