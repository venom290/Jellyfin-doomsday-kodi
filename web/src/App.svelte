<script lang="ts">
  import { onMount } from 'svelte';
  import { api, HttpError } from './lib/api';
  import { restoreSession, saveSession, signOut } from './lib/auth';
  import Login from './lib/Login.svelte';
  import NodeCard from './lib/NodeCard.svelte';
  import PathMap from './lib/PathMap.svelte';
  import PlaylistButton from './lib/PlaylistButton.svelte';
  import Hero from './lib/Hero.svelte';
  import Ticker from './lib/Ticker.svelte';
  import Chapter from './lib/Chapter.svelte';
  import Finale from './lib/Finale.svelte';
  import type { NodeState, PackSummary, PathState, Session } from './lib/types';

  let { embedded = false }: { embedded?: boolean } = $props();

  const ROUTE_KEY = 'doomsday_route';

  let session = $state<Session | null>(null);
  let phase = $state<'loading' | 'login' | 'ready' | 'error'>('loading');
  let error = $state<string | null>(null);
  let packs = $state<PackSummary[]>([]);
  let packId = $state('mcu');
  let routeId = $state(readRoute());
  let path = $state<PathState | null>(null);
  let selected = $state<NodeState | null>(null);

  const pack = $derived(packs.find((p) => p.Id === packId) ?? packs[0]);
  const nextUp = $derived(path?.Nodes.find((n) => n.Key === path?.NextUpKey));
  // Contiguous runs of the same group (phase) become chapters, in route order.
  const chapters = $derived.by(() => {
    const out: { key: string; title: string; nodes: NodeState[]; offset: number }[] = [];
    path?.Nodes.forEach((node, i) => {
      const title = node.Group ?? 'The saga';
      const last = out[out.length - 1];
      if (last && last.title === title) last.nodes.push(node);
      else out.push({ key: `${title}-${i}`, title, nodes: [node], offset: i });
    });
    return out;
  });

  // A character is "met" once you've watched the title they debut in.
  const heroes = $derived.by(() => {
    const all = (path?.Nodes ?? []).flatMap((n) => (n.Introduces ?? []).map(() => n.Status));
    return { met: all.filter((st) => st === 'watched').length, total: all.length };
  });

  function readRoute(): string {
    try {
      return localStorage.getItem(ROUTE_KEY) ?? 'release';
    } catch {
      return 'release';
    }
  }

  onMount(async () => {
    try {
      session = await restoreSession();
      if (!session) {
        phase = 'login';
        return;
      }
      await loadPacks();
    } catch (e) {
      fail(e);
    }
  });

  async function onSignedIn(s: Session) {
    saveSession(s);
    session = s;
    await loadPacks();
  }

  async function loadPacks() {
    phase = 'loading';
    packs = await api.packs(session!.token);
    if (!packs.length) throw new Error('No path packs are installed.');
    if (!packs.some((p) => p.Id === packId)) packId = packs[0].Id;
    const p = packs.find((x) => x.Id === packId)!;
    if (!p.Routes.some((r) => r.Id === routeId)) routeId = p.Routes[0].Id;
    await loadRoute();
    phase = 'ready';
  }

  async function loadRoute() {
    try {
      path = await api.route(session!.token, packId, routeId);
      error = null;
    } catch (e) {
      fail(e);
    }
  }

  async function pickRoute(id: string) {
    routeId = id;
    selected = null;
    try {
      localStorage.setItem(ROUTE_KEY, id);
    } catch {
      /* ignore */
    }
    await loadRoute();
  }

  function fail(e: unknown) {
    if (e instanceof HttpError && e.status === 401) {
      signOut();
      session = null;
      phase = 'login';
      return;
    }
    error = e instanceof Error ? e.message : String(e);
    phase = 'error';
  }

  function doSignOut() {
    signOut();
    session = null;
    path = null;
    phase = 'login';
  }
</script>

<div class="app" class:embedded>
  {#if phase === 'login'}
    <Login onsignedin={onSignedIn} />
  {:else if phase === 'error'}
    <section class="message">
      <p class="eyebrow">Doomsday</p>
      <h1>Something went wrong</h1>
      <p>{error}</p>
      <button class="btn" onclick={() => location.reload()}>Try again</button>
    </section>
  {:else if phase === 'loading' || !path || !pack}
    <section class="message" aria-busy="true">
      <p class="loading">Loading your path</p>
    </section>
  {:else}
    {#if !embedded}
      <nav class="brandbar">
        <span class="brand">Doomsday</span>
        {#if session?.userName}
          <button class="who" onclick={doSignOut} title="Sign out">{session.userName}</button>
        {/if}
      </nav>
    {/if}

    <Hero packName={pack.Name} {path} {nextUp} {heroes} onopen={(n) => (selected = n)} />

    <div class="page">
      {#if path.Finale}
        <Ticker finale={path.Finale} />
      {/if}

      <div class="controls">
        <div class="routes" role="tablist" aria-label="Routes">
          {#each pack.Routes as r (r.Id)}
            <button role="tab" class:active={r.Id === routeId} aria-selected={r.Id === routeId} onclick={() => pickRoute(r.Id)}>
              <span class="r-name">{r.Name}</span>
              <span class="r-count">{r.Count}</span>
            </button>
          {/each}
        </div>
        <PlaylistButton token={session!.token} {packId} {routeId} owned={path.Progress.Owned} />
      </div>

      <section class="board" aria-label="Map">
        {#each chapters as ch, ci (ch.key)}
          <Chapter index={ci} title={ch.title} nodes={ch.nodes} onselect={(n) => (selected = n)} />
          <PathMap
            nodes={ch.nodes}
            offset={ch.offset}
            nextUpKey={path.NextUpKey}
            selectedKey={selected?.Key}
            continues={ci < chapters.length - 1 || !!path.Finale}
            onselect={(n) => (selected = n)}
          />
        {/each}
        {#if path.Finale}
          <Finale finale={path.Finale} characters={path.FinaleIntroduces ?? []} />
        {/if}
      </section>
    </div>

    {#if selected}
      <NodeCard node={selected} onclose={() => (selected = null)} />
    {/if}
  {/if}
</div>

<style>
  .app {
    position: relative;
    min-height: 100vh;
    isolation: isolate;
    background: var(--ink);
  }
  .app.embedded {
    min-height: 0;
    border-radius: 8px;
    overflow: hidden;
  }
  .brandbar {
    position: absolute;
    z-index: 3;
    top: 0;
    left: 0;
    right: 0;
    display: flex;
    align-items: center;
    justify-content: space-between;
    padding: max(16px, env(safe-area-inset-top)) max(20px, 4vw) 0;
  }
  .brand {
    font-family: var(--display);
    font-weight: 800;
    font-size: 22px;
    letter-spacing: 0.32em;
    text-transform: uppercase;
  }
  .who {
    border: 1px solid var(--line-strong);
    background: rgba(10, 10, 11, 0.5);
    border-radius: 4px;
    padding: 6px 12px;
    color: var(--muted);
    cursor: pointer;
    font-size: 13px;
    backdrop-filter: blur(6px);
  }
  .page {
    max-width: 1180px;
    margin: 0 auto;
    padding: 26px max(18px, env(safe-area-inset-right)) 72px max(18px, env(safe-area-inset-left));
    display: grid;
    /* minmax(0, …) so no child's minimum width can stretch the page past the screen */
    grid-template-columns: minmax(0, 1fr);
    gap: 26px;
  }
  .controls {
    container: controls / inline-size;
    display: flex;
    align-items: flex-end;
    justify-content: space-between;
    gap: 14px 24px;
    flex-wrap: wrap;
    border-bottom: 1px solid var(--line);
  }
  .routes {
    display: flex;
    gap: 26px;
    max-width: 100%;
    overflow-x: auto;
    scrollbar-width: none;
  }
  .routes button {
    flex: none;
    display: inline-flex;
    align-items: baseline;
    gap: 8px;
    padding: 0 0 12px;
    border: 0;
    border-bottom: 3px solid transparent;
    margin-bottom: -1px;
    background: none;
    color: var(--dim);
    cursor: pointer;
    transition: color 0.15s ease, border-color 0.15s ease;
  }
  .routes button:hover {
    color: var(--muted);
  }
  .routes button.active {
    color: var(--fg);
    border-bottom-color: var(--red);
  }
  .r-name {
    font-family: var(--display);
    font-weight: 800;
    font-size: 22px;
    letter-spacing: 0.06em;
    text-transform: uppercase;
  }
  .r-count {
    font-size: 12px;
    font-weight: 650;
    font-variant-numeric: tabular-nums;
  }
  .controls :global(.playlist) {
    padding-bottom: 12px;
  }
  /* Narrow: the three routes share the full width instead of scrolling sideways. */
  @container controls (max-width: 680px) {
    .routes {
      width: 100%;
      gap: 10px;
    }
    .routes button {
      flex: 1 1 0;
      min-width: 0;
      justify-content: center;
    }
    .r-name {
      font-size: 16px;
      line-height: 1.05;
      text-align: center;
      white-space: normal;
      text-wrap: balance;
    }
    .r-count {
      display: none;
    }
  }
  .board {
    position: relative;
    display: grid;
    grid-template-columns: minmax(0, 1fr);
  }
  .message {
    display: grid;
    justify-items: center;
    gap: 10px;
    max-width: 420px;
    margin: 0 auto;
    padding: 22vh 18px;
    text-align: center;
    color: var(--muted);
  }
  .message h1 {
    margin: 0;
    font-family: var(--display);
    font-weight: 800;
    text-transform: uppercase;
    color: var(--fg);
  }
  .loading {
    font-family: var(--display);
    font-weight: 800;
    font-size: 20px;
    letter-spacing: 0.24em;
    text-transform: uppercase;
    animation: breathe 1.4s ease-in-out infinite;
  }
  @keyframes breathe {
    50% {
      opacity: 0.35;
    }
  }
</style>
