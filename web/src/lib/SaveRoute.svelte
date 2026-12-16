<script lang="ts">
  import { api, playlistUrl } from './api';
  import type { PlaylistSyncResult } from './types';

  let {
    token,
    packId,
    routeId,
    owned,
    custom = false,
  }: { token: string; packId: string; routeId: string; owned: number; custom?: boolean } = $props();

  type Kind = 'playlist' | 'collection';
  let busy = $state<Kind | null>(null);
  let saved = $state<{ kind: Kind; result: PlaylistSyncResult } | null>(null);
  let error = $state<string | null>(null);
  let canCollect = $state(false);

  // Collections are shared by the whole server, so only people who may manage them get the button.
  $effect(() => {
    api.me(token).then((me) => (canCollect = me.CanManageCollections === true), () => (canCollect = false));
  });

  // A different route means a different playlist and collection; clear the last result.
  $effect(() => {
    void routeId;
    saved = null;
    error = null;
  });

  async function save(kind: Kind) {
    busy = kind;
    error = null;
    try {
      const result = kind === 'playlist' ? await api.syncPlaylist(token, packId, routeId) : await api.syncCollection(token, packId, routeId);
      saved = { kind, result };
    } catch {
      error = `Couldn’t save the ${kind}. Try again.`;
    } finally {
      busy = null;
    }
  }

  const done = (kind: Kind) => saved?.kind === kind && saved.result.Outcome !== 'nothingOwned';
  const empty = 'Nothing on this route is in your library yet';
</script>

<div class="save">
  <div class="buttons">
    <button class="btn" onclick={() => save('playlist')} disabled={busy !== null || owned === 0} title={owned === 0 ? empty : 'A private playlist that plays this route in order'}>
      <svg viewBox="0 0 20 20" width="16" height="16" aria-hidden="true">
        <path d="M3 5h10M3 10h10M3 15h6M15 12v6M12 15h6" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" />
      </svg>
      {busy === 'playlist' ? 'Saving…' : done('playlist') ? 'Update playlist' : 'Save as playlist'}
    </button>
    <!-- Collections are shared by the server, so a person's own order only makes a playlist. -->
    {#if canCollect && !custom}
      <button class="btn" onclick={() => save('collection')} disabled={busy !== null || owned === 0} title={owned === 0 ? empty : 'A collection everyone on this server can browse, in this order'}>
        <svg viewBox="0 0 20 20" width="16" height="16" aria-hidden="true">
          <path d="M4 4h8v12H4zM14 6h2v10h-2" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" />
        </svg>
        {busy === 'collection' ? 'Saving…' : done('collection') ? 'Update collection' : 'Save as collection'}
      </button>
    {/if}
  </div>
  <p class="note" aria-live="polite">
    {#if error}
      <span class="err">{error}</span>
    {:else if saved?.result.Outcome === 'nothingOwned'}
      {empty}.
    {:else if saved && saved.result.PlaylistId}
      {saved.result.Outcome === 'created' ? 'Saved' : 'Updated'} <a href={playlistUrl(saved.result.PlaylistId)} target="_top">{saved.result.Name}</a>
      · {saved.result.ItemCount} items.
      {saved.kind === 'playlist' ? 'It plays in order on any Jellyfin app.' : 'It’s in this order in Jellyfin’s web app for everyone on the server; some apps re-sort collections, so use the playlist to watch in order.'}
    {:else}
      Watch this route in order on your TV, phone, or any Jellyfin app.
    {/if}
  </p>
</div>

<style>
  .save {
    display: flex;
    align-items: center;
    gap: 12px;
    flex-wrap: wrap;
  }
  .buttons {
    display: flex;
    gap: 8px;
    flex-wrap: wrap;
  }
  .btn {
    min-height: 36px;
    padding: 0 14px;
    font-size: 14px;
  }
  .note {
    margin: 0;
    flex: 1 1 220px;
    min-width: 0;
    color: var(--muted);
    font-size: 13px;
  }
  .err {
    color: var(--danger);
  }
</style>
