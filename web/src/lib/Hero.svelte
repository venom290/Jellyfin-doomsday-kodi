<script lang="ts">
  import { itemUrl } from './api';
  import { logoUrl, sceneUrl } from './art';
  import SagaBar from './SagaBar.svelte';
  import type { NodeState, PathState } from './types';

  let {
    packName,
    path,
    nextUp,
    heroes,
    onopen,
  }: {
    packName: string;
    path: PathState;
    nextUp?: NodeState;
    heroes: { met: number; total: number };
    onopen: (n: NodeState) => void;
  } = $props();

  // Feature the next title; with nothing left to watch, the most recent owned title.
  const featured = $derived(nextUp ?? [...path.Nodes].reverse().find((n) => n.ItemId && n.Status !== 'missing'));
  // The picture behind it: the featured title, or with nothing owned yet, where the route starts.
  const scene = $derived(featured ?? path.Nodes[0]);
  let logoFailed = $state(false);
  let sceneFailed = $state(false);
  $effect(() => {
    void featured?.Key;
    logoFailed = false;
  });
  $effect(() => {
    void scene?.Key;
    sceneFailed = false;
  });

  function meta(n: NodeState): string {
    const bits = [String(n.Year), n.Group, n.Type === 'tv' && n.Seasons?.length ? `Season ${n.Seasons.join(', ')}` : null];
    return bits.filter(Boolean).join('  ·  ');
  }
</script>

<div class="hero-wrap">
<section class="hero" class:has-art={!!scene && !sceneFailed}>
  {#if scene && !sceneFailed}
    {#key scene.Key}
      <img class="backdrop" src={sceneUrl(scene)} alt="" onerror={() => (sceneFailed = true)} />
    {/key}
  {/if}
  <div class="shade" aria-hidden="true"></div>

  <div class="content">
    <p class="eyebrow">{packName} <span class="sep">/</span> {path.Route.Name}</p>

    {#if nextUp}
      <p class="tag">{nextUp.Status === 'inProgress' ? 'Continue watching' : 'Up next'}</p>
    {:else if featured}
      <p class="tag done">You’re caught up</p>
    {/if}

    {#if featured}
      {#if featured.ItemId && featured.Art?.Logo && !logoFailed}
        <h1 class="logo-wrap">
          <img class="logo" src={logoUrl(featured.ItemId)} alt={featured.Title} onerror={() => (logoFailed = true)} />
        </h1>
      {:else}
        <h1 class="title">{featured.Title}</h1>
      {/if}
      <p class="meta">{meta(featured)}</p>
      {#if nextUp?.Episodes && nextUp.Episodes.Owned > 0}
        <div class="eps">
          <div class="eps-bar"><span style="width: {(nextUp.Episodes.Watched / nextUp.Episodes.Owned) * 100}%"></span></div>
          <span>{nextUp.Episodes.Watched} of {nextUp.Episodes.Owned} episodes</span>
        </div>
      {/if}
      <div class="actions">
        {#if nextUp?.ItemId}
          <a class="btn primary" href={itemUrl(nextUp.ItemId)} target="_top">
            <svg viewBox="0 0 16 16" width="15" height="15" aria-hidden="true"><path d="M4 2.5v11l9-5.5z" fill="currentColor" /></svg>
            {nextUp.Status === 'inProgress' ? 'Resume' : 'Watch'}
          </a>
        {/if}
        <button class="btn" onclick={() => onopen(featured)}>Details</button>
      </div>
    {:else}
      <h1 class="title">{path.Route.Name}</h1>
      <p class="meta">Nothing from this route is in your library yet.</p>
    {/if}
  </div>

  <div class="stats">
    <SagaBar nodes={path.Nodes} nextUpKey={path.NextUpKey} />
    {#if heroes.total > 0}
      <p class="heroes"><strong>{heroes.met}</strong> of {heroes.total} characters met</p>
    {/if}
  </div>
</section>
</div>

<style>
  .hero-wrap {
    container: hero / inline-size;
  }
  .hero {
    position: relative;
    isolation: isolate;
    display: grid;
    grid-template-rows: 1fr auto;
    gap: 34px;
    min-height: min(78vh, 680px);
    padding: clamp(28px, 6vw, 64px) max(20px, 4vw) 28px;
    overflow: hidden;
    background: var(--ink-2);
  }
  .backdrop {
    position: absolute;
    inset: 0;
    z-index: -2;
    width: 100%;
    height: 100%;
    object-fit: cover;
    object-position: center 25%;
    animation: settle 1.2s ease-out both;
  }
  @keyframes settle {
    from {
      opacity: 0;
      transform: scale(1.04);
    }
  }
  .shade {
    position: absolute;
    inset: 0;
    z-index: -1;
    background:
      linear-gradient(90deg, rgba(10, 10, 11, 0.95) 0%, rgba(10, 10, 11, 0.72) 38%, rgba(10, 10, 11, 0.1) 75%),
      linear-gradient(0deg, var(--ink) 0%, rgba(10, 10, 11, 0.6) 26%, transparent 55%);
  }
  /* A whisper of film grain over the image, not static. */
  .shade::after {
    content: '';
    position: absolute;
    inset: 0;
    background: var(--grain);
    opacity: 0.07;
    mix-blend-mode: overlay;
  }
  .hero:not(.has-art) .shade {
    background:
      var(--halftone) 0 0 / 8px 8px,
      linear-gradient(180deg, var(--ink-3), var(--ink));
  }
  .content {
    align-self: end;
    display: grid;
    gap: 12px;
    max-width: 640px;
    min-width: 0;
  }
  .sep {
    color: var(--red);
    margin: 0 4px;
  }
  .tag {
    justify-self: start;
    margin: 6px 0 0;
    padding: 4px 10px 3px;
    background: var(--red);
    color: var(--on-red);
    font-family: var(--display);
    font-weight: 800;
    font-size: 15px;
    letter-spacing: 0.16em;
    text-transform: uppercase;
  }
  .tag.done {
    background: var(--fg);
    color: var(--ink);
  }
  h1 {
    margin: 0;
  }
  .logo-wrap {
    line-height: 0;
  }
  .logo {
    display: block;
    max-width: min(560px, 100%);
    max-height: 190px;
    width: auto;
    height: auto;
    object-fit: contain;
    object-position: left bottom;
    filter: drop-shadow(0 6px 24px rgba(0, 0, 0, 0.6));
  }
  .title {
    font-family: var(--display);
    font-weight: 800;
    font-size: clamp(48px, 9vw, 112px);
    line-height: 0.86;
    text-transform: uppercase;
    text-wrap: balance;
  }
  .meta {
    margin: 0;
    font-family: var(--display);
    font-weight: 700;
    font-size: 18px;
    letter-spacing: 0.1em;
    text-transform: uppercase;
    color: var(--muted);
  }
  .eps {
    display: flex;
    align-items: center;
    gap: 12px;
    color: var(--muted);
    font-size: 14px;
  }
  .eps-bar {
    width: 180px;
    height: 4px;
    background: rgba(255, 255, 255, 0.2);
  }
  .eps-bar span {
    display: block;
    height: 100%;
    background: var(--red);
  }
  .actions {
    display: flex;
    gap: 10px;
    flex-wrap: wrap;
    margin-top: 6px;
  }
  .stats {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    align-items: end;
    gap: 14px 28px;
    min-width: 0;
  }
  .heroes {
    margin: 0;
    font-family: var(--display);
    font-weight: 700;
    font-size: 18px;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: var(--muted);
    white-space: nowrap;
  }
  .heroes strong {
    color: var(--fg);
    font-size: 1.6em;
    margin-right: 4px;
  }
  @container hero (max-width: 640px) {
    .hero {
      min-height: 0;
      padding-top: 46cqw;
    }
    .backdrop {
      height: 62cqw;
      bottom: auto;
    }
    .shade {
      background: linear-gradient(0deg, var(--ink-2) 34%, rgba(17, 17, 19, 0.4) 62%, transparent 85%);
    }
    .logo {
      max-height: 120px;
      max-width: 100%;
    }
    .stats {
      grid-template-columns: minmax(0, 1fr);
    }
    .actions .btn {
      flex: 1 1 auto;
    }
  }
</style>
