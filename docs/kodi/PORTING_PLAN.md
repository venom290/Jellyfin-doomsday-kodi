# Doomsday for Kodi — Porting Plan

**Target device:** NVIDIA SHIELD TV Pro (Android TV 11, arm64, Kodi from Google Play)
**Owner's setup (confirmed 2026-12-07):** Jellyfin server **12.4**; Kodi on the SHIELD runs **Jellyfin for Kodi** (`plugin.video.jellyfin`) with library sync, plus the **Kodi Sync Queue** server plugin. Kodi **21.3** on the SHIELD; Jellyfin for Kodi connects over plain **HTTP on the LAN**. Still to record in spike S0: Jellyfin for Kodi version and its sync mode (add-on paths or native/direct paths).
**Upstream:** [tjklint/jellyfin-doomsday](https://github.com/tjklint/jellyfin-doomsday) @ `27f6331` (v1.0.1), GPL-3.0
**This repo:** `Jellyfin-doomsday-kodi` (private), a clone of upstream with full history; upstream is tracked as the `upstream` remote
**Status:** Implementation under way (graphic-first MVP; see `kodi/`, `kodi/INSTALL.md`). Revised after an independent review (see [Review changes](#review-changes-independent-review-pass)).
**Written:** 2026-12-07. *Avengers: Doomsday* comes out **2026-12-18, 11 days from now**; see §15.1 for the fast-track slice.

---

## Table of contents

1. [Summary and key decisions](#1-summary-and-key-decisions)
2. [Sources reviewed and the author's intent](#2-sources-reviewed-and-the-authors-intent)
3. [Upstream feature inventory (parity checklist)](#3-upstream-feature-inventory-parity-checklist)
4. [Target platform: SHIELD TV Pro and Kodi constraints](#4-target-platform-shield-tv-pro-and-kodi-constraints)
5. [Architecture](#5-architecture)
6. [Visual design translation](#6-visual-design-translation)
7. [Screen-by-screen specification](#7-screen-by-screen-specification)
8. [Navigation and remote control](#8-navigation-and-remote-control)
9. [Authentication and session](#9-authentication-and-session)
10. [Playback and watch-state sync](#10-playback-and-watch-state-sync)
11. [Data, caching and performance](#11-data-caching-and-performance)
12. [Repository layout and build pipeline](#12-repository-layout-and-build-pipeline)
13. [Testing strategy](#13-testing-strategy)
14. [SHIELD development loop and deployment](#14-shield-development-loop-and-deployment)
15. [Phased delivery and acceptance criteria](#15-phased-delivery-and-acceptance-criteria)
16. [Risks and mitigations](#16-risks-and-mitigations)
17. [Open questions for the owner](#17-open-questions-for-the-owner)
18. [Licensing, attribution and content rules](#18-licensing-attribution-and-content-rules)
19. [Appendices](#19-appendices)
20. [Review changes (independent review pass)](#review-changes-independent-review-pass)

---

## 1. Summary and key decisions

Upstream Doomsday is a **Jellyfin server plugin (C#/.NET 10)** with a **Svelte 5 web app** served at `/Doomsday/`. The server does the hard work: it matches pack titles to the library by TMDB id, reads each user's watch data, caches artwork, and writes playlists. The web app draws a cinematic, phase-by-phase "road" of posters, plus a hero, a countdown, character debuts and a finale.

The port is a **Kodi add-on (`script.doomsday`) with a custom full-screen skin**. It talks to the **upstream plugin's existing JSON API**, so the business logic is reused rather than rewritten, and watch status stays in Jellyfin, where every client sees it.

On the owner's SHIELD, **Jellyfin for Kodi already syncs the library and reports playback to Jellyfin**. The add-on uses that for playback when it can (D6). It still makes its own HTTP calls to `/Doomsday/api/*`: Jellyfin for Kodi does not proxy API calls for other add-ons. Doomsday only borrows its server address and sign-in, and plays the Kodi library items it has synced.

| # | Decision | Why |
|---|----------|-----|
| D1 | **Thin Kodi client over the upstream `/Doomsday/api/*` endpoints.** The MVP works with the unmodified upstream plugin 1.0.1. | No duplicated matching or status logic. Progress stays per Jellyfin user, "on any client" (the author's core promise). Upstream pack updates flow through automatically. |
| D2 | **Custom `WindowXML` skin at 1080p (`resources/skins/Default/1080i`).** No plain Kodi directory listings for the main experience. | Only a custom window can reproduce the road, hero, countdown and finale. Kodi scales 1080p to the SHIELD's 4K output. |
| D3 | **Display typography is pre-rendered to PNG at build time** (Big Shoulders Display). Body text uses the active skin's font. | Kodi add-ons can only use the active skin's fonts (expected; spike S4 confirms). The pack is static, so every title, phase, character name and UI word can be rendered ahead of time. Digits come from sprite sheets. Cost: display text is English only and tied to the pack version the build saw (§12.4). |
| D4 | **The map is generated per route as static controls at exact positions** (one generated window XML per route, model **M1** in §6.4), with the road pre-rendered as per-row strips. *Changed in review:* the original plan put chapter headers, stops and the finale in one Kodi `list` with a different item layout per row and 16 "lane" copies of each stop. | Kodi cannot draw vectors. A Kodi list uses **one** item layout for every item: `<itemlayout condition>` picks a layout for the whole container, not per item, so rows of different heights in one list are not possible (§4.2 item 4). The route order is fixed in the pack, so every stop's position can be generated ahead of time. This also removes lane quantization. The lane list survives as fallback model **M2**. Spike S5 decides, and runs first. |
| D5 | **Greyscale is a must-have**, delivered by a spike-decided method: (a) Pillow on the device, (b) small additive endpoints in this repo's server plugin, (c) a dimmed fallback. | Greyed-out titles and characters are central to the author's design. Kodi's GUI cannot desaturate images. |
| D6 | **Playback goes through Jellyfin for Kodi when it is detected and has synced the item** (play the Kodi library item; that add-on reports progress to Jellyfin). **Built-in "Direct" playback** (stream from Jellyfin and report progress ourselves) is the fallback for items it has not synced, and for setups without it. A JellyCon adapter stays optional. *Changed in review:* Direct was the default and the adapters were opt-in. | The owner already runs Jellyfin for Kodi with library sync against a 12.4 server, so it is proven in this setup. It gives the user their normal player behaviour (direct paths or the add-on's own stream handling, subtitles, skip segments) and removes the two riskiest pieces of new code from the critical path: authenticated stream URLs (R1) and our own progress reporter (R8). Direct stays so the add-on does not depend on another add-on's internals. |
| D7 | **Use only the `Authorization: MediaBrowser …, Token="…"` header.** In Direct mode, stream URLs carry it with Kodi's `url|Header=value` syntax (spike S1 verifies). | Jellyfin 12 removed the legacy `X-Emby-Token` and `api_key` style authentication (see §9.4). |
| D8 | **Remote-first interaction**: focus replaces hover, Left/Right jumps between chapters, Play plays, Back steps out. | The SHIELD remote has a D-pad and no pointer. |
| D9 | **Pure logic in plain Python modules tested with `pytest` off-device**, with a thin Kodi layer on top. | Fast tests, and the logic can be ported faithfully from the TypeScript and C# it replaces. |
| D10 | *(added in review)* **A small background service (`xbmc.service`) owns everything that must outlive the window**: the Direct-mode progress reporter, the retry queue, and the "refresh the map after playback" signal. | A `plugin://` resolve call ends as soon as it returns the URL, so it cannot host a reporter. A queued route advances from item to item with no UI script involved. Only a service is alive for all of it (§10.2). |

---

## 2. Sources reviewed and the author's intent

### 2.1 What was reviewed

- All upstream source: the C# plugin (`src/`), the Svelte app (`web/src`), the pack data and schema (`packs/`), the tests, CI, release notes `v1.0.0`/`v1.0.1`, the README, and the screenshots in `docs/media/`.
- The author's Reddit post in r/jellyfin. The text was supplied by the repo owner because the session could not fetch Reddit.

### 2.2 The author's intent (from the Reddit post), and what it means for the port

| Author's words (paraphrased) | Port implication |
|---|---|
| Built so they could "do a full rewatch before" Dec 18, and kept "losing track of which order" | Time matters: ship a usable slice early (§15.1). The route picker and "Up next" are the heart of the product. |
| "…and what I needed to download for low space" | Missing titles must be obvious. Keep the grey, locked posters and add a **"Missing on this route"** summary (count plus list) as a small TV addition (F21). |
| Watched titles "light up from your Jellyfin history, so it doesn't matter which client you watched it on" | Kodi playback **must report back to Jellyfin** (§10). Never keep a Kodi-only watched state. |
| "Stuff you don't own shows up greyed out" | Greyscale is required (D5). |
| Characters "start grey and turn to colour once you've seen their first appearance" | Greyscale plus a red "met" ring on character portraits is required. |
| "Save any route as a normal Jellyfin playlist so it plays in order on your TV" | Keep the playlist sync (server API), and also add **"Play this route"** directly in Kodi (§10.5). |
| "There's a countdown at the bottom" | Keep the ticker countdown and the finale. They change state on and after Dec 18 (§7.10). |
| "No Marvel art ships with it" | The same rule applies to the add-on, including its icon and fanart (§18). |
| Header button and in-app page are optional extras | In Kodi this becomes an add-on entry, a favourite or home-menu shortcut, and optional widgets (F16). |
| "Needs Jellyfin 12.4+" | The add-on also requires 12.4+. Check it at sign-in (§9). |
| AI disclosure: built partly with LLMs, architecture designed by the author | No impact on the plan, other than keeping the port's architecture just as explicit (this document). |

> Note: the post says **55** titles. That matches v1.0.0. Since v1.0.1 the pack has **62 nodes** (41 movies, 21 TV), 122 node debuts plus 1 finale debut, and 3 routes (release 62, chronological 62, essentials 20). Runtime code must not hard-code counts. Baked assets and generated XML are tied to the pack version by design; §12.4 covers what happens when the server's pack is newer.

> Zero-code option available today: the upstream page at `https://<server>/Doomsday/` works in a phone browser, and anything played on the SHIELD through Jellyfin for Kodi is reported to Jellyfin, so the web map already lights up. The owner can track the rewatch this way while the port is built. "Save as playlist" there also works now.

---

## 3. Upstream feature inventory (parity checklist)

Every row has an ID. Later phases and tests refer to these IDs. "Fidelity target" is what the Kodi version aims for: **Full** means the same feature and look, **Adapted** means the same feature with TV-appropriate interaction, **N/A** means it has no Kodi equivalent.

| ID | Feature (upstream source) | Fidelity target | Kodi approach (section) |
|----|---------------------------|-----------------|-------------------------|
| F1 | Three routes with counts; selection persisted (`App.svelte`, `localStorage doomsday_route`) | Full | Route tabs; persisted in add-on settings (§7.4) |
| F2 | Per-user node status `missing / owned / inProgress / watched`; TV nodes count episodes in the node's seasons only (`PathStateService`, `StatusRules`) | Full | From the server API, unchanged (§5) |
| F3 | Next-up rule: first in-progress, else first owned (`StatusRules.NextUp`) | Full | Server's `NextUpKey` (§5) |
| F4 | Hero: featured title (next up, else last owned), backdrop with settle animation, clear logo or title fallback, tag (Up next / Continue watching / You're caught up), meta, episode bar, Watch/Resume and Details, empty state (`Hero.svelte`). Upstream's Watch/Resume is a link to the item's page in Jellyfin's web client; it is shown only when there is a next-up title. | Full plus | §7.2. Watch/Resume plays in Kodi instead of linking out. |
| F5 | Saga bar: big %, "X of Y watched · Z in your library", one segment per title, next-up outline (`SagaBar.svelte`) | Full | §7.3 |
| F6 | "N of M characters met" (`App.svelte heroes`) | Full | §7.3 |
| F7 | Ticker: "The final stop", finale title, "In theaters <date>", live D/H/M/S countdown with tick animation, "Out now" (`Ticker.svelte`, `Countdown.svelte`) | Full | §7.3 |
| F8 | Route tabs with red active underline (`App.svelte`) | Full | §7.4 |
| F9 | Save route as private Jellyfin playlist: idle note, "Saving…", created/updated/nothing owned, error, link to the playlist (`PlaylistButton.svelte`, `PlaylistService`) | Full plus | Same API, plus "Play this route" in Kodi (§7.4, §10.5). The web link to the playlist has no Kodi equivalent and is dropped. |
| F10 | Chapter header per contiguous phase: "Chapter NN", phase title, years, titles/owned/watched facts, scene backdrop, "Introducing" cast (a horizontally scrolling row, no cap) with met/unmet/locked portraits, initials fallback, select → title (`Chapter.svelte`) | Full (M1) / Adapted (M2) | M1: header group with a focusable, scrolling cast row (§7.5). M2: capped row plus a cast dialog (§7.8). |
| F11 | Path map: winding Catmull-Rom road, red "lit" progress, poster tiles with ±tilt, status frames, locked grey poster with halftone and padlock (brightens on hover/focus), watched seal, episode progress bar, "UP NEXT"/"CONTINUE" ribbon, 1.12× next-up scale, title labels left/right of the road with a "year · Series · status" meta line, staged animations (`PathMap.svelte`) | Full | Baked road strips, generated per-route stop groups (§6.4, §7.6) |
| F12 | Node card: poster or locked art, status pill, title, meta, episode bar, "Watch/Continue/Watch again in Jellyfin" (a link to the web client), Close (`NodeCard.svelte`) | Full plus | Detail dialog with Kodi playback and "Play route from here" (§7.7) |
| F13 | Finale: curated backdrop, "The road ends here", title, "N days · In theaters …", introducing characters (green-tinted until release, costume art shown as-is) (`Finale.svelte`) | Full | §7.10 |
| F14 | Sign-in: reuse the web client's session, saved session, Quick Connect, password, sign out (by selecting the user name in the brand bar), 401 → sign in again (`auth.ts`, `Login.svelte`) | Adapted | Reuse Jellyfin for Kodi's sign-in when present (the Kodi counterpart of "reuse the web client's session"), Quick Connect, password, server discovery; sign out from the user-name button and from Settings (§9) |
| F15 | Artwork: library images (anonymous `/Items/{id}/Images/*`), locked posters, actor headshots and curated TMDB art via the plugin cache; no shipped studio art (`art.ts`, `ArtworkCache`) | Full | Same URLs, loaded by Kodi's texture cache (§11) |
| F16 | Built-in feel: Jellyfin header button (File Transformation) and in-app page (Plugin Pages) | Adapted | Video/Program add-on entry, favourites, Estuary home shortcut, optional widgets (§7.12) |
| F17 | Loading ("Loading your path" breathe), error ("Something went wrong", Try again), empty route (`App.svelte`) | Full | §7.11 |
| F18 | Visual language: ink/fg/red/Doom-green palette, Big Shoulders Display and Inter, grain, halftone, gradients, reduced motion (`app.css`) | Full | §6 |
| F19 | Admin config page (header/menu toggles, hidden Seerr settings) | N/A | Server-side only, untouched. Kodi has its own add-on settings (§7.13) |
| F20 | Data-driven packs (schema, validation); the UI defaults to pack `mcu` | Full | Same default; if a server exposes more than one pack, add a pack picker in Settings (§7.13) |
| F21 | *(new)* "Missing on this route" summary for planning downloads | New | Count in the controls row plus a list dialog (§7.4) |
| F22 | *(new)* Play directly in Kodi (single title, TV node next episode, whole route from any point) | New | §10 |
| F23 | *(new, added in review)* Open the title in the Kodi library (native info dialog) when Jellyfin for Kodi has synced it | New | Detail dialog and context menu (§7.7) |
| F24 | *(new, added in review; was an untracked context-menu item)* Mark watched / unwatched from the map | New | Context menu (§8.2); Jellyfin `UserPlayedItems`, verified in S1 |

Out of scope, as upstream: Seerr requests (hidden in 1.0.1 "until requests ship").

### 3.1 Traceability: parity ID → phase → how it is checked

| ID | Built in phase | Checked by |
|----|----------------|------------|
| F1, F8 | 1 (plain), 3 (styled) | Unit test (route fallback when the saved id is gone); device checklist 4 |
| F2, F3 | 1 | Contract tests against recorded `/routes` JSON; device checklist 6–7 |
| F4 | 3 | Side-by-side screenshot review; unit tests for featured/tag/meta |
| F5, F6, F7 | 3 | Unit tests (percent, counts, countdown); device checklist 10 |
| F9 | 3 | Fake-server test for the three outcomes and the error; device checklist 9 |
| F10, F11 | 4 | Unit tests (chapters, road, lit rule, labels); screenshot review; device checklist 3–5 |
| F12 | 5 | Screenshot review; device checklist 6 |
| F13 | 4 | Unit test for the release-day states; device checklist 10 |
| F14 | 1 | Fake-server tests; device checklist 1 and 12 |
| F15 | 3–4 | Device checklist 5; "no studio art in zip" CI check (§12.3) |
| F16 | 6 (docs), 7 (widgets) | README steps run once on the SHIELD |
| F17 | 1 (plain), 3 (styled) | Fake-server tests for each error; device checklist 12 |
| F18 | 2 (tokens, assets), 3–4 (applied), 6 (reduce motion) | Screenshot review; device checklist 14 |
| F19 | n/a | — |
| F20 | 1 (default pack), 7 (picker) | Unit test: unknown pack id falls back to the first pack |
| F21 | 3 | Unit test (grouping, order); device check |
| F22 | 1 (single title via Jellyfin for Kodi), 5 (Direct, TV episode picker, route queue) | Device checklist 6–8 |
| F23, F24 | 5 | Device checklist 6a, 6b |

### 3.2 Upstream behaviour the port changes or drops on purpose

Listed so nothing is dropped silently.

| Upstream | Port |
|----------|------|
| Watch/Resume and "Watch in Jellyfin" link to the web client's item page | Replaced by playing in Kodi (F22) and "Open in library" (F23) |
| Playlist result links to the playlist in the web client | Text only |
| Hover states (tile zoom, face lift, locked art brightens, tab colour) | Mapped to focus |
| Phone layouts, container queries, embedded mode inside Jellyfin's web client | Not applicable; one 1080p layout |
| `aria` labels and the screen-reader countdown summary | Not ported (Kodi add-on windows have no equivalent) |
| `stroke-dashoffset` road draw | Approximated by a fade (§6.5) |
| `backdrop-filter: blur`, `saturate(.85/.9)`, `contrast(1.05)` | Dropped; not visible at 3 m |
| `text-wrap: balance` on big titles | Done at build time when rendering the title images |
| Dates formatted in the browser's locale | Fixed English format "Dec 18, 2026" (all display text is English, D3) |
| Browser `localStorage` for route and session | Add-on data files (§9.2) |
| `realmColors` palette in `phases.ts` | Unused upstream too; ignored |

---

## 4. Target platform: SHIELD TV Pro and Kodi constraints

### 4.1 Device

| Item | Value / implication |
|------|---------------------|
| SoC / RAM | Tegra X1+, 3 GB RAM. Fast for Kodi, but GUI texture memory and Python CPU time are finite. Keep textures sized for 1080p and avoid per-frame Python work. |
| OS | Android TV 11 (SHIELD Experience 9.x). Kodi installs from Google Play as `org.xbmc.kodi`. |
| Kodi version | **21.3 "Omega" is current stable. 22 "Piers" reached RC1 in Oct 2026 (an RC2 is reported; no final yet).** Build and test on 21.3, which is what Google Play delivers. Run the Phase 6 checklist once on a 22 build (desktop is enough until 22 reaches Google Play). Do not block earlier phases on 22. |
| GUI resolution | Output is 4K, but Kodi on Android renders the GUI at 1080p by default (*Settings → System → Display → Limit GUI size*). Design in **1920×1080** (`1080i`). |
| Input | 2019 SHIELD remote: D-pad, Select, Back, Home, Play/Pause, Rewind, Fast-forward, volume, and a customizable "menu" (≡) button. The ≡ button opens SHIELD settings by default and does **not** reach Kodi unless remapped, so nothing may depend on it. The 2017 remote has only D-pad, Select, Back, Home. Home always leaves Kodi. No pointer or touch. Phone remote apps and CEC TV remotes send the same D-pad/Select/Back set. Every function must be reachable with **D-pad, Select, long-press Select and Back** alone. Spike S11 records which key reaches the add-on as which action id. |
| Viewing distance | About 3 m ("10-foot UI"). Minimum body text about 28 px at 1080p, focus states at least 3 px and high contrast, titles inside a safe area of about 5% (96 × 54 px). |
| Playback | Hardware decode for H.264, HEVC and VP9; HDR10; Dolby Vision in Kodi 20+ for common profiles. No AV1 hardware decode (software only; not practical at 4K). Exact behaviour for the owner's files is whatever Jellyfin for Kodi gives them today; the port does not change it when it plays through that add-on. |
| Paths | Kodi data folder: `/sdcard/Android/data/org.xbmc.kodi/files/.kodi/`. Log: `…/.kodi/temp/kodi.log`. Android 11 restricts other apps from this folder; `adb` access is expected to work but is verified in S0 (§14.2). |
| Already installed | Jellyfin for Kodi with library sync, and Kodi Sync Queue on the server (keeps the Kodi library current). Its files the port reads (non-public contracts, §9.1 and Appendix D): `addon_data/plugin.video.jellyfin/data.json`, `…/jellyfin_guid`, and `special://database/jellyfin.db`. |

### 4.2 Kodi platform constraints that shape the design

1. **No vector drawing, no CSS filters, no arbitrary per-item coordinates in containers.** Image controls support `colordiffuse` (multiply), `diffuse` masks (alpha), `aspectratio`, and the `fade`, `slide`, `zoom` and `rotate` animations. Positions in container item layouts are static. Outside containers, every control has its own fixed position in XML, which is what the generated map uses (D4). Rotated textures are not edge-antialiased: give every rotated texture or mask a 2 px transparent border.
2. **Fonts come from the active skin.** Add-on windows are expected not to load their own fonts (spike S4 confirms on 21.3; time-box 1 hour). Hence the pre-rendered display type. Font names differ between skins; only `font10`–`font14`-style names that Estuary defines are used, and Kodi falls back to its default font for unknown names.
3. **Python runs outside the render loop.** UI state is pushed through `Window.Property(...)` and `ListItem` properties and art. Animations are declared in XML and triggered by conditions.
4. **A list container has one item layout for all its items.** Several `<itemlayout condition="…">` blocks are allowed, but Kodi picks one for the whole container when the list refreshes; the condition is not evaluated per item, and `ListItem.*` in that condition does not mean "this row". All rows of a list therefore have the same height. (The original plan assumed the opposite. See the Kodi wiki page "Container Item Layout".) Inside one layout, controls can still be shown or hidden per item with `<visible>` conditions on `ListItem.Property(...)`. A `grouplist` is the Kodi control that stacks children of different heights and scrolls to the focused one; its children are static XML controls, not list items.
5. **Image URLs over HTTP are cached** by Kodi's texture cache. `background="true"` loads images off the GUI thread.
6. **No third-party Python packages on device** unless installed through Kodi's repository. Use the standard library (`urllib`, `json`, `socket`, `threading`, `datetime`, `sqlite3`). Pillow is optional, behind a capability check (spike S3); using it properly means declaring `<import addon="script.module.pil"/>`.
   - **HTTPS caveat:** Python's default TLS trust store may be empty on Kodi for Android, so `urllib` can fail certificate checks against a valid HTTPS server. Spike S12 tests this. If it fails, depend on `script.module.requests` (official repository; brings `certifi`) or load `script.module.certifi`'s bundle into an `ssl` context. All HTTP goes through one `api/http.py` wrapper so this is a one-file decision. Not an issue for a plain-HTTP LAN address.
7. **Python lifetimes.** A script (`default.py`) lives as long as its window's `doModal()`. A `plugin://` call lives only until it returns a directory or a resolved URL; Kodi kills leftovers after a few seconds. A service (`service.py`) lives for the whole Kodi session. Each runs in its own interpreter: they share nothing in memory. They talk through `Window(10000)` (Home) properties and files in `addon_data`.
8. **Known embedded-Python traps.** `datetime.strptime` fails on its second use inside Kodi (a long-standing embedded-interpreter bug): parse `yyyy-mm-dd` by hand. Never block the GUI thread: all HTTP runs in worker threads, and every wait uses `xbmc.Monitor().waitForAbort()` so Kodi can shut down.
9. **Textures cost memory at decoded size** (width × height × 4 bytes), not file size. A 1920×1080 backdrop is 8 MB; a 300×450 poster is 0.5 MB. Controls outside a list are not virtualized by Kodi, so the generated map must only assign art to stops near the focus (§11.3).

---

## 5. Architecture

### 5.1 Options considered

| Option | Description | Verdict |
|--------|-------------|---------|
| **A. Thin client over the Doomsday server plugin API** | The add-on calls `/Doomsday/api/packs`, `/routes/{id}`, `/playlist` and the art endpoints | **Chosen for the MVP.** Highest parity, least new logic, and works with upstream 1.0.1 unchanged. |
| B. Standalone over Jellyfin's core API | Port `PathStateService`/`StatusRules` to Python, bundle `mcu.json`, match by TMDB ids from `/Items?Fields=ProviderIds` | Optional later (Phase 7) for servers without the plugin. More code; the Jellyfin HTTP API can't filter by TMDB id, so the whole library is scanned client-side. |
| C. Kodi-library only | Read Kodi's own video library (`uniqueid.tmdb`) and Kodi play counts | Not planned. The owner's Kodi library *is* synced by Jellyfin for Kodi, so this could work for them, but Kodi's copy of the watch state lags the server and it would mean porting the status rules. The Kodi library is used for **playback** only (D6); status always comes from the server. |

The add-on is built around a `DataSource` interface so B and C can be added later without touching the UI.

### 5.2 Component view

```
┌──────────────────────── Kodi on SHIELD ──────────────────────────┐
│ script.doomsday                                                  │
│  ├─ default.py        → app entry (xbmc.python.script)           │
│  ├─ plugin.py         → plugin:// router (play resolver, widgets)│
│  ├─ service.py        → background service (D10): reporter, queue │
│  ├─ resources/lib/doomsday/                                      │
│  │   core/      pure Python: models, chapters, countdown,        │
│  │              hero/featured, saga stats, layout math, wrap     │
│  │   api/       JellyfinClient (urllib), DoomsdayApi, auth,      │
│  │              discovery, DataSource interface + ServerPlugin   │
│  │   playback/  backends: JellyfinForKodi (preferred), Direct    │
│  │              (+ ProgressReporter), JellyCon; RouteQueue       │
│  │   ui/        HomeWindow, DetailDialog, CastDialog,            │
│  │              SignInWindow, MissingDialog, presenters          │
│  │   kodi/      thin wrappers: settings, logging, properties     │
│  ├─ resources/skins/Default/1080i/*.xml   (partly generated)     │
│  ├─ resources/skins/Default/media/…       (pre-rendered assets)  │
│  └─ resources/settings.xml, language/…/strings.po                │
└──────────────────────────────┬───────────────────────────────────┘
                               │ HTTPS/HTTP, Authorization: MediaBrowser … Token="…"
┌──────────────────────────────▼───────────────────────────────────┐
│ Jellyfin 12.4+ server                                            │
│  ├─ Doomsday plugin (upstream 1.0.1, or this repo's fork build)  │
│  │    /Doomsday/api/me | packs | packs/{p}/routes/{r}            │
│  │    POST …/routes/{r}/playlist                                  │
│  │    /Doomsday/api/art/poster|person|tmdb (anonymous)           │
│  └─ Core API: /QuickConnect/*, /Users/Authenticate*, /Items/*,   │
│       /Items/{id}/PlaybackInfo, /Videos/{id}/stream,             │
│       /Sessions/Playing[/Progress|/Stopped], /Shows/{id}/Episodes│
│       /Playlists/{id}/Items, /System/Info/Public                 │
└──────────────────────────────────────────────────────────────────┘
```

### 5.3 Add-on identity and manifest

- **ID:** `script.doomsday`. **Name:** "Doomsday". **Provider:** owner. **License:** `GPL-3.0-only`.
- **Extension points:**
  - `xbmc.python.script` (`default.py`), `<provides>video executable</provides>`, so it appears under Video add-ons and Program add-ons.
  - `xbmc.python.pluginsource` (`plugin.py`), `<provides>video</provides>`. It resolves `plugin://script.doomsday/play?...` queue items lazily with `setResolvedUrl` (Direct mode only), and serves optional widgets (§7.12). Opening the plugin root (which is what happens when the user picks the add-on under Video add-ons) must launch the script UI with `RunScript(script.doomsday)` and end the directory cleanly. Having both points in one add-on is an established pattern (e.g. `script.extendedinfo`); spike S6 confirms how the add-on is listed and launched on 21.3.
  - `xbmc.service` (`service.py`, `start="login"`), required by D10. Keep it tiny: an `xbmc.Player` subclass and a `Monitor().waitForAbort()` loop. It must do nothing (no HTTP, no timers) when no Doomsday playback is active.
  - Until Direct mode is built (Phase 5), the add-on can ship with the script point alone. The fast-track slice does.
  - `xbmc.addon.metadata` with summary, description, `icon.png` (512²), `fanart.jpg` (1920×1080), `clearlogo.png`, and screenshots. No studio art (§18).
- **Imports:** `xbmc.python` at the version `kodi-addon-checker --branch omega` accepts (expected 3.0.1). Possible additions, each decided by a spike: `script.module.requests` (S12), `script.module.pil` (S3). Do **not** declare `plugin.video.jellyfin` as an import: it is detected at runtime with `System.HasAddon(plugin.video.jellyfin)` and the add-on must run without it.
- **Python:** write for 3.8+ (Kodi 21 ships a newer Python; 3.8 is a safe floor) with type hints. No syntax newer than 3.8. S0 records the real version from `sys.version` on the SHIELD.

### 5.4 DataSource contract (MVP implementation: `ServerPluginSource`)

```python
class DataSource(Protocol):
    def me(self) -> Me
    def packs(self) -> list[PackSummary]
    def route_state(self, pack_id: str, route_id: str) -> PathState
    def sync_playlist(self, pack_id: str, route_id: str) -> PlaylistSyncResult
    def playable_queue(self, pack_id: str, route_id: str) -> list[QueueItem]   # §10.5
    def node_episodes(self, node: NodeState) -> list[EpisodeItem]               # §10.4
    def art(self) -> ArtUrls          # builds poster/backdrop/logo/person/locked/curated URLs
```

The models mirror `web/src/lib/types.ts` exactly. JSON is PascalCase, and null fields are omitted by Jellyfin's serializer, so every optional field gets a default. See Appendix A for the full contract.

Playback sits behind a second small interface, so the UI never knows which backend plays (§10):

```python
class PlaybackBackend(Protocol):
    def can_play(self, item: PlayableRef) -> bool        # e.g. "Jellyfin for Kodi has synced this Jellyfin item id"
    def play(self, item: PlayableRef, resume: bool) -> None
    def queue(self, items: list[PlayableRef], start: int) -> None
    def open_in_library(self, item: PlayableRef) -> bool  # F23; False when unsupported
```

`PlayableRef` carries the Jellyfin item id, type (movie/episode), and for episodes the series id, season and episode numbers, plus the TMDB id of the movie or series for fallback matching.

### 5.5 Server plugin additions (optional, additive, upstreamable)

The MVP needs **no** server changes. The owner has not yet said whether they will run a fork build of the server plugin (§17), so nothing before Phase 7 may depend on these. For full fidelity, this repo's copy of the plugin can gain small additive endpoints. They are kept upstream-friendly and offered back to tjklint as a PR, so this repo does not have to maintain a fork long-term.

| ID | Endpoint | Purpose | Needed when |
|----|----------|---------|-------------|
| S-A | `GET /Doomsday/api/version` (anonymous) → `{ Plugin, ApiLevel, Packs: [{Id, Version, Hash}] }` | Detect plugin presence and version; detect pack drift against the add-on's baked assets (§12.4) | Recommended. Without it, the add-on falls back to `/packs` plus a hash of the node keys it can see. |
| S-B | `fx=gray` query on `/api/art/poster/…`, `/api/art/person/…`, plus `GET /Doomsday/api/art/item/{itemId}/primary?fx=gray&width=` limited to person items referenced by packs | Server-side greyscale for locked posters and unmet characters | If spike S3 shows Pillow is unavailable on the SHIELD (D5b) |
| S-C | `GET /Doomsday/api/packs/{p}/routes/{r}/playable` → ordered items with `NodeKey`, `ItemId`, `Season`, `Episode`, `Played`, `PositionTicks`, `RunTimeTicks` | "Play this route" without creating a server playlist | Nice to have. The MVP gets the same order by syncing the playlist and reading `/Playlists/{id}/Items` (§10.5). |
| S-D | `Finale.ItemId` when the finale title is in the library | Make the finale playable once *Doomsday* is owned (after release) | Post-release enhancement (§7.10) |

The greyscale implementation (S-B) uses SkiaSharp, which the Jellyfin server already ships. Reference it with `ExcludeAssets="runtime"` pinned to the server's version, apply a luminance color filter, and cache variants as `<key>-gray.jpg` beside the existing cache files. Add tests mirroring `TmdbImagesTests`.

---

## 6. Visual design translation

### 6.1 Design tokens (from `app.css`)

These are generated into `resources/lib/doomsday/ui/tokens.py` and into a skin `includes_tokens.xml`, so color values live in one place. Kodi colors are `AARRGGBB`.

| Token | Web | Kodi | Use |
|-------|-----|------|-----|
| ink | `#0a0a0b` | `FF0A0A0B` | page background |
| ink-2 / ink-3 | `#111113` / `#19191c` | `FF111113` / `FF19191C` | panels, hero fallback |
| line / line-strong | white 10% / 22% | `1AFFFFFF` / `38FFFFFF` | borders, dividers |
| fg / muted / dim | `#f5f5f4` / `#a3a3a0` / `#64645f` | `FFF5F5F4` / `FFA3A3A0` / `FF64645F` | text tiers |
| red / red-deep | `#e62429` / `#9e1418` | `FFE62429` / `FF9E1418` | action, progress, next-up, chapter numbers |
| doom / doom-deep | `#5ce39a` / `#0f3d27` | `FF5CE39A` / `FF0F3D27` | finale and ticker only |
| amber | `#f4b13e` | `FFF4B13E` | in-progress pill and bar in the detail dialog |
| danger | `#ff6b5e` | `FFFF6B5E` | errors |

White text images are tinted with `colordiffuse`, so one asset serves fg, muted, dim, red and doom.

### 6.2 Typography (D3)

| Tier | Upstream | Kodi | Assets |
|------|----------|------|--------|
| T1 display headlines | Big Shoulders Display 800, uppercase, tight leading | **Pre-rendered white PNGs**, tinted at runtime | Chapter titles (6 phases plus "The saga"); "CHAPTER 01–20"; finale title (ticker size and finale size); hero title fallback per node (62; upstream lets it wrap freely with `text-wrap: balance`, so wrap to the 640 px-equivalent column, balanced, ≤3 lines, and shrink the size for long titles); **stop labels per route and node** (62 + 62 + 20 = 144 images, each already wrapped and aligned for its side; ≤3 lines, upstream `wrap()` rules); detail-dialog titles per node (62); character names (122 unique debuts plus Doctor Doom); route names; pack name; fixed words (UP NEXT, CONTINUE, CONTINUE WATCHING, YOU'RE CAUGHT UP, WATCH, RESUME, WATCH AGAIN, DETAILS, CLOSE, TRY AGAIN, INTRODUCING, THE FINAL STOP, THE ROAD ENDS HERE, IN THEATERS, DAY/DAYS, HOURS, MINUTES, SECONDS, OUT NOW, DOOMSDAY wordmark, LOADING YOUR PATH, SOMETHING WENT WRONG, YOUR ROAD TO THE FINALE, SERIES, TITLE/TITLES, OWNED, WATCHED, OF, CHARACTERS MET, the four map status words WATCHED / IN PROGRESS / READY / NOT IN LIBRARY, SEASON, button labels SAVE AS PLAYLIST / UPDATE PLAYLIST / SAVING… / PLAY ROUTE / PLAY ROUTE FROM HERE / CHOOSE EPISODE / OPEN IN LIBRARY / SIGN IN WITH QUICK CONNECT / SIGN IN / SIGN OUT). `render_text.py` reads this list from one `strings.yaml`, so adding a word is a one-line change. |
| T1 numbers | Big Shoulders tabular numerals | **Digit sprites** `0–9`, `%`, `:`, `–`, `·` and `,` at 3 sizes, as white PNGs with fixed advance width. A number is a row of image controls; Python sets each digit's texture and hides unused leading slots. Right-aligned or centred numbers use a fixed slot count with the group positioned by Python (`setPosition`) from the digit count. | Countdown tiles, saga %, "N of M characters met", chapter facts, route counts, years, season numbers, finale day count |
| T2 small display | Big Shoulders 700, letter-spaced (meta lines, facts, eyebrow) | Pre-rendered where the text is static; otherwise skin font, uppercased in Python | Meta strings combining year and status are built from parts |
| T3 body | Inter | Skin font (`font13`/`font12`/`font14`, defined by most skins; Estuary uses Noto Sans, close to Inter) | Notes, errors, playlist result, sign-in instructions, user name |

- Fonts are SIL OFL 1.1 (`@fontsource/big-shoulders-display`, Inter Variable). They are used only at build time; the OFL text is included in `kodi/LICENSES/`.
- **Fallback:** if a T1 image for a node or character is missing (because the server's pack has a new title the build hasn't seen), the layout shows a skin-font label in the same slot (§12.4). Python decides this from the asset manifest, not by probing files in XML.
- **Why labels are per route:** a label's wrap width is the room between the tile and the map edge, and the tile's x depends on the stop's index in the route. With the TV values in §6.4 the room ranges from 599 to 939 px, and 60 of the 62 titles sit at a different x in at least two routes.
- **Asset count estimate** (text only): about 144 stop labels, 62 hero titles, 62 dialog titles, 123 names, about 70 fixed words and labels, 3 digit sets. Roughly 470 small PNGs. Expect 3–6 MB after 8-bit quantization; the 25 MB zip budget in Phase 2 covers text plus road strips.
- **10-foot scale:** about 1.5–2× upstream desktop px. For example, stop title 23 px → 34 px, meta 13 px → 22 px, chapter title 120 px → 150 px, finale title 132 px → 170 px, countdown digits 52 px → 72 px.

### 6.3 Textures and effects

| Upstream effect | Kodi technique |
|-----------------|----------------|
| Halftone dot pattern (radial-gradient 7–8 px) | Pre-rendered 1920×1080 transparent PNGs (white dots and black dots variants) stretched over the area, plus a smaller tile-sized version for posters. |
| Film grain (SVG feTurbulence, opacity 0.07) | Pre-rendered 1920×1080 noise PNG at about 7% alpha over the hero only. |
| Linear and radial shades (hero, chapter, finale) | Pre-rendered gradient PNGs (alpha) per component, stretched. |
| Rounded corners (posters `rx 5`, cards 6 px, sheet 22 px) | `diffuse` alpha masks (rounded rect) on image controls, plus 9-slice `border` textures for panels. Poster masks include a 2 px transparent edge so the ±2.5° tilt does not show jagged edges. Spike S2 checks the tilted, masked poster on the SHIELD; if the edge still looks rough, drop the tilt on posters and keep it on the frame. |
| Circular portraits | `diffuse="masks/circle.png"`. Rings are separate PNG rings tinted red or doom. |
| Drop shadows (tiles, logo, sheet) | Pre-rendered soft-shadow PNG placed behind (9-slice for panels). |
| Text glow ("Out now"; upstream's ticker turns the lead tile's glow off) | Pre-rendered glow sprite behind the "OUT NOW" image only. |
| `grayscale(1) brightness(.7)` on locked posters and unmet faces | **D5:** (a) Pillow on device writes cached grey variants to `addon_data/…/gray/`; else (b) the server's `fx=gray` endpoints (S-B); else (c) `colordiffuse="FF6E6E6E"` dimming plus halftone overlay (reads as "locked" but isn't true greyscale; documented as degraded). |
| Finale "Doom green" tint on unreleased faces (sepia + hue-rotate) | Only Doctor Doom (curated costume art, shown as-is) today. For future non-costume faces, use the grey variant multiplied with `colordiffuse="FF9CF0C4"`. |
| Costume portrait crop (`scale(1.35)`, `object-position center 35%`) | The portrait image control is 1.35× the circle and offset upward, clipped by the circle mask group. Tune by eye against `docs/media/finale.jpg`. |
| Portrait crop `object-position center 20%` (faces) | `aspectratio="scale"` with `align="center" aligny="top"` and a small negative offset. Kodi has no percentage focal point; tune once. |
| `saturate(.85)` on chapter scenes | Ignored (imperceptible on TV). |
| `backdrop-filter: blur(3px)` (dialog scrim) | Dark scrim PNG at 60%, no blur. Optionally Jellyfin's `blur=` parameter on the backdrop behind dialogs. |

### 6.4 The road and the map container (D4)

**Upstream geometry** (`PathMap.svelte`). Each chapter is its own SVG. For the stop with global route index `i` (the index continues across chapters): `x = cx + amp·sin(0.78·i)`; `y = top + k·step` where `k` is the index inside the chapter and `top = 34 + tileHeight/2`. The road is a Catmull-Rom spline through the stops (control points ±(p₂−p₀)/6). It starts with a lead-in from `(x of the first stop, 0)`. When the road continues (another chapter or the finale follows), it ends with a tail to `(x the next index would have, h)` where `h = lastY + tileHeight/2 + 60`; otherwise `h = lastY + tileHeight/2 + 40` and there is no tail. Strokes: outer edge 34 px black, road 26 px `#1d1d20`, centre dash 2.5 px white 35% (`12 14`). The lit path is 6 px red, from the chapter top through the **last watched stop in the chapter** (even if earlier stops are unwatched); if that is the chapter's last stop, the tail is lit too. Tilt is `−2.5°` for even `i`, `+2.5°` for odd `i`. The label goes left of the tile when `x > cx`.

**TV adaptation** (starting values, tuned on device in Phase 4):

| Param | Web desktop | TV (1080p) |
|-------|-------------|------------|
| Map column width | ≤1100 | 1400 (centred) |
| Tile w×h | 112×168 | 150×225 |
| Step | 206 | 280 |
| Amplitude | min(w·0.26, 270) | 340 |
| Label gap | 18 | 26 |
| Tilt | ±2.5° | ±2.5° |
| Next-up scale | 1.12 | 1.12 |

At step 280, a next-up tile (225 × 1.12 = 252 px) plus its ribbon (about 25 px) just fits one row. Check on device that neighbours do not overlap it.

**Container model.** The original plan used one Kodi `list` with a different item layout per row kind. Kodi does not support that (§4.2 item 4). Three models can work. They share the same road strips, text images and Python state code, so switching between them late is affordable.

| Model | What it is | Strengths | Open questions (spike S5) |
|-------|------------|-----------|---------------------------|
| **M1: generated `grouplist`** (working assumption) | `gen_skin.py` writes one home window XML per route. A vertical `grouplist` holds, in order: hero, ticker, controls row, then for each chapter a header group and one group per stop, then the finale. Every stop is a real button at its exact x. Heights differ freely. Kodi scrolls to the focused child. | Exact positions, no lane quantization, no 16× duplicated controls per row. The whole page scrolls like the web page. Per-stop animation delays are possible. Chapter cast rows can be real scrolling lists. | (a) `grouplist` scrolls only as far as needed to show the focused child, so the focused stop may sit at the screen edge with nothing visible beyond it. (b) About 1,000–1,300 controls in one window: open time and frame rate. (c) Kodi does not virtualize textures here; Python must (§11.3). |
| **M3: generated `group`, Python camera** | Same generated XML, but the children sit in a plain `group` with absolute y. Python moves the group on each focus change (`setPosition`, with a short slide animation) so the focused stop is centred. | Full control of scroll position (centred focus). | Smoothness of Python-driven movement; focus navigation must be wired explicitly (`<onup>/<ondown>` are generated, so this is cheap). |
| **M2: uniform `list` with lanes** (the original idea, corrected) | One vertical `list`, every row 280 px. One item layout containing L copies of the stop group, each visible when `ListItem.Property(lane)` matches (L = 16, x quantized to about 45 px). Chapter headers cannot be rows of their own height: the chapter card becomes a fixed panel above the list that follows the focused stop's chapter, and the chapter boundary in the list is a 280 px divider row. | Kodi virtualizes rows and textures. Route data stays fully dynamic (works for unknown routes). | Less faithful: chapter card is not in the flow; quantized x; cost of 16× controls per visible row. |

**S5 decides, and runs before any asset or skin work (Phase 2).** Build M1 as a throwaway with the release route (62 stops, 6 chapter groups, placeholder art, real road strips can be flat colour). Pass criteria on the SHIELD, Kodi 21.3, GUI at 1080p:

1. The window opens in ≤ 1.5 s after `doModal()`.
2. Holding Down from the first to the last stop stays ≥ 50 fps (Kodi's debug overlay) with all 62 posters assigned.
3. With normal single presses, the focused stop is fully on screen and at least half of the next stop in the direction of travel is visible. In M1, first try making each stop's row group (the direct child of the `grouplist`) taller than the tile so "scrolled into view" includes some margin. If the criterion still cannot be met, convert the same XML to M3.
4. Kodi's graphics memory grows by ≤ 150 MB with the map open (`adb shell dumpsys meminfo org.xbmc.kodi`, "Graphics" and "GL mtrack" rows, before and after).

If M1 and M3 both fail 1 or 2, use M2. Time-box: 2 days. Write the result to `docs/kodi/spikes/S5.md` and update this section.

**M1 details** (assumed in the rest of this plan):

- **Files.** `script-doomsday-home-<routeId>.xml` for every route in the pack at build time (3 today). Switching route closes the window and opens the other file, with a short cross-fade. A route the build has never seen has no file: the add-on opens the **generic list window** instead (the plain list from Phase 1, kept as a permanent fallback; §12.4).
- **Control ids.** Stop `n` (0-based route index) uses ids `2000 + 20·n … 2000 + 20·n + 19` (button, poster, locked poster, frame variants, seal, ribbon, bar, label, meta parts, road strip). Chapter `c` uses `1000 + 40·c …`. `gen_skin.py` also writes `layout_index.json` (node key → ids, x, y, side, tilt) that Python loads, so no id arithmetic is duplicated by hand.
- **State.** Python pushes state as window properties on the home window: `dd.s<n>.status`, `.poster`, `.next`, `.road`, `.bar`, and so on. XML reads them with `$INFO[Window.Property(dd.s12.poster)]` and `String.IsEqual(Window.Property(dd.s12.status),watched)`. No list items are involved for stops. A refresh only changes properties whose value changed, so focus never moves.
- **Road strips.** `tools/bake_road.py` renders each chapter's road through the exact stop positions and slices it into one strip per stop row (exactly `step` high, centred on the stop), plus the lead-in strip and the tail strip. Each strip has 3 variants: `unlit`, `lit-full` (lit through the whole row) and `lit-in` (lit from the row top to the stop centre; used for the last watched stop when it is not the chapter's last). Lead-ins and tails have `unlit` and `lit`. Strips are cropped to the map column, deduplicated by content hash and quantized to 8-bit PNG. Expect about 144 rows × 3 plus about 64 leads/tails × 2 ≈ 560 files before deduplication.
- **Lighting at runtime.** Python computes the variant per row from statuses with upstream's rule (`lastWatched`, `everything`) and sets `dd.s<n>.road`.
- **Label side and tilt** are fixed per stop at generation time.

**M2 details** are in the first revision of this plan (git history) and are only written out again if S5 selects M2.

### 6.5 Motion

| Upstream animation | Kodi equivalent |
|--------------------|-----------------|
| Hero backdrop `settle` (fade in + scale 1.04 → 1, 1.2 s) | `<animation type="Visible|WindowOpen">` with fade 0 → 100 and zoom 104 → 100 over 1200 ms, ease out. Re-triggered on featured change by toggling between two backdrop controls (A/B). |
| Road `draw` (stroke-dashoffset, 1.4 s) | Lit strips fade in over 600 ms when the window opens and when a strip's variant changes after playback (A/B image pair per strip only if a plain texture swap looks abrupt). A true path-draw isn't possible; documented in §3.2. |
| Stop `rise` with staggered delay (`min(k, 10) × 45 ms`) | `WindowOpen` fade + slide `0,14` over 500 ms. In M1 each stop is its own control, so the generated XML gives each its own `delay`. It plays when the window opens (launch and route switch), not when a stop scrolls into view; stops far down the page are already settled when reached. In M2 only 2 delay buckets are possible. |
| Tile hover scale 1.06 | `Focus` zoom 106, 200 ms, centred on the tile, combined with the static tilt (a `Conditional` rotate with `condition="true"`). The next-up tile's 1.12 scale is a second conditional zoom. Spike S2 confirms the three animations compose in the right order. |
| Locked poster brightens on hover (brightness .7 → .9) | `Focus` fade of a dark overlay on the locked poster. |
| Countdown digit `tick` (slide from −35% + fade, 350 ms) | Two alternating image controls per digit (A/B). Python flips which one shows each change, and each has a `Visible` slide+fade animation. |
| Loading `breathe` (opacity 1 ↔ 0.35, 1.4 s loop) | `Conditional` fade with `pulse="true"`. |
| Quick Connect "Waiting for approval…" pulse | Same. |
| Sheet `up` / scrim `fade` | Dialog `WindowOpen`/`WindowClose` slide+fade. |
| `prefers-reduced-motion` | Add-on setting **Reduce motion** (default off) sets `Window(Home).Property(dd.reducedmotion)`. Every animation has `condition="!String.IsEqual(Window(Home).Property(dd.reducedmotion),1)"`. |

---

## 7. Screen-by-screen specification

Coordinates assume 1920×1080 with a 96 px horizontal safe margin.

### 7.1 Window structure

| Window | Type | XML | Purpose |
|--------|------|-----|---------|
| `HomeWindow` | `WindowXML` (full screen) | `script-doomsday-home-<routeId>.xml` (generated per route, M1) | Hero, ticker, controls, map, finale |
| `GenericListWindow` | `WindowXML` (full screen) | `script-doomsday-list.xml` (hand-written, skin fonts) | Plain list of stops with poster, title, status and Play. Built in Phase 1 and for the fast-track; kept as the fallback for routes without generated XML (§12.4). |
| `DetailDialog` | `WindowXMLDialog` | `script-doomsday-detail.xml` | Node card (F12) |
| `CastDialog` | `WindowXMLDialog` | `script-doomsday-cast.xml` | Full "Introducing" grid for a chapter or the whole route (F10) |
| `MissingDialog` | `WindowXMLDialog` | `script-doomsday-missing.xml` | Titles not in the library on this route (F21) |
| `SignInWindow` | `WindowXML` | `script-doomsday-signin.xml` | Server and sign-in (F14) |
| `EpisodePicker` | `Dialog().select` with art | n/a | Choose an episode within a TV node's seasons (§10.4) |

### 7.2 Hero (F4)

Layout, from top to bottom (about 640 px tall while the hero is in view):

1. **Top-left brand:** "DOOMSDAY" wordmark (T1, letter-spaced). Top right: the user name as a small focusable button (skin font), reachable with Up from the hero buttons. Upstream signs out when this is clicked; here Select opens a two-item menu (Sign out / Cancel) so a stray press does not sign out.
2. **Backdrop:** featured node's `/Items/{id}/Images/Backdrop/0?fillWidth=1920&quality=82`, `aspectratio=scale`, aligned top (upstream `object-position center 25%`). Shade PNG (left-to-right dark plus bottom fade). Grain overlay. Without backdrop art: ink-3 → ink gradient plus halftone.
3. **Eyebrow:** "MARVEL CINEMATIC UNIVERSE / RELEASE ORDER". The pack name comes from the API; T1 images for known packs and routes, with skin-font fallback; the red "/".
4. **Tag:** red block "UP NEXT" or "CONTINUE WATCHING", or a white block "YOU'RE CAUGHT UP".
5. **Title:** clear logo `/Items/{id}/Images/Logo?fillWidth=800` (max 560×190, bottom-left, shadow). Show the logo when `Art.Logo` is true, else the pre-rendered hero title image. The server sets `Art.Logo` from `item.HasImage(Logo)`, so the flag is reliable; upstream's `onerror` fallback only covers a failed download. Kodi skin XML cannot detect a failed texture load, so the port does not try to in XML. Optional hardening (spike S7, 1 hour, low priority): Python sends a `HEAD` for the logo URL with a 2 s timeout before showing it and falls back to the title image on failure.
6. **Meta:** "2021 · PHASE FOUR · SEASON 1" (built from parts).
7. **Episode bar** for TV next-up: 180 px red-on-white-20% progress control plus "1 of 2 episodes" (skin font).
8. **Buttons:** **Resume/Watch** (primary red; plays in Kodi, §10) and **Details** (opens the detail dialog for the featured title). As upstream, Resume/Watch exists only when there is a next-up title; label "Resume" when it is in progress, else "Watch". When the user is caught up, only Details shows and takes initial focus. If nothing in the route is owned: title = route name, meta "Nothing from this route is in your library yet.", no tag, no buttons; initial focus goes to the route tabs.
   - The episode bar (item 7) shows only when the next-up node has `Episodes.Owned > 0`.
   - The "characters met" block is hidden when the route has no debuts.
9. **Stats row:** Saga bar (§7.3) on the left; "N OF M CHARACTERS MET" on the right.

"Featured" follows upstream: the next-up node, else the most recent owned node (`[...nodes].reverse().find(ItemId && status != missing)`).

### 7.3 Saga bar, characters met, ticker and countdown (F5, F6, F7)

- **Saga bar:** big % (digit sprites, `%` at half size and muted), "**X** of Y watched · Z in your library" (skin font). Percent is `round(watched / total × 100)` (Python must round half up like JavaScript's `Math.round`, not use banker's rounding). Below it, one image control per node, generated per route (width = barWidth / count, 12 px high, 3 px gap; a non-focusable row of plain images, not a list), textured white and tinted per status:
  - missing: white 8%
  - owned: 32%
  - in progress: half red, half 32% (a split texture)
  - watched: fg
  - next: red 2 px outline image
- **Characters met:** count of debuts whose node is watched ÷ all debuts on the route (upstream counts node debuts only, not the finale).
- **Ticker:** green halftone panel (pre-rendered background, 9-slice border `doom` at 30%). Left: "THE FINAL STOP" (doom), finale title (T1), "In theaters Dec 18, 2026" (skin font; fixed English format built from a month-name table, no locale lookup and no `strptime`). Right: 4 tiles **DAYS : HOURS : MINUTES : SECONDS** with dim `:` separators. The lead tile (days) has doom-coloured digits and a brighter doom border. Days are **not** zero-padded (1 to 3 digits, centred in the tile); hours, minutes and seconds are always 2 digits.
- **Countdown engine:** one worker thread in the UI script, looping on `xbmc.Monitor().waitForAbort(...)` aligned to the next whole second, computes `left = max(0, local_midnight(releaseDate) − now)` exactly like `Countdown.svelte`. Target = **local midnight at the start of the release date**. It sets `Window.Property(dd.cd.d1…d3/h1/h2/m1/m2/s1/s2)` to sprite paths and flips the A/B tick controls.
  - When `left == 0`, it shows "OUT NOW" (doom with glow).
  - The thread stops when the window closes. It skips its work while `xbmc.getCondVisibility('Window.IsActive(fullscreenvideo)')` is true, and recomputes from the clock on the next tick (it never counts ticks, so it cannot drift).
  - Only digits that changed are updated, so the tick animation fires per changed digit pair, as upstream re-keys per unit.

### 7.4 Controls row: route tabs, playlist, play route, missing (F1, F8, F9, F21, F22)

- **Route tabs:** 3 focusable buttons (generated from `pack.Routes`; assets for the 3 known routes plus a skin-font fallback). Label is T1 white tinted dim, muted (focused) or fg (active). Count digits are small. Active tab gets a 3 px red underline. Selecting a tab loads that route, resets selection, persists `last_route` in add-on settings, and re-renders (with a cache-first paint, §11.2).
- **Save as playlist** (secondary button): `POST …/playlist`. States, as upstream:
  - idle note: "Plays this route in order on your TV, phone, or any Jellyfin app."
  - while the call runs: label "Saving…", button disabled
  - created / updated: "Saved (or Updated) *Marvel Cinematic Universe · Release order* · 41 items. It plays in order on any Jellyfin app." The label becomes "Update playlist".
  - `nothingOwned`: "Nothing on this route is in your library yet."
  - failure: "Couldn't save the playlist. Try again." in the danger colour
  - disabled when `Progress.Owned == 0`
  - switching route clears the result and restores the idle note and the "Save as playlist" label
- **Play route** (new, F22): plays the whole route in order starting at next-up (§10.5). Long-press Select offers "Play from the beginning". Hidden when nothing is owned.
- **Missing** (new, F21): "**12** not in your library". Select opens `MissingDialog`: the titles with `Status == missing`, grouped by chapter, with year and type, sorted in route order. It helps decide what to download for space. Read-only.

### 7.5 Chapter header (F10)

A generated group per chapter, about 560 px high when it has a cast row and about 330 px when it has none. (Chronological has 20 chapters; 9 of them hold a single title and several introduce nobody. The short variant keeps those from filling the screen.)

- **Background:** scene backdrop = the last node in the chapter with `ItemId` and `Art.Backdrop` (`fillWidth=1600`), top-biased crop, with the shade PNG. Without one: ink-3 → ink gradient plus halftone, no shade. 1 px line border, 6 px corners (mask).
- "CHAPTER 01" (red, T1; numbering restarts per route and is zero-padded to 2 digits; 01–20 in chronological), title "PHASE ONE" (T1, 150 px), facts line "2008 – 2012 ▪ 6 TITLES ▪ 4 OWNED ▪ 1 WATCHED". Details from upstream:
  - a single year when all titles share it ("2008", not "2008 – 2008")
  - "1 TITLE" in the singular
  - the red ▪ separators are images
  - "N WATCHED" turns fg when the whole chapter is watched
  - numbers are digit sprites; the facts line is laid out by Python because its parts vary in width
- **"INTRODUCING"** plus the cast row. Each face:
  - circular portrait (grey variant unless met), 2 px white-14% ring
  - red 3 px ring when met
  - initials (first letters of the first two words of the character name) underneath the image; they show whenever the portrait fails to load, which is how upstream's `onerror` behaves
  - name (T1 small)
  - debut title under the name (skin font, one line, ellipsis). Upstream shows the **debut title** here, not the actor.
- States, as upstream:
  - **met**: debut node watched → colour plus red ring, name fg
  - **locked**: debut node missing → grey at 50% brightness, name dim
  - **unmet**: grey at 75%, name muted
- **Cast row in M1:** a horizontal Kodi `list` inside the chapter group (uniform item size, so a list fits; 124 px pitch, about 13 faces visible). It is focusable and scrolls, so every debut is reachable in place, as upstream's scrolling row (release *Phase Four* has 32). Python fills it with `ListItem`s (portrait art, name image path, state property). Select on a face opens that debut title's `DetailDialog`, matching upstream's `onselect(d.node)`. A focused face lifts 2 px.
- **Cast row in M2:** not focusable; capped at 13 faces plus "+N more"; Select on the chapter opens `CastDialog` (§7.8).
- **Focus:** the chapter group has one focusable element of its own (the header button, a subtle lift) so Left/Right chapter jumps have a landing place and chapters without a cast row are still reachable. Down from it goes to the cast row when present, else the first stop.
- **Portrait source:** curated `Image` → `/Doomsday/api/art/tmdb/{file}`; else library `PersonId` → `/Items/{PersonId}/Images/Primary?fillWidth=240&quality=85`; else `/Doomsday/api/art/person/{ActorSlug}`. This is upstream's `characterPhotoUrl` order. The plugin endpoints fetch from TMDB on first use, so the first load of a face can take seconds or return 404; the initials cover both cases.

### 7.6 Stops: the map (F11)

One generated group per stop, `step` = 280 px high (M1; §6.4). The page order is: chapter header, its stops, the chapter's tail strip, next chapter header, …, finale.

Per stop:

- **Road strip** `Window.Property(dd.s<n>.road)` across the full map width, behind everything.
- **Stop group** at its exact x, rotated −2.5° (even route index) or +2.5° (odd), scaled 1.12 when next-up:
  - card background `#141416`, soft shadow
  - **Owned** (`ItemId` present and status ≠ missing): poster `/Items/{id}/Images/Primary?fillWidth=300&quality=85`, rounded mask, bottom dark gradient. TV nodes use the **series** poster; two nodes of the same series (e.g. `loki-s1`, `loki-s2`) show the same poster.
  - **Missing:** locked poster `/Doomsday/api/art/poster/{type}/{tmdb}` (grey variant, §6.3), dotted halftone overlay, circular padlock badge. If the endpoint returns 404, the card background with the padlock still reads as locked.
  - **Frame** by status (pre-rendered frame PNGs, one visible at a time):
    - missing: white 14%, 1.5 px, dashed
    - owned: white 40%, 1.5 px
    - watched: white, 3 px
    - in progress, or next-up: red, 3.5 px
    - focused: white, 3.5 px (wins over the others)
  - **Watched seal** (white circle with black check) at the top right
  - **Episode bar** (5 px, red over black 70%, minimum fill 6 px-equivalent) only when status is in progress **and** the node has `Episodes.Owned > 0`
  - **Ribbon** above the tile: red "CONTINUE" when this is the next-up stop and it is in progress, else red "UP NEXT"
- **Label** beside the tile (left when the stop is right of centre): the pre-wrapped title image for this route and node (≤3 lines, uppercase T1, dim when missing). Below it the meta line "2008 · SERIES · WATCHED", built from year digits, an optional "· SERIES" image for TV nodes, and one of the four status words: WATCHED, IN PROGRESS, READY, NOT IN LIBRARY. The meta line is red when the stop is in progress or next-up, else muted.
- **Focus:** the focused stop's frame turns white and zooms 106%; a locked poster brightens. Select opens `DetailDialog`. Play/Pause plays (§8).
- **Art virtualization (M1/M3):** Python assigns poster and face URLs only for stops within ±6 of the focused stop and clears the rest (§11.3).

### 7.7 Detail dialog (F12, F22)

Bottom-anchored sheet (`min(1000, 100%−192)` wide), 22 px corners, gradient `#15232a → #0c1417`, strong line border (doom 45% when watched).

- **Left:** poster (or the locked grey poster with halftone and padlock), 2:3 aspect, 220 px wide.
- **Right:**
  - status pill. Text per status:
    - watched: "Watched" (doom)
    - in progress: "3 of 8 episodes watched" or "In progress" (amber)
    - owned: "8 episodes ready" or "Ready to watch"
    - missing: "Not in your library yet"
  - title (T1)
  - meta "2021 · Phase Four · Season 1 · Series"
  - amber episode bar
- **Buttons** (horizontal, focus starts on the first):
  - **Watch / Continue / Watch again** (owned only): movie → play with a resume prompt; TV node → plays the next unwatched episode within the node's seasons, with **Choose episode…** as a second button
  - **Play route from here** (owned only): queues this node and everything owned after it on the route
  - **Open in library** (F23; only when Jellyfin for Kodi has synced the item): opens Kodi's own video info dialog for the movie, or the show's season list for a TV node. Gives trailers, cast, versions and audio/subtitle choices without rebuilding them. Mechanism verified in spike S10.
  - **Close** (Back also closes)
- A missing title shows only **Close**, as upstream.
- The episode bar shows whenever `Episodes.Owned > 0` (any status), as upstream. Upstream's button reads "Watch/Continue/Watch again in Jellyfin"; here the "in Jellyfin" suffix is dropped because playback is local.

### 7.8 Cast dialog (F10 adapted)

In M1 the chapter cast rows scroll in place, so this dialog is only the **all-characters overview**, opened by selecting the hero's "characters met" block (a TV addition; build it in Phase 6 if time allows). In M2 it is also how a chapter's full cast is reached. A full-screen dark overlay titled "INTRODUCING · ALL CHAPTERS" (or "· PHASE FOUR" in M2). It holds a panel grid of faces (6 per row, scrolling) with the same met/unmet/locked states and the "first appears in *Title* (Year)" caption. Select opens that title's detail.

### 7.9 Hero / map transition

- **M1:** the hero, ticker and controls row are the first children of the same `grouplist` as the map, so moving Down scrolls the whole page, as on the web. No special transition is needed. Back from anywhere in the map returns focus to the route tabs (the page scrolls to the top); Back at the top exits.
- **M3:** the same, with Python moving the page group.
- **M2:** when focus enters the map list (`Control.HasFocus(50)`), the hero, ticker and controls slide up off screen (`slide 0,-860`, 300 ms) and the list grows to full height. Up from the first map row, or Back in the map, slides them back and focuses the route tabs.

### 7.10 Finale (F13)

The last group on the page (about 900 px high):

- Curated backdrop `/Doomsday/api/art/tmdb/{Backdrop}` (1280 px source; scaled to fill), top-aligned, 78% opacity, with a radial mask PNG plus a darkening gradient and halftone.
- Content: "THE ROAD ENDS HERE" (doom), "AVENGERS: DOOMSDAY" (T1, about 170 px), "**11** DAYS · IN THEATERS DEC 18, 2026" ("1 DAY" in the singular; the number is doom-coloured), "INTRODUCING", then Doctor Doom's costume portrait (148 px circle on the web; about 200 px here; doom ring and glow, shown as-is, cropped as in §6.3), with name (doom) and actor (skin font). In the finale the caption under the name is the **actor**, unlike the chapter cast rows.
- **Two different release triggers, as upstream:**
  - The **finale** uses whole days left: `daysUntil = floor((local midnight of release − now) / 24 h)`. When that is 0, which is from local midnight at the start of **Dec 17**, the day count disappears (only "IN THEATERS DEC 18, 2026" remains) and non-costume faces lose the green tint.
  - The **ticker** shows "OUT NOW" only when the countdown reaches zero, at local midnight at the start of **Dec 18**. During Dec 17 it still counts hours, minutes and seconds.
  - The port keeps both rules exactly. `daysUntil` is recomputed on each data refresh and when the countdown crosses a day boundary, not only at window open.
- *(Post-release, optional S-D)*: if the finale title is in the library, add a **Watch** button.

The finale has one focusable element so the page can scroll to it. Select does nothing before release.

### 7.11 Loading, error, empty and sign-in states (F17, F14)

- **Loading:** centred "LOADING YOUR PATH" (T1), pulsing. Shown only when there is no cached state (§11.2).
- **Error:** eyebrow "DOOMSDAY", "SOMETHING WENT WRONG", the message (skin font), and a **Try again** button. Specific messages:
  - server unreachable
  - Doomsday plugin missing (`/Doomsday/api/packs` → 404): "Install Doomsday on your Jellyfin server", with the manifest URL
  - Jellyfin version below 12.4 (from `/System/Info/Public`)
  - no packs
- **401** from any call clears the token and opens sign-in (upstream `fail()` behaviour).
- **Sign-in window** (§9): Emblem (rasterized from `Emblem.svelte` SVG, with its green glow), "DOOMSDAY", "YOUR ROAD TO THE FINALE", and the lede "Sign in with your Jellyfin account. The map lights up with what you own and what you've watched." Upstream copy to keep:
  - Quick Connect panel: "YOUR CODE", the code in large doom-coloured digits, "Open Jellyfin on any signed-in device, go to Settings → Quick Connect, and enter this code.", and a pulsing "Waiting for approval…"
  - "Use a password instead"; when Quick Connect is disabled on the server, the password path shows directly
  - errors: "That username and password didn't work." and "The code expired. Start again for a new one."
- **Loading and error screens work without the asset pipeline** in Phase 1 (skin fonts) and are restyled in Phase 3.

### 7.12 Kodi integration (F16)

- The add-on appears under **Add-ons → Video add-ons** and **Program add-ons** (exact listing confirmed in S6).
- Docs show how to pin it:
  - **Favourites:** context menu → Add to favourites
  - **Estuary home** (Add-ons row, or a custom main-menu entry in skins that support it)
  - **A remote button**, via a user keymap file in `userdata/keymaps/` that maps a key to `RunScript(script.doomsday)`. Documented as an optional manual step; the add-on never writes keymaps itself.
- **Widgets (Phase 7):** `plugin://script.doomsday/widget/upnext` returns the next 10 playable items on the last route, with art and progress. `…/widget/countdown` returns a single item whose label is "11 days to Avengers: Doomsday". Skins such as Estuary, Arctic Fuse and AZ2 can show these on the home screen.

### 7.13 Settings (`resources/settings.xml`, new-style format: `<settings version="1">` with `<section>/<category>/<group>/<setting>`)

Action rows are settings of `type="action"` whose `<data>` is `RunScript(script.doomsday, <command>)`; `default.py` dispatches on the argument. The token is **not** a setting (§9.2). Read settings with `xbmcaddon.Addon().getSettings()` typed getters (Kodi 20+).

| Category | Setting | Default |
|----------|---------|---------|
| Server | Server address (with **Find servers…** action: UDP discovery, §9.3) | empty; pre-filled from Jellyfin for Kodi when present |
| Server | Signed in as (read-only) / **Sign out** action | — |
| Server | Sign-in source: Jellyfin for Kodi's sign-in / Own sign-in (Quick Connect or password) | set by spike S9; see §9.1 |
| Server | Verify HTTPS certificate | on |
| Map | Default route (Release / Chronological / Road to Doomsday) | last used |
| Map | Pack (only shown when the server has more than 1 pack) | `mcu` |
| Playback | Playback method: **Auto** / Jellyfin for Kodi / Direct (built-in) / JellyCon | Auto = Jellyfin for Kodi when it has the item, else Direct (§10.1) |
| Playback | Ask to resume | on |
| Appearance | Reduce motion | off |
| Appearance | Greyscale method: Auto / On device / Server / Dim only | Auto |
| Advanced | Image quality (poster width 240/300/400) | 300 |
| Advanced | Debug logging (never logs tokens) | off |
| Advanced | Pretend the time is… (`dd.debug.now`; only visible with debug logging on; for testing the release-day states) | empty |
| Advanced | Clear Doomsday image cache | action |

---

## 8. Navigation and remote control

### 8.1 Focus graph (home)

```
                                   [User name] (Up from hero buttons)
[Hero: Resume/Watch] ⇄ [Hero: Details] ⇄ [Characters met → overview]
       ↓
[Tab Release] ⇄ [Tab Chronological] ⇄ [Tab Essentials] ⇄ [Save playlist] ⇄ [Play route] ⇄ [Missing]
       ↓
[Chapter 01 header] → [cast row ⇄ faces] → [stop] → [stop] → … → [Chapter 02 header] → … → [Finale]
```

In M1/M3 every `onup`/`ondown` is written by `gen_skin.py`. Buttons that are hidden (no next-up, nothing owned) must not strand focus: the generator gives each row a fallback target, and Python sets initial focus by state (§7.2).

### 8.2 Key mapping

Only D-pad, Select, long-press Select and Back are required. Everything else is a shortcut. The action ids in this table are what Kodi's default keymaps are expected to send; **spike S11 presses every key on the owner's remote and records the action id that reaches `onAction`**, and this table is corrected from that.

| Remote | Kodi action (expected) | Context | Behaviour |
|--------|------------------------|---------|-----------|
| D-pad Up/Down | `ACTION_MOVE_UP/DOWN` | map | Previous / next stop or chapter element |
| D-pad Left/Right | `ACTION_MOVE_LEFT/RIGHT` | stop, chapter header | **Jump to the previous / next chapter header.** Stops and headers have no horizontal neighbours, so these keys are free. |
| D-pad Left/Right | | cast row | Move between faces (normal list behaviour) |
| Select | `ACTION_SELECT_ITEM` | stop | Open detail |
| Select | | face | Open the debut title's detail |
| Select | | chapter header | M1: no action. M2: open cast dialog |
| Long-press Select | `ACTION_CONTEXT_MENU` | stop | Context menu (`Dialog().contextmenu`): Play, Play route from here, Details, Open in library (F23), Mark watched / unwatched (F24), Refresh. This is the only route to these actions that every remote has, so nothing may exist *only* behind a shortcut key. |
| Play/Pause | `ACTION_PLAYER_PLAY` (79) or `ACTION_PLAYER_PLAYPAUSE` (229) or `ACTION_PAUSE` (12) | stop / hero | Shortcut: play immediately (resume prompt if relevant). Handle all three ids. Ignore them while a video is already playing, so the key keeps its normal pause meaning. |
| Fast-forward / Rewind | `ACTION_PLAYER_FORWARD` (77) / `ACTION_PLAYER_REWIND` (78); some remotes send `ACTION_PAGE_DOWN/UP` | map | Shortcut: next / previous chapter (same as Left/Right) |
| Info (if the remote has it) | `ACTION_SHOW_INFO` | stop | Detail |
| ≡ menu (2019 remote) | none by default | — | Not used. It opens SHIELD settings unless the user remaps it. |
| Back | `ACTION_NAV_BACK` (92), also `ACTION_PREVIOUS_MENU` (10) | dialog | Close |
| Back | | map | Return to the route tabs (page scrolls to the top) |
| Back | | top | Exit the add-on |
| Home | handled by Android | anywhere | Leaves Kodi. Nothing to do, except that state must already be saved (§11.2). |

Implementation notes:

- A Python `WindowXML.onAction` receives every action after the focused control has had its turn, so Left/Right on a stop arrive there. Because the script overrides `onAction`, it must call `close()` itself for Back.
- F24 calls Jellyfin (`POST` / `DELETE /UserPlayedItems/{itemId}`; path verified in S1), then refreshes the route. For a TV node it applies to every owned episode in the node's seasons, after a confirm dialog that states the count. With Jellyfin for Kodi installed, the Kodi library picks the change up through its normal sync.

### 8.3 "Up next" jump

On load, focus sits on the hero **Resume/Watch** button (or the fallback in §7.2). Two extra ways reach the next-up stop without scrolling the whole route:

- **Details** on the hero opens the next-up title's dialog directly.
- Moving Down from the route tabs lands on the **next-up stop**, not the first chapter: Python handles that one transition with `self.setFocusId(<stop button id>)` (M1/M3) or `self.getControl(50).selectItem(index)` followed by `self.setFocusId(50)` (M2). Up from there walks back through the map normally, and Left jumps to the chapter header. If there is no next-up stop, Down goes to the first chapter header.

A 62-stop route never needs 40 presses to reach the current title.

---

## 9. Authentication and session

### 9.1 Sign-in methods (in order of preference on TV)

1. **Reuse Jellyfin for Kodi's sign-in** (the likely first-run path for the owner; the Kodi counterpart of upstream reading the web client's `jellyfin_credentials`). When `System.HasAddon(plugin.video.jellyfin)` is true:
   - read `special://profile/addon_data/plugin.video.jellyfin/data.json` → `Servers[0]` → `address`, `UserId`, `AccessToken` (older files use `ManualAddress` / `LocalAddress`; accept those too)
   - validate with `GET /Doomsday/api/me`
   - the first-run screen then shows one button: **"Continue as <name> (from Jellyfin for Kodi)"**, with "Sign in another way" beneath it
   - This is **not a public contract** (Appendix D). Wrap it in try/except; on any surprise fall through to Quick Connect without an error.
   - What Doomsday borrows is the server address and the credentials. It still sends every request itself.
   - **Device identity is an open question (spike S9).** A Jellyfin token belongs to a device entry (the DeviceId the token was issued to). Doomsday sending that token with its own `DeviceId`, `Client` and `Device` values could be rejected by Jellyfin 12, could rename or re-attribute Jellyfin for Kodi's device entry in the dashboard, or could be harmless. S9 tests three variants against the owner's 12.4 server and looks at *Dashboard → Devices* and *Activity* after each: (a) borrowed token with Jellyfin for Kodi's own DeviceId (read from `addon_data/plugin.video.jellyfin/jellyfin_guid`) and Doomsday's client name; (b) borrowed token with the same DeviceId **and** the same Client/Device/Version strings that add-on sends; (c) borrowed token with Doomsday's own DeviceId. Rule for picking: use the first variant that returns 200 and leaves Jellyfin for Kodi's device entry and its playback reporting unchanged after a play/stop cycle. If none does, borrow only the server address and require method 2.
   - **Default until S9 is done:** variant (b) for read-only calls, and never use a borrowed token for Direct-mode session reporting (`/Sessions/Playing*`), because those calls would land on Jellyfin for Kodi's own session. Direct mode with a borrowed token asks for a Quick Connect sign-in first.
2. **Quick Connect** (port of `startQuickConnect`). Gives Doomsday its own token and its own device entry ("Doomsday for Kodi"), which is the clean option and the fallback for everything above:
   - `GET /QuickConnect/Enabled` (if false or failing, go straight to method 3)
   - `POST /QuickConnect/Initiate` → show the 6-character code in big digits
   - poll `GET /QuickConnect/Connect?secret=` every 3 s for up to 10 min (cancel on Back); the poll runs in a worker thread with `waitForAbort(3)`
   - `POST /Users/AuthenticateWithQuickConnect {Secret}`
   - Instructions: "Open Jellyfin on any signed-in device, go to Settings → Quick Connect, and enter this code."
3. **Username and password**: Kodi on-screen keyboard (`Dialog().input`, with `option=xbmcgui.ALPHANUM_HIDE_INPUT` for the password), then `POST /Users/AuthenticateByName {Username, Pw}`. The password is never stored.

### 9.2 Session storage

- Session data (server URL, user id, user name, token, sign-in source, device id) goes in **`special://profile/addon_data/script.doomsday/session.json`**, not in `settings.xml`. A token stored as a setting can show up in the settings dialog and in debug dumps of settings. Each Kodi profile gets its own file, so its own Jellyfin user.
- With a borrowed sign-in, do not copy the token: store `"source": "jellyfin-for-kodi"` and re-read `data.json` at each launch, so a re-login in that add-on is picked up.
- **Device id (own sign-in):** a UUID generated once and stored in `session.json`.
- **Sign out:** own sign-in → `POST /Sessions/Logout` (best effort), then delete the token. Borrowed sign-in → just forget the choice; **never** call `/Sessions/Logout` with a borrowed token, because that would sign Jellyfin for Kodi out.
- **Never log tokens.** The logger scrubs `Token="…"`, `AccessToken`, `ApiKey=` and anything after `|Authorization=` in URLs. A unit test feeds the logger each pattern.
- 401 handling by source: own token → clear it and open sign-in (upstream `fail()` behaviour). Borrowed token → do not clear anything; show "Jellyfin for Kodi's sign-in was not accepted" with "Sign in another way".

### 9.3 Server discovery and validation

- **Find servers…**: UDP broadcast "Who is JellyfinServer?" to port 7359, collect replies for 3 s, and list `Name — Address`. This requires the server's auto-discovery setting, which is on by default. Low priority: the owner's address comes from Jellyfin for Kodi, and manual entry covers the rest. Build it in Phase 6, and check on the SHIELD that UDP broadcast works from Kodi's Python on Android.
- **Manual entry**: normalize the scheme, strip a trailing `/`, and keep any base URL path (e.g. `/jellyfin`).
- **Validate**:
  - `GET /System/Info/Public` → must be version ≥ 12.4.0 (compare as integer tuples, not strings), else show an error. This call is anonymous.
  - `GET /Doomsday/api/packs` with the token → 404 means "plugin not installed"
  - optional `GET /Doomsday/api/version` (S-A)

### 9.4 Request authentication on Jellyfin 12

- Every request sends `Authorization: MediaBrowser Client="Doomsday for Kodi", Device="<Kodi device name, e.g. SHIELD Android TV>", DeviceId="<uuid>", Version="<addon version>", Token="<token>"`. This is upstream's `authHeader()` with a different client name. Values must not contain `"` or `,`; strip them from the device name (`xbmc.getInfoLabel('System.FriendlyName')`). With a borrowed sign-in, the identity fields follow the S9 result (§9.1).
- **Do not use** `X-Emby-Token`, `X-Emby-Authorization`, `X-MediaBrowser-Token` or `?api_key=`. Jellyfin 12 removed or disabled these "legacy" methods by default (jellyfin/jellyfin#15559, and several client breakages reported in 2026).
- **Anonymous image URLs** (`/Items/{id}/Images/*`, `/Doomsday/api/art/*`) need no token, so Kodi can load them as plain URLs. The three `/Doomsday/api/art/*` routes are `[AllowAnonymous]` in the controller (checked). Upstream relies on Jellyfin's item image endpoint being anonymous; S1 confirms that still holds on the owner's 12.4 server from the SHIELD (one `curl` without a header).
- **Stream URLs (Direct mode only)** are assumed to need auth; S1 checks whether 12.4 actually requires it for `/Videos/{id}/stream`. Pass the header through Kodi's pipe syntax: `…/Videos/{id}/stream?static=true&mediaSourceId=…&playSessionId=…|Authorization=MediaBrowser%20Token%3D%22<token>%22` (value URL-encoded). S1 verifies this on 12.4 with a real file, including a seek (range requests must carry the header too). Sources disagree on whether an `ApiKey` query parameter replaced `api_key`; S1 tests it and it is used only if S1 shows it works. Check `kodi.log` at debug level for the token after playing; if Kodi logs the header, document it and keep debug logging off outside development (R18).
- **TLS:** see §4.2 item 6 (S12). The "Verify HTTPS certificate" setting exists for self-signed servers; when it is off, image and stream URLs handed to Kodi need `|verifypeer=false` as well.
- Every 401 is handled by sign-in source (§9.2).

---

## 10. Playback and watch-state sync

The author's promise is that watched state comes from Jellyfin, whatever the client. Every playback path must therefore end with Jellyfin knowing the position and whether the item was played. Exactly one component reports each playback: Jellyfin for Kodi for items it plays, our service for Direct items.

### 10.1 Playback method selection ("Auto")

Auto picks per item, in this order:

1. **Jellyfin for Kodi** (preferred when detected): `System.HasAddon(plugin.video.jellyfin)` is true and the item maps to a Kodi library id (§10.2a). The add-on reports progress and played state to Jellyfin itself. The owner runs it against a 12.4 server today, which is direct evidence it works there.
2. **Direct (built-in)**: for items Jellyfin for Kodi has not synced (a library excluded from sync, a sync still running, an item added seconds ago), and for setups without it. Always available once Phase 5 is done.
3. **JellyCon**, only if the user picked it and `plugin.video.jellycon` is installed: hand off to its play URL (format verified in spike S6). JellyCon reports progress itself.

Until Direct exists (fast-track and Phases 1–4), an item that cannot be mapped shows "Not in the Kodi library yet. Open Jellyfin for Kodi and let it finish syncing." instead of playing.

### 10.2a Playback through Jellyfin for Kodi (preferred)

1. **Map the Jellyfin item to a Kodi library id.** Two lookups, tried in order:
   - **(i) Jellyfin for Kodi's own mapping database** (preferred; non-public contract, Appendix D): open `special://database/jellyfin.db` read-only with the stdlib `sqlite3` module (`sqlite3.connect("file:<path>?mode=ro", uri=True, timeout=1)`), and run `SELECT kodi_id, media_type FROM jellyfin WHERE jellyfin_id = ?`. Movies: `jellyfin_id` is the node's `ItemId`. Episodes: `jellyfin_id` is the episode's Jellyfin id from `/Shows/{id}/Episodes` or `/Playlists/{id}/Items`. This is exact, including when the library holds two versions of a film. Any exception (file missing, locked during a sync, schema changed) falls through to (ii). Never write to this file.
   - **(ii) Match on TMDB id through JSON-RPC** (public API): `VideoLibrary.GetMovies` with `properties: ["uniqueid", "file", "resume", "playcount"]`, match `uniqueid.tmdb == node.Tmdb` client-side (JSON-RPC has no filter on `uniqueid`; fetch once per session and cache). For TV: `VideoLibrary.GetTVShows` matched on `uniqueid.tmdb`, then `VideoLibrary.GetEpisodes {tvshowid, season}` matched on season and episode number. If several movies share the TMDB id, take the first, as the server does.
   - Which ids `jellyfin.db` really holds depends on the add-on version and its sync mode (add-on paths or native paths). **Spike S10 records both and checks (i) and (ii) on the owner's SHIELD for one movie and one episode.**
2. **Resume prompt.** Read the Kodi library item's `resume.position`. If it is > 0 and "Ask to resume" is on, ask `Dialog().contextmenu(["Resume from 00:42:10", "Play from beginning"])`.
3. **Play** with JSON-RPC `Player.Open {"item": {"movieid": N}, "options": {"resume": true|false}}` (or `episodeid`). Jellyfin for Kodi's own service sees the playback and reports start, progress and stop.
4. **Do not report anything ourselves in this mode.** Two reporters for one playback would create a second session on the server.
5. **Known gap to check in S10:** the Kodi library's resume point and play count are Jellyfin for Kodi's copy and can lag the server by a sync interval. The decision *which* title or episode is next always comes from the server (`/routes`, `/Shows/{id}/Episodes`); only the resume position for the prompt comes from Kodi. If S10 shows the Kodi copy is often stale, read the position from the server (`UserData.PlaybackPositionTicks` on the item) instead and pass it to `Player.Open` as `options.resume` in its time form (`{"hours":…, "minutes":…, "seconds":…}`).

### 10.2 Direct playback (built-in, fallback)

1. `POST /Items/{id}/PlaybackInfo?userId=` with a permissive `DeviceProfile` (direct play everything the SHIELD decodes, high `MaxStreamingBitrate`). Take `MediaSources[0]` (or ask, if several versions exist) and `PlaySessionId`. If the chosen source reports `SupportsDirectPlay` and `SupportsDirectStream` both false, show "This title can't be played directly. Play it through Jellyfin for Kodi." Transcoding is out of scope for Direct mode.
2. Build the stream URL (static, header pipe, §9.4). Create a `ListItem` with title, art and `InfoTagVideo` (title, year, plot if fetched). External subtitles: if S1 shows the subtitle endpoints need auth, download `.srt`/`.ass` streams to `special://temp/doomsday/subs/` first and pass local paths to `setSubtitles`; otherwise pass the URLs. Embedded audio and subtitle tracks need nothing: Kodi reads them from the file.
3. **Resume prompt:** if `PlaybackPositionTicks > 0` and "Ask to resume" is on, use `Dialog().contextmenu(["Resume from 00:42:10", "Play from beginning"])`. Only for a title the user started by hand, never between items of a running queue.
4. **Start at the resume position.** Candidates, tested in S1 in this order, first one that works wins: `InfoTagVideo.setResumePoint(seconds, total)` on the `ListItem`; the `StartOffset` list-item property; `Player.seekTime()` after `onAVStarted`.
5. Start with `xbmc.Player().play(url, listitem)` for a single title started from the window. Queue items are `plugin://script.doomsday/play?id=…` paths resolved with `setResolvedUrl`.
6. **Hand-off to the service.** Before starting, the caller writes a JSON blob to `Window(10000).setProperty("doomsday.play.<itemId>", …)` with ItemId, MediaSourceId, PlaySessionId and the server/user it belongs to, and sets the list-item property `doomsday.itemid`. The service matches the playing item by that property (fallback: by the item id in the playing URL).
7. **ProgressReporter** (an `xbmc.Player` subclass inside `service.py`, D10):
   - `onAVStarted` → `POST /Sessions/Playing` (ItemId, MediaSourceId, PlaySessionId, PositionTicks, CanSeek, `PlayMethod: "DirectPlay"`)
   - every 10 s, and on pause, resume and seek → `POST /Sessions/Playing/Progress` (IsPaused, PositionTicks)
   - `onPlayBackStopped` / `onPlayBackEnded` / `onPlayBackError` → `POST /Sessions/Playing/Stopped` with the last known PositionTicks (the player has already closed, so the position comes from the last tick, not from `getTime()`)
   - The server decides played/resume using its own thresholds, exactly as for any Jellyfin client.
   - If the stopped call fails (network), queue it in `addon_data/pending.json` and retry when the service next starts or the next playback begins.
   - It ignores every playback that has no `doomsday.itemid` hand-off, so it never interferes with Jellyfin for Kodi or other add-ons.
   - If Kodi is killed mid-playback (Home, then Android reclaims it), no stopped call is sent. The last 10 s progress call has already saved the position on the server, so at most 10 s are lost.

**Lifetimes (decided, D10).** The reporter lives in the service. The window script cannot host it for queued items, and a `plugin://` resolve ends as soon as it returns. Spike S8 only verifies the hand-off mechanism in step 6 and that `onPlayBackStopped` fires in the service for both start paths.

### 10.3 Movies

The primary action plays (or resumes) the movie item `ItemId` through the backend chosen in §10.1.

### 10.4 TV nodes (seasons-scoped)

Upstream's TV nodes cover **specific seasons only** (e.g. `loki-s1` vs `loki-s2`).

- The node's `ItemId` is the **series** id. Several nodes can share it (`loki-s1`/`loki-s2`, `what-if-s1/2/3`, `daredevil-born-again-s1/2`).
- `GET /Shows/{seriesId}/Episodes?userId=&season=<n>&fields=UserData,Overview&isMissing=false` for each season in `node.Seasons` (all seasons, specials included, only if the node lists none; every TV node in the current pack lists exactly one season). Keep only episodes whose season number (`ParentIndexNumber`) is in `node.Seasons`, as the server does. Sort by (season, episode). Parameter names are verified in S1.
- **Watch/Continue** plays the first in-progress episode (unplayed with a resume position), else the first unplayed, else (Watch again) the first episode. Then it queues the remaining episodes of the node in order.
- **Mapping in Jellyfin for Kodi mode:** each episode's Jellyfin id → `jellyfin.db` → `episodeid`; fallback: show by `uniqueid.tmdb == node.Tmdb`, then season and episode number. The season-scoped rules above are unchanged, because the episode list and the choice of episode still come from the server; only the last step (which Kodi item to open) differs. An episode that maps to nothing is skipped in a queue and reported once ("2 episodes are not in the Kodi library yet").
- **Choose episode…** opens a `Dialog().select` list with thumbs and ✓ markers.

### 10.5 Play this route / Play route from here (F22)

- **MVP (upstream server):** call the existing `POST …/routes/{r}/playlist`, then `GET /Playlists/{PlaylistId}/Items?userId=&fields=UserData` to get the server's ordered item list (movies plus the right episodes). This is exactly upstream's `GetPlayableItems`.
  - Side effect: the user's private Jellyfin playlist is created or updated, which is what "Save as playlist" does anyway. The UI says so ("Also saved as your Jellyfin playlist").
- **With S-C:** `GET …/playable` instead, with no side effect.
- **Queue in Jellyfin for Kodi mode:** map each item to a Kodi library id (§10.2a), then `Playlist.Clear {playlistid: 1}`, `Playlist.Add {playlistid: 1, item: {movieid|episodeid}}` for each (one batched JSON-RPC request), and `Player.Open {item: {playlistid: 1, position: 0}}`. Jellyfin for Kodi reports each item as it plays. Items it has not synced are added as Direct `plugin://` entries once Direct exists; before that they are skipped with one notice.
- **Queue in Direct mode:** a Kodi video playlist of `plugin://script.doomsday/play?id=<itemId>` items. Each entry resolves lazily (PlaybackInfo + URL) when Kodi reaches it, so play sessions stay fresh. Every entry needs a `ListItem` with title and art set up front, or the playlist shows raw URLs.
- Both start at the next-up item (or the selected node's first item).
- **Size:** the release route expands to roughly 41 movies plus every episode of 21 seasons (on the order of 200 entries). Cap the queue at the next 50 playable items; "Play route" can be pressed again later, and it always starts from the current next-up.
- Skip items already played when starting from next-up. Playing from a specific node plays from there regardless.

### 10.6 Refreshing the map after playback

The map must update after a title is watched, whichever backend played it.

- **Trigger.** The service sets `Window(10000)` property `doomsday.refresh` to a timestamp on `onPlayBackStopped` / `onPlayBackEnded` (for any video, since Jellyfin for Kodi playbacks carry no Doomsday marker). The home window polls that property in its existing 1 s loop; `onFocus`-style callbacks are not reliable for "the window is showing again".
- **Timing.** In Jellyfin for Kodi mode the stop report to the server is sent by another add-on, asynchronously. So re-fetch `/routes/{id}` at **2 s, 5 s and 10 s** after the stop. Apply each response (diff by node key; unchanged responses cost nothing visible). Stop early once the played node's `Status` or `Episodes.Watched` differs from before playback. If nothing changed after 10 s, stop: a short watch of an already in-progress title legitimately changes nothing. S10 measures the real delay on the owner's setup and these numbers are adjusted to cover it.
- **Direct mode** uses the same schedule, starting when the service's stopped call returns.
- The 5-minute background refresh (§11.2) is the safety net for anything missed, including titles watched on another device.

---

## 11. Data, caching and performance

### 11.1 Requests per screen

| Moment | Calls |
|--------|-------|
| Launch | `/Doomsday/api/me` (validate the token), `/Doomsday/api/packs`, `/routes/{last}`. As upstream: if the saved pack id is gone use the first pack; if the saved route id is gone use the pack's first route; no packs → error "No path packs are installed." |
| Route switch | `/routes/{id}` |
| After playback | `/routes/{id}`, up to 3 times (§10.6) |
| Play (Jellyfin for Kodi mode) | No HTTP. One `sqlite3` read or one cached JSON-RPC library query, then `Player.Open` |
| Play (Direct mode) | `/Items/{id}/PlaybackInfo`, then the session reports |
| Detail (TV) | `/Shows/{id}/Episodes` (per season) |
| Images | Anonymous image URLs, cached by Kodi |

### 11.2 Cache-first paint

- Store the last `PathState` per route in `addon_data/cache/<pack>-<route>.json` with a timestamp.
- On open, render the cached state immediately (no "Loading" screen), fetch fresh state in the background, and diff by node `Key`. Only re-set the properties of rows that changed, so focus is never lost.
- The cache file is per server and user (`cache/<sha1(server+userId)[:8]>-<pack>-<route>.json`) so switching user never shows someone else's progress. Write it atomically (temp file, then rename); Kodi can be killed at any time on Android.
- If the fresh response has a different node list than the generated XML for that route (pack drift), switch to the generic list window (§12.4).
- Refresh triggers: window open, route switch, after playback (§10.6), the context-menu "Refresh", and every 5 min while the window is visible and no video is playing.
- All HTTP has a 10 s timeout and runs off the GUI thread. A failed background refresh keeps the cached view and shows one small "Couldn't refresh" notification; it never replaces a working screen with the error screen.

### 11.3 Images on the SHIELD

| Image | Request size | Notes |
|-------|--------------|-------|
| Posters | `fillWidth=300` (setting) | 2× the 150 px tile width, so the 1.12 and 1.06 zooms stay sharp. Decoded: about 0.5 MB each. |
| Backdrops (hero, chapters) | 1920 / 1600 | Decoded: about 8 MB / 5.8 MB each. At most the hero plus 2 chapter scenes assigned at once. |
| Logos | 800 | |
| Faces | 240 | |

- Locked posters and TMDB faces are 342/185 px from the plugin cache, which is fine.
- All dynamic images use `<texture background="true">` and fade in on load (`<fadetime>200</fadetime>`).
- **Art virtualization (M1/M3).** Assume Kodi keeps textures loaded for controls that are merely scrolled out of a `grouplist` (S5 measures whether it does). Python therefore keeps a window of assigned art around the focus: posters for stops within ±6 of the focused stop, the scene and faces of the focused chapter and its neighbours, the hero backdrop only while the hero is on screen. Everything else has an empty texture path. On each focus change Python updates the window (a handful of `setProperty` calls). Budget, checked in S5 and in the device checklist: **≤ 150 MB** growth in Kodi's graphics memory with the map open and after scrolling the whole release route.
- **M2** needs none of this: lists load only the rows near the viewport.
- **Kodi's texture cache keys on the URL.** Image URLs carry no version tag, so if artwork is changed on the server, Kodi keeps showing the old image until its cache entry is refreshed. Acceptable; "Clear Doomsday image cache" in Settings removes the entries for the server's URLs (via JSON-RPC `Textures.GetTextures` / `Textures.RemoveTexture`).
- First-time loads of `/Doomsday/api/art/*` images are slow (the server fetches them from TMDB on demand) and can 404 for a day after a miss. The layouts must look right with those images absent.
- **Greyscale via Pillow (D5a):** process in a worker thread, write `gray/<sha1(url)>.jpg`, then swap the item's art path when done. The coloured or dim variant shows meanwhile. Cap the cache (for example 300 files, LRU) and add a "Clear Doomsday image cache" action.

### 11.4 Python and XML budget

- Never run Python per frame. The only periodic Python is the 1 s countdown tick, the 10 s progress report during playback, and the 5 min refresh.
- Where lists are used (cast rows, the generic list window, dialogs), build all items in one `addItems` call with every property set up front.
- M1 puts about 1,000–1,300 controls in the home window (62 stops × about 14, chapter groups, saga segments, digit slots). Kodi evaluates each control's visibility condition every frame. S5 measures the open time and frame rate; S2 then tunes (fewer controls per stop, e.g. one frame image whose texture Python switches instead of five frame images with conditions).
- Property updates are batched: compute the full new state in Python, diff against the last state, then set only the changed properties. Never clear and rebuild.
- Generated XML and images are checked into `resources/skins` (so a release zip needs no build tools), and CI regenerates them to confirm the checked-in copy matches. PNG output must be deterministic for that check: pin Pillow and `pngquant` versions in CI, strip metadata, and compare images by decoded pixels if byte equality proves flaky.

---

## 12. Repository layout and build pipeline

### 12.1 Layout (additions only; upstream files untouched)

```
Jellyfin-doomsday-kodi/
├─ (upstream tree: src/, web/, packs/, tests/, docs/, dev/, …)
├─ docs/kodi/PORTING_PLAN.md                 ← this document
├─ kodi/
│  ├─ script.doomsday/                       ← the add-on (zip root)
│  │  ├─ addon.xml  default.py  plugin.py  service.py   (plugin.py and service.py from Phase 5)
│  │  ├─ icon.png  fanart.jpg  LICENSE.txt
│  │  └─ resources/
│  │     ├─ settings.xml
│  │     ├─ language/resource.language.en_gb/strings.po
│  │     ├─ lib/doomsday/{core,api,playback,ui,kodi}/…
│  │     └─ skins/Default/
│  │        ├─ 1080i/*.xml                    (templates + generated)
│  │        └─ media/{text,digits,road,masks,shades,ui}/…
│  ├─ tools/
│  │  ├─ render_text.py     (Pillow + fonts → T1 PNGs, digit sprites)
│  │  ├─ bake_road.py       (route geometry → strips, dedupe, pngquant)
│  │  ├─ render_textures.py (halftone, grain, shades, masks, rings, emblem)
│  │  ├─ gen_skin.py        (Jinja2 templates → per-route window XML)
│  │  ├─ build_assets.py    (orchestrates; writes assets/manifest.json with pack hash)
│  │  └─ package.py         (zip, version stamp, checksum)
│  ├─ spikes/               (throwaway add-ons S0…S12; results go to docs/kodi/spikes/S<n>.md)
│  ├─ tests/                (pytest: core logic, api with fake server, layout, XML lint)
│  ├─ fonts/                (OFL fonts used at build time only + OFL.txt)
│  ├─ requirements-dev.txt  (pillow, jinja2, pytest, kodistubs, kodi-addon-checker, ruff, mypy)
│  └─ README.md             (install on SHIELD, dev loop)
└─ .github/workflows/kodi.yml
```

### 12.2 Build steps (`make -C kodi` or `python kodi/tools/build_assets.py`)

1. Read `packs/*.json` (the same files the server embeds) and validate them with the upstream schema.
2. `render_text.py`: every T1 string, using wrap rules ported from `PathMap.wrap()` and scaled to TV sizes. It also produces digit sprites.
3. `render_textures.py`: halftone, grain, shades, masks, rings, padlock, seal, ribbon, dashed frames, emblem, and the button 9-slices.
4. `bake_road.py`: for each route, the stop positions, strips (3 variants), chapter leads and tails, and `road_index.json` (node key → x, y, tilt, side, strip ids).
5. `gen_skin.py`: expands XML templates into one home window per route (stop groups, chapter groups, saga segments, digit slots, focus wiring), writes `layout_index.json`, and records hashes. Every generated file starts with a "generated, do not edit" comment.
6. `package.py`: produces `script.doomsday-<version>.zip` with an exact folder root. Excludes tests and tools.

### 12.3 CI (`.github/workflows/kodi.yml`)

- **Lint:** `ruff`, `mypy --strict` on `core`/`api`.
- **Test:** `pytest` (with `kodistubs` plus small fakes for `xbmc`/`xbmcgui`).
- **XML lint:** every skin XML parses; control ids are unique per window; every `onup/ondown/onleft/onright` target exists; every texture path referenced exists in `media/`; every `Window.Property(dd.*)` name used in XML is one Python sets (checked against a generated list).
- **Content check:** the zip contains no image that is not produced by `kodi/tools` (guards the "no studio art" rule, §18), and no file over 1 MB.
- `build_assets.py --check`: regenerating produces no git diff.
- `kodi-addon-checker --branch omega` (and `piers` once published).
- Package the zip as a workflow artifact. On a tag `kodi-v*`, attach it to a (private) GitHub release.
- Upstream's existing `build.yml` keeps running unchanged.

### 12.4 Pack drift

- The add-on's `assets/manifest.json` stores, per route, the ordered list of node keys the generated XML was built for, plus each node's title.
- At runtime the add-on compares the server's `/routes/{id}` node keys, in order, with that list. Upstream changes packs in point releases (1.0.1 added 7 titles), and the owner's server updates from the upstream catalog independently of this add-on, so this will happen.
  - **Exact match:** use the generated window.
  - **Any difference** (a title added, removed or reordered, or a route the build has never seen): the generated positions and road no longer fit, so open the **generic list window** for that route. It shows every stop with skin-font text and all functions (status, play, playlist, countdown). A one-time notification says "The server has a newer title list. Update Doomsday for Kodi for the full map."
  - A title whose text changed but whose key did not keeps the generated window; the label image is stale until the next build. Accepted.
- `/api/version` (S-A), if present, lets this check run before the first route fetch. It is not required.
- Upstream sync is a documented `git fetch upstream && git merge upstream/main`. CI regenerates assets whenever `packs/` changes.

---

## 13. Testing strategy

### 13.1 Unit tests (off-device, pytest)

| Area | Cases |
|------|-------|
| `core.chapters` | Contiguous grouping with repeats (chronological has 20 chapters with phases recurring, 9 of them single-title); offsets; "The saga" default; year range collapses to one year; "1 title" singular; scene = last node with `ItemId` and backdrop; initials from the first two words |
| `core.hero` | featured = next-up, else last owned; tag text; meta builder |
| `core.saga` | % rounds half up (e.g. 1/8 → 13, 5/8 → 63; guards against Python's banker's rounding); owned and watched counts; characters met excludes the finale; essentials has 51 debuts, the full routes 122; segment states |
| `core.countdown` | Local-midnight target; D/H/M/S split; days unpadded, others 2 digits; zero clamp; 3-digit days; DST transition days; ticker "released" only at zero; finale `daysUntil` is 0 during the whole day before release (the Dec 17 case) and "1 day" is singular; date parsing does not use `strptime` |
| `core.road` | Stop x/y against values computed from the upstream formula (golden file generated once by running the TypeScript math); tilt sign by index parity; label side; lit variant per row for: nothing watched, partial, last watched in the middle with unwatched stops before it, whole chapter watched (tail lit), missing stops in between; no tail on the last chapter when the pack has no finale |
| `core.wrap` | Parity with upstream `wrap()` (≤3 lines, ellipsis, minimum 9 characters per line) for every title in the pack at every width that occurs, including the two 43-character titles |
| `api` | Header format (no legacy headers, ever); 401 → `AuthError`; PascalCase parsing with omitted nulls; base-URL paths; Quick Connect polling and cancel; timeouts |
| `playback` | Resume ticks ↔ seconds; reporter call sequence; reporter ignores playbacks without the hand-off; offline queue; route-queue start index and 50-item cap; TV next-episode choice; season filter; backend selection (mapped → Jellyfin for Kodi, unmapped → Direct, unmapped before Direct exists → message) |
| `playback.jf4k` | Mapping against a fixture `jellyfin.db` built in the test (movie, episode, missing id, locked file, missing file, wrong schema → fallback); TMDB fallback against recorded JSON-RPC replies, including two movies with the same TMDB id; `data.json` parsing for the current and the legacy key names; a borrowed sign-in never triggers `/Sessions/Logout` |
| `core.refresh` | Post-playback schedule: stops early on change, stops after the cap, applies responses in order |
| Generated skin | The XML lint in §12.3 run as tests; ids in `layout_index.json` match the XML; each route's XML has exactly the pack's node count |
| Status parity | Port upstream `StatusRulesTests` cases to verify the Python models interpret server statuses identically (also future-proofs option B) |

A fake Jellyfin server fixture (`http.server` in a thread) serves recorded JSON captured from the dev server (`dev/up.sh` → Jellyfin 12.4 on :8097 with placeholder media, login `dev/dev`). Record fixtures for at least: nothing owned, some owned, one movie in progress, one TV node in progress, a whole chapter watched, everything watched ("caught up"). `dev/up.sh` needs Docker and a plugin build (`dotnet build -c Release`, .NET 10 SDK); see §14.1.

### 13.2 Integration (desktop Kodi)

- Desktop Kodi 21.3 (Linux or Windows) pointed at `dev/up.sh`'s server; a 22 build for the Phase 6 pass. The add-on is symlinked into `~/.kodi/addons/` and enabled once in the add-on browser. Re-running the add-on picks up Python and XML changes; `ReloadSkin()` is not needed for add-on windows.
- Install **Jellyfin for Kodi** in the desktop Kodi too and sync it against the dev server, so the preferred playback path (§10.2a) can be tested off-device. Use the same add-on version the owner has (recorded in S0).
- Scripted smoke test through Kodi JSON-RPC (`Addons.ExecuteAddon`, `Input.Down`/`Select`, `GUI.GetProperties`) plus screenshots (`TakeScreenshot`) compared with reference PNGs (tolerance-based) for the hero, a chapter, the map, the detail dialog and the finale.

### 13.3 Device test checklist (SHIELD TV Pro)

Each item has a pass condition. Record results in `docs/kodi/test-runs/<date>.md`.

1. **Install and sign in.** Install from zip on Kodi 21.3. First run offers "Continue as <name> (from Jellyfin for Kodi)" and reaches the map with no typing. Separately: sign out, then sign in with Quick Connect from a phone.
2. **Launch time.** From pressing Select on the add-on to a focusable hero: ≤ 3 s with a cache, ≤ 6 s without (stopwatch on a screen recording, 3 runs, worst case).
3. **Scrolling.** Hold Down through the 62-stop release route: ≥ 50 fps on Kodi's debug overlay throughout; posters for the focused stop and its neighbours are visible within 0.5 s of stopping. Graphics memory growth ≤ 150 MB (§11.3).
4. **Navigation.** Using only D-pad, Select, long-press Select and Back: switch route, jump chapters with Left/Right, open a face's title, open the context menu, return to the tabs with Back, exit with Back. Focus is never lost (there is always exactly one visibly focused control). The focused stop is identifiable from 3 m.
5. **Grey states.** Locked posters and unmet faces are greyscale (D5 method noted in the run log). Met faces are colour with a red ring. Locked faces are darker than unmet ones.
6. **Movie, Jellyfin for Kodi mode.** Play an owned movie. Stop at about 30%: within 10 s of returning, the tile shows red frame and IN PROGRESS, the hero says CONTINUE WATCHING, and the upstream web page agrees. Resume and finish it: within 10 s the tile shows the seal, the road is lit through it, its characters turn colour, the "characters met" count rises, and UP NEXT moves. The Jellyfin dashboard shows exactly **one** session for the playback.
   - 6a. **Open in library** (F23) opens Kodi's info dialog for the same movie.
   - 6b. **Mark watched / unwatched** (F24) changes the tile within 5 s and the web page agrees.
7. **TV node.** Play a node whose series has more than one season in the pack (Loki): the episode played belongs to the node's season; the episode bar and "N of M episodes" update; finishing the season marks only that node watched.
8. **Play route.** "Play route" from next-up plays movie → episodes → movie in route order without returning to the map between items; each item is reported to Jellyfin.
9. **Playlist.** Save as playlist shows "Saved … · N items"; pressing again shows "Updated"; the playlist plays in order in another Jellyfin client.
10. **Countdown.** Digits match the upstream web page on a phone to within 1 s, in the SHIELD's time zone. With the test flag `dd.debug.now` (a setting only visible with debug logging on) set to 2026-12-17 12:00: the finale shows no day count and the ticker still counts down. Set to 2026-12-18 00:00:01: the ticker shows OUT NOW.
11. **Direct mode.** Set Playback method to Direct. Repeat 6 and 7. Also play one 4K HDR title and confirm in the Jellyfin dashboard that it is not transcoding.
12. **Failures.** Pull the network during Direct playback, stop, restore: the stopped report is retried and the position is on the server. Stop the Jellyfin server: the map keeps its cached view and shows "Couldn't refresh". Revoke the token in the dashboard: own sign-in → the sign-in screen; borrowed sign-in → the "not accepted" message. Start a Jellyfin for Kodi sync and press Play during it: playback still starts (database-locked fallback).
13. **Kodi 22** (Phase 6): repeat 1–9 on a 22 build.
14. **Display.** Nothing important within 5% of the screen edges on the owner's TV. With Reduce motion on, no animation plays except focus changes.
15. **Coexistence.** After a full session, Jellyfin for Kodi still syncs and reports normally, its device entry in the dashboard is unchanged, and `kodi.log` at normal level contains no token.

## 14. SHIELD development loop and deployment

### 14.1 One-time setup

1. SHIELD: *Settings → Device Preferences → About*. Click **Build** 7 times. In *Developer options*, turn on **Network debugging**. Note the IP address.
2. Kodi: *Settings → System → Add-ons → Unknown sources* = on. *Settings → Services → Control → Allow remote control via HTTP* = on, with a username and password, for JSON-RPC test scripts. *Settings → System → Logging → Enable debug logging* while developing.
3. Dev machine: `adb connect <shield-ip>:5555`, and accept the prompt on the TV.
4. Dev machine tools: Python 3.11, `pip install -r kodi/requirements-dev.txt`, `pngquant`, desktop Kodi 21.3, Docker, and the .NET 10 SDK (only to build the plugin for the dev server; `dev/up.sh` then starts Jellyfin 12.4 on :8097, login `dev/dev`). The dev server's placeholder media needs TMDB access from the container for posters and logos.
5. **Spike S0 (30 minutes, before anything else):** record in `docs/kodi/spikes/S0.md`: SHIELD Experience version; Kodi version and build date; `sys.version` from Kodi's Python; Kodi skin and GUI resolution setting; Jellyfin server version (confirmed 12.4; note the exact build); Doomsday plugin version on the server and that `https://<server>/Doomsday/` works; **Jellyfin for Kodi version and its sync mode** (Add-on or Native; setting `useDirectPaths`), which libraries it syncs, and whether the MCU titles are in the Kodi library; whether `adb push` into Kodi's data folder works (§14.2).

### 14.2 Iteration

| Step | Command |
|------|---------|
| First install | Always from a zip (§14.3). Kodi only registers and enables an add-on it installed itself; a folder that just appears under `addons/` is found at the next start but stays disabled. |
| Fast push (Python, XML, media) | `adb push kodi/script.doomsday /sdcard/Android/data/org.xbmc.kodi/files/.kodi/addons/` over the installed copy. S0 verifies that Android 11 lets `adb` write there and that Kodi can read the pushed files; if not, use the zip route or the LAN repository (§14.3). Python and XML changes apply the next time the add-on is launched. `addon.xml` changes need a Kodi restart. Service changes need the add-on disabled and enabled (or a Kodi restart). |
| Relaunch | JSON-RPC `{"jsonrpc":"2.0","id":1,"method":"Addons.ExecuteAddon","params":{"addonid":"script.doomsday"}}` to `http://<shield-ip>:8080/jsonrpc` |
| Frame rate | Kodi builtin `ToggleDebug` (via JSON-RPC `Input.ExecuteAction {"action":"toggledebug"}` or a keymap) shows FPS on screen |
| Memory | `adb shell dumpsys meminfo org.xbmc.kodi` before and after opening the map |
| Logs | `adb shell tail -f /sdcard/Android/data/org.xbmc.kodi/files/.kodi/temp/kodi.log`, or `adb logcat -s Kodi` |
| Screenshot | `adb exec-out screencap -p > shot.png` |

### 14.3 Installing builds

- **Zip install:** `adb push script.doomsday-x.y.z.zip /sdcard/Download/`, then in Kodi *Add-ons → Install from zip file → Download*.
- **Private repo caveat:** a Kodi repository add-on can't pull from a **private** GitHub repo, because raw URLs need auth. Options:
  - (a) zip install as above
  - (b) a **LAN Kodi repository** (`kodi/tools/serve_repo.py` serves `addons.xml`, its md5 and zips over HTTP on the dev machine), which gives auto-updates on the SHIELD
  - (c) a separate public "binary-only" repo, which is not recommended while personal (GPL source obligations apply when distributing)

### 14.4 Server prerequisites

- Jellyfin **12.4+** with the **Doomsday** plugin (upstream manifest, or this repo's build if S-A/S-B/S-C are adopted). The owner's server is on 12.4; whether Doomsday is installed there is confirmed in S0.
- **Jellyfin for Kodi** signed in and synced, for the preferred playback path. The MCU libraries must be among the libraries it syncs. Kodi Sync Queue on the server keeps that library current; Doomsday does not talk to it.
- **Quick Connect** enabled (*Dashboard → General*), for the own-sign-in path.
- Libraries with TMDB ids (the default metadata providers), which upstream also requires.
- For direct play, the SHIELD must reach the server URL. Prefer a LAN address. Use HTTPS if exposed.

---

## 15. Phased delivery and acceptance criteria

Each phase ends with a tagged build installed on the SHIELD and a short checklist run (§13.3 subset). Parity IDs refer to §3; §3.1 maps every ID to a phase.

**Honest schedule note.** Effort estimates below are for one developer working full-time and are rough. They add up to about 5–6 weeks. The full-fidelity port will **not** exist by Dec 18. The fast-track slice can. The map stays useful after release (the ticker and finale have a released state, and the rewatch does not end on the day), but the owner should confirm the full port is still wanted after Dec 18 (§17).

### 15.1 Fast-track slice (recommended; target on the SHIELD by Dec 12)

The slice is Phase 1 done first and done small. It is not throwaway: its window becomes the permanent `GenericListWindow` fallback (§12.4).

It is realistic only because the owner already runs Jellyfin for Kodi: playback and progress reporting are delegated, so the slice needs **no** stream authentication, **no** service, **no** progress reporter and **no** asset pipeline.

| Day | Work | Done when |
|-----|------|-----------|
| Dec 8 | S0 (environment record). S10 (map one movie and one episode to Kodi ids; `Player.Open`; confirm Jellyfin shows the progress; measure the report delay). S9 (borrowed token and device id). S11 (key ids), 30 minutes. | Each spike has a written result. If S10 fails, stop: the slice then needs Direct playback and cannot make Dec 12. |
| Dec 9–10 | Add-on skeleton (script extension only). `api/` client with the borrowed sign-in, Quick Connect as the alternative. `core/` models, featured/next-up, chapters, countdown, with tests. | `pytest` green; the add-on signs in on the SHIELD and logs the route state. |
| Dec 10–11 | `GenericListWindow` with skin fonts: header (title of the next-up item, "Up next"/"Continue watching", **Resume/Watch** button, backdrop), countdown as a text label, three route buttons, a vertical list of stops (poster, title, year, status word, chapter name; missing titles dimmed with `colordiffuse`), "N not in your library" count, Save as playlist. Select on a stop plays it through Jellyfin for Kodi (TV nodes: next episode in the node's season). Refresh after playback (§10.6; in the slice the window's own loop watches `xbmc.Player().isPlayingVideo()` going from true to false, since there is no service yet). | Works in desktop Kodi against the dev server. |
| Dec 12 | Install on the SHIELD, run checklist items 1, 4 (subset), 6, 7, 10. Fix what fails. | Those items pass. |
| Dec 13–17 | Buffer, and use. S5 (map container) can start here. | — |

Not in the slice: the road, chapter cards, faces, finale card, greyscale, pre-rendered type, Direct playback, Play route, widgets.

If the slice is not on the SHIELD by Dec 14, stop polishing it for the date: the zero-code option in §2.2 (the upstream web page on a phone, playback through Jellyfin for Kodi) already covers the rewatch.

### 15.2 Phases

| Phase | Est. | Scope | Exit criteria (all measurable) |
|-------|------|-------|--------------------------------|
| **0a. First spikes** | 1 day (+2 for S5) | S0, S10, S9, S11 before any add-on code. S5 before Phase 2 starts (it decides what `gen_skin.py` generates). Repo scaffolding (`kodi/` tree, CI skeleton, `addon.xml`, pytest). | Each spike has a result file in `docs/kodi/spikes/` with pass/fail against the criteria in §15.3 and the decision taken; D4 model chosen; this plan updated where a spike changed it |
| **1. Core, API, generic list, playback through Jellyfin for Kodi** (= fast-track) | 3–4 days | `core/*` ported with tests; `JellyfinClient`, `DoomsdayApi`, models; borrowed sign-in, Quick Connect, password; session file; cache; error mapping; `GenericListWindow`; `JellyfinForKodi` backend for movies and TV nodes; post-playback refresh | F1, F2, F3, F14, F17 and single-title F22 work on the SHIELD; checklist 1, 6, 7 pass; `pytest --cov` shows ≥ 90% line coverage of `core/`; no token in `kodi.log` |
| **2. Asset pipeline and tokens** | 4–5 days | S4 first. `render_text`, `render_textures`, digit sprites, tokens include, `bake_road`, `gen_skin` for the chosen model, packaging; CI `--check` | Every file named in `assets/manifest.json` exists in the zip (CI test); `build_assets.py --check` produces no diff; `kodi-addon-checker --branch omega` reports no errors; zip ≤ 25 MB; XML lint (§12.3) passes |
| **3. Home top: hero, saga, ticker and controls** | 4–5 days | Hero with backdrop/logo/title fallback, tag, meta, episode bar, buttons; saga bar; characters met; ticker plus live countdown; route tabs; Save playlist (all states); Missing dialog; styled loading, error and sign-in screens | F4–F9, F17, F21: owner reviews screenshots next to `docs/media/inapp.jpg` and signs off a written list of accepted differences; checklist 2, 9, 10 pass |
| **4. The map** | 6–8 days | S2 and S3 first. Generated stop groups; statuses, frames, seal, ribbon, episode bars, labels; road lighting; chapter headers with cast rows; finale; chapter jump; "Up next" jump; art virtualization; animations; greyscale (D5 method) | F10, F11, F13, F15, F18: owner signs off screenshots next to `docs/media/chapter.jpg` and `finale.jpg`; checklist 3, 4, 5 pass; each of the three routes shows exactly its pack node count and chapter count (Appendix C) |
| **5. Detail, Direct playback, queue** | 5–6 days | S1, S6, S8, S12 first. Detail dialog; `service.py`; Direct backend with reporter and retry queue; resume; episode picker; Play route / from here in both modes; context menu; Open in library (F23); mark watched (F24) | F12, F22, F23, F24; checklist 6a, 6b, 8, 11, 12, 15 pass |
| **6. Polish and hardening** | 3–4 days | Reduce motion; strings.po for skin-font text; icon and fanart; safe-area pass; performance tuning; error copy; pack-drift fallback test with a modified pack on the dev server; server discovery; all-characters overview; Kodi 22 pass; README for SHIELD install | The full §13.3 checklist passes on 21.3; items 1–9 pass on a 22 build; F16 README steps verified once |
| **7. Optional extensions** | per item | Server additions S-A…S-D (with tests, offered upstream); widgets; JellyCon adapter; standalone data source (option B); post-release finale playback; pack picker | Each item behind a setting, with its own test; the §13.3 checklist still passes |
| **8. Maintenance** | ongoing | Upstream merge procedure; release tagging; LAN repo | Documented in `kodi/README.md`; a merge of upstream `main` regenerates assets in CI without manual steps |

Ordering rules:

- Phases 3 and 4 depend on 2. Phase 5 depends only on 1, so it can be pulled ahead of 3–4 if playback features matter more than looks.
- After Dec 18 the released state is live. Phase 3 must be tested with the `dd.debug.now` flag for both before and after release, whichever side of the date it is built on.

### 15.3 Spikes

Each spike is a throwaway add-on or script under `kodi/spikes/`, with a result file `docs/kodi/spikes/S<n>.md` stating what was run, on which versions, the outcome against the pass criteria, and the decision.

| ID | Question | Method | Pass criteria / decision it feeds | When |
|----|----------|--------|-----------------------------------|------|
| **S0** | What exactly is on the owner's SHIELD and server? | §14.1 step 5 | A filled-in record. Feeds everything. | First |
| **S10** | Can Doomsday play a title through Jellyfin for Kodi and see the result? | For one movie and one episode: map Jellyfin id → Kodi id through `jellyfin.db` (Appendix D) and through TMDB `uniqueid`; `Player.Open`; stop at 30%; watch the Jellyfin dashboard and `/routes`; time from stop to changed status (10 runs). Try `Dialog().info()` or `ActivateWindow` for "Open in library". Repeat one play while a library sync runs. | Both lookups return the right Kodi id; exactly one session on the server; status changes within 10 s (else adjust §10.6); F23 mechanism chosen. Fail → Direct becomes the default again and D6 is revisited. | First |
| **S9** | Is a borrowed token safe to use, and with which device identity? | §9.1, three variants | Picks the variant, or "address only". | First |
| **S11** | Which action ids reach `onAction` from the owner's remote? | A window that logs every action id; press every key, short and long | §8.2 table corrected. Long-press Select must arrive as context menu; if it does not, the context actions move into the detail dialog. | First |
| **S5** | Which map container model? | §6.4 | The four numbered criteria in §6.4. Chooses M1, M3 or M2. | Before Phase 2 |
| **S4** | Can an add-on window use its own font? | Ship a `Font.xml` and TTF in the add-on's skin folder; reference the font in a label | Expected: no. If yes, D3 shrinks to "pre-render only what needs tight tracking" and the asset count drops. 1 hour. | Before Phase 2 |
| **S2** | Rendering quality and cost of one stop | Tilted masked poster edge quality; rotate + two zooms composing; neighbours not overlapping the 1.12 next-up tile; controls per stop minimized; FPS re-measured with real art | No visible jaggies at 3 m, else no tilt on posters; ≥ 50 fps | Start of Phase 4 |
| **S3** | Is Pillow usable in Kodi on the SHIELD? | `import PIL` with `script.module.pil` declared; convert 20 posters to greyscale in a worker thread and time it | Import works and a poster converts in ≤ 150 ms → D5(a). Else D5(b) if the owner will run a fork build of the server plugin, else D5(c). | Before Phase 4 |
| **S1** | Jellyfin 12.4 HTTP details | Against the owner's server and the dev server: the `Authorization` header on every endpoint in Appendix A, checked against `/api-docs/openapi.json`; item images without a header; `/Videos/{id}/stream` with and without the header pipe, including a seek; whether an `ApiKey` query parameter works; subtitle endpoints; `PlaybackInfo`; the three session calls; `UserPlayedItems`; the three resume mechanisms (§10.2 step 4); token visibility in `kodi.log` | A table of endpoint → works / needs change. Direct mode is built from this table. | Before Phase 5 (the `UserPlayedItems` row earlier if F24 is pulled forward) |
| **S8** | Does the service see Doomsday playbacks reliably? | Hand-off property (§10.2 step 6) for a window-started play and a queued `plugin://` play; `onPlayBackStopped` arrives in both | Both paths report start and stop. The service itself is already decided (D10). | Before Phase 5 |
| **S6** | Extension points and JellyCon | `script` + `pluginsource` + `service` in one add-on: where it is listed, what launching it from each place runs; JellyCon's play URL format | Listing documented; plugin root launches the UI. | Before Phase 5 |
| **S12** | Does stdlib HTTPS verify certificates on Kodi for Android? | `urllib.request.urlopen("https://<a public host>")` and the owner's server URL if it is HTTPS | Works → stdlib only. Fails → `script.module.requests` or certifi bundle (§4.2 item 6). Skip if the owner uses plain HTTP on the LAN, but record that. | Before Phase 1 if the server URL is HTTPS, else before Phase 6 |
| **S7** | Logo download failure handling | `HEAD` check with timeout | Optional; 1 hour. | Phase 3, if time |

---

## 16. Risks and mitigations

| # | Risk | Likelihood / impact | Mitigation |
|---|------|---------------------|------------|
| R1 | Jellyfin 12 auth changes break stream URLs handed to Kodi's player (Direct mode) | Medium / **Low for the owner** (was High): playback normally goes through Jellyfin for Kodi, which needs no URL from us | Spike S1 before Phase 5; header pipe; `ApiKey` only if S1 shows it works; Jellyfin for Kodi remains the main path |
| R2 | The generated map (M1: about 1,000+ controls, `grouplist` scrolling) is slow, or scrolls awkwardly, on the SHIELD | Medium / High | Spike S5 first, with numeric criteria; M3 reuses the same XML; M2 as the last resort; S2 trims controls per stop |
| R3 | No true greyscale on device (no Pillow) | Medium / Medium | S3. Server endpoints S-B need the owner to run a fork build of the server plugin (undecided, §17); otherwise the dim fallback, documented as degraded |
| R4 | Fonts can't be loaded, so dynamic display text looks off | High (expected) / Medium | Pre-render everything static; digit sprites; skin-font fallback only for truly dynamic or new text; S4 confirms in 1 hour |
| R5 | Pack drift between server and add-on build | Medium / Low | See R20 and §12.4: exact node-list check; generic list fallback; CI regenerates on `packs/` change |
| R6 | Jellyfin for Kodi incompatible with Jellyfin 12 | **Low** (was Medium) / High now that it is the main playback path. Lowered because the owner runs it with library sync and Kodi Sync Queue against their 12.4 server today; S0 records the exact versions. No general compatibility statement was found, so this is evidence for this setup, not for every user. | Direct playback as fallback (Phase 5); S10 confirms progress reporting end to end |
| R7 | Kodi 22 changes skin or Python behaviour | Medium / Medium | One full pass on a 22 build in Phase 6 (not every phase; 22 is not final and not on Google Play); avoid deprecated APIs (`ListItem.setInfo` → `InfoTagVideo`); check Jellyfin for Kodi supports 22 before the owner upgrades Kodi |
| R8 | Progress lost if the add-on process exits during playback (Direct mode) | Low / Medium (was Medium / High): applies only to Direct mode; in the main path Jellyfin for Kodi reports | Service-owned reporter (D10, S8); 10 s progress calls; offline retry queue |
| R9 | Countdown wrong due to time zone or clock | Low / Medium | Local-midnight rule identical to upstream; test across DST; uses the device clock (NTP on the SHIELD) |
| R10 | Private repo means no Kodi-repo auto-update | Certain / Low | LAN repo (§14.3) |
| R11 | Upstream evolves (new routes, packs, API changes) | Medium / Medium | Track `upstream`; API contract tests against recorded fixtures; `ApiLevel` check (S-A) |
| R12 | The date: Dec 18 arrives before the full port | **Certain** / Low–Medium | Fast-track slice by Dec 12 (§15.1); the zero-code option (§2.2); the finale and ticker handle the "released" state; owner confirms the port is still wanted afterwards (§17) |
| R13 | Asset count and zip size grow (road strips × routes) | Medium / Low | Dedupe by hash; 8-bit PNG; strips cropped to the map column; size budget in CI |
| R14 | Reading another add-on's token file (`data.json`) breaks | Medium / Low | Convenience only; silent fallback to Quick Connect |
| R15 | *(added)* Jellyfin for Kodi changes its internals (`jellyfin.db` schema, `data.json` keys, `jellyfin_guid`) in an update | Medium / Medium | All access in one module (`playback/jf4k.py`) behind try/except; TMDB `uniqueid` lookup through public JSON-RPC as fallback; Quick Connect as sign-in fallback; fixtures of the current formats in tests; Appendix D records the version the formats were read from |
| R16 | *(added)* A borrowed token used with a different device identity is rejected, or disturbs Jellyfin for Kodi's device entry or session | Medium / Medium | S9 before any code relies on it; never call `/Sessions/*` with a borrowed token; own Quick Connect token as the clean alternative |
| R17 | *(added)* An item is in Jellyfin but not yet in the Kodi library (sync lag, excluded library), so the preferred path cannot play it | Medium / Low | Clear message before Phase 5; Direct fallback after; S0 checks the MCU libraries are synced |
| R18 | *(added)* The token appears in `kodi.log` (Kodi logging a URL with its header options, or our own logging) | Medium / Medium | Logger scrubbing with a unit test; S1 checks Kodi's own logging; checklist item 15; debug logging off by default |
| R19 | *(added)* HTTPS certificate checks fail in Kodi's Python on Android | Medium / Medium if the server is HTTPS | S12; one HTTP wrapper; `script.module.requests` or certifi |
| R20 | *(added)* The server's pack changes (upstream point release) and no longer matches the generated map | High over months / Low | Exact node-list comparison; generic list fallback with all functions; rebuild and reinstall (§12.4) |
| R21 | *(added)* Kodi does not release textures for off-screen map controls; memory grows until Android kills Kodi | Medium / High | Art virtualization (§11.3); 150 MB budget measured in S5 and checklist item 3 |
| R22 | *(added)* Two reporters for one playback (ours and Jellyfin for Kodi's) create duplicate sessions or fight over the position | Low / Medium | Our reporter only acts on playbacks carrying the Doomsday hand-off, which only Direct mode sets; checklist item 6 counts sessions |
| R23 | *(added)* Display text is baked English images; no localization, and any wording change needs a rebuild | Certain / Low | Accepted for a personal port; skin-font strings go through `strings.po` |
| R24 | *(added)* Generated-asset `--check` in CI is flaky because PNG bytes differ between tool versions | Medium / Low | Pin tool versions; compare decoded pixels if needed |

---

## 17. Open questions for the owner

Answered so far:

- ~~Current Jellyfin client in Kodi~~ → **Answered (2026-12-07): Jellyfin for Kodi with library sync, plus the Kodi Sync Queue server plugin.** It is now the preferred playback path (D6) and the likely sign-in source (§9.1).
- ~~Server version~~ → **Answered (2026-12-07): Jellyfin 12.4.**
- ~~Kodi version~~ → **Answered (2026-12-07): Kodi 21.3.**
- ~~Sign-in~~ → **Answered (2026-12-07): reuse Jellyfin for Kodi's sign-in.** Doomsday's own Quick Connect / password sign-in stays as the fallback when Jellyfin for Kodi isn't signed in or its token is refused.
- ~~Server address~~ → **Answered (2026-12-07): plain HTTP, LAN only.** S12 (HTTPS) is not urgent.
- ~~Fast-track~~ → **Answered (2026-12-07): start with the full graphic version, ship an MVP early and iterate quickly while the owner tests.** The plain-list fast-track is dropped; builds reach the SHIELD through a Kodi repository (`kodi/tools/build_repo.py`, `kodi/INSTALL.md`) and update themselves.
- Skin → owner's main skin reported as "Atlus" (name to confirm). The add-on draws its own windows and uses only `font13`/`font12` from the active skin, so the skin choice does not block anything.

Still open:

1. **Jellyfin for Kodi details** (S0 records them; the owner can answer faster): which version, and is it in **Add-on** mode or **Native** (direct paths) mode? Are the libraries holding the MCU titles included in its sync?
2. **Server plugin:** is upstream Doomsday already installed on the server? Are you willing to run this repo's build of the server plugin instead of the upstream catalog version? That is only needed for server-side greyscale (S-B) and the optional extra endpoints. Without it, greyscale depends on Pillow on the SHIELD (S3) or falls back to dimming.
3. **Distribution:** personal only, or might this be shared (with tjklint, or publicly)? This affects the license tasks, a public binary repo, and offering S-A…S-D upstream.
4. **Multiple viewers:** the author and their partner each tracked their own rewatch. Do you need fast **user switching** on the SHIELD? Note that with a borrowed sign-in the Doomsday user is whoever Jellyfin for Kodi is signed in as, and plays through that add-on are always recorded for that user. A second viewer would need their own Kodi profile (with its own Jellyfin for Kodi sign-in), not just an in-add-on switch.

---

## 18. Licensing, attribution and content rules

- Upstream is **GPL-3.0-only**, so the add-on is GPL-3.0-only as a derivative. It ships `LICENSE.txt`, and `addon.xml` declares `<license>GPL-3.0-only</license>`. The source stays available if a build is ever distributed (a private repo for personal use is fine).
- **Attribution:** `addon.xml` description and `kodi/README.md` credit *Doomsday by tjklint* with the upstream link.
- **Fonts:** SIL OFL 1.1 (Big Shoulders Display, Inter). Include the OFL text in `kodi/LICENSES/`. Fonts are used only at build time; the rendered images are permitted.
- **Jellyfin for Kodi:** Doomsday reads that add-on's data files and plays library items it created. It copies none of its code. If code is ever borrowed from it, note that it is GPL-3.0 as well and credit it.
- **Baked text:** the generated images contain film titles and character names as plain text (the same strings as `packs/mcu.json`). They contain no logos or artwork.
- **No Marvel/studio artwork in the repo or zip.** That includes `icon.png`, `fanart.jpg` and screenshots in `addon.xml`. Use the original Emblem / mask mark (from `Emblem.svelte`, `docs/brand/mask.svg`) and generated typography. All posters, backdrops, logos and photos load at runtime from the user's own server, as upstream does.
- Screenshots for docs are taken with the placeholder media from `dev/seed-media.sh` (upstream's approach) or kept private.

---

## 19. Appendices

### Appendix A — API contract used by the add-on (upstream 1.0.1)

| Method & path | Auth | Response (PascalCase; nulls omitted) |
|---------------|------|--------------------------------------|
| `GET /Doomsday/api/me` | token | `{ UserId, Name }` |
| `GET /Doomsday/api/packs` | token | `[{ Id, Name, Routes:[{Id, Name, Description?, Count}], Finale?:{Title, Tmdb?, Type, ReleaseDate:"yyyy-mm-dd", Backdrop?, Introduces?} }]` |
| `GET /Doomsday/api/packs/{p}/routes/{r}` | token | `{ PackId, Route:{…}, Nodes:[NodeState], Progress:{Total, Owned, Watched}, NextUpKey?, Finale?, FinaleIntroduces?:[Character] }` |
| `POST /Doomsday/api/packs/{p}/routes/{r}/playlist` | token | `{ PlaylistId?, Name, ItemCount, Outcome:"created"|"updated"|"nothingOwned" }` |
| `GET /Doomsday/api/art/poster/{movie|tv}/{tmdb}` | anonymous | JPEG, TMDB `w342` (pack titles only; 404 otherwise, and 404 when the server's TMDB lookup finds nothing) |
| `GET /Doomsday/api/art/person/{actorSlug}` | anonymous | JPEG, TMDB `w185` (pack actors only) |
| `GET /Doomsday/api/art/tmdb/{file}` | anonymous | JPEG/PNG, TMDB `w1280` (pack-curated files only) |

Notes checked against the controller and services: the art endpoints fetch from TMDB through the server on first request, cache on disk, send `Cache-Control: public, max-age=604800`, and remember misses for a day. `/routes` returns 404 for an unknown pack or route. `Status` and `Type` are lowercase strings (`inProgress` is camelCase). `PersonId` is omitted when the character has a curated `Image`. `Finale.Introduces` in `/packs` and in `/routes` is the raw pack list (`Name`, `Actor`, `Image?`); the resolved list with `PersonId` and `ActorSlug` is `FinaleIntroduces`. When the library has two copies of a title with the same TMDB id, the server uses the first it finds.

`NodeState = { Key, Title, Year, Type:"movie"|"tv", Group?, Seasons?:[int], Tmdb, Status:"missing"|"owned"|"inProgress"|"watched", ItemId?, Episodes?:{Watched, Owned}, Art?:{Backdrop, Logo}, Introduces?:[Character] }`
`Character = { Name, Actor, PersonId?, ActorSlug, Image? }`

Jellyfin core endpoints used: `/System/Info/Public`, `/QuickConnect/{Enabled,Initiate,Connect}`, `/Users/AuthenticateWithQuickConnect`, `/Users/AuthenticateByName`, `/Sessions/Logout`, `/Items/{id}/Images/{Primary|Backdrop/0|Logo}`, `/Items/{id}/PlaybackInfo`, `/Videos/{id}/stream`, `/Videos/{id}/{msid}/Subtitles/{idx}/Stream.{fmt}`, `/Sessions/Playing`, `/Sessions/Playing/Progress`, `/Sessions/Playing/Stopped`, `/Shows/{id}/Episodes`, `/Playlists/{id}/Items`, `/UserPlayedItems/{id}`. **Verify every path and parameter against the live 12.4 server's `/api-docs/openapi.json` in spike S1.** Several were renamed in 10.9+ (e.g. `UserPlayedItems`).

### Appendix B — Upstream rules to preserve exactly

- **Status** (server, `StatusRules`): movie → `watched` if played, else `inProgress` if position > 0, else `owned`. TV → `missing` if 0 episodes owned in the node's seasons, `watched` if all owned are played, `inProgress` if any played or any resume point, else `owned`.
- **Next up:** the first `inProgress` in route order, else the first `owned`, else none.
- **Chapters:** contiguous runs of equal `Group` (`"The saga"` when absent). Chapter numbering restarts per route and is zero-padded.
- **Featured (hero):** next up, else the last node with `ItemId` and status ≠ missing.
- **Met:** a debut is met when its node's status is `watched`. Total = all node debuts on the route (not the finale).
- **Chapter scene:** the last node in the chapter with `ItemId` and `Art.Backdrop`.
- **Character photo order:** curated `Image` → library `PersonId` → plugin person endpoint.
- **Lit road:** from the chapter top through the last watched stop; if the chapter's last stop is watched, through the tail too.
- **Countdown:** target = local midnight at the start of `ReleaseDate`. Parts = days (not padded), hours % 24, minutes % 60, seconds % 60 (each padded to 2 digits). "Out now" at 0. `daysUntil` floors whole days (11 days 22 hours shows as 11).
- **Finale card:** the day count shows only while `daysUntil > 0`, with "day" in the singular for 1. The card's released state starts when `daysUntil` reaches 0, a day before the ticker's "Out now" (§7.10).
- **Saga percent:** `Math.round(watched / total × 100)`, half rounds up.
- **Hero:** the Watch/Resume button exists only with a next-up title; the tag is "Continue watching" when next-up is in progress, "Up next" otherwise, "You're caught up" when there is a featured title but no next-up; no tag when nothing is owned.
- **Map status words:** Watched / In progress / Ready / Not in library. **Detail pill:** Watched / "N of M episodes watched" or In progress / "M episodes ready" or Ready to watch / Not in your library yet.
- **Chapter facts:** one year when min = max; "1 title" singular; "N watched" highlighted when N equals the chapter's title count.
- **Cast caption:** chapter faces show the debut title under the name; finale faces show the actor.
- **Route fallback:** unknown saved pack → first pack; unknown saved route → first route of the pack; default route `release`.
- **Playlist:** private, named `"{Pack.Name} · {Route.Name}"`, rebuilt in full each sync, owned items only, TV nodes expand to the episodes of the listed seasons in (season, episode) order.

### Appendix C — Route and chapter facts (pack v1, plugin 1.0.1)

| Route | Nodes | Chapters | Max debuts in one chapter |
|-------|-------|----------|---------------------------|
| release | 62 | 6 (Phase One–Six); largest has 17 titles | 32 (Phase Four) |
| chronological | 62 | 20 (phases recur; 9 chapters have a single title; largest has 11) | 18 |
| essentials ("Road to Doomsday") | 20 | 6; largest has 5 | 12 |

Recomputed from `packs/mcu.json` during the review: 62 nodes (41 movies, 21 TV); 122 node debuts, all with unique character names, none with curated images; the finale adds Doctor Doom with a curated image. The full routes carry all 122 debuts; essentials carries 51. Every TV node lists exactly one season; three series appear as more than one node (Loki ×2, What If...? ×3, Daredevil: Born Again ×2).

The two longest titles are "Doctor Strange in the Multiverse of Madness" and "The Guardians of the Galaxy Holiday Special" (43 characters each). They drive label wrapping and hero title sizes.

### Appendix D — Jellyfin for Kodi: what the port reads (non-public contracts)

Read from the `jellyfin/jellyfin-kodi` source (default branch, 2026-12-07; its release file listed version 2.2.0). **These are internals of another add-on and can change in any update.** S0 records the owner's installed version; S10 confirms each item on the SHIELD. All access lives in `playback/jf4k.py`, read-only, behind try/except.

| What | Where | Used for |
|------|-------|----------|
| Server address, user id, token | `special://profile/addon_data/plugin.video.jellyfin/data.json` → `Servers[]` → `address` (legacy: `ManualAddress`, `LocalAddress`), `UserId`, `AccessToken` | Borrowed sign-in (§9.1) |
| Device id | `special://profile/addon_data/plugin.video.jellyfin/jellyfin_guid` (plain text) | S9 variants (a) and (b) |
| Jellyfin id ↔ Kodi id | `special://database/jellyfin.db`, table `jellyfin`, columns `jellyfin_id`, `kodi_id`, `kodi_fileid`, `kodi_pathid`, `jellyfin_type`, `media_type`, `parent_id`, `checksum`, `media_folder`, `jellyfin_parent_id` | Preferred item lookup (§10.2a) |
| Sync mode | Add-on setting `useDirectPaths` | Recorded in S0; explains whether library paths are `plugin://` or file paths. `Player.Open` by library id works the same either way. |

Public Kodi JSON-RPC methods the port uses: `VideoLibrary.GetMovies`, `VideoLibrary.GetTVShows`, `VideoLibrary.GetEpisodes`, `VideoLibrary.GetMovieDetails`, `Player.Open`, `Playlist.Clear`, `Playlist.Add`, `Addons.GetAddonDetails`, `Textures.GetTextures`, `Textures.RemoveTexture`.

What Jellyfin for Kodi does **not** do: it does not expose an API for other add-ons and does not proxy HTTP calls. Kodi Sync Queue is a server plugin that tells Jellyfin for Kodi what changed; Doomsday never talks to it.

---

## Review changes (independent review pass)

Reviewed on 2026-12-07 against the upstream source at `27f6331` (every Svelte component, `app.css`, `api.ts`, `auth.ts`, `art.ts`, the controller, services and models, `packs/mcu.json`, and the screenshots), and against the Jellyfin for Kodi source for the files the port reads. Format: section → change → why.

**Corrections of things that were wrong**

- §1 D4, §4.2 item 4, §6.4, §7.5, §7.6, §7.9 → the map is no longer one Kodi `list` with a different item layout per row; it is generated per route as static controls (M1), with M3 and the corrected lane list (M2) as fallbacks → a Kodi list uses one item layout for the whole container; per-item layouts and per-row heights do not exist, so the original design could not be built. S5 was "confirm"; it is now the deciding spike with numeric criteria.
- §1 D6, §10.1, new §10.2a → Jellyfin for Kodi is the preferred playback path when detected; Direct is the fallback → the owner runs it with library sync against a 12.4 server; it removes stream auth and our own reporter from the critical path.
- §1 D10, §10.2 → a service owns the Direct-mode reporter; this is decided, not left to a spike → the plan said a `plugin://` resolve keeps the Python invoker alive during playback; it does not.
- §8.2 → key table rewritten: Fast-forward/Rewind arrive as player actions, not page up/down; the ≡ button on the 2019 remote does not reach Kodi; three play/pause ids handled; nothing may depend on a shortcut key → the original mapping would not have worked on the SHIELD remote. S11 added to record real ids.
- §8.3 → "`Container(50).SetFocus(index)`" replaced with `setFocusId` / `ControlList.selectItem` → the former is not a Kodi API.
- §7.2 item 5 → logo fallback simplified to the server's `Art.Logo` flag → the suggested XML checks (`Control.GetLabel`, `Container.Content`) cannot detect a failed texture.
- §7.3 → countdown days are not zero-padded; the lead tile has doom digits and border (the glow is overridden upstream); date is a fixed English format without `strptime` or `xbmc.getRegion` → matches `Countdown.svelte`/`Ticker.svelte`; `strptime` is unreliable in Kodi's Python.
- §7.10, Appendix B → the finale card and the ticker have different release triggers (the card drops its day count a day earlier) → the plan merged them; upstream's `daysUntil` floors whole days.
- §10.2 → `PlayMethod` is `DirectPlay` for a static stream; resume start mechanism listed as three candidates to test; stopped position comes from the last tick → the plan's values were wrong or untested.
- §10.2a, Appendix D → JSON-RPC cannot filter by `uniqueid`; lookup is client-side, with Jellyfin for Kodi's `jellyfin.db` as the preferred exact mapping → the plan implied a server-side filter.
- §6.2 → stop labels are rendered per route and node (144), not per node in two alignments → label wrap width depends on the stop's x, which differs between routes for 60 of 62 titles.
- §7.5 → the caption under a chapter face is the debut title; "1 title" singular; single year when min = max; cast row has no cap upstream → read from `Chapter.svelte`.
- Appendix C → two titles tie for longest; added per-route debut totals, single-title chapter count, multi-node series → recomputed from the pack.

**Additions**

- Header, §4.1, §17 → owner's setup recorded (Jellyfin 12.4; Jellyfin for Kodi with library sync; Kodi Sync Queue); two open questions marked answered → new information from the owner.
- §2.2 → zero-code option noted (upstream web page plus playback through Jellyfin for Kodi) → it already covers the rewatch use case today.
- §3 → F23 (Open in library) and F24 (mark watched) given IDs; F4, F9, F10, F11, F12, F14 descriptions corrected against the code → untracked or misdescribed features.
- §3.1 → traceability table: every F-ID → phase → check → several IDs (F15, F16, F20) had no phase.
- §3.2 → list of upstream behaviour changed or dropped on purpose → so nothing is dropped silently.
- §4.2 items 6–9 → HTTPS trust store caveat, Python lifetimes, embedded-Python traps, texture memory → things a developer would hit in the first week.
- §5.3 → `xbmc.service` extension; plugin root behaviour; optional imports; no hard dependency on Jellyfin for Kodi.
- §5.4 → `PlaybackBackend` interface → keeps the UI independent of the playback path.
- §7.4 → all playlist button states from `PlaylistButton.svelte` (idle note, Saving…, error, reset on route change).
- §7.7 → "Open in library" as a first-class action; missing titles show only Close; episode bar rule.
- §7.11 → sign-in copy and error strings from `Login.svelte`.
- §9.1, §9.2 → sign-in order starts with Jellyfin for Kodi's sign-in; device-identity question isolated in S9 with a decision rule; session stored in a JSON file, not settings; never log out a borrowed token; 401 handling by source.
- §9.4 → what is assumed versus verified about anonymous images, stream auth, `ApiKey`, TLS.
- §10.4, §10.5 → TV mapping in Jellyfin for Kodi mode; route queue through `Playlist.Add`; 50-item cap; list items for Direct queue entries.
- §10.6 → post-playback refresh schedule (2 s, 5 s, 10 s, stop early on change) → the stop report is sent asynchronously by another add-on.
- §11.2, §11.3 → per-user cache key, atomic writes, failed refresh keeps the cached view; art virtualization and a 150 MB graphics-memory budget.
- §12.3 → XML lint and "no foreign images in the zip" checks; deterministic asset check.
- §12.4 → pack drift now compares the exact node list and falls back to the generic list window → positions and road are generated, so a partial fallback inside the map is not possible; upstream already changed the pack once (1.0.1).
- §13.1 → tests for rounding, singular forms, release-day states, Jellyfin for Kodi mapping and fallbacks, refresh schedule, generated XML.
- §13.3 → every checklist item has a pass condition; added coexistence, memory, direct-mode and failure items.
- §14.1, §14.2 → dev-machine prerequisites; S0 environment record; first install must be from zip; what needs a restart.
- §15.1 → fast-track rescoped to "Phase 1 through Jellyfin for Kodi", with a day plan, a stop rule and a Dec 12 target → the original slice included Direct playback and progress reporting, which is the riskiest code and not needed for this owner.
- §15.2 → effort estimates; measurable exit criteria; spikes attached to the phase that needs them; Phase 5 can precede 3–4.
- §15.3 → spike table with method and pass criteria; new S0, S9, S10, S11, S12; S5 repurposed; S7 downgraded; S8 narrowed.
- §16 → R1, R6, R8 lowered with reasons; R2, R3, R7, R12 reworded; R15–R24 added.
- §18 → notes on Jellyfin for Kodi and baked text.
- Appendix A, B → endpoint notes checked against the controller; more upstream rules listed.
- Appendix D → the Jellyfin for Kodi files and tables the port reads, with the source they were read from.

**Left for a spike rather than asserted**

- Whether add-on windows can load fonts (S4); whether Pillow is in Kodi for Android (S3); `grouplist` scrolling and texture behaviour (S5); rotated poster edge quality and animation composition (S2); whether 12.4 requires auth on stream and subtitle URLs, whether `ApiKey` works, the header pipe, the resume mechanism, `UserPlayedItems` paths (S1); borrowed token with another device identity (S9); `jellyfin.db` contents on the owner's version and sync mode, report delay, the "Open in library" mechanism (S10); remote action ids (S11); stdlib HTTPS on Android (S12); `adb push` under Android 11 (S0); extension-point listing and JellyCon URL (S6).

### Points still needing the owner's decision

Answered on 2026-12-07: graphic-first MVP instead of the plain-list fast-track; reuse Jellyfin for Kodi's sign-in; Kodi 21.3; plain HTTP on the LAN; skin reported as "Atlus" (name to confirm). See §17.

1. Willing to run this repo's build of the server plugin? It is the only route to true greyscale if Pillow is missing on the SHIELD (§17 item 2).
2. Jellyfin for Kodi version and sync mode (Add-on or Native), and whether the MCU libraries are synced (§17 item 1). S0 can read this off the device.
3. Second viewer: is a second Kodi profile acceptable, since plays through Jellyfin for Kodi are always recorded for the user it is signed in as (§17 item 4)?
4. Personal use only, or to be shared (§17 item 3).

---

## Revision log

| Date | Author | Change |
|------|--------|--------|
| 2026-12-07 | Claude | Initial plan from a full review of upstream @ `27f6331` and the author's Reddit post |
| 2026-12-07 | Claude (independent review) | Review pass: map container model corrected (D4), playback re-based on Jellyfin for Kodi (D6), service decided (D10), remote keys fixed, spikes and exit criteria made measurable, fast-track rescoped, owner's setup folded in. Details in "Review changes". |
