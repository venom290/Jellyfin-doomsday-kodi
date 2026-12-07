import { defineConfig } from 'vite';
import { svelte } from '@sveltejs/vite-plugin-svelte';

// The build is embedded in the plugin DLL and served from /Doomsday/, so asset URLs are relative.
// `npm run dev` proxies Jellyfin calls to the dev server from dev/docker-compose.yml.
const jellyfin = process.env.JELLYFIN_URL ?? 'http://localhost:8097';

export default defineConfig({
  plugins: [svelte()],
  base: './',
  build: {
    outDir: '../src/Jellyfin.Plugin.Doomsday/Web',
    emptyOutDir: true,
    assetsDir: 'assets',
  },
  server: {
    proxy: Object.fromEntries(
      ['/Doomsday/api', '/QuickConnect', '/Users', '/Items', '/System'].map((p) => [p, { target: jellyfin, changeOrigin: true }]),
    ),
  },
});
