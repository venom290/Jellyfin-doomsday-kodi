<script lang="ts">
  // Switches between the franchises someone chose. Hidden when they chose only one.
  import PackEmblem from './PackEmblem.svelte';
  import type { PackSummary } from './types';

  let { packs, current, onpick, onedit }: { packs: PackSummary[]; current: string; onpick: (id: string) => void; onedit: () => void } = $props();
</script>

<nav class="franchises" aria-label="Franchises">
  <div class="list">
    {#each packs as p (p.Id)}
      <button
        type="button"
        class:active={p.Id === current}
        aria-current={p.Id === current ? 'page' : undefined}
        style:--c={p.Theme.Accent}
        onclick={() => onpick(p.Id)}
      >
        <PackEmblem emblem={p.Theme.Emblem} color={p.Id === current ? 'var(--c)' : 'currentColor'} size={18} />
        {p.ShortName}
      </button>
    {/each}
  </div>
  <button type="button" class="edit" onclick={onedit}>{packs.length > 1 ? 'Edit' : 'More franchises'}</button>
</nav>

<style>
  .franchises {
    display: flex;
    align-items: flex-end;
    justify-content: space-between;
    gap: 10px 16px;
    flex-wrap: wrap;
  }
  .list {
    flex: 1 1 0;
    min-width: min(100%, 320px);
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
  }
  .list button {
    flex: none;
    display: inline-flex;
    align-items: center;
    gap: 8px;
    padding: 7px 14px 7px 10px;
    border: 1px solid var(--line-strong);
    border-radius: 999px;
    background: transparent;
    color: var(--muted);
    font-family: var(--display);
    font-weight: 800;
    font-size: 16px;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    cursor: pointer;
  }
  .list button:hover {
    color: var(--fg);
  }
  .list button.active {
    color: var(--fg);
    border-color: var(--c);
    background: color-mix(in srgb, var(--c) 14%, transparent);
  }
  .edit {
    padding: 9px 0;
    border: 0;
    background: none;
    color: var(--muted);
    font-size: 13px;
    text-decoration: underline;
    text-underline-offset: 3px;
    cursor: pointer;
  }
  .edit:hover {
    color: var(--fg);
  }
</style>
