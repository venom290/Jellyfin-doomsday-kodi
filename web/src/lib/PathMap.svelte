<script lang="ts">
  import { posterUrl } from './api';
  import { lockedPosterUrl } from './art';
  import type { NodeState } from './types';

  // One stretch of road: the titles of a single chapter, winding down the page.
  let {
    nodes,
    offset = 0,
    nextUpKey,
    selectedKey,
    continues = false,
    onselect,
  }: {
    nodes: NodeState[];
    /** Index of the first node on the whole route, so the curve and tilt continue across chapters. */
    offset?: number;
    nextUpKey?: string;
    selectedKey?: string | null;
    /** The road keeps going past this chapter (draw a tail toward the next one). */
    continues?: boolean;
    onselect: (n: NodeState) => void;
  } = $props();

  let width = $state(900);

  interface Placed {
    node: NodeState;
    i: number;
    x: number;
    y: number;
    tilt: number;
    labelLeft: boolean;
    lines: string[];
  }

  const layout = $derived.by(() => {
    // No floor above the smallest phones; the board must never be wider than its box.
    const w = Math.max(240, Math.min(width, 1100));
    const mobile = w < 600;
    const tw = mobile ? 76 : 112;
    const th = tw * 1.5;
    const step = mobile ? 168 : 206;
    const cx = w / 2;
    const amp = mobile ? w * 0.2 : Math.min(w * 0.26, 270);
    const top = 34 + th / 2;

    const placed: Placed[] = nodes.map((node, k) => {
      const i = offset + k;
      const x = cx + amp * Math.sin(i * 0.78);
      const labelLeft = x > cx;
      const room = labelLeft ? x - tw / 2 - 18 : w - (x + tw / 2 + 18);
      return {
        node,
        i,
        x,
        y: top + k * step,
        tilt: (i % 2 ? 1 : -1) * (mobile ? 1.5 : 2.5),
        labelLeft,
        lines: wrap(node.Title, Math.max(9, Math.floor(room / (mobile ? 8.4 : 11)))),
      };
    });

    const pts = placed.map((p) => [p.x, p.y] as [number, number]);
    // Lead in from the top edge, and out the bottom if the road continues.
    const start: [number, number] = [pts[0][0], 0];
    const lastY = pts[pts.length - 1][1];
    const h = lastY + th / 2 + (continues ? 60 : 40);
    const end: [number, number] | null = continues ? [cx + amp * Math.sin((offset + nodes.length) * 0.78), h] : null;
    const all = [start, ...pts, ...(end ? [end] : [])];

    let lastWatched = -1;
    placed.forEach((p, k) => p.node.Status === 'watched' && (lastWatched = k));
    const everything = lastWatched === placed.length - 1;

    return {
      w,
      h,
      mobile,
      tw,
      th,
      placed,
      road: smooth(all),
      // Lit from the top through the last watched stop (and onward if the whole chapter is done).
      lit: lastWatched >= 0 ? smooth(everything ? all : all.slice(0, lastWatched + 2)) : '',
    };
  });

  // Catmull-Rom spline through the stops, as cubic Béziers.
  function smooth(pts: [number, number][]): string {
    if (pts.length < 2) return '';
    let d = `M${pts[0][0].toFixed(1)},${pts[0][1].toFixed(1)}`;
    for (let i = 0; i < pts.length - 1; i++) {
      const p0 = pts[Math.max(0, i - 1)];
      const p1 = pts[i];
      const p2 = pts[i + 1];
      const p3 = pts[Math.min(pts.length - 1, i + 2)];
      const c1 = [p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6];
      const c2 = [p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6];
      d += ` C${c1[0].toFixed(1)},${c1[1].toFixed(1)} ${c2[0].toFixed(1)},${c2[1].toFixed(1)} ${p2[0].toFixed(1)},${p2[1].toFixed(1)}`;
    }
    return d;
  }

  function wrap(title: string, max: number): string[] {
    const words = title.split(' ');
    const lines: string[] = [];
    let line = '';
    for (const word of words) {
      if ((line + ' ' + word).trim().length > max && line) {
        lines.push(line);
        line = word;
      } else line = (line + ' ' + word).trim();
    }
    if (line) lines.push(line);
    if (lines.length > 3) return [lines[0], lines[1], lines.slice(2).join(' ').slice(0, max - 1) + '…'];
    return lines;
  }

  const statusText: Record<NodeState['Status'], string> = {
    watched: 'Watched',
    inProgress: 'In progress',
    owned: 'Ready',
    missing: 'Not in library',
  };

  function key(e: KeyboardEvent, n: NodeState) {
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      onselect(n);
    }
  }
</script>

<div class="map" bind:clientWidth={width}>
  <svg
    viewBox="0 0 {layout.w} {layout.h}"
    width={layout.w}
    height={layout.h}
    role="group"
    aria-label="{nodes.length} stops"
    class:mobile={layout.mobile}
  >
    <defs>
      <clipPath id="dd-tile" clipPathUnits="objectBoundingBox">
        <rect width="1" height="1" rx="0.05" ry="0.034" />
      </clipPath>
      <pattern id="dd-dots" width="6" height="6" patternUnits="userSpaceOnUse">
        <circle cx="3" cy="3" r="0.9" fill="rgba(0,0,0,0.35)" />
      </pattern>
      <linearGradient id="dd-shade" x1="0" y1="0" x2="0" y2="1">
        <stop offset="0.6" stop-color="#000" stop-opacity="0" />
        <stop offset="1" stop-color="#000" stop-opacity="0.6" />
      </linearGradient>
      <filter id="dd-shadow" x="-40%" y="-40%" width="180%" height="180%">
        <feDropShadow dx="0" dy="12" stdDeviation="10" flood-color="#000" flood-opacity="0.7" />
      </filter>
    </defs>

    <path class="road-edge" d={layout.road} />
    <path class="road" d={layout.road} />
    <path class="road-dash" d={layout.road} />
    {#if layout.lit}<path class="road-lit" d={layout.lit} />{/if}

    {#each layout.placed as p (p.node.Key)}
      {@const n = p.node}
      {@const next = n.Key === nextUpKey}
      <g
        class="stop {n.Status}"
        class:next
        class:selected={n.Key === selectedKey}
        style="--delay: {Math.min(p.i - offset, 10) * 45}ms"
        transform="translate({p.x},{p.y})"
        role="button"
        tabindex="0"
        aria-label="{n.Title} ({n.Year}), {statusText[n.Status]}{next ? ', up next' : ''}"
        onclick={() => onselect(n)}
        onkeydown={(e) => key(e, n)}
      >
        <g class="tile" transform="rotate({p.tilt}) scale({next ? 1.12 : 1})">
          <rect class="card" x={-layout.tw / 2} y={-layout.th / 2} width={layout.tw} height={layout.th} rx="5" filter="url(#dd-shadow)" />
          {#if n.ItemId && n.Status !== 'missing'}
            <image
              href={posterUrl(n.ItemId, layout.mobile ? 160 : 240)}
              x={-layout.tw / 2}
              y={-layout.th / 2}
              width={layout.tw}
              height={layout.th}
              preserveAspectRatio="xMidYMid slice"
              clip-path="url(#dd-tile)"
            />
            <rect x={-layout.tw / 2} y={-layout.th / 2} width={layout.tw} height={layout.th} rx="5" fill="url(#dd-shade)" />
          {:else if n.MarkedWatched}
            <!-- Not in the library but seen elsewhere: the poster in full colour, no lock. -->
            <image
              href={lockedPosterUrl(n.Type, n.Tmdb)}
              x={-layout.tw / 2}
              y={-layout.th / 2}
              width={layout.tw}
              height={layout.th}
              preserveAspectRatio="xMidYMid slice"
              clip-path="url(#dd-tile)"
            />
            <rect x={-layout.tw / 2} y={-layout.th / 2} width={layout.tw} height={layout.th} rx="5" fill="url(#dd-shade)" />
          {:else}
            <!-- Not in the library: the real poster, drained of colour, under halftone and a lock. -->
            <image
              class="locked-art"
              href={lockedPosterUrl(n.Type, n.Tmdb)}
              x={-layout.tw / 2}
              y={-layout.th / 2}
              width={layout.tw}
              height={layout.th}
              preserveAspectRatio="xMidYMid slice"
              clip-path="url(#dd-tile)"
            />
            <rect x={-layout.tw / 2} y={-layout.th / 2} width={layout.tw} height={layout.th} rx="5" fill="url(#dd-dots)" />
            <g class="locked">
              <circle r="19" />
              <path d="M-6,-3 v-4.5 a6,6 0 0 1 12,0 v4.5 M-9,-3 h18 v13 h-18 z" />
            </g>
          {/if}
          {#if n.Status === 'inProgress' && n.Episodes && n.Episodes.Owned > 0}
            <rect class="prog-track" x={-layout.tw / 2} y={layout.th / 2 - 5} width={layout.tw} height="5" />
            <rect class="prog" x={-layout.tw / 2} y={layout.th / 2 - 5} width={Math.max(6, layout.tw * (n.Episodes.Watched / n.Episodes.Owned))} height="5" />
          {/if}
          <rect class="frame" x={-layout.tw / 2} y={-layout.th / 2} width={layout.tw} height={layout.th} rx="5" />
          {#if n.Status === 'watched'}
            <g class="seal" transform="translate({layout.tw / 2 - 2},{-layout.th / 2 + 2})">
              <circle r="13" />
              <path d="M-5.5,0 l3.8,4 l7.5,-8.5" />
            </g>
          {/if}
          {#if next}
            <g class="ribbon" transform="translate({-layout.tw / 2},{-layout.th / 2 - 22})">
              <rect width={layout.tw} height="20" />
              <text x={layout.tw / 2} y="14.5" text-anchor="middle">{n.Status === 'inProgress' ? 'CONTINUE' : 'UP NEXT'}</text>
            </g>
          {/if}
        </g>

        <g class="label" transform="translate({p.labelLeft ? -(layout.tw / 2 + 18) : layout.tw / 2 + 18},{-((p.lines.length - 1) * (layout.mobile ? 17 : 23)) / 2 - 6})">
          {#each p.lines as line, li (li)}
            <text class="title" text-anchor={p.labelLeft ? 'end' : 'start'} y={li * (layout.mobile ? 17 : 23)}>{line}</text>
          {/each}
          <text class="meta" text-anchor={p.labelLeft ? 'end' : 'start'} y={p.lines.length * (layout.mobile ? 17 : 23) + 2}>
            {n.Year}{n.Type === 'tv' ? ' · Series' : ''} · {statusText[n.Status]}
          </text>
        </g>
      </g>
    {/each}
  </svg>
</div>

<style>
  .map {
    width: 100%;
    display: flex;
    justify-content: center;
    overflow: hidden;
  }
  svg {
    max-width: 100%;
    height: auto;
    overflow: visible;
  }

  .road-edge,
  .road,
  .road-dash,
  .road-lit {
    fill: none;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  .road-edge {
    stroke: #000;
    stroke-width: 34;
  }
  .road {
    stroke: #1d1d20;
    stroke-width: 26;
  }
  .road-dash {
    stroke: rgba(255, 255, 255, 0.35);
    stroke-width: 2.5;
    stroke-dasharray: 12 14;
  }
  .road-lit {
    stroke: var(--red);
    stroke-width: 6;
    stroke-dasharray: 6000;
    animation: draw 1.4s ease-out both;
  }
  .mobile .road-edge {
    stroke-width: 24;
  }
  .mobile .road {
    stroke-width: 18;
  }
  @keyframes draw {
    from {
      stroke-dashoffset: 6000;
    }
  }

  .stop {
    cursor: pointer;
    outline: none;
    animation: rise 0.5s ease-out both;
    animation-delay: var(--delay);
  }
  @keyframes rise {
    from {
      opacity: 0;
      translate: 0 14px;
    }
  }
  .tile {
    transition: transform 0.2s ease;
  }
  .stop:hover .tile,
  .stop:focus-visible .tile {
    transform: scale(1.06);
  }
  .card {
    fill: #141416;
  }
  .frame {
    fill: none;
    stroke: rgba(255, 255, 255, 0.14);
    stroke-width: 1.5;
  }
  .stop.owned .frame {
    stroke: rgba(255, 255, 255, 0.4);
  }
  .stop.watched .frame {
    stroke: #fff;
    stroke-width: 3;
  }
  .stop.inProgress .frame,
  .stop.next .frame {
    stroke: var(--red);
    stroke-width: 3.5;
  }
  .stop.missing .frame {
    stroke-dasharray: 4 4;
  }
  .stop.selected .frame,
  .stop:focus-visible .frame {
    stroke: #fff;
    stroke-width: 3.5;
  }
  .stop.owned image {
    filter: saturate(0.9);
  }
  .locked-art {
    filter: grayscale(1) brightness(0.7) contrast(1.05);
    transition: filter 0.25s ease;
  }
  .stop.missing:hover .locked-art,
  .stop.missing:focus-visible .locked-art {
    filter: grayscale(1) brightness(0.9) contrast(1.05);
  }
  .locked circle {
    fill: rgba(10, 10, 11, 0.78);
    stroke: rgba(255, 255, 255, 0.35);
    stroke-width: 1.5;
  }
  .locked path {
    fill: none;
    stroke: #fff;
    stroke-width: 2.2;
    stroke-linejoin: round;
  }
  .prog-track {
    fill: rgba(0, 0, 0, 0.7);
  }
  .prog {
    fill: var(--red);
  }
  .seal circle {
    fill: #fff;
    stroke: #000;
    stroke-width: 2.5;
  }
  .seal path {
    fill: none;
    stroke: #000;
    stroke-width: 3;
    stroke-linecap: round;
    stroke-linejoin: round;
  }
  .ribbon rect {
    fill: var(--red);
  }
  .ribbon text {
    font: 800 14px var(--display);
    letter-spacing: 0.18em;
    fill: #fff;
  }

  .label .title {
    font-family: var(--display);
    font-weight: 800;
    font-size: 23px;
    text-transform: uppercase;
    letter-spacing: 0.01em;
    fill: var(--fg);
  }
  .mobile .label .title {
    font-size: 17px;
  }
  .stop.missing .label .title {
    fill: var(--dim);
  }
  .label .meta {
    font: 700 13px var(--display);
    letter-spacing: 0.1em;
    text-transform: uppercase;
    fill: var(--muted);
  }
  .stop.inProgress .label .meta,
  .stop.next .label .meta {
    fill: var(--red);
  }
</style>
