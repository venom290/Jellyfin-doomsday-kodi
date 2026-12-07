<script lang="ts">
  import { itemUrl, posterUrl } from './api';
  import { lockedPosterUrl } from './art';
  import type { NodeState } from './types';

  let { node, onclose }: { node: NodeState; onclose: () => void } = $props();

  const statusLine = $derived.by(() => {
    switch (node.Status) {
      case 'watched':
        return 'Watched';
      case 'inProgress':
        return node.Episodes ? `${node.Episodes.Watched} of ${node.Episodes.Owned} episodes watched` : 'In progress';
      case 'owned':
        return node.Episodes ? `${node.Episodes.Owned} episodes ready` : 'Ready to watch';
      default:
        return 'Not in your library yet';
    }
  });

  const seasons = $derived(node.Seasons?.length ? `Season ${node.Seasons.join(', ')}` : null);
  const owned = $derived(!!node.ItemId && node.Status !== 'missing');
</script>

<svelte:window onkeydown={(e) => e.key === 'Escape' && onclose()} />

<div class="scrim" onclick={onclose} aria-hidden="true"></div>
<div class="sheet {node.Status}" role="dialog" aria-modal="true" aria-labelledby="dd-card-title">
  <div class="art">
    {#if owned}
      <img src={posterUrl(node.ItemId!, 320)} alt="" />
    {:else}
      <img class="locked-art" src={lockedPosterUrl(node.Type, node.Tmdb)} alt="" />
      <div class="locked" aria-hidden="true">
        <svg viewBox="0 0 40 40" width="34" height="34"><path d="M12 18v-5a8 8 0 0 1 16 0v5M9 18h22v16H9z" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linejoin="round" /></svg>
      </div>
    {/if}
  </div>
  <div class="body">
    <span class="pill">{statusLine}</span>
    <h2 id="dd-card-title">{node.Title}</h2>
    <p class="meta">{node.Year}{node.Group ? ` · ${node.Group}` : ''}{seasons ? ` · ${seasons}` : ''}{node.Type === 'tv' ? ' · Series' : ''}</p>
    {#if node.Episodes && node.Episodes.Owned > 0}
      <div class="bar" aria-hidden="true"><span style="width: {(node.Episodes.Watched / node.Episodes.Owned) * 100}%"></span></div>
    {/if}
  </div>
  <div class="actions">
    {#if owned}
      <a class="btn primary" href={itemUrl(node.ItemId!)} target="_top">
        <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true"><path d="M4 2.5v11l9-5.5z" fill="currentColor" /></svg>
        {node.Status === 'watched' ? 'Watch again' : node.Status === 'inProgress' ? 'Continue' : 'Watch'} in Jellyfin
      </a>
    {/if}
    <button class="btn" onclick={onclose}>Close</button>
  </div>
</div>

<style>
  .scrim {
    position: fixed;
    inset: 0;
    background: rgba(2, 5, 6, 0.6);
    backdrop-filter: blur(3px);
    z-index: 1000;
    animation: fade 0.15s ease-out;
  }
  .sheet {
    position: fixed;
    left: 50%;
    bottom: max(18px, env(safe-area-inset-bottom));
    transform: translateX(-50%);
    width: min(600px, calc(100% - 28px));
    z-index: 1001;
    display: grid;
    grid-template-columns: auto minmax(0, 1fr);
    grid-template-areas:
      'art body'
      'art actions';
    column-gap: 20px;
    row-gap: 12px;
    max-height: calc(100dvh - 36px);
    overflow-y: auto;
    padding: 18px;
    border-radius: 22px;
    background: linear-gradient(160deg, #15232a, #0c1417);
    border: 1px solid var(--line-strong);
    box-shadow: 0 30px 80px -20px rgba(0, 0, 0, 0.85);
    animation: up 0.2s ease-out;
  }
  .sheet.watched {
    border-color: rgba(66, 227, 155, 0.45);
  }
  @keyframes up {
    from {
      transform: translate(-50%, 18px);
      opacity: 0;
    }
  }
  @keyframes fade {
    from {
      opacity: 0;
    }
  }
  .art {
    grid-area: art;
    align-self: start;
    width: 128px;
    aspect-ratio: 2 / 3;
    border-radius: 14px;
    overflow: hidden;
    background: #0d1518;
    box-shadow: 0 14px 30px -10px rgba(0, 0, 0, 0.9);
  }
  .art img {
    width: 100%;
    height: 100%;
    object-fit: cover;
    display: block;
  }
  .art {
    position: relative;
  }
  .locked-art {
    filter: grayscale(1) brightness(0.72) contrast(1.05);
  }
  .locked {
    position: absolute;
    inset: 0;
    display: grid;
    place-items: center;
    color: #fff;
    background: var(--halftone) 0 0 / 6px 6px;
  }
  .body {
    grid-area: body;
    min-width: 0;
    display: grid;
    gap: 6px;
    align-content: start;
  }
  .pill {
    justify-self: start;
    padding: 3px 10px;
    border-radius: 999px;
    font-size: 12px;
    font-weight: 700;
    letter-spacing: 0.04em;
    background: rgba(255, 255, 255, 0.07);
    color: var(--muted);
  }
  .watched .pill {
    background: rgba(66, 227, 155, 0.15);
    color: var(--green);
  }
  .inProgress .pill {
    background: rgba(242, 176, 79, 0.15);
    color: var(--amber);
  }
  h2 {
    margin: 2px 0 0;
    font-family: var(--display);
    font-weight: 800;
    font-size: clamp(26px, 5vw, 36px);
    line-height: 0.95;
    text-transform: uppercase;
    text-wrap: balance;
  }
  .meta {
    margin: 0;
    color: var(--muted);
    font-size: 14px;
  }
  .bar {
    height: 6px;
    border-radius: 99px;
    background: rgba(255, 255, 255, 0.08);
    overflow: hidden;
  }
  .bar span {
    display: block;
    height: 100%;
    background: var(--amber);
  }
  .actions {
    grid-area: actions;
    align-self: start;
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
  }
  @media (max-width: 480px) {
    .sheet {
      column-gap: 14px;
      padding: 14px;
      grid-template-areas:
        'art body'
        'actions actions';
    }
    .art {
      width: 84px;
    }
    .actions .btn {
      flex: 1 1 auto;
    }
  }
</style>
