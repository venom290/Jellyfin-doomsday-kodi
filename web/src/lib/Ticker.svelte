<script lang="ts">
  import Countdown from './Countdown.svelte';
  import { formatDate } from './phases';
  import type { Finale } from './types';

  // A marquee strip for the finale: the one place Doom green lives.
  let { finale }: { finale: Finale } = $props();
</script>

<!-- The section is the size container; the panel inside it changes layout (an element can't
     query its own size). -->
<section class="ticker-wrap" aria-label="Countdown to {finale.Title}">
<div class="ticker">
  <div class="copy">
    <p class="kicker">The final stop</p>
    <p class="title">{finale.Title}</p>
    <p class="date">{finale.Streaming ? 'Streaming' : 'In theaters'} {formatDate(finale.ReleaseDate)}</p>
  </div>
  <div class="clock"><Countdown date={finale.ReleaseDate} title={finale.Title} /></div>
</div>
</section>

<style>
  .ticker-wrap {
    container: ticker / inline-size;
  }
  .ticker {
    position: relative;
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(0, 1.1fr);
    align-items: center;
    gap: 18px 28px;
    padding: 22px 26px;
    border-radius: var(--radius);
    background:
      var(--halftone) 0 0 / 7px 7px,
      linear-gradient(100deg, #07170f 0%, #0b2618 55%, #0a0a0b 100%);
    border: 1px solid rgba(92, 227, 154, 0.3);
    overflow: hidden;
  }
  .ticker::before {
    /* fade the halftone toward the clock */
    content: '';
    position: absolute;
    inset: 0;
    background: linear-gradient(90deg, transparent 30%, rgba(10, 10, 11, 0.85));
    pointer-events: none;
  }
  .copy,
  .clock {
    position: relative;
    min-width: 0;
  }
  .kicker {
    margin: 0;
    font-family: var(--display);
    font-weight: 800;
    font-size: 14px;
    letter-spacing: 0.22em;
    text-transform: uppercase;
    color: var(--doom);
  }
  .title {
    margin: 2px 0 0;
    font-family: var(--display);
    font-weight: 800;
    font-size: clamp(30px, 4.6vw, 48px);
    line-height: 0.92;
    text-transform: uppercase;
    text-wrap: balance;
  }
  .date {
    margin: 6px 0 0;
    color: var(--muted);
    font-size: 14px;
  }
  .clock {
    justify-self: end;
    width: 100%;
    max-width: 460px;
  }
  .clock :global(.num) {
    background: rgba(0, 0, 0, 0.55);
    border-color: rgba(92, 227, 154, 0.25);
    border-radius: 4px;
  }
  .clock :global(.lead .num) {
    color: var(--doom);
    border-color: rgba(92, 227, 154, 0.55);
    text-shadow: none;
  }
  @container ticker (max-width: 620px) {
    .ticker {
      grid-template-columns: minmax(0, 1fr);
    }
    .clock {
      justify-self: stretch;
      max-width: none;
    }
  }
  @media (max-width: 480px) {
    .ticker {
      padding: 18px 16px;
    }
  }
</style>
