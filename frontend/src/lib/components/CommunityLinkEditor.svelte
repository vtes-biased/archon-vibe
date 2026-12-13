<script lang="ts">
  import { onMount } from "svelte";
  import { dialogPanel } from "#lib/actions/dialog.ts";
  import { apiRequest } from "#lib/api.ts";
  import Button from "#lib/components/Button.svelte";
  import SegmentedToggle from "#lib/components/SegmentedToggle.svelte";
  import { LABELS } from "#lib/components/CommunityLinkPills.svelte";
  import UserPicker from "#lib/components/UserPicker.svelte";
  import { LANGUAGES, LANGUAGE_NAMES } from "#lib/data/languages.ts";
  import { getUserListItems, type UserListItem } from "#lib/db.ts";
  import {
    canAddLinkForMember, canModerateLink, canPromoteLinkGlobal, canPromoteLinkNational,
    detectCommunityLink, getCommunityLinkReference, linkPlacement,
  } from "#lib/engine.ts";
  import { getAuthState } from "#lib/stores/auth.svelte.ts";
  import { getCountries, getCountryFlag, getSortedCountries } from "#lib/geonames.ts";
  import type { CommunityLink, CommunityLinkType, LinkPlacement } from "#lib/types.ts";
  import { Loader2, Pin, Trash2, X } from "@lucide/svelte";
  import * as m from '#lib/paraglide/messages.js';

  type Owner = Pick<UserListItem, "uid" | "name" | "country">;

  interface Props {
    link: CommunityLink | null;
    owner: Owner | null;
    canEditUrl?: boolean;
    takenUrls?: string[];
    defaultLanguage: string;
    onclose: () => void;
    onsave: (
      link: CommunityLink,
      state: string | null,
      pinnedCountries: string[] | null,
      newOwner: Owner | null,
      previousUrl: string | null,
    ) => Promise<boolean>;
    ondelete?: (url: string) => void;
  }
  let { link, owner, canEditUrl = true, takenUrls = [], defaultLanguage, onclose, onsave, ondelete }: Props = $props();

  const MAX_LANGUAGES = 5;
  const sortedCountries = getSortedCountries();
  const countriesByCode = getCountries();
  const countryName = (code: string) => countriesByCode[code]?.name || code;
  const reference = getCommunityLinkReference();

  // Snapshot at open: an SSE frame must not rewrite the form mid-edit.
  /* svelte-ignore state_referenced_locally */
  const original = link;
  /* svelte-ignore state_referenced_locally */
  const currentOwner = owner;
  /* svelte-ignore state_referenced_locally */
  const initialCountry = currentOwner?.country ?? getAuthState().user?.country ?? null;
  let placement = $state<LinkPlacement>(original ? linkPlacement(original) : "community");
  let type = $state<CommunityLinkType>(original?.type ?? "discord");
  let url = $state(original?.url ?? "");
  let committedUrl = $state(original?.url ?? "");
  let label = $state(original?.label ?? "");
  // svelte-ignore state_referenced_locally
  let languages = $state<string[]>([...(original?.languages ?? (original ? [] : [defaultLanguage]))]);
  // svelte-ignore state_referenced_locally
  let countries = $state<string[]>(
    original ? [...(original.countries ?? [])] : (initialCountry ? [initialCountry] : [])
  );
  // svelte-ignore state_referenced_locally
  let pinnedCountries = $state<string[]>([...(original?.pinned_countries ?? [])]);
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
  const actorCountry = $derived(auth.user?.country ?? null);
  const ownerCountry = $derived(newOwner?.country ?? currentOwner?.country ?? actorCountry);
  const ownerUid = $derived(newOwner?.uid ?? currentOwner?.uid ?? auth.user?.uid);
  const currentModeration = original?.moderation ?? "none";
  let moderation = $state<string>(currentModeration);
  let savedModeration = $state<string>(currentModeration);
  let savedPins = [...(original?.pinned_countries ?? [])].sort();

  const isCommunity = $derived(placement === "community");
  const isContent = $derived(placement === "content");
  const isPersonal = $derived(placement === "personal");

  const availableTypes = $derived(
    isContent ? reference.types.filter(t => reference.media[t] !== null) : reference.types
  );

  const canModerateList = (list: string[]) =>
    list.length > 0 ? list.some(c => canModerateLink(auth.user, c).allowed) : canModerateLink(auth.user, null).allowed;
  const canModerateOriginal = $derived(
    original
      ? (linkPlacement(original) === "community"
        ? canModerateList(original.countries ?? [])
        : canModerateLink(auth.user, currentOwner?.country ?? actorCountry).allowed)
      : true
  );
  const canModerateCurrent = $derived(
    isCommunity ? canModerateList(countries) : canModerateLink(auth.user, ownerCountry).allowed
  );
  const isGlobalModerator = $derived(canModerateLink(auth.user, null).allowed);
  const canPinGlobal = $derived(canPromoteLinkGlobal(auth.user).allowed);
  const pinOnly = $derived(isContent && !canEditUrl && !canModerateOriginal);
  const canRemoveCountry = (code: string) =>
    canEditUrl || isGlobalModerator || (canModerateLink(auth.user, code).allowed && countries.length > 1);
  const addableCountries = $derived(
    canEditUrl || isGlobalModerator
      ? sortedCountries.filter(o => !countries.includes(o.iso_code))
      : actorCountry && !countries.includes(actorCountry)
        ? sortedCountries.filter(o => o.iso_code === actorCountry)
        : []
  );

  const canPinOwnCountry = $derived(
    !isPersonal
    && !!actorCountry
    && canPromoteLinkNational(auth.user, actorCountry).allowed
    && (isContent || countries.includes(actorCountry))
  );
  const canPinAny = $derived(
    !isPersonal && (isGlobalModerator ? (isContent || countries.length > 0) : canPinOwnCountry)
  );
  const ownCountryPinned = $derived(!!actorCountry && pinnedCountries.includes(actorCountry));
  const otherPinned = $derived(pinnedCountries.filter(c => c !== actorCountry));

  const statusChoices = $derived(
    savedModeration === "global" && !canPinGlobal
      ? []
      : [
          ...(canModerateCurrent || (canPinGlobal && !isPersonal)
            ? [{ id: "none", label: m.community_status_normal() }]
            : []),
          ...(canPinGlobal && !isPersonal
            ? [{ id: "global", label: m.community_moderate_promote_global() }]
            : []),
          ...(canModerateCurrent
            ? [{ id: "hidden", label: m.community_moderate_hide() }]
            : []),
        ]
  );

  const ownerMode = $derived(
    original
      ? currentOwner && currentOwner.uid !== auth.user?.uid && canModerateOriginal ? "move" : null
      : canAddLinkForMember(auth.user, actorCountry).allowed ? "file" : null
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
  const dropsPin = $derived(
    (original?.moderation === "global" || (original?.pinned_countries?.length ?? 0) > 0) && url.trim() !== savedUrl
  );

  const sortedCountriesDraft = $derived(isCommunity ? [...countries].sort() : []);
  const sortedPinsDraft = $derived(
    moderation !== "none" || isPersonal
      ? []
      : isCommunity
        ? [...pinnedCountries].filter(c => countries.includes(c)).sort()
        : [...pinnedCountries].sort()
  );

  const draft = $derived<CommunityLink>({
    type,
    url: (autosave ? committedUrl : url).trim(),
    label: label.trim(),
    languages: isContent ? languages : [],
    countries: sortedCountriesDraft,
    placement,
  });
  const valid = $derived(
    draft.url.startsWith("http") && !urlTaken && !claimedBy && !nameMissing && !needsLanguage && !ownerRefused
  );
  const signature = $derived(JSON.stringify([draft, moderation, sortedPinsDraft]));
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
      const sent = { signature, link: draft, moderation, pins: sortedPinsDraft };
      saving = true;
      const stateArg =
        sent.moderation === savedModeration || (savedModeration === "global" && !canPinGlobal)
          ? null
          : sent.moderation;
      const pinsArg = JSON.stringify(sent.pins) === JSON.stringify(savedPins) ? null : sent.pins;
      const ok = await onsave(sent.link, stateArg, pinsArg, null, savedUrl);
      saving = false;
      if (ok) {
        savedSignature = sent.signature;
        savedUrl = sent.link.url;
        savedModeration = sent.moderation;
        savedPins = [...sent.pins];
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
    if (await onsave(draft, null, null, user, savedUrl)) onclose();
  }

  onMount(async () => {
    const map = new Map<string, Owner>();
    for (const user of await getUserListItems()) {
      for (const held of user.community_links ?? []) map.set(detectCommunityLink(held.url).key, user);
    }
    holders = map;
  });

  function onPlacementChange(next: LinkPlacement) {
    placement = next;
    if (next === "content" && !reference.media[type]) {
      type = reference.types.find(t => reference.media[t] !== null) ?? "website";
    }
    if (next === "personal") {
      pinnedCountries = [];
      if (moderation === "global") moderation = "none";
    } else if (next === "community") {
      if (!canEditUrl && !isGlobalModerator && countries.length === 0 && actorCountry) {
        countries = [actorCountry];
      }
      pinnedCountries = pinnedCountries.filter(c => countries.includes(c));
    }
  }

  function onUrlChange() {
    const trimmed = url.trim();
    committedUrl = trimmed;
    if (!trimmed.startsWith("http")) return;
    const detected = detectCommunityLink(trimmed);
    if (detected.type) type = detected.type;
    if (detected.placement) {
      onPlacementChange(detected.placement);
    } else if (placement === "content" && !reference.media[type]) {
      onPlacementChange(reference.placement[type]);
    }
    suggestLabel(trimmed);
  }

  function onStatusChange(next: string) {
    moderation = next;
    if (next !== "none") pinnedCountries = [];
    if (autosave) flush();
  }

  function togglePin(code: string) {
    pinnedCountries = pinnedCountries.includes(code)
      ? pinnedCountries.filter(c => c !== code)
      : [...pinnedCountries, code].sort();
    if (autosave) flush();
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
    const stateArg = moderation === currentModeration ? null : moderation;
    const pinsArg = sortedPinsDraft.length > 0 ? sortedPinsDraft : null;
    if (await onsave(draft, stateArg, pinsArg, filed, null)) onclose();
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
          <span class="block text-sm font-medium text-ink-muted mb-1">{m.community_link_kind()}</span>
          <SegmentedToggle
            options={[
              { id: "community" as LinkPlacement, label: m.community_link_kind_community() },
              { id: "content" as LinkPlacement, label: m.community_link_kind_content() },
              { id: "personal" as LinkPlacement, label: m.community_link_kind_personal() },
            ]}
            active={placement}
            onchange={onPlacementChange}
            label={m.community_link_kind()}
            block
          />
        </div>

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
          <label for="link-type" class="block text-sm font-medium text-ink-muted mb-1">{m.community_link_type()}</label>
          <select id="link-type" bind:value={type} class={inputClass}>
            {#each availableTypes as value (value)}
              <option {value}>{LABELS[value]}</option>
            {/each}
          </select>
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

        {#if isCommunity}
          <div>
            <span class="block text-sm font-medium text-ink-muted mb-1">{m.community_link_countries()}</span>
            <div class="flex flex-wrap items-center gap-1.5">
              {#each countries as code (code)}
                {@const removable = canRemoveCountry(code)}
                <span class="inline-flex items-center gap-1 pl-2 {removable ? 'pr-1' : 'pr-2'} py-1 rounded-full bg-surface-hover text-ink-bright text-xs">
                  <span aria-hidden="true">{getCountryFlag(code)}</span> {countryName(code)}
                  {#if removable}
                    <button type="button" aria-label={m.community_link_remove_country({ country: countryName(code) })}
                      onclick={() => {
                        countries = countries.filter(c => c !== code);
                        pinnedCountries = pinnedCountries.filter(c => c !== code);
                      }}
                      class="grid place-items-center w-6 h-6 -m-1 rounded-full text-ink-faint hover:text-link cursor-pointer">
                      <X class="w-3.5 h-3.5" />
                    </button>
                  {/if}
                </span>
              {/each}
              {#if addableCountries.length > 0}
                <select value="" aria-label={m.community_link_add_country()}
                  onchange={(e) => {
                    const c = e.currentTarget.value; e.currentTarget.value = "";
                    if (c && !countries.includes(c)) countries = [...countries, c].sort();
                  }}
                  class="px-2 py-1.5 border border-line-strong rounded bg-surface-card text-ink-muted text-xs">
                  <option value="" disabled selected>+ {m.community_link_add_country()}</option>
                  {#each addableCountries as option (option.iso_code)}
                    <option value={option.iso_code}>{option.name} {getCountryFlag(option.iso_code)}</option>
                  {/each}
                </select>
              {/if}
            </div>
            <p class="mt-1 text-xs text-ink-faint">{m.community_link_countries_hint()}</p>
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
                  {#each LANGUAGES.filter(l => !languages.includes(l.value)) as language (language.value)}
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

      {#if statusChoices.length > 1}
        <div>
          <span class="block text-sm font-medium text-ink-muted mb-1">{m.community_status_label()}</span>
          <SegmentedToggle
            options={statusChoices}
            active={moderation}
            onchange={onStatusChange}
            label={m.community_status_label()}
          />
        </div>
      {/if}

      {#if moderation === "none" && canPinAny}
        <div>
          <span class="block text-sm font-medium text-ink-muted mb-1">{m.community_pinned_in()}</span>
          {#if isGlobalModerator}
            {#if isCommunity}
              <div class="flex flex-wrap gap-2">
                {#each countries as code (code)}
                  {@const active = pinnedCountries.includes(code)}
                  <button type="button" onclick={() => togglePin(code)} aria-pressed={active}
                    class="inline-flex items-center gap-1.5 px-3 min-h-11 rounded-full text-sm font-medium transition-colors {active ? 'bg-accent-strong text-white' : 'bg-surface-hover text-ink hover:bg-surface-active'}">
                    <Pin class="w-3.5 h-3.5" aria-hidden="true" />
                    <span aria-hidden="true">{getCountryFlag(code)}</span> {countryName(code)}
                  </button>
                {/each}
              </div>
            {:else}
              <div class="flex flex-wrap items-center gap-1.5">
                {#each pinnedCountries as code (code)}
                  <span class="inline-flex items-center gap-1 pl-2 pr-1 py-1 rounded-full bg-surface-hover text-ink-bright text-xs">
                    <span aria-hidden="true">{getCountryFlag(code)}</span> {countryName(code)}
                    <button type="button" aria-label={m.community_link_remove_country({ country: countryName(code) })}
                      onclick={() => togglePin(code)}
                      class="grid place-items-center w-6 h-6 -m-1 rounded-full text-ink-faint hover:text-link cursor-pointer">
                      <X class="w-3.5 h-3.5" />
                    </button>
                  </span>
                {/each}
                <select value="" aria-label={m.community_link_add_country()}
                  onchange={(e) => {
                    const c = e.currentTarget.value; e.currentTarget.value = "";
                    if (c && !pinnedCountries.includes(c)) togglePin(c);
                  }}
                  class="px-2 py-1.5 border border-line-strong rounded bg-surface-card text-ink-muted text-xs">
                  <option value="" disabled selected>+ {m.community_link_add_country()}</option>
                  {#each sortedCountries.filter(o => !pinnedCountries.includes(o.iso_code)) as option (option.iso_code)}
                    <option value={option.iso_code}>{option.name} {getCountryFlag(option.iso_code)}</option>
                  {/each}
                </select>
              </div>
            {/if}
          {:else if actorCountry}
            <SegmentedToggle
              options={[
                { id: "off", label: m.community_pin_none() },
                { id: "on", label: m.community_pin_in({ country: countryName(actorCountry) }) },
              ]}
              active={ownCountryPinned ? "on" : "off"}
              onchange={(v) => {
                if ((v === "on") !== ownCountryPinned) togglePin(actorCountry);
              }}
              label={m.community_pinned_in()}
            />
            {#if otherPinned.length > 0}
              <p class="mt-1 text-xs text-ink-faint">
                {m.community_pinned_also({ countries: otherPinned.map(c => `${getCountryFlag(c)} ${countryName(c)}`).join(", ") })}
              </p>
            {/if}
          {/if}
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
