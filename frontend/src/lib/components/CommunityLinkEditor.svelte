<script lang="ts">
  import { onMount } from "svelte";
  import { dialogPanel } from "#lib/actions/dialog.ts";
  import { apiRequest } from "#lib/api.ts";
  import Button from "#lib/components/Button.svelte";
  import { LABELS } from "#lib/components/CommunityLinkPills.svelte";
  import UserPicker from "#lib/components/UserPicker.svelte";
  import { LANGUAGES, LANGUAGE_NAMES } from "#lib/data/languages.ts";
  import { getUserListItems, type UserListItem } from "#lib/db.ts";
  import {
    canAddLinkForMember, canModerateLink, canPromoteLinkGlobal, canPromoteLinkNational,
    detectCommunityLink, getCommunityLinkReference, linkPlacement,
  } from "#lib/engine.ts";
  import { getAuthState } from "#lib/stores/auth.svelte.ts";
  import { getSortedCountries, getCountryFlag } from "#lib/geonames.ts";
  import type { CommunityLink, CommunityLinkType, LinkPlacement } from "#lib/types.ts";
  import { Loader2, Trash2, X } from "@lucide/svelte";
  import * as m from '#lib/paraglide/messages.js';

  type Owner = Pick<UserListItem, "uid" | "name" | "country">;

  interface Props {
    link: CommunityLink | null;
    owner: Owner | null;
    canEditUrl?: boolean;
    takenUrls?: string[];
    defaultLanguage: string;
    onclose: () => void;
    onsave: (link: CommunityLink, state: string | null, newOwner: Owner | null, previousUrl: string | null) => Promise<boolean>;
    ondelete?: (url: string) => void;
  }
  let { link, owner, canEditUrl = true, takenUrls = [], defaultLanguage, onclose, onsave, ondelete }: Props = $props();

  const MAX_LANGUAGES = 5;
  const PLACES: LinkPlacement[] = ["channel", "content", "profile"];
  const PLACE_LABEL: Record<LinkPlacement, () => string> = {
    channel: m.community_link_place_channel,
    content: m.community_link_place_content,
    profile: m.community_link_place_profile,
  };
  const PLACE_HINT: Record<LinkPlacement, () => string> = {
    channel: m.community_link_place_channel_hint,
    content: m.community_link_place_content_hint,
    profile: m.community_link_place_profile_hint,
  };
  const sortedCountries = getSortedCountries();
  const reference = getCommunityLinkReference();

  // Snapshot at open: an SSE frame must not rewrite the form mid-edit.
  /* svelte-ignore state_referenced_locally */
  const original = link;
  /* svelte-ignore state_referenced_locally */
  const currentOwner = owner;
  let type = $state<CommunityLinkType>(original?.type ?? "website");
  let url = $state(original?.url ?? "");
  let committedUrl = $state(original?.url ?? "");
  let label = $state(original?.label ?? "");
  let note = $state(original?.note ?? "");
  // svelte-ignore state_referenced_locally
  let languages = $state<string[]>([...(original?.languages ?? (original ? [] : [defaultLanguage]))]);
  // svelte-ignore state_referenced_locally
  let country = $state(original?.country ?? currentOwner?.country ?? getAuthState().user?.country ?? "");
  let placement = $state<LinkPlacement | null>(original ? linkPlacement(original) : null);
  let choosing = $state(false);
  let newOwner = $state<Owner | null>(null);
  let suggestion = $state("");
  let fetching = $state(false);
  // svelte-ignore state_referenced_locally
  let touched = $state(!!original);
  const autosave = !!original;
  let savedUrl = $state(original?.url ?? null);
  let saving = $state(false);
  let timer: ReturnType<typeof setTimeout> | undefined;
  let chain = Promise.resolve(true);
  let holders = $state(new Map<string, Owner>());

  const auth = $derived(getAuthState());
  const ownerCountry = $derived(newOwner?.country ?? currentOwner?.country ?? auth.user?.country ?? null);
  const ownerUid = $derived(newOwner?.uid ?? currentOwner?.uid ?? auth.user?.uid);
  const currentModeration = original?.moderation ?? "none";
  let moderation = $state<string>(currentModeration);
  let savedModeration = currentModeration;
  const isContent = $derived(placement === "content");
  const isChannel = $derived(placement === "channel");
  // svelte-ignore state_referenced_locally
  const pinnedIn = currentModeration === "national" ? original?.country ?? currentOwner?.country ?? null : null;
  const scope = $derived(isChannel ? country || null : pinnedIn ?? ownerCountry);
  const canHide = $derived(canModerateLink(auth.user, scope).allowed);
  const pinOnly = $derived(isContent && !canEditUrl && !canHide);
  const canPinNational = $derived(
    isContent && !pinnedIn
      ? (currentModeration === "none" || canHide) && canPromoteLinkNational(auth.user, auth.user?.country ?? null).allowed
      : canPromoteLinkNational(auth.user, scope).allowed
  );
  const canPinGlobal = $derived(canPromoteLinkGlobal(auth.user).allowed);
  const moderationChoices = $derived([
    ...(canHide || pinOnly ? [{ value: "none", label: m.community_pin_none() }] : []),
    ...(canPinNational && placement !== "profile" ? [{ value: "national", label: m.community_moderate_promote_national() }] : []),
    ...(canPinGlobal && placement !== "profile" ? [{ value: "global", label: m.community_moderate_promote_global() }] : []),
    ...(canHide ? [{ value: "hidden", label: m.community_moderate_hide() }] : []),
  ]);
  const ownerMode = $derived(
    original
      ? currentOwner && currentOwner.uid !== auth.user?.uid && canModerateLink(auth.user, scope).allowed ? "move" : null
      : canAddLinkForMember(auth.user, auth.user?.country ?? null).allowed ? "file" : null
  );
  const ownerRefused = $derived(
    !original && !!newOwner && newOwner.uid !== auth.user?.uid && !canAddLinkForMember(auth.user, newOwner.country).allowed
  );

  const linkKey = $derived(url.trim().startsWith("http") ? detectCommunityLink(url.trim()).key : "");
  const takenKeys = $derived(new Set(takenUrls.filter(t => t !== savedUrl).map((taken) => detectCommunityLink(taken).key)));
  const urlTaken = $derived(!!linkKey && takenKeys.has(linkKey));
  const claimedBy = $derived.by(() => {
    const holder = linkKey ? holders.get(linkKey) : undefined;
    return holder && holder.uid !== ownerUid && holder.uid !== currentOwner?.uid ? holder : null;
  });
  const nameMissing = $derived(!label.trim() || (label.trim() !== original?.label && reference.bareNames.has(label.trim().toLowerCase())));
  const needsLanguage = $derived(isContent && languages.length === 0);
  const dropsPin = $derived(!!original?.moderation && original.moderation !== "hidden" && url.trim() !== savedUrl);
  const showChoice = $derived(choosing || placement === null);

  const draft = $derived<CommunityLink>({
    type,
    url: (autosave ? committedUrl : url).trim(),
    label: label.trim(),
    note: note.trim(),
    languages: placement === "profile" ? [] : languages,
    country: isChannel ? country || null : null,
    placement,
  });
  const valid = $derived(
    draft.url.startsWith("http") && !urlTaken && !claimedBy && !nameMissing && !!placement &&
    !needsLanguage && !(isChannel && !country) && !ownerRefused
  );
  const signature = $derived(JSON.stringify([draft, moderation]));
  // svelte-ignore state_referenced_locally
  let savedSignature = $state(signature);
  // svelte-ignore state_referenced_locally
  const initialSignature = savedSignature;

  $effect(() => {
    if (!autosave || !valid || signature === savedSignature) return;
    timer = setTimeout(flush, 800);
    return () => clearTimeout(timer);
  });

  function flush(): Promise<boolean> {
    clearTimeout(timer);
    chain = chain.then(async () => {
      if (!valid || signature === savedSignature) return true;
      const sent = { signature, link: draft, moderation };
      saving = true;
      const ok = await onsave(sent.link, sent.moderation === savedModeration ? null : sent.moderation, null, savedUrl);
      saving = false;
      if (ok) {
        savedSignature = sent.signature;
        savedUrl = sent.link.url;
        savedModeration = sent.moderation;
      }
      return ok;
    });
    return chain;
  }

  async function close() {
    if (autosave) {
      committedUrl = url.trim();
      await flush();
    }
    onclose();
  }

  async function moveTo(user: Owner) {
    if (!(await flush())) return;
    if (await onsave(draft, null, user, savedUrl)) onclose();
  }

  onMount(async () => {
    const map = new Map<string, Owner>();
    for (const user of await getUserListItems()) {
      for (const held of user.community_links ?? []) map.set(detectCommunityLink(held.url).key, user);
    }
    holders = map;
  });

  function onUrlChange() {
    const trimmed = url.trim();
    committedUrl = trimmed;
    if (!trimmed.startsWith("http")) return;
    const detected = detectCommunityLink(trimmed);
    if (detected.type) type = detected.type;
    placement = detected.placement ?? (reference.ask[type] ? null : reference.placement[type]);
    if (placement === "content" && !reference.media[type]) placement = null;
    choosing = false;
    suggestLabel(trimmed);
  }

  function pickType(value: CommunityLinkType) {
    type = value;
    if (placement === "content" && !reference.media[value]) placement = null;
  }

  async function suggestLabel(trimmed: string) {
    fetching = true;
    try {
      const result = await apiRequest<{ title: string | null }>(
        `/auth/me/link-title?url=${encodeURIComponent(trimmed)}`,
        {},
        { suppressErrorToast: true }
      );
      if (!result.title) return;
      if (label.trim()) suggestion = result.title;
      else label = result.title;
    } catch {
      suggestion = "";
    } finally {
      fetching = false;
    }
  }

  async function add() {
    touched = true;
    if (!valid) return;
    const filed = newOwner && newOwner.uid !== auth.user?.uid ? newOwner : null;
    if (await onsave(draft, moderation === currentModeration ? null : moderation, filed, null)) onclose();
  }

  const inputClass = "w-full px-3 py-2 border border-line-strong rounded bg-surface-card text-ink-bright focus:ring-2 focus:ring-accent focus:border-transparent";
</script>

<!-- svelte-ignore a11y_no_noninteractive_element_interactions -->
<div
  class="fixed inset-0 z-50 bg-black/50 backdrop-blur-sm sm:flex sm:items-center sm:justify-center sm:p-4"
  role="presentation"
  onclick={close}
>
  <!-- svelte-ignore a11y_no_noninteractive_element_interactions -->
  <div
    use:dialogPanel={close}
    role="dialog"
    aria-modal="true"
    aria-labelledby="link-editor-title"
    tabindex="-1"
    class="bg-surface-card w-full h-full overflow-y-auto pt-safe-t pb-safe-b sm:pt-0 sm:h-auto sm:max-h-[85dvh] sm:max-w-lg sm:rounded-lg sm:border sm:border-line sm:shadow-xl"
    onclick={(e) => e.stopPropagation()}
    onkeydown={(e) => e.stopPropagation()}
  >
    <div class="p-6 border-b border-line flex items-center justify-between gap-4">
      <h2 id="link-editor-title" class="text-xl font-medium text-ink-strong">
        {original ? m.community_edit_link() : m.community_add_link()}
      </h2>
      <button onclick={close} aria-label={m.common_close()} class="grid place-items-center w-11 h-11 text-ink-faint hover:text-link transition-colors">
        <X class="w-5 h-5" />
      </button>
    </div>

    <div class="p-6 space-y-4">
      <fieldset disabled={pinOnly} class="min-w-0 space-y-4 disabled:opacity-50">
        <div>
          <label for="link-url" class="block text-sm font-medium text-ink-muted mb-1">{m.community_link_url()}</label>
          <div class="relative">
            <input id="link-url" type="url" bind:value={url} onchange={onUrlChange} disabled={!canEditUrl}
              placeholder="https://..." class="{inputClass} disabled:opacity-50" />
            {#if fetching}
              <Loader2 class="absolute right-3 top-1/2 -translate-y-1/2 w-4 h-4 text-ink-faint animate-spin motion-reduce:animate-none" />
            {/if}
          </div>
          {#if touched && !url.trim().startsWith("http")}
            <p class="mt-1 text-xs text-link">{m.community_link_url_invalid()}</p>
          {:else if urlTaken}
            <p class="mt-1 text-xs text-link">{m.community_link_url_taken()}</p>
          {:else if claimedBy}
            <p class="mt-2 p-3 rounded border text-sm banner-warn">{m.community_link_claimed({ name: claimedBy.name })}</p>
          {/if}
        </div>

        <div>
          <label for="link-label" class="block text-sm font-medium text-ink-muted mb-1">{m.community_link_label()}</label>
          <input id="link-label" type="text" bind:value={label} class={inputClass} />
          {#if suggestion && suggestion !== label}
            <button type="button" onclick={() => { label = suggestion; suggestion = ""; }}
              class="mt-1 min-h-11 text-left text-xs text-link hover:text-link-soft transition-colors">
              {m.community_link_use_title()} “{suggestion}”
            </button>
          {/if}
          {#if touched && nameMissing}
            <p class="mt-1 text-xs text-link">{m.community_link_name_required()}</p>
          {/if}
        </div>

        <div>
          <label for="link-note" class="block text-sm font-medium text-ink-muted mb-1">{m.community_link_note()}</label>
          <input id="link-note" type="text" bind:value={note} maxlength="80" class={inputClass} />
          <p class="mt-1 text-xs text-ink-faint">{m.community_link_note_hint()}</p>
        </div>

        {#if showChoice}
          <div class="space-y-3">
            <span class="block text-sm font-medium text-ink-muted">{m.community_link_what()}</span>
            <div class="grid grid-cols-1 sm:grid-cols-3 gap-2">
              {#each PLACES as place}
                <button type="button" onclick={() => { placement = place; choosing = false; }}
                  disabled={place === "content" && !reference.media[type]}
                  aria-pressed={placement === place}
                  class="min-h-11 px-3 py-2 rounded-lg border text-left transition-colors disabled:opacity-40 {placement === place ? 'border-accent-strong border-2 text-ink-strong' : 'border-line-strong text-ink hover:bg-surface-hover'}">
                  <span class="block text-sm font-medium">{PLACE_LABEL[place]()}</span>
                  <span class="block text-xs text-ink-muted">{PLACE_HINT[place]()}</span>
                </button>
              {/each}
            </div>
            <div>
              <label for="link-type" class="block text-xs text-ink-muted mb-1">{m.community_link_type()}</label>
              <select id="link-type" value={type} onchange={(e) => pickType(e.currentTarget.value as CommunityLinkType)} class={inputClass}>
                {#each reference.types as value}
                  <option {value}>{LABELS[value]}</option>
                {/each}
              </select>
            </div>
            {#if touched && !placement}
              <p class="text-xs text-link">{m.community_link_what()}</p>
            {/if}
          </div>
        {:else if placement}
          <div class="flex items-center justify-between gap-3 text-sm">
            <span class="text-ink">
              <span class="font-medium text-ink-strong">{LABELS[type]} · {PLACE_LABEL[placement]()}</span>
              <span class="block text-xs text-ink-muted">{PLACE_HINT[placement]()}</span>
            </span>
            <button type="button" onclick={() => { choosing = true; }}
              class="min-h-11 px-3 text-link hover:text-link-soft transition-colors">{m.community_link_place_change()}</button>
          </div>
        {/if}

        {#if isChannel}
          <div>
            <label for="link-country" class="block text-sm font-medium text-ink-muted mb-1">{m.common_country()}</label>
            <select id="link-country" bind:value={country} class={inputClass}>
              <option value="" disabled>{m.user_country_placeholder()}</option>
              {#each sortedCountries as option}
                <option value={option.iso_code}>{option.name} {getCountryFlag(option.iso_code)}</option>
              {/each}
            </select>
            {#if touched && !country}
              <p class="mt-1 text-xs text-link">{m.community_link_country_required()}</p>
            {/if}
            <p class="mt-1 text-xs text-ink-faint">{m.community_link_country_hint()}</p>
          </div>
        {:else if isContent}
          <div>
            <span class="block text-sm font-medium text-ink-muted mb-1">{m.community_link_languages()}</span>
            <div class="flex flex-wrap items-center gap-1.5">
              {#each languages as code (code)}
                <span class="inline-flex items-center gap-1 pl-2 pr-1 py-1 rounded-full bg-surface-hover text-ink-bright text-xs">
                  {LANGUAGE_NAMES[code] ?? code}
                  <button type="button" aria-label={m.profile_remove_language({ lang: LANGUAGE_NAMES[code] ?? code })}
                    onclick={() => { languages = languages.filter(c => c !== code); }}
                    class="grid place-items-center w-6 h-6 -m-1 rounded-full text-ink-faint hover:text-link cursor-pointer">
                    <X class="w-3.5 h-3.5" />
                  </button>
                </span>
              {/each}
              {#if languages.length < MAX_LANGUAGES}
                <select value="" aria-label={m.profile_add_language()}
                  onchange={(e) => {
                    const c = e.currentTarget.value; e.currentTarget.value = "";
                    if (c && !languages.includes(c)) languages = [...languages, c];
                  }}
                  class="px-2 py-1.5 border border-line-strong rounded bg-surface-card text-ink-muted text-xs">
                  <option value="" disabled selected>+ {m.profile_add_language()}</option>
                  {#each LANGUAGES.filter(l => !languages.includes(l.value)) as language}
                    <option value={language.value}>{language.label}</option>
                  {/each}
                </select>
              {/if}
            </div>
            {#if touched && needsLanguage}
              <p class="mt-1 text-xs text-link">{m.community_link_language_required()}</p>
            {/if}
          </div>
        {/if}
      </fieldset>

      {#if ownerMode}
        <div>
          <label for="link-owner" class="block text-sm font-medium text-ink-muted mb-1">{m.community_link_owner()}</label>
          <div class="flex items-center justify-between gap-2 mb-2 text-sm text-ink-bright">
            <span>{newOwner?.name ?? currentOwner?.name ?? auth.user?.name}</span>
            {#if newOwner}
              <button type="button" onclick={() => { newOwner = null; }} aria-label={m.common_close()}
                class="grid place-items-center w-11 h-11 text-ink-faint hover:text-link"><X class="w-4 h-4" /></button>
            {/if}
          </div>
          <UserPicker inputId="link-owner" onselect={(user) => { if (ownerMode === "move") moveTo(user); else newOwner = user; }}
            excludeUids={[currentOwner?.uid ?? auth.user?.uid ?? ""]} />
          {#if ownerMode === "move"}
            <p class="mt-1 text-xs text-ink-faint">{m.community_link_owner_hint()}</p>
          {/if}
          {#if ownerRefused}
            <p class="mt-1 text-xs text-link">{m.community_link_owner_out_of_scope()}</p>
          {/if}
        </div>
      {/if}

      {#if moderationChoices.length > 1}
        <div>
          <span class="block text-sm font-medium text-ink-muted mb-1">{m.community_card_pinned()}</span>
          <div class="flex flex-wrap gap-2">
            {#each moderationChoices as choice}
              <button type="button" onclick={() => { moderation = choice.value; if (autosave) flush(); }}
                aria-pressed={moderation === choice.value}
                class="px-3 min-h-11 rounded-full text-sm font-medium transition-colors {moderation === choice.value ? 'bg-accent-strong text-white' : 'bg-surface-hover text-ink hover:bg-surface-active'}"
              >{choice.label}</button>
            {/each}
          </div>
        </div>
      {/if}

      {#if dropsPin}
        <div class="p-3 rounded border text-sm banner-warn">{m.community_link_pin_drop_warning()}</div>
      {/if}
    </div>

    <div class="p-6 border-t border-line flex items-center justify-between gap-3">
      {#if ondelete && savedUrl}
        <Button variant="danger" size="lg" onclick={() => { clearTimeout(timer); ondelete(savedUrl!); }}>
          <Trash2 class="w-4 h-4" />
          {m.common_delete()}
        </Button>
      {:else}
        <span></span>
      {/if}
      {#if autosave}
        <span class="text-sm text-ink-muted" aria-live="polite">
          {saving ? m.common_saving() : signature === savedSignature && savedSignature !== initialSignature ? m.common_saved() : ""}
        </span>
      {:else}
        <Button variant="primary" size="lg" onclick={add}>{m.common_add()}</Button>
      {/if}
    </div>
  </div>
</div>
