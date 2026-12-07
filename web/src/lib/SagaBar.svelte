<script lang="ts">
  import type { NodeState } from './types';

  // One segment per title on the route: the whole saga at a glance.
  let { nodes, nextUpKey }: { nodes: NodeState[]; nextUpKey?: string } = $props();

  const watched = $derived(nodes.filter((n) => n.Status === 'watched').length);
  const owned = $derived(nodes.filter((n) => n.Status !== 'missing').length);
  const pct = $derived(nodes.length ? Math.round((watched / nodes.length) * 100) : 0);
</script>

<div class="saga">
  <div class="head">
    <span class="pct">{pct}<small>%</small></span>
    <span class="text"><strong>{watched}</strong> of {nodes.length} watched · {owned} in your library</span>
  </div>
  <div class="bar" role="img" aria-label="{watched} of {nodes.length} watched, {owned} in your library">
    {#each nodes as n (n.Key)}
      <span class="seg {n.Status}" class:next={n.Key === nextUpKey} title="{n.Title} ({n.Year})"></span>
    {/each}
  </div>
</div>

<style>
  .saga {
    display: grid;
    gap: 10px;
    min-width: 0;
  }
  .head {
    display: flex;
    align-items: baseline;
    gap: 14px;
    flex-wrap: wrap;
  }
  .pct {
    font-family: var(--display);
    font-weight: 800;
    font-size: 44px;
    line-height: 0.9;
    font-variant-numeric: tabular-nums;
  }
  .pct small {
    font-size: 0.5em;
    color: var(--muted);
  }
  .text {
    color: var(--muted);
    font-size: 14px;
  }
  .text strong {
    color: var(--fg);
  }
  .bar {
    display: flex;
    /* Long routes on small phones: tighter gaps so every segment still fits. */
    gap: clamp(1px, 0.4vw, 3px);
    height: 12px;
    min-width: 0;
  }
  .seg {
    flex: 1 1 0;
    min-width: 0;
    border-radius: 2px;
    background: rgba(255, 255, 255, 0.08);
    box-shadow: inset 0 0 0 1px rgba(255, 255, 255, 0.06);
  }
  .seg.owned {
    background: rgba(255, 255, 255, 0.32);
  }
  .seg.inProgress {
    background: linear-gradient(90deg, var(--red) 50%, rgba(255, 255, 255, 0.32) 50%);
  }
  .seg.watched {
    background: var(--fg);
  }
  .seg.next {
    outline: 2px solid var(--red);
    outline-offset: 2px;
  }
</style>
