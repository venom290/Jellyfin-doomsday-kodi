import { mount, unmount } from 'svelte';
// Fonts are bundled, so the server never calls out to a font CDN.
import '@fontsource/big-shoulders-display/latin-700';
import '@fontsource/big-shoulders-display/latin-800';
import '@fontsource-variable/inter/wght';
import './app.css';
import App from './App.svelte';
import { configureEmbedded } from './lib/api';

export interface MountOptions {
  /** Running inside Jellyfin's web client (via Plugin Pages) instead of on its own page. */
  embedded?: boolean;
  /** Open this franchise (pack id), e.g. from a franchise's own menu link. */
  pack?: string;
}

const instances = new WeakMap<Element, ReturnType<typeof mount>>();

/** Mounts the app into `target`. Safe to call again on the same or a new element. */
function mountDoomsday(target: HTMLElement, opts: MountOptions = {}) {
  const previous = instances.get(target);
  if (previous) void unmount(previous);
  if (opts.embedded) configureEmbedded();
  target.classList.add('doomsday-root');
  if (opts.embedded) target.classList.add('doomsday-embedded');
  instances.set(target, mount(App, { target, props: { embedded: !!opts.embedded, pack: opts.pack } }));
}

declare global {
  interface Window {
    Doomsday?: { mount: typeof mountDoomsday };
  }
}

// The embed fragment imports this module once, then calls Doomsday.mount on every visit,
// because a module only runs on its first import.
window.Doomsday = { mount: mountDoomsday };

const standalone = document.getElementById('app');
if (standalone) {
  document.body.classList.add('doomsday-standalone');
  mountDoomsday(standalone);
}
