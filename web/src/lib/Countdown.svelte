<script lang="ts">
  import { onDestroy } from 'svelte';

  // Counts down to local midnight at the start of the release date (the viewer's own time zone).
  let { date, title }: { date: string; title: string } = $props();

  const target = $derived(new Date(date + 'T00:00:00').getTime());
  let now = $state(Date.now());
  const timer = setInterval(() => (now = Date.now()), 1000);
  onDestroy(() => clearInterval(timer));

  const left = $derived(Math.max(0, target - now));
  const parts = $derived([
    { label: 'Days', short: 'Days', value: Math.floor(left / 86_400_000) },
    { label: 'Hours', short: 'Hrs', value: Math.floor(left / 3_600_000) % 24 },
    { label: 'Minutes', short: 'Min', value: Math.floor(left / 60_000) % 60 },
    { label: 'Seconds', short: 'Sec', value: Math.floor(left / 1000) % 60 },
  ]);
  const released = $derived(left === 0);

  // Screen readers get a calm summary that changes once a minute, not every second.
  const spoken = $derived(
    released ? `${title} is out now` : `${parts[0].value} days, ${parts[1].value} hours and ${parts[2].value} minutes until ${title}`,
  );
  const pad = (n: number) => String(n).padStart(2, '0');
</script>

<!-- Tiles size to this element's own width (a CSS container), so the clock always fits its panel. -->
<div class="clock" role="timer" aria-label={spoken}>
  {#if released}
    <p class="out">Out now</p>
  {:else}
    <div class="row">
      {#each parts as p, i (p.label)}
        <div class="unit" class:lead={i === 0} aria-hidden="true">
          <span class="num">
            {#key p.value}<span class="digits">{i === 0 ? p.value : pad(p.value)}</span>{/key}
          </span>
          <span class="label"><span class="long">{p.label}</span><span class="short">{p.short}</span></span>
        </div>
        {#if i < parts.length - 1}<span class="sep" aria-hidden="true">:</span>{/if}
      {/each}
    </div>
  {/if}
</div>

<style>
  .clock {
    container-type: inline-size;
    width: 100%;
    max-width: 440px;
  }
  .row {
    display: flex;
    align-items: flex-start;
    gap: clamp(3px, 1.6cqi, 8px);
  }
  .unit {
    flex: 1 1 0;
    min-width: 0;
    display: grid;
    gap: 6px;
  }
  .num {
    display: grid;
    place-items: center;
    padding: 0.14em 0 0.08em;
    border-radius: clamp(8px, 2.6cqi, 12px);
    background: rgba(0, 0, 0, 0.35);
    border: 1px solid rgba(66, 227, 155, 0.18);
    font-family: var(--display);
    font-weight: 800;
    /* ~11% of the clock's width per tile, between phone and desktop sizes */
    font-size: clamp(22px, 11.5cqi, 52px);
    line-height: 1;
    font-variant-numeric: tabular-nums;
    color: var(--fg);
    overflow: hidden;
  }
  .lead .num {
    color: var(--green);
    border-color: rgba(66, 227, 155, 0.45);
    text-shadow: 0 0 22px var(--glow);
  }
  .digits {
    display: block;
    animation: tick 0.35s ease-out;
  }
  @keyframes tick {
    from {
      transform: translateY(-35%);
      opacity: 0;
    }
  }
  .label {
    text-align: center;
    font-size: clamp(9px, 2.4cqi, 11px);
    font-weight: 700;
    letter-spacing: 0.12em;
    text-transform: uppercase;
    color: var(--muted);
    white-space: nowrap;
  }
  .short {
    display: none;
  }
  .sep {
    flex: none;
    font-family: var(--display);
    font-weight: 800;
    font-size: clamp(18px, 8cqi, 40px);
    line-height: 1.3;
    color: var(--dim);
  }
  .out {
    margin: 0;
    font-family: var(--display);
    font-weight: 800;
    font-size: clamp(40px, 16cqi, 72px);
    line-height: 0.9;
    text-transform: uppercase;
    color: var(--green);
    text-shadow: 0 0 28px var(--glow);
  }
  /* Narrow panels: drop the colons and use short labels. */
  @container (max-width: 340px) {
    .sep {
      display: none;
    }
    .long {
      display: none;
    }
    .short {
      display: inline;
    }
    .label {
      letter-spacing: 0.08em;
    }
  }
</style>
