/**
 * Moves an overlay (a dialog and its scrim) to the end of <body>. Inside Jellyfin's web client
 * the app sits in Jellyfin's page, whose stacking puts Jellyfin's own header above anything the
 * app draws, however high its z-index; at the top level the overlay covers the whole window.
 * The new parent carries the app's root class and theme, so the app's styles still apply.
 */
export function portal(node: HTMLElement) {
  const host = document.createElement('div');
  host.className = 'doomsday-root doomsday-portal';
  const theme = node.parentElement?.closest<HTMLElement>('.app')?.getAttribute('style');
  if (theme) host.setAttribute('style', theme);
  document.body.appendChild(host);
  host.appendChild(node);
  return {
    destroy() {
      host.remove();
    },
  };
}
