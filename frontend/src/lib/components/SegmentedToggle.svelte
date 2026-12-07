<script lang="ts" generics="T extends string">
  let { options, active = $bindable(), label, block = false, onchange }: {
    options: { id: T; label: string; disabled?: boolean }[];
    active: T;
    label?: string;
    block?: boolean;
    onchange?: (id: T) => void;
  } = $props();
</script>

<div role="group" aria-label={label} class="flex flex-wrap gap-1 bg-surface-card rounded-lg border border-line p-1 {block ? 'w-full' : 'w-fit max-w-full'}">
  {#each options as option (option.id)}
    {@const isActive = active === option.id}
    <button
      type="button"
      onclick={() => { active = option.id; onchange?.(option.id); }}
      disabled={option.disabled}
      aria-pressed={isActive}
      class="min-h-11 px-4 text-sm font-medium rounded-md whitespace-nowrap transition-colors disabled:opacity-40 {block ? 'flex-1' : ''} {isActive ? 'bg-accent-strong text-white' : 'text-ink-muted hover:text-ink-bright'}"
    >{option.label}</button>
  {/each}
</div>
