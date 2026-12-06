<script lang="ts">
    import { searchCities } from "#lib/geonames.ts";
    import type { City } from "#lib/types.ts";
    import { Loader2 } from "@lucide/svelte";
    import * as m from '#lib/paraglide/messages.js';

    let {
        id = undefined,
        value = $bindable(""),
        geonameId = $bindable<number | null>(null),
        countryCode,
        disabled = false,
        required = false,
        class: className = "",
        onchange,
    }: {
        id?: string;
        value?: string;
        geonameId?: number | null;
        countryCode: string;
        disabled?: boolean;
        required?: boolean;
        class?: string;
        onchange?: () => void;
    } = $props();

    let inputValue = $state(value);
    let suggestions = $state<City[]>([]);
    let showSuggestions = $state(false);
    let selectedIndex = $state(-1);
    let searching = $state(false);
    let noMatch = $state(false);
    let searchTimeout: ReturnType<typeof setTimeout> | null = null;

    $effect(() => {
        inputValue = value;
    });

    async function handleInput() {
        const query = inputValue.trim();

        if (!query || query.length < 2) {
            suggestions = [];
            showSuggestions = false;
            noMatch = false;
            return;
        }

        if (searchTimeout) {
            clearTimeout(searchTimeout);
        }

        searching = true;
        searchTimeout = setTimeout(async () => {
            try {
                const results = await searchCities(query, countryCode, 10);
                suggestions = results;
                showSuggestions = results.length > 0;
                noMatch = results.length === 0;
                selectedIndex = -1;
            } catch (error) {
                console.error("Failed to search cities:", error);
                suggestions = [];
                showSuggestions = false;
            } finally {
                searching = false;
            }
        }, 300);
    }

    function selectCity(city: City) {
        value = city.name;
        geonameId = city.geoname_id;
        inputValue = city.name;
        showSuggestions = false;
        suggestions = [];
        selectedIndex = -1;
        onchange?.();
    }

    function handleKeydown(e: KeyboardEvent) {
        if (!showSuggestions || suggestions.length === 0) return;

        if (e.key === "ArrowDown") {
            e.preventDefault();
            selectedIndex = Math.min(selectedIndex + 1, suggestions.length - 1);
        } else if (e.key === "ArrowUp") {
            e.preventDefault();
            selectedIndex = Math.max(selectedIndex - 1, -1);
        } else if (e.key === "Enter" && selectedIndex >= 0) {
            e.preventDefault();
            const selectedCity = suggestions[selectedIndex];
            if (selectedCity) {
                selectCity(selectedCity);
            }
        } else if (e.key === "Escape") {
            showSuggestions = false;
            selectedIndex = -1;
        }
    }

    function handleBlur() {
        // Delay to allow click on suggestion
        setTimeout(() => {
            if (searchTimeout) clearTimeout(searchTimeout);
            searching = false;
            showSuggestions = false;
            selectedIndex = -1;
            noMatch = false;
            if (!inputValue.trim() && value && !required) {
                value = "";
                geonameId = null;
                onchange?.();
            } else {
                inputValue = value;
            }
        }, 200);
    }
</script>

<div class="relative {className}">
    <input
        {id}
        type="text"
        bind:value={inputValue}
        oninput={handleInput}
        onkeydown={handleKeydown}
        onblur={handleBlur}
        onfocus={() => inputValue && inputValue.length >= 2 && handleInput()}
        {disabled}
        {required}
        autocomplete="off"
        autocorrect="off"
        autocapitalize="off"
        spellcheck="false"
        placeholder={disabled
            ? m.city_select_country_first()
            : m.city_search_placeholder()}
        class="w-full px-3 py-2 border border-line-strong rounded bg-surface-card text-ink-bright placeholder:text-ink-faint focus:ring-2 focus:ring-accent focus:border-transparent disabled:bg-surface-muted disabled:text-ink-faint"
    />

    {#if searching}
        <div class="absolute right-3 top-1/2 -translate-y-1/2">
            <Loader2 class="animate-spin h-4 w-4 text-ink-faint" />
        </div>
    {/if}

    {#if showSuggestions && suggestions.length > 0}
        <div
            class="absolute z-10 w-full mt-1 bg-surface-card border border-line-strong rounded shadow-lg max-h-60 overflow-auto"
        >
            {#each suggestions as city, i}
                <button
                    type="button"
                    onclick={() => selectCity(city)}
                    class="w-full text-left px-3 py-2 hover:bg-surface-hover {i ===
                    selectedIndex
                        ? 'bg-surface-hover'
                        : ''}"
                >
                    <div class="font-medium text-ink-bright">
                        {city.name}
                    </div>
                    <div class="text-xs text-ink-faint">
                        {m.city_population({ population: city.population.toLocaleString() })}
                    </div>
                </button>
            {/each}
        </div>
    {:else if noMatch}
        <div
            class="absolute z-10 w-full mt-1 px-3 py-2 text-sm text-ink-muted bg-surface-card border border-line-strong rounded shadow-lg"
        >
            {m.city_no_match()}
        </div>
    {/if}
</div>
