<script lang="ts">
  import type { User } from "#lib/types.ts";
  import { deobfuscateContact } from "#lib/contact.ts";
  import { linkPlacement } from "#lib/engine.ts";
  import ContactChannels from "#lib/components/ContactChannels.svelte";
  import CommunityLinkPills from "#lib/components/CommunityLinkPills.svelte";
  import * as m from '#lib/paraglide/messages.js';

  let { user }: { user: User } = $props();

  const email = $derived(deobfuscateContact(user.contact_email));
  const phone = $derived(deobfuscateContact(user.contact_phone));
  const personalLinks = $derived((user.community_links ?? []).filter((l) => linkPlacement(l) === "personal"));
  const communityLinks = $derived((user.community_links ?? []).filter((l) => linkPlacement(l) !== "personal"));
</script>

<section>
  <h2 class="text-lg font-semibold text-ink-bright mb-3">{m.profile_contact()}</h2>
  <div class="bg-surface-card border border-line rounded-lg p-4 flex flex-col items-start gap-1 text-sm">
    <ContactChannels contact={user} />
    {#if !email && !user.discord_id && !phone}
      <p class="text-ink-faint">{m.user_detail_no_contact()}</p>
    {/if}
  </div>
</section>

{#if personalLinks.length}
  <section class="mt-6">
    <h2 class="text-lg font-semibold text-ink-bright mb-3">{m.profile_social()}</h2>
    <div class="bg-surface-card border border-line rounded-lg p-4">
      <CommunityLinkPills links={personalLinks} ownerName={user.name} />
    </div>
  </section>
{/if}

{#if communityLinks.length}
  <section class="mt-6">
    <h2 class="text-lg font-semibold text-ink-bright mb-3">{m.profile_community_links()}</h2>
    <div class="bg-surface-card border border-line rounded-lg p-4">
      <CommunityLinkPills links={communityLinks} ownerName={user.name} />
    </div>
  </section>
{/if}
