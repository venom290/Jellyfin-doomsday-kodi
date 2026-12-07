<script lang="ts">
  // Original mark for the finale: an iron gate with a green core. Deliberately not any studio's art.
  let { size = 120, glow = true }: { size?: number; glow?: boolean } = $props();
</script>

<svg class="emblem" class:glow width={size} height={size} viewBox="0 0 120 120" aria-hidden="true">
  <defs>
    <linearGradient id="emblem-iron" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#3a4b50" />
      <stop offset="1" stop-color="#151f22" />
    </linearGradient>
    <radialGradient id="emblem-core" cx="0.5" cy="0.5" r="0.5">
      <stop offset="0" stop-color="#d6ffe9" />
      <stop offset="0.35" stop-color="#42e39b" />
      <stop offset="1" stop-color="#0e5a3c" stop-opacity="0" />
    </radialGradient>
  </defs>
  <path d="M60 6 L106 30 V68 C106 92 86 108 60 116 C34 108 14 92 14 68 V30 Z" fill="url(#emblem-iron)" stroke="#5c7378" stroke-width="2" />
  <path d="M60 18 L94 36 V66 C94 84 80 96 60 103 C40 96 26 84 26 66 V36 Z" fill="none" stroke="#2a393d" stroke-width="2" />
  <path d="M40 48 H80 M40 60 H80 M44 72 H76" stroke="#0b1214" stroke-width="5" stroke-linecap="round" />
  <circle cx="60" cy="60" r="26" fill="url(#emblem-core)" />
  <circle cx="60" cy="60" r="7" fill="#eafff4" />
</svg>

<style>
  .emblem {
    display: block;
    overflow: visible;
  }
  .glow {
    filter: drop-shadow(0 0 18px rgba(66, 227, 155, 0.55));
  }
</style>
