<script lang="ts">
  // The first screen once there's more than one franchise: tick the ones you want. Franchises you
  // already have titles for start ticked, so most people only press the button.
  import PackEmblem from './PackEmblem.svelte';
  import type { PackSummary } from './types';

  let {
    packs,
    owned,
    chosen,
    onsave,
    oncancel,
  }: {
    packs: PackSummary[];
    owned: Record<string, number>;
    /** The current choice when editing; null on first run. */
    chosen: string[] | null;
    onsave: (ids: string[]) => Promise<void>;
    oncancel?: () => void;
  } = $props();

  function initial(): string[] {
    if (chosen?.length) return chosen;
    const have = packs.filter((p) => (owned[p.Id] ?? 0) > 0).map((p) => p.Id);
    return have.length ? have : [packs[0].Id];
  }

  let picked = $state(new Set(initial()));
  let busy = $state(false);
  let error = $state<string | null>(null);

  // Packs arrive by shelf, most popular first; each shelf gets its own heading.
  const shelves = $derived.by(() => {
    const out: { name: string; packs: PackSummary[] }[] = [];
    for (const p of packs) {
      const last = out.at(-1);
      if (last?.name === p.Category) last.packs.push(p);
      else out.push({ name: p.Category, packs: [p] });
    }
    return out;
  });

  function toggle(id: string) {
    const next = new Set(picked);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    picked = next;
  }

  // Ticks a whole shelf, or clears it when it's already all ticked.
  function toggleShelf(shelf: PackSummary[]) {
    const all = shelf.every((p) => picked.has(p.Id));
    const next = new Set(picked);
    for (const p of shelf) {
      if (all) next.delete(p.Id);
      else next.add(p.Id);
    }
    picked = next;
  }

  async function save() {
    busy = true;
    error = null;
    try {
      // Keep the on-screen order so the switcher matches what people saw here.
      await onsave(packs.filter((p) => picked.has(p.Id)).map((p) => p.Id));
    } catch {
      error = 'Couldn’t save that. Try again.';
      busy = false;
    }
  }
</script>

<section class="picker">
  <p class="eyebrow">Choose your roads</p>
  <h1>What are you watching?</h1>
  <p class="hint">
    {chosen ? 'Pick the franchises to show.' : 'We ticked the ones you already have.'} You can change this any time.
  </p>

  {#each shelves as shelf (shelf.name)}
    {@const all = shelf.packs.every((p) => picked.has(p.Id))}
    <section class="shelf" aria-labelledby="shelf-{shelf.name}">
      <header>
        <h2 id="shelf-{shelf.name}">{shelf.name}</h2>
        <span class="n">{shelf.packs.length}</span>
        {#if shelf.packs.length > 1}
          <button type="button" class="all" onclick={() => toggleShelf(shelf.packs)}>{all ? 'Clear' : 'Pick all'}</button>
        {/if}
      </header>
      <div class="grid">
        {#each shelf.packs as p (p.Id)}
          {@const have = owned[p.Id] ?? 0}
          <button type="button" class="card" style:--c={p.Theme.Accent} aria-pressed={picked.has(p.Id)} onclick={() => toggle(p.Id)}>
            <span class="check" aria-hidden="true">
              <svg viewBox="0 0 16 16" width="12" height="12"><path d="M3 8.5l3 3 7-7" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" /></svg>
            </span>
            <span class="glyph"><PackEmblem emblem={p.Theme.Emblem} color="var(--c)" size={30} /></span>
            <span class="name">{p.Name}</span>
            <span class="own">{have ? `You have ${have} of ${p.Titles}` : `None on this server · ${p.Titles} titles`}</span>
            <span class="meter"><i style:width="{(100 * have) / Math.max(1, p.Titles)}%"></i></span>
          </button>
        {/each}
      </div>
    </section>
  {/each}

  <div class="bar">
    <span class="count" aria-live="polite">
      {#if error}{error}{:else if picked.size === 0}Pick at least one{:else if picked.size === 1}1 franchise{:else}{picked.size} franchises{/if}
    </span>
    <div class="actions">
      {#if oncancel}<button class="btn" type="button" onclick={oncancel} disabled={busy}>Cancel</button>{/if}
      <button class="btn primary" type="button" onclick={save} disabled={busy || picked.size === 0}>{busy ? 'Saving…' : 'Show my roads'}</button>
    </div>
  </div>
</section>

<style>
  .picker {
    max-width: 980px;
    margin: 0 auto;
    padding: max(72px, 10vh) max(18px, env(safe-area-inset-right)) 64px max(18px, env(safe-area-inset-left));
  }
  h1 {
    margin: 8px 0 6px;
    font-family: var(--display);
    font-weight: 800;
    font-size: clamp(36px, 7vw, 60px);
    line-height: 0.95;
    text-transform: uppercase;
  }
  .hint {
    margin: 0 0 26px;
    color: var(--muted);
  }
  .shelf + .shelf {
    margin-top: 26px;
  }
  .shelf header {
    display: flex;
    align-items: baseline;
    gap: 10px;
    margin-bottom: 10px;
  }
  h2 {
    margin: 0;
    font-family: var(--display);
    font-weight: 800;
    font-size: 15px;
    letter-spacing: 0.22em;
    text-transform: uppercase;
    color: var(--muted);
  }
  .n {
    font-size: 12px;
    color: var(--muted);
    font-variant-numeric: tabular-nums;
  }
  .all {
    margin-left: auto;
    padding: 4px 2px;
    border: 0;
    background: none;
    color: var(--muted);
    font-size: 13px;
    text-decoration: underline;
    text-underline-offset: 3px;
    cursor: pointer;
  }
  .all:hover {
    color: var(--fg);
  }
  .grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
    gap: 12px;
  }
  .card {
    position: relative;
    display: grid;
    gap: 8px;
    min-width: 0;
    padding: 16px 16px 14px;
    text-align: left;
    color: var(--fg);
    background: var(--ink-2);
    border: 2px solid var(--line);
    border-radius: 10px;
    cursor: pointer;
    transition: border-color 0.15s ease, background 0.15s ease;
  }
  .card:hover {
    background: var(--ink-3);
  }
  .card[aria-pressed='true'] {
    border-color: var(--c);
  }
  .glyph {
    display: grid;
    place-items: center;
    width: 44px;
    height: 44px;
    border-radius: 8px;
    background: color-mix(in srgb, var(--c) 18%, transparent);
  }
  .name {
    font-family: var(--display);
    font-weight: 800;
    font-size: 23px;
    line-height: 1;
    text-transform: uppercase;
    letter-spacing: 0.02em;
  }
  .own {
    font-size: 13px;
    color: var(--muted);
    font-variant-numeric: tabular-nums;
  }
  .meter {
    height: 5px;
    border-radius: 3px;
    background: var(--line);
    overflow: hidden;
  }
  .meter i {
    display: block;
    height: 100%;
    background: var(--c);
  }
  .check {
    position: absolute;
    top: 12px;
    right: 12px;
    display: grid;
    place-items: center;
    width: 22px;
    height: 22px;
    border-radius: 50%;
    border: 2px solid var(--line-strong);
    color: transparent;
    transition: background 0.15s ease;
  }
  .card[aria-pressed='true'] .check {
    background: var(--c);
    border-color: var(--c);
    color: var(--ink);
  }
  .bar {
    display: flex;
    flex-wrap: wrap;
    gap: 12px 20px;
    align-items: center;
    justify-content: space-between;
    margin-top: 22px;
    padding-top: 18px;
    border-top: 1px solid var(--line);
  }
  .count {
    color: var(--muted);
  }
  .actions {
    display: flex;
    gap: 10px;
  }
  /* On phones each franchise is a compact row, so a long list stays short. */
  @media (max-width: 560px) {
    .grid {
      grid-template-columns: 1fr;
      gap: 8px;
    }
    .card {
      grid-template-columns: 40px 1fr;
      align-items: center;
      gap: 4px 12px;
      padding: 12px 46px 12px 12px;
    }
    .glyph {
      grid-row: span 2;
      width: 40px;
      height: 40px;
    }
    .name {
      font-size: 19px;
    }
    .meter {
      grid-column: 1 / -1;
      height: 4px;
    }
    .check {
      top: 50%;
      transform: translateY(-50%);
    }
  }
  @media (prefers-reduced-motion: reduce) {
    .card,
    .check {
      transition: none;
    }
  }
</style>
