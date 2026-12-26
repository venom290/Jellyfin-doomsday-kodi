<script lang="ts">
  // A franchise's emblem (web/public/emblems), drawn in its accent colour through a CSS mask so one
  // SVG works at any size and colour. Doomsday's mask, or game-icons.net icons (see emblems/CREDITS.md).
  import { serverBase } from './api';

  let { emblem = 'mask', color = 'currentColor', size = 28 }: { emblem?: string; color?: string; size?: number } = $props();
  const url = $derived(`url("${serverBase}/Doomsday/emblems/${encodeURIComponent(emblem)}.svg")`);
</script>

<span class="emblem" aria-hidden="true" style:width="{size}px" style:height="{size}px" style:background-color={color} style:--mask={url}></span>

<style>
  .emblem {
    display: inline-block;
    flex: none;
    -webkit-mask: var(--mask) center / contain no-repeat;
    mask: var(--mask) center / contain no-repeat;
  }
</style>
