<script lang="ts">
  import { onDestroy, onMount } from 'svelte';
  import { quickConnectEnabled, signInWithPassword, startQuickConnect } from './auth';
  import Emblem from './Emblem.svelte';
  import type { Session } from './types';

  let { onsignedin }: { onsignedin: (s: Session) => void } = $props();

  let qcAvailable = $state<boolean | null>(null);
  let code = $state<string | null>(null);
  let error = $state<string | null>(null);
  let showPassword = $state(false);
  let username = $state('');
  let password = $state('');
  let busy = $state(false);
  let cancel: (() => void) | null = null;

  onMount(async () => {
    qcAvailable = await quickConnectEnabled();
    if (!qcAvailable) showPassword = true;
  });
  onDestroy(() => cancel?.());

  async function quickConnect() {
    error = null;
    busy = true;
    try {
      const qc = await startQuickConnect((c) => (code = c));
      cancel = qc.cancel;
      onsignedin(await qc.result);
    } catch (e) {
      if ((e as Error).message !== 'cancelled') error = (e as Error).message;
      code = null;
    } finally {
      busy = false;
    }
  }

  async function submitPassword(e: SubmitEvent) {
    e.preventDefault();
    error = null;
    busy = true;
    try {
      onsignedin(await signInWithPassword(username, password));
    } catch {
      error = 'That username and password didn’t work.';
    } finally {
      busy = false;
    }
  }
</script>

<section class="login">
  <div class="mark"><Emblem size={84} /></div>
  <p class="eyebrow">Doomsday</p>
  <h1>Your road to the finale</h1>
  <p class="lede">Sign in with your Jellyfin account. The map lights up with what you own and what you’ve watched.</p>

  {#if code}
    <div class="code" aria-live="polite">
      <span class="label">Your code</span>
      <span class="digits">{code}</span>
      <p>Open Jellyfin on any signed-in device, go to <strong>Settings → Quick Connect</strong>, and enter this code.</p>
      <p class="waiting">Waiting for approval…</p>
    </div>
  {:else if qcAvailable}
    <button class="btn primary" onclick={quickConnect} disabled={busy}>Sign in with Quick Connect</button>
    {#if !showPassword}
      <button class="link" onclick={() => (showPassword = true)}>Use a password instead</button>
    {/if}
  {/if}

  {#if showPassword && !code}
    <form onsubmit={submitPassword}>
      <label for="username">Username</label>
      <input id="username" autocomplete="username" bind:value={username} required />
      <label for="password">Password</label>
      <input id="password" type="password" autocomplete="current-password" bind:value={password} />
      <button class="btn primary" type="submit" disabled={busy}>Sign in</button>
    </form>
  {/if}

  {#if error}<p class="error" role="alert">{error}</p>{/if}
</section>

<style>
  .login {
    max-width: 420px;
    margin: 12vh auto 0;
    padding: 0 max(16px, env(safe-area-inset-left));
    display: grid;
    gap: 14px;
    text-align: center;
  }
  .mark {
    justify-self: center;
    margin-bottom: 6px;
  }
  h1 {
    font-family: var(--display);
    font-weight: 800;
    font-size: clamp(36px, 8vw, 52px);
    line-height: 0.95;
    text-transform: uppercase;
    margin: 0;
  }
  .lede {
    color: var(--muted);
    margin: 0 0 8px;
  }
  .code {
    display: grid;
    gap: 6px;
    padding: 20px;
    border-radius: var(--radius);
    background: var(--panel);
    border: 1px solid var(--line-strong);
  }
  .label {
    font-size: 12px;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: var(--muted);
  }
  .digits {
    font-family: var(--mono);
    font-size: 40px;
    letter-spacing: 0.2em;
    color: var(--green);
  }
  .code p {
    margin: 0;
    color: var(--muted);
    font-size: 14px;
  }
  .waiting {
    animation: pulse 1.6s ease-in-out infinite;
  }
  @keyframes pulse {
    50% {
      opacity: 0.4;
    }
  }
  form {
    display: grid;
    gap: 8px;
    text-align: left;
  }
  label {
    font-size: 13px;
    color: var(--muted);
  }
  input {
    min-height: 42px;
    padding: 0 12px;
    border-radius: 10px;
    border: 1px solid var(--line);
    background: rgba(255, 255, 255, 0.04);
    color: var(--fg);
    font: inherit;
  }
  form .btn {
    margin-top: 8px;
  }
  .link {
    background: none;
    border: 0;
    color: var(--muted);
    text-decoration: underline;
    cursor: pointer;
  }
  .error {
    color: var(--danger);
    margin: 0;
  }
</style>
