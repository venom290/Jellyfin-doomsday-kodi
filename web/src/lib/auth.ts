import { api, HttpError, jellyfinApiClient, request, serverBase } from './api';
import type { Session } from './types';

const SAVED_KEY = 'doomsday_session';

function read(key: string): string | null {
  try {
    return localStorage.getItem(key);
  } catch {
    return null;
  }
}

/**
 * Tokens we can try without asking the user, best first:
 * 1. Our own saved session (from an earlier Quick Connect or password sign-in).
 * 2. The Jellyfin web client's saved session. Same origin, so its localStorage is readable.
 *    This key isn't a public contract, so it's a convenience only.
 */
function candidates(): Session[] {
  const out: Session[] = [];
  try {
    const saved = JSON.parse(read(SAVED_KEY) ?? 'null') as Session | null;
    if (saved?.token) out.push({ ...saved, source: 'saved' });
  } catch {
    /* ignore */
  }
  try {
    const creds = JSON.parse(read('jellyfin_credentials') ?? '{}') as {
      Servers?: { AccessToken?: string; UserId?: string; ManualAddress?: string; LocalAddress?: string; RemoteAddress?: string }[];
    };
    const servers = (creds.Servers ?? []).filter((s) => s.AccessToken);
    const here = servers.find((s) => [s.ManualAddress, s.LocalAddress, s.RemoteAddress].some((a) => a && serverBase.startsWith(a)));
    for (const s of here ? [here, ...servers.filter((x) => x !== here)] : servers) {
      out.push({ token: s.AccessToken!, userId: s.UserId, source: 'web-client' });
    }
  } catch {
    /* ignore */
  }
  return out;
}

/** Returns a working session without user input, or null if the user needs to sign in. */
export async function restoreSession(): Promise<Session | null> {
  // Inside the web client (Plugin Pages): use its live session directly.
  const client = jellyfinApiClient();
  if (client?.accessToken()) {
    const me = await api.me(client.accessToken());
    return { token: client.accessToken(), userId: me.UserId, userName: me.Name, source: 'jellyfin-app' };
  }

  for (const c of candidates()) {
    try {
      const me = await api.me(c.token);
      return { ...c, userId: me.UserId, userName: me.Name };
    } catch (e) {
      if (!(e instanceof HttpError && e.status === 401)) throw e;
    }
  }
  return null;
}

export function saveSession(s: Session): void {
  try {
    localStorage.setItem(SAVED_KEY, JSON.stringify({ token: s.token, userId: s.userId, userName: s.userName, source: s.source }));
  } catch {
    /* private mode: session lasts for this page only */
  }
}

export function signOut(): void {
  try {
    localStorage.removeItem(SAVED_KEY);
  } catch {
    /* ignore */
  }
}

interface AuthResult {
  AccessToken: string;
  User: { Id: string; Name: string };
}

const toSession = (r: AuthResult, source: Session['source']): Session => ({
  token: r.AccessToken,
  userId: r.User.Id,
  userName: r.User.Name,
  source,
});

export async function quickConnectEnabled(): Promise<boolean> {
  try {
    return await request<boolean>('/QuickConnect/Enabled');
  } catch {
    return false;
  }
}

/**
 * Quick Connect: show `code`, the user approves it in any signed-in Jellyfin app,
 * and we poll until it's authorized. Call `cancel()` to stop polling.
 */
export async function startQuickConnect(onCode: (code: string) => void): Promise<{ result: Promise<Session>; cancel: () => void }> {
  const init = await request<{ Secret: string; Code: string }>('/QuickConnect/Initiate', { method: 'POST' });
  onCode(init.Code);
  let cancelled = false;
  const result = (async () => {
    const deadline = Date.now() + 10 * 60_000;
    while (!cancelled && Date.now() < deadline) {
      await new Promise((r) => setTimeout(r, 3000));
      const state = await request<{ Authenticated: boolean }>(`/QuickConnect/Connect?secret=${encodeURIComponent(init.Secret)}`);
      if (state.Authenticated) {
        const auth = await request<AuthResult>('/Users/AuthenticateWithQuickConnect', {
          method: 'POST',
          body: JSON.stringify({ Secret: init.Secret }),
        });
        return toSession(auth, 'quick-connect');
      }
    }
    throw new Error(cancelled ? 'cancelled' : 'The code expired. Start again for a new one.');
  })();
  return { result, cancel: () => (cancelled = true) };
}

export async function signInWithPassword(username: string, password: string): Promise<Session> {
  const auth = await request<AuthResult>('/Users/AuthenticateByName', {
    method: 'POST',
    body: JSON.stringify({ Username: username, Pw: password }),
  });
  return toSession(auth, 'password');
}
