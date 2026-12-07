<script lang="ts">
  import { api, playlistUrl } from './api';
  import type { PlaylistSyncResult } from './types';

  let { token, packId, routeId, owned }: { token: string; packId: string; routeId: string; owned: number } = $props();

  let busy = $state(false);
  let result = $state<PlaylistSyncResult | null>(null);
  let error = $state<string | null>(null);

  // A different route means a different playlist; clear the last result.
  $effect(() => {
    void routeId;
    result = null;
    error = null;
  });

  async function sync() {
    busy = true;
    error = null;
    try {
      result = await api.syncPlaylist(token, packId, routeId);
    } catch {
      error = 'Couldn’t save the playlist. Try again.';
    } finally {
      busy = false;
    }
  }
</script>

<div class="playlist">
  <button class="btn" onclick={sync} disabled={busy || owned === 0} title={owned === 0 ? 'Nothing on this route is in your library yet' : ''}>
    <svg viewBox="0 0 20 20" width="16" height="16" aria-hidden="true">
      <path d="M3 5h10M3 10h10M3 15h6M15 12v6M12 15h6" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" />
    </svg>
    {busy ? 'Saving…' : result && result.Outcome !== 'nothingOwned' ? 'Update playlist' : 'Save as playlist'}
  </button>
  <p class="note" aria-live="polite">
    {#if error}
      <span class="err">{error}</span>
    {:else if result?.Outcome === 'nothingOwned'}
      Nothing on this route is in your library yet.
    {:else if result && result.PlaylistId}
      {result.Outcome === 'created' ? 'Saved' : 'Updated'} <a href={playlistUrl(result.PlaylistId)} target="_top">{result.Name}</a>
      · {result.ItemCount} items. It plays in order on any Jellyfin app.
    {:else}
      Plays this route in order on your TV, phone, or any Jellyfin app.
    {/if}
  </p>
</div>

<style>
  .playlist {
    display: flex;
    align-items: center;
    gap: 12px;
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
