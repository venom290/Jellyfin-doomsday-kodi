// Artwork URLs. Everything comes from the user's own Jellyfin library (TMDB metadata), so the
// repo ships no studio art. Jellyfin's image endpoints need no auth, so plain <img> works.
import { serverBase } from './api';
import type { Character, NodeState } from './types';

export const backdropUrl = (itemId: string, width = 1920) =>
  `${serverBase}/Items/${itemId}/Images/Backdrop/0?fillWidth=${width}&quality=82`;

export const logoUrl = (itemId: string, width = 800) => `${serverBase}/Items/${itemId}/Images/Logo?fillWidth=${width}&quality=90`;

/** Poster for a title that isn't in the library, cached by the plugin (from TMDB via Jellyfin). */
export const lockedPosterUrl = (type: 'movie' | 'tv', tmdb: number) => `${serverBase}/Doomsday/api/art/poster/${type}/${tmdb}`;

/** Backdrop for a title that isn't in the library, cached by the plugin (from TMDB via Jellyfin). */
export const lockedBackdropUrl = (type: 'movie' | 'tv', tmdb: number) => `${serverBase}/Doomsday/api/art/backdrop/${type}/${tmdb}`;

/** A backdrop for a title: the library's own when you have it, else the plugin's TMDB copy. */
export const sceneUrl = (n: NodeState, width = 1920) =>
  n.ItemId && n.Art?.Backdrop ? backdropUrl(n.ItemId, width) : lockedBackdropUrl(n.Type, n.Tmdb);

export const personUrl = (personId: string, width = 160) =>
  `${serverBase}/Items/${personId}/Images/Primary?fillWidth=${width}&quality=85`;

/** Artwork a pack curates from TMDB (e.g. the finale's backdrop), cached by the plugin. */
export const curatedArtUrl = (file: string) => `${serverBase}/Doomsday/api/art/tmdb/${file}`;

/**
 * Portrait: the pack's curated image (a character in costume) when it has one, else the library's
 * photo of the actor, else the plugin's cached TMDB headshot.
 */
export const characterPhotoUrl = (c: Character, width = 160) =>
  c.Image
    ? curatedArtUrl(c.Image)
    : c.PersonId
      ? personUrl(c.PersonId, width)
      : `${serverBase}/Doomsday/api/art/person/${c.ActorSlug}`;

export interface Debut {
  character: Character;
  node: NodeState;
}

/** Debuts in the given titles, in route order then billing order. */
export const debutsIn = (nodes: NodeState[]): Debut[] =>
  nodes.flatMap((node) => (node.Introduces ?? []).map((character) => ({ character, node })));
