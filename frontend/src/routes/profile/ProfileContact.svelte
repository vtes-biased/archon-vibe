<script lang="ts">
  import { EyeOff, Plus, Pencil, Unlink } from "@lucide/svelte";
  import CommunityLinkEditor from "#lib/components/CommunityLinkEditor.svelte";
  import CommunityLinkPills from "#lib/components/CommunityLinkPills.svelte";
  import InlineNotice from "#lib/components/InlineNotice.svelte";
  import { apiRequest } from "#lib/api.ts";
  import { updateProfile } from "#lib/stores/auth.svelte.ts";
  import { showToast } from "#lib/stores/toast.svelte.ts";
  import { isOfficial as engineIsOfficial, contactFloor, breaksContactFloor, linkPlacement } from "#lib/engine.ts";
  import { COUNTRY_LANGUAGE } from "#lib/data/country-language.ts";
  import { getLocale } from "#lib/paraglide/runtime.js";
  import type { CommunityLink } from "#lib/types.ts";
  import * as m from '#lib/paraglide/messages.js';

  let { user }: { user: any } = $props();

  // Identity, not authority: it only decides which contact-visibility note to show.
  const isOfficial = $derived(engineIsOfficial(user ?? null));

  // svelte-ignore state_referenced_locally
  const initial = { ...user };
  let editContactEmail = $state(initial.contact_email || "");
  let editContactPhone = $state(initial.contact_phone || "");
  let editPhoneIsWhatsapp = $state(initial.phone_is_whatsapp ?? false);

  const floor = $derived(contactFloor(user));

  const editLinks = $derived<CommunityLink[]>(user.community_links ?? []);
  const personalLinks = $derived(editLinks.filter((l) => linkPlacement(l) === "personal"));
  const communityLinks = $derived(editLinks.filter((l) => linkPlacement(l) !== "personal"));
  const since = (iso: string) =>
    new Date(iso).toLocaleString(undefined, { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
  let editing = $state<{ link: CommunityLink | null } | null>(null);

  const defaultLanguage = $derived(COUNTRY_LANGUAGE[user.country] || getLocale());
  const maxLinks = $derived(isOfficial ? 10 : 5);

  let lastSaved: Record<string, unknown> = {
    contact_email: initial.contact_email || "",
    contact_phone: initial.contact_phone || "",
    phone_is_whatsapp: initial.phone_is_whatsapp ?? false,
    community_links: JSON.stringify(initial.community_links || []),
  };

  async function saveField(field: string, value: unknown): Promise<boolean> {
    const cmp = field === "community_links" ? JSON.stringify(value) : value;
    if (lastSaved[field] === cmp) return true;
    const ok = await updateProfile({ [field]: value });
    if (ok) {
      lastSaved[field] = cmp;
    } else {
      showToast({ type: "error", message: m.profile_save_error() });
    }
    return ok;
  }

  function saveContact(field: "contact_email" | "contact_phone", value: string) {
    if (!value && breaksContactFloor(user, { ...user, [field]: null })) {
      showToast({ type: "error", message: m.profile_contact_floor_refused() });
      if (field === "contact_email") editContactEmail = user.contact_email ?? "";
      else editContactPhone = user.contact_phone ?? "";
      return;
    }
    saveField(field, value);
  }

  function saveLink(
    link: CommunityLink,
    state: string | null,
    pinnedCountries: string[] | null,
    previousUrl: string | null,
  ): Promise<boolean> {
    const payload = {
      ...link,
      ...(state !== null ? { state } : {}),
      ...(pinnedCountries !== null ? { pinned_countries: pinnedCountries } : {}),
    };
    return saveField(
      "community_links",
      previousUrl ? editLinks.map(l => (l.url === previousUrl ? payload : l)) : [...editLinks, payload],
    );
  }

  async function fileFor(uid: string, link: CommunityLink & { state?: string }): Promise<boolean> {
    try {
      await apiRequest(`/api/users/${uid}/community-links`, { method: "POST", body: JSON.stringify(link) });
      return true;
    } catch (e: any) {
      showToast({ type: "error", message: e.detail || m.profile_save_error() });
      return false;
    }
  }

  const inputClass = "w-full px-3 py-2 border border-line-strong rounded bg-surface-card text-ink-bright focus:ring-2 focus:ring-accent focus:border-transparent";
</script>

<div class="space-y-4">
  <h3 class="text-sm font-medium text-ink-muted uppercase tracking-wide">{m.profile_contact_info()}</h3>

  {#if isOfficial}
    <div class="p-3 rounded border text-sm banner-info">
      {#if user.roles?.includes("IC")}
        {m.profile_ic_contact_visibility()}
      {:else}
        {m.profile_official_contact_visibility()}
      {/if}
    </div>
  {:else}
    <div class="p-3 rounded border text-sm banner-info">
      {m.profile_member_contact_visibility()}
    </div>
  {/if}

  {#if floor.publishes && floor.channels.length === 0}
    <InlineNotice tone="warn">{m.profile_contact_none()}</InlineNotice>
  {:else if floor.publishes && floor.channels.length === 1 && floor.channels[0] !== "discord_id"}
    <InlineNotice>{m.profile_contact_discord_nudge()}</InlineNotice>
  {/if}

  <div>
    <label for="edit-contact-email" class="block text-sm font-medium text-ink-muted mb-1">{m.profile_contact_email()}</label>
    <input id="edit-contact-email" type="email" bind:value={editContactEmail}
      onblur={() => saveContact("contact_email", editContactEmail)}
      class={inputClass} />
  </div>
  <div>
    <label for="edit-contact-phone" class="block text-sm font-medium text-ink-muted mb-1">{m.profile_phone()}</label>
    <input id="edit-contact-phone" type="tel" bind:value={editContactPhone}
      onblur={() => saveContact("contact_phone", editContactPhone)}
      class={inputClass} />
    <label class="flex items-center gap-2 mt-2 text-sm text-ink-muted cursor-pointer">
      <input type="checkbox" bind:checked={editPhoneIsWhatsapp}
        onchange={() => saveField("phone_is_whatsapp", editPhoneIsWhatsapp)}
        class="rounded border-line-strong bg-surface-card text-accent focus:ring-accent" />
      {m.profile_phone_is_whatsapp()}
    </label>
  </div>
</div>

{#snippet linkRow(link: CommunityLink)}
  <div class="border border-line-strong rounded-lg p-2">
    <div class="flex items-center justify-between gap-2">
      <CommunityLinkPills links={[link]} ownerName={user.name} />
      <button type="button" onclick={() => { editing = { link }; }}
        aria-label={m.community_edit_link()}
        class="grid place-items-center w-11 h-11 shrink-0 text-ink-faint hover:text-link transition-colors">
        <Pencil class="w-4 h-4" />
      </button>
    </div>
    {#if link.moderation === "hidden"}
      <p class="flex items-start gap-1.5 px-1 pb-1 text-xs text-ink-muted">
        <EyeOff class="w-3.5 h-3.5 shrink-0 mt-px" /> {m.community_link_hidden_notice()}
      </p>
    {/if}
    {#if link.unreachable_since}
      <p class="flex items-start gap-1.5 px-1 pb-1 text-xs text-ink-muted">
        <Unlink class="w-3.5 h-3.5 shrink-0 mt-px" /> {linkPlacement(link) === "personal"
          ? m.community_link_unreachable({ date: since(link.unreachable_since) })
          : m.community_link_unreachable_notice({ date: since(link.unreachable_since) })}
      </p>
    {/if}
  </div>
{/snippet}

{#if user.vekn_id}
  {#if personalLinks.length > 0}
    <div class="mt-6 pt-6 border-t border-line">
      <h3 class="text-sm font-medium text-ink-muted uppercase tracking-wide mb-4">{m.profile_social()}</h3>
      <div class="space-y-2">
        {#each personalLinks as link (link.url + link.type)}
          {@render linkRow(link)}
        {/each}
      </div>
    </div>
  {/if}

  {#if communityLinks.length > 0 || personalLinks.length === 0}
    <div class="mt-6 pt-6 border-t border-line">
      <h3 class="text-sm font-medium text-ink-muted uppercase tracking-wide mb-4">{m.profile_community_links()}</h3>

      {#if !isOfficial}
        <div class="p-3 rounded border text-sm banner-info mb-4">
          {m.profile_community_links_member()}
        </div>
      {/if}

      <div class="space-y-2">
        {#each communityLinks as link (link.url + link.type)}
          {@render linkRow(link)}
        {/each}
      </div>
    </div>
  {/if}

  {#if editLinks.length < maxLinks}
    <button type="button" onclick={() => { editing = { link: null }; }}
      class="mt-3 flex items-center gap-1 min-h-11 text-sm text-link hover:text-link-soft transition-colors">
      <Plus class="w-4 h-4" />
      {m.profile_add_link()}
    </button>
  {/if}
{/if}

{#if editing}
  <CommunityLinkEditor
    link={editing.link}
    owner={user}
    takenUrls={editLinks.map(l => l.url)}
    {defaultLanguage}
    onclose={() => { editing = null; }}
    onsave={(link, state, pinnedCountries, newOwner, previousUrl) => newOwner
      ? fileFor(newOwner.uid, {
        ...link,
        ...(state !== null ? { state } : {}),
        ...(pinnedCountries !== null ? { pinned_countries: pinnedCountries } : {}),
      })
      : saveLink(link, state, pinnedCountries, previousUrl)}
    ondelete={(url) => { editing = null; saveField("community_links", editLinks.filter(l => l.url !== url)); }}
  />
{/if}
