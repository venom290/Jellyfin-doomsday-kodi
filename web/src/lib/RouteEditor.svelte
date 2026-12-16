<script lang="ts">
  import { flushSync, onDestroy, onMount, tick } from 'svelte';
  import { flip } from 'svelte/animate';
  import { api } from './api';
  import { lockedPosterUrl } from './art';
  import { portal } from './portal';
  import type { PackSummary, PackTitle, RouteSummary } from './types';

  // Someone's own watch order for a franchise: drag titles (or use the arrow keys on a handle),
  // take some out, put others in, and start over from any of the pack's routes.
  let {
    token,
    pack,
    startFrom,
    custom,
    onsaved,
    ondeleted,
    onclose,
  }: {
    token: string;
    pack: PackSummary;
    /** The pack route to start from when there's no order of their own yet. */
    startFrom: string;
    /** Their existing order, if any. */
    custom?: RouteSummary;
    onsaved: () => void;
    ondeleted: () => void;
    onclose: () => void;
  } = $props();

  const MAX_NAME = 40;
  const packRoutes = $derived(pack.Routes.filter((r) => !r.Custom));

  let titles = $state<Record<string, PackTitle>>({});
  let routeKeys = $state<Record<string, string[]>>({});
  let order = $state<string[]>([]);
  let name = $state('My order');
  let base = $state<string | undefined>(undefined);
  let phase = $state<'loading' | 'ready' | 'saving' | 'error'>('loading');
  let error = $state<string | null>(null);
  let announce = $state('');
  let confirmDelete = $state(false);
  let dirty = $state(false);

  const left = $derived(Object.values(titles).filter((t) => !order.includes(t.Key)));

  onMount(async () => {
    try {
      const data = await api.titles(token, pack.Id);
      titles = Object.fromEntries(data.Titles.map((t) => [t.Key, t]));
      routeKeys = data.Routes;
      if (custom && data.Mine?.length) {
        order = data.Mine;
        name = custom.Name;
        base = custom.Base;
      } else {
        base = routeKeys[startFrom] ? startFrom : packRoutes[0]?.Id;
        order = [...(routeKeys[base!] ?? data.Titles.map((t) => t.Key))];
      }
      phase = 'ready';
    } catch {
      phase = 'error';
      error = 'Couldn’t load the titles. Try again.';
    }
  });

  function label(key: string) {
    const t = titles[key];
    return t ? `${t.Title} (${t.Year})` : key;
  }

  function meta(t: PackTitle) {
    const parts = [String(t.Year)];
    if (t.Seasons?.length) parts.push(`Season ${t.Seasons.join(', ')}`);
    else if (t.Type === 'tv') parts.push('Series');
    if (t.Group) parts.push(t.Group);
    return parts.join(' · ');
  }

  function setOrder(next: string[]) {
    order = next;
    dirty = true;
  }

  function moveTo(from: number, to: number) {
    if (to < 0 || to >= order.length || from === to) return;
    const next = [...order];
    const [key] = next.splice(from, 1);
    next.splice(to, 0, key);
    setOrder(next);
  }

  function remove(key: string) {
    setOrder(order.filter((k) => k !== key));
    announce = `Took out ${label(key)}.`;
  }

  async function add(key: string) {
    setOrder([...order, key]);
    announce = `Added ${label(key)} at the end, number ${order.length}.`;
    await tick();
    listEl?.querySelector<HTMLElement>(`[data-key="${CSS.escape(key)}"]`)?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  }

  function startOver(routeId: string) {
    if (!routeKeys[routeId]) return;
    setOrder([...routeKeys[routeId]]);
    base = routeId;
    announce = `Started over from ${pack.Routes.find((r) => r.Id === routeId)?.Name ?? routeId}.`;
  }

  // Arrow keys on a handle move that title; Home and End send it to either end.
  async function onHandleKey(e: KeyboardEvent, key: string) {
    const i = order.indexOf(key);
    const to = { ArrowUp: i - 1, ArrowDown: i + 1, Home: 0, End: order.length - 1 }[e.key];
    if (to === undefined) return;
    e.preventDefault();
    moveTo(i, Math.max(0, Math.min(order.length - 1, to)));
    announce = `${label(key)}, number ${order.indexOf(key) + 1} of ${order.length}.`;
    await tick();
    listEl?.querySelector<HTMLElement>(`[data-key="${CSS.escape(key)}"] .handle`)?.focus();
  }

  // Pointer dragging (mouse, pen and touch). The row follows the pointer; it swaps with a
  // neighbour once the pointer passes that neighbour's middle, and the list scrolls near its edges.
  let listEl = $state<HTMLOListElement>();
  let scroller = $state<HTMLDivElement>();
  let dragKey = $state<string | null>(null);
  let dragOffset = $state(0);
  let anchor = 0;
  let pointerY = 0;
  let frame = 0;

  function rowOf(key: string) {
    return listEl?.querySelector<HTMLElement>(`[data-key="${CSS.escape(key)}"]`) ?? null;
  }

  function onPointerDown(e: PointerEvent, key: string) {
    if (e.button !== 0) return;
    e.preventDefault();
    (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
    dragKey = key;
    anchor = pointerY = e.clientY;
    dragOffset = 0;
    frame = requestAnimationFrame(autoScroll);
  }

  function onPointerMove(e: PointerEvent) {
    if (dragKey === null) return;
    pointerY = e.clientY;
    follow();
  }

  function onPointerUp() {
    if (dragKey === null) return;
    const key = dragKey;
    dragKey = null;
    dragOffset = 0;
    cancelAnimationFrame(frame);
    announce = `${label(key)}, number ${order.indexOf(key) + 1} of ${order.length}.`;
  }

  function follow() {
    const key = dragKey!;
    for (;;) {
      const i = order.indexOf(key);
      const row = rowOf(key);
      if (!row) break;
      const down = pointerY > anchor;
      const neighbour = rowOf(order[down ? i + 1 : i - 1] ?? '');
      if (!neighbour) break;
      const r = neighbour.getBoundingClientRect();
      const middle = r.top + r.height / 2;
      if (down ? pointerY < middle : pointerY > middle) break;
      // Swap, then move the anchor by however far the row moved, so it stays under the pointer.
      const before = row.getBoundingClientRect().top - dragOffset;
      flushSync(() => moveTo(i, down ? i + 1 : i - 1));
      anchor += row.getBoundingClientRect().top - dragOffset - before;
    }
    dragOffset = pointerY - anchor;
  }

  function autoScroll() {
    if (dragKey === null || !scroller) return;
    const r = scroller.getBoundingClientRect();
    const edge = 56;
    const speed = pointerY < r.top + edge ? -(r.top + edge - pointerY) : pointerY > r.bottom - edge ? pointerY - (r.bottom - edge) : 0;
    if (speed !== 0) {
      const before = scroller.scrollTop;
      scroller.scrollTop += Math.max(-18, Math.min(18, speed / 3));
      anchor -= scroller.scrollTop - before;
      follow();
    }
    frame = requestAnimationFrame(autoScroll);
  }

  onDestroy(() => cancelAnimationFrame(frame));

  async function save() {
    phase = 'saving';
    error = null;
    try {
      await api.saveOwnRoute(token, pack.Id, { Name: name.trim() || 'My order', Base: base, Keys: order });
      onsaved();
    } catch {
      phase = 'ready';
      error = 'Couldn’t save your order. Try again.';
    }
  }

  async function deleteOrder() {
    phase = 'saving';
    try {
      await api.deleteOwnRoute(token, pack.Id);
      ondeleted();
    } catch {
      phase = 'ready';
      error = 'Couldn’t delete your order. Try again.';
    }
  }

  function close() {
    if (dirty && phase === 'ready' && !confirm('Leave without saving your order?')) return;
    onclose();
  }
</script>

<svelte:window onkeydown={(e) => e.key === 'Escape' && dragKey === null && close()} />

<div class="layer" use:portal>
<div class="scrim" onclick={close} aria-hidden="true"></div>
<div class="sheet" role="dialog" aria-modal="true" aria-labelledby="dd-order-title">
  <header>
    <p class="eyebrow">{pack.ShortName} · your order</p>
    <h2 id="dd-order-title">{custom ? 'Edit your order' : 'Make your own order'}</h2>
    <p class="lede">Disagree with the guides? Drag titles into the order you want, take out what you’d skip, and add what’s missing. Your order gets its own tab and playlist; nobody else sees it.</p>
    <div class="fields">
      <label class="field name">
        <span>Name</span>
        <input bind:value={name} maxlength={MAX_NAME} placeholder="My order" oninput={() => (dirty = true)} />
      </label>
      <label class="field">
        <span>Start over from</span>
        <select
          value=""
          disabled={phase !== 'ready'}
          onchange={(e) => {
            const el = e.currentTarget;
            startOver(el.value);
            el.value = '';
          }}
        >
          <option value="" disabled>Pick a route…</option>
          {#each packRoutes as r (r.Id)}
            <option value={r.Id}>{r.Name}</option>
          {/each}
        </select>
      </label>
    </div>
  </header>

  <div class="scroller" bind:this={scroller}>
    {#if phase === 'loading'}
      <p class="status">Loading titles…</p>
    {:else if phase === 'error' && !order.length}
      <p class="status err">{error}</p>
    {:else}
      <ol class="list" bind:this={listEl} aria-label="Your order, {order.length} titles">
        {#each order as key, i (key)}
          {@const t = titles[key]}
          <li
            data-key={key}
            class:dragging={dragKey === key}
            style={dragKey === key ? `transform: translateY(${dragOffset}px)` : undefined}
            animate:flip={{ duration: dragKey === key ? 0 : 160 }}
          >
            <button
              class="handle"
              aria-label="Move {label(key)}, number {i + 1}. Use the arrow keys."
              onpointerdown={(e) => onPointerDown(e, key)}
              onpointermove={onPointerMove}
              onpointerup={onPointerUp}
              onpointercancel={onPointerUp}
              onkeydown={(e) => onHandleKey(e, key)}
            >
              <svg viewBox="0 0 12 20" width="12" height="20" aria-hidden="true">
                {#each [4, 10, 16] as y (y)}<circle cx="3" cy={y} r="1.6" /><circle cx="9" cy={y} r="1.6" />{/each}
              </svg>
            </button>
            <span class="num">{i + 1}</span>
            {#if t}
              <img src={lockedPosterUrl(t.Type, t.Tmdb)} alt="" loading="lazy" draggable="false" />
              <span class="text">
                <span class="title">{t.Title}</span>
                <span class="meta">{meta(t)}</span>
              </span>
            {/if}
            <button class="icon" aria-label="Take out {label(key)}" title="Take out" onclick={() => remove(key)} disabled={order.length === 1}>
              <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true"><path d="M3 3l10 10M13 3L3 13" stroke="currentColor" stroke-width="2" stroke-linecap="round" /></svg>
            </button>
          </li>
        {/each}
      </ol>

      {#if left.length}
        <section class="left" aria-labelledby="dd-left">
          <h3 id="dd-left">Not in your order <span>{left.length}</span></h3>
          <ul>
            {#each left as t (t.Key)}
              <li>
                <img src={lockedPosterUrl(t.Type, t.Tmdb)} alt="" loading="lazy" />
                <span class="text">
                  <span class="title">{t.Title}</span>
                  <span class="meta">{meta(t)}</span>
                </span>
                <button class="icon add" aria-label="Add {label(t.Key)}" title="Add at the end" onclick={() => add(t.Key)}>
                  <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true"><path d="M8 2v12M2 8h12" stroke="currentColor" stroke-width="2" stroke-linecap="round" /></svg>
                </button>
              </li>
            {/each}
          </ul>
        </section>
      {/if}
    {/if}
  </div>

  <footer>
    {#if error && order.length}<p class="err">{error}</p>{/if}
    {#if custom}
      {#if confirmDelete}
        <span class="confirm">
          Delete “{custom.Name}”?
          <button class="btn danger" onclick={deleteOrder} disabled={phase === 'saving'}>Delete</button>
          <button class="btn" onclick={() => (confirmDelete = false)}>Keep</button>
        </span>
      {:else}
        <button class="link" onclick={() => (confirmDelete = true)} disabled={phase !== 'ready'}>Delete my order</button>
      {/if}
    {/if}
    <span class="spacer"></span>
    <button class="btn" onclick={close}>Cancel</button>
    <button class="btn primary" onclick={save} disabled={phase !== 'ready' || order.length === 0}>
      {phase === 'saving' ? 'Saving…' : 'Save order'}
    </button>
  </footer>
  <p class="sr" aria-live="polite">{announce}</p>
</div>
</div>

<style>
  .layer {
    position: relative;
    z-index: 10000;
  }
  .scrim {
    position: fixed;
    inset: 0;
    z-index: 1000;
    background: rgba(0, 0, 0, 0.72);
    backdrop-filter: blur(3px);
  }
  .sheet {
    position: fixed;
    z-index: 1001;
    inset: max(4vh, 16px) 50% auto;
    transform: translateX(-50%);
    width: min(720px, calc(100vw - 24px));
    max-height: calc(100dvh - 2 * max(4vh, 16px));
    display: grid;
    grid-template-rows: auto minmax(0, 1fr) auto;
    border: 1px solid var(--line-strong);
    border-top: 3px solid var(--red);
    border-radius: var(--radius);
    background: var(--ink-2);
    box-shadow: 0 30px 80px rgba(0, 0, 0, 0.7);
    overflow: hidden;
  }
  header {
    display: grid;
    gap: 8px;
    padding: 20px 22px 16px;
    border-bottom: 1px solid var(--line);
  }
  h2 {
    margin: 0;
    font-family: var(--display);
    font-weight: 800;
    font-size: 30px;
    line-height: 1;
    text-transform: uppercase;
  }
  .lede {
    margin: 0;
    color: var(--muted);
    font-size: 14px;
  }
  .fields {
    display: flex;
    flex-wrap: wrap;
    gap: 10px 14px;
    margin-top: 4px;
  }
  .field {
    display: grid;
    gap: 4px;
    flex: 1 1 180px;
    font-size: 12px;
    font-weight: 650;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    color: var(--dim);
  }
  .field.name {
    flex-grow: 2;
  }
  input,
  select {
    min-height: 40px;
    padding: 0 12px;
    border: 1px solid var(--line-strong);
    border-radius: 4px;
    background: var(--ink);
    color: var(--fg);
    font: inherit;
    font-size: 15px;
    letter-spacing: 0;
    text-transform: none;
  }
  input:focus,
  select:focus {
    outline: none;
    border-color: var(--red);
  }
  .scroller {
    overflow-y: auto;
    overscroll-behavior: contain;
    padding: 12px 14px 18px;
  }
  .status {
    padding: 40px 0;
    text-align: center;
    color: var(--muted);
  }
  .list,
  .left ul {
    display: grid;
    gap: 6px;
    margin: 0;
    padding: 0;
    list-style: none;
  }
  .list li,
  .left li {
    position: relative;
    display: flex;
    align-items: center;
    gap: 10px;
    min-height: 62px;
    padding: 5px 8px 5px 4px;
    border: 1px solid var(--line);
    border-radius: 4px;
    background: var(--ink-3);
  }
  .list li.dragging {
    z-index: 2;
    border-color: var(--red);
    background: #222226;
    box-shadow: 0 14px 30px rgba(0, 0, 0, 0.6);
  }
  .handle {
    flex: none;
    display: grid;
    place-items: center;
    width: 34px;
    align-self: stretch;
    border: 0;
    border-radius: 3px;
    background: none;
    color: var(--dim);
    cursor: grab;
    touch-action: none;
  }
  .handle svg {
    fill: currentColor;
  }
  .handle:hover,
  .handle:focus-visible,
  .dragging .handle {
    color: var(--fg);
  }
  .dragging .handle {
    cursor: grabbing;
  }
  .num {
    flex: none;
    width: 2ch;
    text-align: right;
    font-family: var(--display);
    font-weight: 800;
    font-size: 18px;
    color: var(--muted);
    font-variant-numeric: tabular-nums;
  }
  img {
    flex: none;
    width: 34px;
    height: 51px;
    border-radius: 2px;
    object-fit: cover;
    background: var(--ink);
    user-select: none;
  }
  .text {
    display: grid;
    min-width: 0;
    flex: 1;
  }
  .title {
    overflow: hidden;
    white-space: nowrap;
    text-overflow: ellipsis;
    font-weight: 600;
  }
  .meta {
    overflow: hidden;
    white-space: nowrap;
    text-overflow: ellipsis;
    color: var(--muted);
    font-size: 12.5px;
  }
  .icon {
    flex: none;
    display: grid;
    place-items: center;
    width: 36px;
    height: 36px;
    border: 1px solid transparent;
    border-radius: 4px;
    background: none;
    color: var(--muted);
    cursor: pointer;
  }
  .icon:hover:not(:disabled) {
    border-color: var(--line-strong);
    color: var(--fg);
  }
  .icon:disabled {
    opacity: 0.3;
    cursor: default;
  }
  .icon.add {
    color: var(--fg);
    border-color: var(--line-strong);
  }
  .left {
    margin-top: 22px;
  }
  .left h3 {
    margin: 0 0 8px;
    font-family: var(--display);
    font-weight: 800;
    font-size: 16px;
    letter-spacing: 0.14em;
    text-transform: uppercase;
    color: var(--muted);
  }
  .left h3 span {
    color: var(--dim);
  }
  .left li {
    padding-left: 10px;
    background: transparent;
    border-style: dashed;
  }
  .left img {
    opacity: 0.7;
  }
  footer {
    display: flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 10px;
    padding: 14px 18px max(14px, env(safe-area-inset-bottom));
    border-top: 1px solid var(--line);
    background: var(--ink-2);
  }
  footer .btn {
    min-height: 40px;
    padding: 0 16px;
    font-size: 15px;
  }
  .btn.danger {
    border-color: var(--danger);
    color: var(--danger);
  }
  .spacer {
    flex: 1;
  }
  .link {
    border: 0;
    background: none;
    padding: 0;
    color: var(--muted);
    text-decoration: underline;
    cursor: pointer;
    font-size: 14px;
  }
  .confirm {
    display: inline-flex;
    align-items: center;
    flex-wrap: wrap;
    gap: 8px;
    font-size: 14px;
  }
  .err {
    flex-basis: 100%;
    margin: 0;
    color: var(--danger);
    font-size: 14px;
  }
  .sr {
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip-path: inset(50%);
    white-space: nowrap;
  }
  @media (max-width: 560px) {
    .sheet {
      inset: auto 0 0;
      transform: none;
      width: 100%;
      max-height: 94dvh;
      border-radius: 10px 10px 0 0;
    }
    header {
      padding: 16px 16px 12px;
    }
    .lede {
      display: none;
    }
    .scroller {
      padding: 10px 8px 14px;
    }
    .num {
      display: none;
    }
  }
  @media (prefers-reduced-motion: reduce) {
    .list li {
      transition: none;
    }
  }
</style>
