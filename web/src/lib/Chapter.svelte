<script lang="ts">
  import { characterPhotoUrl, debutsIn, sceneUrl } from './art';
  import type { NodeState } from './types';

  // The opening card of a phase: a backdrop from the phase, its stats, and the characters who
  // first appear in it. Characters stay grayscale until you've watched their debut.
  let {
    index,
    title,
    nodes,
    onselect,
  }: { index: number; title: string; nodes: NodeState[]; onselect: (n: NodeState) => void } = $props();

  const years = $derived.by(() => {
    const ys = nodes.map((n) => n.Year);
    const lo = Math.min(...ys);
    const hi = Math.max(...ys);
    return lo === hi ? `${lo}` : `${lo} – ${hi}`;
  });
  const watched = $derived(nodes.filter((n) => n.Status === 'watched').length);
  const owned = $derived(nodes.filter((n) => !!n.ItemId).length);
  // Last owned title with a backdrop sets the scene (often the phase's big team-up); with nothing
  // owned, the chapter's last title, from TMDB.
  const scene = $derived([...nodes].reverse().find((n) => n.ItemId && n.Art?.Backdrop) ?? nodes.at(-1));
  let sceneFailed = $state(false);
  $effect(() => {
    void scene?.Key;
    sceneFailed = false;
  });
  // Curated in the pack, so a debut doesn't depend on what you own.
  const shown = $derived(debutsIn(nodes));
  const initials = (s: string) =>
    s
      .split(/\s+/)
      .map((w) => w[0])
      .join('')
      .slice(0, 2)
      .toUpperCase();
</script>

<header class="chapter" class:has-scene={!!scene && !sceneFailed}>
  {#if scene && !sceneFailed}
    <img class="scene" src={sceneUrl(scene, 1600)} alt="" loading="lazy" onerror={() => (sceneFailed = true)} />
  {/if}
  <div class="shade" aria-hidden="true"></div>

  <div class="text">
    <p class="num">Chapter {String(index + 1).padStart(2, '0')}</p>
    <h2>{title}</h2>
    <p class="facts">
      <span>{years}</span>
      <span>{nodes.length} {nodes.length === 1 ? 'title' : 'titles'}</span>
      <span>{owned} owned</span>
      <span class:done={watched === nodes.length}>{watched} watched</span>
    </p>
  </div>

  {#if shown.length}
    <div class="intro">
      <p class="label">Introducing</p>
      <ul class="cast">
        {#each shown as d (d.node.Key + d.character.Name)}
          {@const met = d.node.Status === 'watched'}
          <li class:met class:locked={d.node.Status === 'missing'}>
            <button onclick={() => onselect(d.node)} title="First appears in {d.node.Title} ({d.node.Year})">
              <span class="face">
                <span class="initials" aria-hidden="true">{initials(d.character.Name)}</span>
                <img src={characterPhotoUrl(d.character)} alt="" loading="lazy" onerror={(e) => ((e.currentTarget as HTMLImageElement).style.display = 'none')} />
              </span>
              <span class="hero">{d.character.Name}</span>
              <span class="actor">{d.node.Title}</span>
            </button>
          </li>
        {/each}
      </ul>
    </div>
  {/if}
</header>

<style>
  .chapter {
    position: relative;
    isolation: isolate;
    display: grid;
    gap: 22px;
    padding: clamp(26px, 5vw, 48px) clamp(18px, 4vw, 40px) 24px;
    border-radius: var(--radius);
    overflow: hidden;
    background:
      var(--halftone) 0 0 / 7px 7px,
      linear-gradient(160deg, var(--ink-3), var(--ink));
    border: 1px solid var(--line);
  }
  .scene {
    position: absolute;
    inset: 0;
    z-index: -2;
    width: 100%;
    height: 100%;
    object-fit: cover;
    object-position: center 30%;
    filter: saturate(0.85);
  }
  .shade {
    position: absolute;
    inset: 0;
    z-index: -1;
    background:
      linear-gradient(90deg, rgba(10, 10, 11, 0.94) 0%, rgba(10, 10, 11, 0.7) 45%, rgba(10, 10, 11, 0.35) 100%),
      linear-gradient(0deg, rgba(10, 10, 11, 0.92) 0%, transparent 60%);
  }
  .chapter:not(.has-scene) .shade {
    display: none;
  }
  .text {
    display: grid;
    gap: 4px;
  }
  .num {
    margin: 0;
    font-family: var(--display);
    font-weight: 800;
    font-size: 15px;
    letter-spacing: 0.24em;
    text-transform: uppercase;
    color: var(--red);
  }
  h2 {
    margin: 0;
    font-family: var(--display);
    font-weight: 800;
    font-size: clamp(52px, 10vw, 120px);
    line-height: 0.84;
    text-transform: uppercase;
    letter-spacing: -0.005em;
  }
  .facts {
    display: flex;
    flex-wrap: wrap;
    gap: 6px 18px;
    margin: 8px 0 0;
    font-family: var(--display);
    font-weight: 700;
    font-size: 17px;
    letter-spacing: 0.1em;
    text-transform: uppercase;
    color: var(--muted);
  }
  .facts span + span::before {
    content: '';
    display: inline-block;
    width: 5px;
    height: 5px;
    margin: 0 14px 3px -10px;
    background: var(--red);
  }
  .facts .done {
    color: var(--fg);
  }
  .intro {
    display: grid;
    gap: 10px;
    min-width: 0;
  }
  .label {
    margin: 0;
    font-family: var(--display);
    font-weight: 800;
    font-size: 14px;
    letter-spacing: 0.22em;
    text-transform: uppercase;
    color: var(--muted);
  }
  .cast {
    display: flex;
    gap: 14px;
    margin: 0;
    padding: 0 0 6px;
    list-style: none;
    overflow-x: auto;
    scrollbar-width: thin;
    scroll-snap-type: x proximity;
  }
  .cast li {
    flex: none;
    scroll-snap-align: start;
  }
  .cast button {
    display: grid;
    justify-items: center;
    gap: 3px;
    width: 92px;
    padding: 0;
    border: 0;
    background: none;
    cursor: pointer;
    text-align: center;
  }
  .face {
    display: grid;
    place-items: center;
    width: 76px;
    height: 76px;
    border-radius: 50%;
    overflow: hidden;
    background: var(--ink-3);
    box-shadow: 0 0 0 2px rgba(255, 255, 255, 0.14);
    transition: box-shadow 0.2s ease, transform 0.2s ease;
  }
  .face {
    position: relative;
  }
  .face .initials {
    position: absolute;
  }
  .face img {
    position: relative;
    width: 100%;
    height: 100%;
    object-fit: cover;
    object-position: center 20%;
    filter: grayscale(1) brightness(0.75);
    transition: filter 0.3s ease;
  }
  .initials {
    font-family: var(--display);
    font-weight: 800;
    font-size: 24px;
    color: var(--dim);
  }
  .met .face {
    box-shadow: 0 0 0 3px var(--red);
  }
  .met .face img {
    filter: none;
  }
  .locked .face img {
    filter: grayscale(1) brightness(0.5);
  }
  .locked .hero {
    color: var(--dim);
  }
  .cast button:hover .face,
  .cast button:focus-visible .face {
    transform: translateY(-2px);
  }
  .cast button:hover .face img {
    filter: grayscale(0.2);
  }
  .hero {
    margin-top: 5px;
    font-family: var(--display);
    font-weight: 800;
    font-size: 16px;
    line-height: 1;
    letter-spacing: 0.04em;
    text-transform: uppercase;
    color: var(--muted);
    max-width: 100%;
  }
  .met .hero {
    color: var(--fg);
  }
  .actor {
    font-size: 11px;
    color: var(--dim);
    line-height: 1.2;
    max-width: 100%;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
  @media (max-width: 480px) {
    .cast button {
      width: 76px;
    }
    .face {
      width: 62px;
      height: 62px;
    }
    .hero {
      font-size: 14px;
    }
  }
</style>
