import type { FranchiseChoice, PackSummary, PackTitles, PathState, PlaylistSyncResult, RouteSummary, SeerrStatus } from './types';

// The app is served at <jellyfin>/Doomsday/. Everything before /Doomsday is the server's base URL
// (which may include a reverse-proxy prefix like /jellyfin). In `vite dev` it's the dev origin.
export let serverBase: string = (() => {
  const i = location.pathname.toLowerCase().indexOf('/doomsday');
  return location.origin + (i >= 0 ? location.pathname.slice(0, i) : '');
})();

/** Jellyfin web client's API client, present when we run inside the web app. */
interface JellyfinApiClient {
  serverAddress(): string;
  accessToken(): string;
  getCurrentUserId(): string;
}

export function jellyfinApiClient(): JellyfinApiClient | null {
  const c = (window as unknown as { ApiClient?: JellyfinApiClient }).ApiClient;
  return c && typeof c.accessToken === 'function' ? c : null;
}

/** Inside the web client, talk to the server it's connected to. */
export let embedded = false;

export function configureEmbedded(): void {
  embedded = true;
  const c = jellyfinApiClient();
  if (c) serverBase = c.serverAddress().replace(/\/$/, '');
}

const CLIENT = 'Doomsday';
const VERSION = '2.0.0';

function deviceId(): string {
  const key = 'doomsday_device_id';
  try {
    let id = localStorage.getItem(key);
    if (!id) {
      id = crypto.randomUUID();
      localStorage.setItem(key, id);
    }
    return id;
  } catch {
    return 'doomsday-web';
  }
}

export function authHeader(token?: string): string {
  const parts = [`Client="${CLIENT}"`, `Device="Browser"`, `DeviceId="${deviceId()}"`, `Version="${VERSION}"`];
  if (token) parts.push(`Token="${token}"`);
  return `MediaBrowser ${parts.join(', ')}`;
}

export class HttpError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export async function request<T>(path: string, init: RequestInit & { token?: string } = {}): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set('Authorization', authHeader(init.token));
  if (init.body && !headers.has('Content-Type')) headers.set('Content-Type', 'application/json');
  const res = await fetch(serverBase + path, { ...init, headers });
  if (!res.ok) throw new HttpError(res.status, `${init.method ?? 'GET'} ${path} failed (${res.status})`);
  const text = await res.text();
  return (text ? JSON.parse(text) : undefined) as T;
}

export const api = {
  me: (token: string) =>
    request<{ UserId: string; Name: string; CanManageCollections?: boolean; CanRequest?: boolean }>('/Doomsday/api/me', { token }),
  packs: (token: string) => request<PackSummary[]>('/Doomsday/api/packs', { token }),
  franchises: (token: string) => request<FranchiseChoice>('/Doomsday/api/me/franchises', { token }),
  setFranchises: (token: string, packs: string[]) =>
    request<void>('/Doomsday/api/me/franchises', { token, method: 'PUT', body: JSON.stringify({ Packs: packs }) }),
  titles: (token: string, pack: string) => request<PackTitles>(`/Doomsday/api/packs/${encodeURIComponent(pack)}/titles`, { token }),
  saveOwnRoute: (token: string, pack: string, route: { Name: string; Base?: string; Keys: string[] }) =>
    request<RouteSummary>(`/Doomsday/api/me/packs/${encodeURIComponent(pack)}/route`, { token, method: 'PUT', body: JSON.stringify(route) }),
  deleteOwnRoute: (token: string, pack: string) =>
    request<void>(`/Doomsday/api/me/packs/${encodeURIComponent(pack)}/route`, { token, method: 'DELETE' }),
  setWatched: (token: string, pack: string, key: string, watched: boolean) =>
    request<void>(`/Doomsday/api/me/packs/${encodeURIComponent(pack)}/titles/${encodeURIComponent(key)}/watched`, {
      token,
      method: watched ? 'PUT' : 'DELETE',
    }),
  requestStatus: (token: string, pack: string, key: string) =>
    request<SeerrStatus>(`/Doomsday/api/me/packs/${encodeURIComponent(pack)}/titles/${encodeURIComponent(key)}/request`, { token }),
  requestTitle: (token: string, pack: string, key: string) =>
    request<SeerrStatus>(`/Doomsday/api/me/packs/${encodeURIComponent(pack)}/titles/${encodeURIComponent(key)}/request`, {
      token,
      method: 'POST',
    }),
  route: (token: string, pack: string, route: string) =>
    request<PathState>(`/Doomsday/api/packs/${encodeURIComponent(pack)}/routes/${encodeURIComponent(route)}`, { token }),
  syncPlaylist: (token: string, pack: string, route: string) =>
    request<PlaylistSyncResult>(`/Doomsday/api/packs/${encodeURIComponent(pack)}/routes/${encodeURIComponent(route)}/playlist`, {
      token,
      method: 'POST',
    }),
  syncCollection: (token: string, pack: string, route: string) =>
    request<PlaylistSyncResult>(`/Doomsday/api/packs/${encodeURIComponent(pack)}/routes/${encodeURIComponent(route)}/collection`, {
      token,
      method: 'POST',
    }),
};

/** Link to a playlist or collection (or any item) in Jellyfin's web client. */
export function playlistUrl(playlistId: string): string {
  return itemUrl(playlistId);
}

/** Poster URL for an owned item. The image endpoint needs no auth, so plain <img> works. */
export function posterUrl(itemId: string, width = 180): string {
  return `${serverBase}/Items/${itemId}/Images/Primary?fillWidth=${width}&quality=85`;
}

/** Link to the item in Jellyfin's web client. */
export function itemUrl(itemId: string): string {
  // Inside the web client, stay in the app with a hash route instead of reloading it.
  if (embedded) return `#/details?id=${itemId}`;
  return `${serverBase}/web/#/details?id=${itemId}`;
}

/** Jellyfin's home screen, for the standalone page's way back. */
export function homeUrl(): string {
  return `${serverBase}/web/`;
}
