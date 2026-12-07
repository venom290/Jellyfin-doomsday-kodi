# Doomsday for Kodi — Porting Plan

**Target device:** NVIDIA SHIELD TV Pro (Android TV 11, arm64, Kodi from Google Play)
**Upstream:** [tjklint/jellyfin-doomsday](https://github.com/tjklint/jellyfin-doomsday) @ `27f6331` (v1.0.1), GPL-3.0
**This repo:** `Jellyfin-doomsday-kodi` (private), a clone of upstream with full history; upstream is tracked as the `upstream` remote
**Status:** Plan, no code yet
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

---

## 1. Summary and key decisions

Upstream Doomsday is a **Jellyfin server plugin (C#/.NET 10)** with a **Svelte 5 web app** served at `/Doomsday/`. The server does the hard work: it matches pack titles to the library by TMDB id, reads each user's watch data, caches artwork, and writes playlists. The web app draws a cinematic, phase-by-phase "road" of posters, plus a hero, a countdown, character debuts and a finale.

The port is a **Kodi add-on (`script.doomsday`) with a custom full-screen skin**. It talks to the **upstream plugin's existing JSON API**, so the business logic is reused rather than rewritten, and watch status stays in Jellyfin, where every client sees it.

| # | Decision | Why |
|---|----------|-----|
| D1 | **Thin Kodi client over the upstream `/Doomsday/api/*` endpoints.** The MVP works with the unmodified upstream plugin 1.0.1. | No duplicated matching or status logic. Progress stays per Jellyfin user, "on any client" (the author's core promise). Upstream pack updates flow through automatically. |
| D2 | **Custom `WindowXML` skin at 1080p (`resources/skins/Default/1080i`).** No plain Kodi directory listings for the main experience. | Only a custom window can reproduce the road, hero, countdown and finale. Kodi scales 1080p to the SHIELD's 4K output. |
| D3 | **Display typography is pre-rendered to PNG at build time** (Big Shoulders Display). Body text uses the active skin's font. | Kodi add-ons can only use the active skin's fonts. The pack is static, so every title, phase, character name and UI word can be rendered ahead of time. Digits come from sprite sheets. |
| D4 | **Pre-render the winding road as per-row strips** and place posters in quantized "lanes" in generated skin XML. | Kodi cannot draw vectors or place list items at arbitrary positions. The upstream road geometry is deterministic per route, so it can be baked. |
| D5 | **Greyscale is a must-have**, delivered by a spike-decided method: (a) Pillow on the device, (b) small additive endpoints in this repo's server plugin, (c) a dimmed fallback. | Greyed-out titles and characters are central to the author's design. Kodi's GUI cannot desaturate images. |
| D6 | **Built-in "Direct" playback** (stream from Jellyfin and report progress back) is the default. Adapters for **Jellyfin for Kodi** and **JellyCon** are optional. | Removes the dependency on third-party add-ons whose Jellyfin 12 compatibility is unconfirmed. Keeps watch status correct in Jellyfin. |
| D7 | **Use only the `Authorization: MediaBrowser …, Token="…"` header.** Stream URLs carry it with Kodi's `url|Header=value` syntax. | Jellyfin 12 removed the legacy `X-Emby-Token` and `api_key` style authentication (see §9.4). |
| D8 | **Remote-first interaction**: focus replaces hover, Left/Right jumps between chapters, Play plays, Back steps out. | The SHIELD remote has a D-pad and no pointer. |
| D9 | **Pure logic in plain Python modules tested with `pytest` off-device**, with a thin Kodi layer on top. | Fast tests, and the logic can be ported faithfully from the TypeScript and C# it replaces. |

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

> Note: the post says **55** titles. That matches v1.0.0. Since v1.0.1 the pack has **62 nodes** (41 movies, 21 TV), 122 node debuts plus 1 finale debut, and 3 routes (release 62, chronological 62, essentials 20). The add-on must not hard-code counts.

---

## 3. Upstream feature inventory (parity checklist)

Every row has an ID. Later phases and tests refer to these IDs. "Fidelity target" is what the Kodi version aims for: **Full** means the same feature and look, **Adapted** means the same feature with TV-appropriate interaction, **N/A** means it has no Kodi equivalent.

| ID | Feature (upstream source) | Fidelity target | Kodi approach (section) |
|----|---------------------------|-----------------|-------------------------|
| F1 | Three routes with counts; selection persisted (`App.svelte`, `localStorage doomsday_route`) | Full | Route tabs; persisted in add-on settings (§7.4) |
| F2 | Per-user node status `missing / owned / inProgress / watched`; TV nodes count episodes in the node's seasons only (`PathStateService`, `StatusRules`) | Full | From the server API, unchanged (§5) |
| F3 | Next-up rule: first in-progress, else first owned (`StatusRules.NextUp`) | Full | Server's `NextUpKey` (§5) |
| F4 | Hero: featured title (next up, else last owned), backdrop with settle animation, clear logo or title fallback, tag (Up next / Continue watching / You're caught up), meta, episode bar, Watch/Resume and Details, empty state (`Hero.svelte`) | Full | §7.2 |
| F5 | Saga bar: big %, "X of Y watched · Z in your library", one segment per title, next-up outline (`SagaBar.svelte`) | Full | §7.3 |
| F6 | "N of M characters met" (`App.svelte heroes`) | Full | §7.3 |
| F7 | Ticker: "The final stop", finale title, "In theaters <date>", live D/H/M/S countdown with tick animation, "Out now" (`Ticker.svelte`, `Countdown.svelte`) | Full | §7.3 |
| F8 | Route tabs with red active underline (`App.svelte`) | Full | §7.4 |
| F9 | Save route as private Jellyfin playlist (created/updated/nothing owned, link, note) (`PlaylistButton.svelte`, `PlaylistService`) | Full plus | Same API, plus "Play this route" in Kodi (§7.4, §10.5) |
| F10 | Chapter header per contiguous phase: "Chapter NN", phase title, years, titles/owned/watched facts, scene backdrop, "Introducing" cast with met/unmet/locked portraits, initials fallback, select → title (`Chapter.svelte`) | Adapted | Header row plus a cast dialog for full lists (§7.5, §7.8) |
| F11 | Path map: winding Catmull-Rom road, red "lit" progress, poster tiles with ±tilt, status frames, locked grey poster with halftone and padlock, watched seal, episode progress bar, "UP NEXT"/"CONTINUE" ribbon, 1.12× next-up scale, title labels left/right of the road, staged animations (`PathMap.svelte`) | Full | Baked road strips, lane-placed tiles (§6.4, §7.6) |
| F12 | Node card: poster or locked art, status pill, title, meta, episode bar, Watch/Continue/Watch again, Close (`NodeCard.svelte`) | Full plus | Detail dialog with Kodi playback and "Play route from here" (§7.7) |
| F13 | Finale: curated backdrop, "The road ends here", title, "N days · In theaters …", introducing characters (green-tinted until release, costume art shown as-is) (`Finale.svelte`) | Full | §7.10 |
| F14 | Sign-in: reuse the web client's session, saved session, Quick Connect, password, sign out, 401 → sign in again (`auth.ts`, `Login.svelte`) | Adapted | Quick Connect first, password, optional reuse of a Jellyfin-for-Kodi token, server discovery (§9) |
| F15 | Artwork: library images (anonymous `/Items/{id}/Images/*`), locked posters, actor headshots and curated TMDB art via the plugin cache; no shipped studio art (`art.ts`, `ArtworkCache`) | Full | Same URLs, loaded by Kodi's texture cache (§11) |
| F16 | Built-in feel: Jellyfin header button (File Transformation) and in-app page (Plugin Pages) | Adapted | Video/Program add-on entry, favourites, Estuary home shortcut, optional widgets (§7.12) |
| F17 | Loading ("Loading your path" breathe), error ("Something went wrong", Try again), empty route (`App.svelte`) | Full | §7.11 |
| F18 | Visual language: ink/fg/red/Doom-green palette, Big Shoulders Display and Inter, grain, halftone, gradients, reduced motion (`app.css`) | Full | §6 |
| F19 | Admin config page (header/menu toggles, hidden Seerr settings) | N/A | Server-side only, untouched. Kodi has its own add-on settings (§7.13) |
| F20 | Data-driven packs (schema, validation); the UI defaults to pack `mcu` | Full | Same default; if a server exposes more than one pack, add a pack picker in Settings (§7.13) |
| F21 | *(new)* "Missing on this route" summary for planning downloads | New | Count in the controls row plus a list dialog (§7.4) |
| F22 | *(new)* Play directly in Kodi (single title, TV node next episode, whole route from any point) | New | §10 |

Out of scope, as upstream: Seerr requests (hidden in 1.0.1 "until requests ship").

---

## 4. Target platform: SHIELD TV Pro and Kodi constraints

### 4.1 Device

| Item | Value / implication |
|------|---------------------|
| SoC / RAM | Tegra X1+, 3 GB RAM. Fast for Kodi, but GUI texture memory and Python CPU time are finite. Keep textures sized for 1080p and avoid per-frame Python work. |
| OS | Android TV 11 (SHIELD Experience 9.x). Kodi installs from Google Play as `org.xbmc.kodi`. |
| Kodi version | **21.3 "Omega" is current stable. 22 "Piers" reached RC in Oct 2026.** Target 21.x as the minimum and test on 22 before calling a phase done. |
| GUI resolution | Output is 4K, but Kodi on Android renders the GUI at 1080p by default (*Settings → System → Display → Limit GUI size*). Design in **1920×1080** (`1080i`). |
| Input | SHIELD remote: D-pad, Select, Back, Home, Play/Pause, plus a menu/settings button on the 2019 remote. Some remotes have FF/RW. No pointer or touch. Many users also use the Android TV phone remote app or a CEC TV remote. |
| Viewing distance | About 3 m ("10-foot UI"). Minimum body text about 28 px at 1080p, focus states at least 3 px and high contrast, titles inside a safe area of about 5% (96 × 54 px). |
| Playback | Direct-plays HEVC/AV1(SW)/H.264, HDR10 and (on Kodi 20+) Dolby Vision profile 5/8 for typical libraries. Direct play avoids server transcoding. |
| Paths | Kodi data folder: `/sdcard/Android/data/org.xbmc.kodi/files/.kodi/`. Log: `…/.kodi/temp/kodi.log`. |

### 4.2 Kodi platform constraints that shape the design

1. **No vector drawing, no CSS filters, no arbitrary per-item coordinates in containers.** Image controls support `colordiffuse` (multiply), `diffuse` masks (alpha), `aspectratio`, and the `fade`, `slide`, `zoom` and `rotate` animations. Positions in container item layouts are static, so variation comes from conditional variants.
2. **Fonts come from the active skin.** Add-on windows can't ship their own fonts (to be confirmed in spike S4). Hence the pre-rendered display type.
3. **Python runs outside the render loop.** UI state is pushed through `Window.Property(...)` and `ListItem` properties and art. Animations are declared in XML and triggered by conditions.
4. **Multiple `itemlayout`s with different heights and conditions** in one container let one vertical list hold chapter headers, stops and the finale (spike S5 confirms this on 21 and 22).
5. **Image URLs over HTTP are cached** by Kodi's texture cache. `background="true"` loads images off the GUI thread.
6. **No third-party Python packages on device** unless installed through Kodi's repository. Use the standard library (`urllib`, `json`, `socket`, `threading`, `datetime`). Pillow is optional, behind a capability check (spike S3).

---

## 5. Architecture

### 5.1 Options considered

| Option | Description | Verdict |
|--------|-------------|---------|
| **A. Thin client over the Doomsday server plugin API** | The add-on calls `/Doomsday/api/packs`, `/routes/{id}`, `/playlist` and the art endpoints | **Chosen for the MVP.** Highest parity, least new logic, and works with upstream 1.0.1 unchanged. |
| B. Standalone over Jellyfin's core API | Port `PathStateService`/`StatusRules` to Python, bundle `mcu.json`, match by TMDB ids from `/Items?Fields=ProviderIds` | Optional later (Phase 7) for servers without the plugin. More code; the Jellyfin HTTP API can't filter by TMDB id, so the whole library is scanned client-side. |
| C. Kodi-library only | Read Kodi's own video library (`uniqueid.tmdb`) and Kodi play counts | Stretch goal. It breaks "progress from Jellyfin history" unless the library is synced by Jellyfin for Kodi. |

The add-on is built around a `DataSource` interface so B and C can be added later without touching the UI.

### 5.2 Component view

```
┌──────────────────────── Kodi on SHIELD ──────────────────────────┐
│ script.doomsday                                                  │
│  ├─ default.py        → app entry (xbmc.python.script)           │
│  ├─ plugin.py         → plugin:// router (play resolver, widgets)│
│  ├─ resources/lib/doomsday/                                      │
│  │   core/      pure Python: models, chapters, countdown,        │
│  │              hero/featured, saga stats, layout math, wrap     │
│  │   api/       JellyfinClient (urllib), DoomsdayApi, auth,      │
│  │              discovery, DataSource interface + ServerPlugin   │
│  │   playback/  DirectPlayer, ProgressReporter, adapters         │
│  │              (JellyfinForKodi, JellyCon), RouteQueue          │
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
  - `xbmc.python.pluginsource` (`plugin.py`), `<provides>video</provides>`. It resolves `plugin://script.doomsday/play?...` queue items lazily with `setResolvedUrl`, and serves optional widgets (§7.12). Having both points in one add-on is an established pattern (e.g. `script.extendedinfo`); spike S6 confirms it on 21 and 22.
  - `xbmc.addon.metadata` with summary, description, `icon.png` (512²), `fanart.jpg` (1920×1080), `clearlogo.png`, and screenshots. No studio art (§18).
- **Imports:** `xbmc.python` at the version `kodi-addon-checker --branch omega` accepts (expected 3.0.1). No other dependencies for the MVP.
- **Python:** write for 3.8+ (Kodi 21 ships a newer Python; 3.8 is a safe floor) with type hints. No f-string features newer than 3.8.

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

### 5.5 Server plugin additions (optional, additive, upstreamable)

The MVP needs **no** server changes. For full fidelity, this repo's copy of the plugin can gain small additive endpoints. They are kept upstream-friendly and offered back to tjklint as a PR, so this repo does not have to maintain a fork long-term.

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
| T1 display headlines | Big Shoulders Display 800, uppercase, tight leading | **Pre-rendered white PNGs**, tinted at runtime | Chapter titles (6 phases plus "The saga"); "CHAPTER 01–20"; finale title; hero title fallback per node (62, wrapped to ≤2 lines at hero size); stop labels per node in both alignments (≤3 lines, upstream `wrap()` rules); character names (123); route names; fixed words (UP NEXT, CONTINUE, CONTINUE WATCHING, YOU'RE CAUGHT UP, WATCH, RESUME, DETAILS, INTRODUCING, THE FINAL STOP, THE ROAD ENDS HERE, IN THEATERS, DAYS/HOURS/MINUTES/SECONDS (and short forms), OUT NOW, DOOMSDAY wordmark, LOADING YOUR PATH, SOMETHING WENT WRONG, YOUR ROAD TO THE FINALE, status words) |
| T1 numbers | Big Shoulders tabular numerals | **Digit sprites** `0–9`, `%`, `:` and `–` at 3 sizes, as white PNGs with fixed advance width | Countdown tiles, saga %, "N of M characters met", chapter facts, route counts |
| T2 small display | Big Shoulders 700, letter-spaced (meta lines, facts, eyebrow) | Pre-rendered where the text is static; otherwise skin font, uppercased in Python | Meta strings combining year and status are built from parts |
| T3 body | Inter | Skin font (`font13`/`font12`/`font14`, defined by most skins; Estuary uses Noto Sans, close to Inter) | Notes, errors, playlist result, sign-in instructions, user name |

- Fonts are SIL OFL 1.1 (`@fontsource/big-shoulders-display`, Inter Variable). They are used only at build time; the OFL text is included in `kodi/LICENSES/`.
- **Fallback:** if a T1 image for a node or character is missing (because the server's pack has a new title the build hasn't seen), the layout shows a skin-font label in the same slot (§12.4).
- **10-foot scale:** about 1.5–2× upstream desktop px. For example, stop title 23 px → 34 px, meta 13 px → 22 px, chapter title 120 px → 150 px, finale title 132 px → 170 px, countdown digits 52 px → 72 px.

### 6.3 Textures and effects

| Upstream effect | Kodi technique |
|-----------------|----------------|
| Halftone dot pattern (radial-gradient 7–8 px) | Pre-rendered 1920×1080 transparent PNGs (white dots and black dots variants) stretched over the area, plus a smaller tile-sized version for posters. |
| Film grain (SVG feTurbulence, opacity 0.07) | Pre-rendered 1920×1080 noise PNG at about 7% alpha over the hero only. |
| Linear and radial shades (hero, chapter, finale) | Pre-rendered gradient PNGs (alpha) per component, stretched. |
| Rounded corners (posters `rx 5`, cards 6 px, sheet 22 px) | `diffuse` alpha masks (rounded rect) on image controls, plus 9-slice `border` textures for panels. |
| Circular portraits | `diffuse="masks/circle.png"`. Rings are separate PNG rings tinted red or doom. |
| Drop shadows (tiles, logo, sheet) | Pre-rendered soft-shadow PNG placed behind (9-slice for panels). |
| Text glow (countdown lead tile, "Out now") | Pre-rendered glow sprite behind the digits. |
| `grayscale(1) brightness(.7)` on locked posters and unmet faces | **D5:** (a) Pillow on device writes cached grey variants to `addon_data/…/gray/`; else (b) the server's `fx=gray` endpoints (S-B); else (c) `colordiffuse="FF6E6E6E"` dimming plus halftone overlay (reads as "locked" but isn't true greyscale; documented as degraded). |
| Finale "Doom green" tint on unreleased faces (sepia + hue-rotate) | Only Doctor Doom (curated costume art, shown as-is) today. For future non-costume faces, use the grey variant multiplied with `colordiffuse="FF9CF0C4"`. |
| `saturate(.85)` on chapter scenes | Ignored (imperceptible on TV). |
| `backdrop-filter: blur(3px)` (dialog scrim) | Dark scrim PNG at 60%, no blur. Optionally Jellyfin's `blur=` parameter on the backdrop behind dialogs. |

### 6.4 The road (D4)

Upstream geometry (`PathMap.svelte`): `x = cx + amp·sin(0.78·i)` over the global index `i`; fixed vertical `step`; Catmull-Rom splines through stops (control points ±(p₂−p₀)/6); lead-in from the chapter top; tail out when the road continues; outer edge 34 px black, road 26 px `#1d1d20`, centre dash 2.5 px white 35% (`12 14`); lit path 6 px red from the chapter top through the last watched stop (the whole chapter including the tail if everything is watched).

TV adaptation (starting values, tuned on device in Phase 4):

| Param | Web desktop | TV (1080p) |
|-------|-------------|------------|
| Map column width | ≤1100 | 1400 (centred) |
| Tile w×h | 112×168 | 150×225 |
| Step | 206 | 280 |
| Amplitude | min(w·0.26, 270) | 340 |
| Label gap | 18 | 26 |
| Tilt | ±2.5° | ±2.5° |
| Next-up scale | 1.12 | 1.12 |

**Baking.** For each route, `tools/bake_road.py` computes every stop position. X is **quantized to L lanes** (start with L = 16, about 45 px apart). The script renders the road through the quantized points, then **slices it into one strip per list row**, each exactly `step` high and centred on the stop. Each strip has 3 variants:

- `unlit`
- `lit-full` (lit path passes through the whole row)
- `lit-in` (lit from the row top to the stop centre: the last watched stop)

Chapter tails and lead-ins are separate strips. Identical strips are deduplicated by content hash, and the whole set is quantized to 8-bit PNG (`pngquant`).

**Lighting at runtime.** Python computes the lit variant per row from statuses (upstream's `lastWatched`/`everything` rule) and sets `ListItem.Art(road)`.

**Lanes in XML.** The item layout contains L copies of the stop group (tile, frame, seal, ribbon, label), each visible only when `ListItem.Property(lane)` matches. The copies are generated from one template by `tools/gen_skin.py`, so they are never hand-written.

Label side (left or right of the tile) follows upstream: `labelLeft = x > cx`. It is baked into the lane variant.

> Performance guard: spike S2 measures scroll FPS with L = 16 and L = 24 on the SHIELD. If FPS drops below 50 at L = 16, either reduce L, or switch to the alternative: a Python absolute layout with a moving "camera" that re-positions about 6 visible rows' controls on each focus change.

### 6.5 Motion

| Upstream animation | Kodi equivalent |
|--------------------|-----------------|
| Hero backdrop `settle` (fade in + scale 1.04 → 1, 1.2 s) | `<animation type="Visible|WindowOpen">` with fade 0 → 100 and zoom 104 → 100 over 1200 ms, ease out. Re-triggered on featured change by toggling between two backdrop controls (A/B). |
| Road `draw` (stroke-dashoffset, 1.4 s) | Lit strips fade and wipe in: slide `0,-40` with fade over 600 ms on first show. A true path-draw isn't possible; documented. |
| Stop `rise` with staggered delay | `Visible` fade + slide `0,14` over 500 ms. Stagger by lane parity (2 delay buckets: 0/90 ms); a per-item delay isn't available. |
| Tile hover scale 1.06 | `Focus` zoom 106, 200 ms. |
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
| `HomeWindow` | `WindowXML` (full screen) | `script-doomsday-home.xml` | Hero, ticker, controls, map list, finale |
| `DetailDialog` | `WindowXMLDialog` | `script-doomsday-detail.xml` | Node card (F12) |
| `CastDialog` | `WindowXMLDialog` | `script-doomsday-cast.xml` | Full "Introducing" grid for a chapter or the whole route (F10) |
| `MissingDialog` | `WindowXMLDialog` | `script-doomsday-missing.xml` | Titles not in the library on this route (F21) |
| `SignInWindow` | `WindowXML` | `script-doomsday-signin.xml` | Server and sign-in (F14) |
| `EpisodePicker` | `Dialog().select` with art | n/a | Choose an episode within a TV node's seasons (§10.4) |

### 7.2 Hero (F4)

Layout, from top to bottom (about 640 px tall while the hero is in view):

1. **Top-left brand:** "DOOMSDAY" wordmark (T1, letter-spaced). Top right: user name in skin font. Hidden in embedded-style "widget" contexts.
2. **Backdrop:** featured node's `/Items/{id}/Images/Backdrop/0?fillWidth=1920&quality=82`, `aspectratio=scale`, aligned top (upstream `object-position center 25%`). Shade PNG (left-to-right dark plus bottom fade). Grain overlay. Without backdrop art: ink-3 → ink gradient plus halftone.
3. **Eyebrow:** "MARVEL CINEMATIC UNIVERSE / RELEASE ORDER". The pack name comes from the API; T1 images for known packs and routes, with skin-font fallback; the red "/".
4. **Tag:** red block "UP NEXT" or "CONTINUE WATCHING", or a white block "YOU'RE CAUGHT UP".
5. **Title:** clear logo `/Items/{id}/Images/Logo?fillWidth=800` (max 560×190, bottom-left, shadow). If the logo is missing or fails to load, show the pre-rendered hero title image. Kodi has no `onerror`; use the `Art.Logo` flag from the API and treat an empty texture as missing via `!String.IsEmpty(Control.GetLabel)` / `Container.Content` checks. Spike S7 picks a reliable missing-texture fallback; worst case, the logo always shows over the title with the title hidden whenever `Art.Logo` is true.
6. **Meta:** "2021 · PHASE FOUR · SEASON 1" (built from parts).
7. **Episode bar** for TV next-up: 180 px red-on-white-20% progress control plus "1 of 2 episodes" (skin font).
8. **Buttons:** **Resume/Watch** (primary red; plays in Kodi, §10) and **Details** (opens the detail dialog). If nothing in the route is owned: title = route name, meta "Nothing from this route is in your library yet." and no buttons.
9. **Stats row:** Saga bar (§7.3) on the left; "N OF M CHARACTERS MET" on the right.

"Featured" follows upstream: the next-up node, else the most recent owned node (`[...nodes].reverse().find(ItemId && status != missing)`).

### 7.3 Saga bar, characters met, ticker and countdown (F5, F6, F7)

- **Saga bar:** big % (digit sprites, `%` at half size and muted), "**X** of Y watched · Z in your library" (skin font). Below it, a non-focusable horizontal `list` with one item per node (width = barWidth / count, 12 px high, 3 px gap), textured white and tinted per status:
  - missing: white 8%
  - owned: 32%
  - in progress: half red, half 32% (a split texture)
  - watched: fg
  - next: red 2 px outline image
- **Characters met:** count of debuts whose node is watched ÷ all debuts on the route (upstream counts node debuts only, not the finale).
- **Ticker:** green halftone panel (pre-rendered background, 9-slice border `doom` at 30%). Left: "THE FINAL STOP" (doom), finale title (T1), "In theaters Dec 18, 2026" (date formatted with Kodi's locale through `xbmc.getRegion('datelong')`, falling back to `%b %d, %Y`). Right: 4 tiles **DAYS : HOURS : MINUTES : SECONDS**. The lead tile (days) is doom-colored with a glow. Each tile shows two digit sprites (days can be 3 digits).
- **Countdown engine:** a `threading.Thread` (or `xbmc.Monitor.waitForAbort(1)` loop) computes `left = max(0, local_midnight(releaseDate) − now)` exactly like `Countdown.svelte`. Target = **local midnight at the start of the release date**. It sets `Window.Property(dd.cd.d1…d3/h1/h2/m1/m2/s1/s2)` to sprite paths and flips the A/B tick controls.
  - When `left == 0`, it shows "OUT NOW" (doom with glow).
  - The thread stops when the window closes and never runs while video plays fullscreen. Updating properties on a hidden window is wasted work, so it pauses on `onPlayBackStarted`.

### 7.4 Controls row: route tabs, playlist, play route, missing (F1, F8, F9, F21, F22)

- **Route tabs:** 3 focusable buttons (generated from `pack.Routes`; assets for the 3 known routes plus a skin-font fallback). Label is T1 white tinted dim, muted (focused) or fg (active). Count digits are small. Active tab gets a 3 px red underline. Selecting a tab loads that route, resets selection, persists `last_route` in add-on settings, and re-renders (with a cache-first paint, §11.2).
- **Save as playlist** (secondary button): `POST …/playlist`. The note line below it says "Saved/Updated *MCU · Release order* · 41 items. It plays in order on any Jellyfin app.", "Nothing on this route is in your library yet.", or an error. Disabled when `Progress.Owned == 0`. The button label becomes "Update playlist" after success, as upstream.
- **Play route** (new, F22): plays the whole route in order starting at next-up (§10.5). A long press or the menu button offers "Play from the beginning".
- **Missing** (new, F21): "**12** not in your library". Select opens `MissingDialog`: the titles with `Status == missing`, grouped by chapter, with year and type, sorted in route order. It helps decide what to download for space. Read-only.

### 7.5 Chapter header row (F10)

A list item layout about 560 px high (`itemlayout condition="String.IsEqual(ListItem.Property(kind),chapter)"`):

- **Background:** scene backdrop = the last owned node in the chapter with a backdrop (`fillWidth=1600`), with shade PNG. Without one: ink-3 → ink gradient plus halftone. 1 px line border, 6 px corners (mask).
- "CHAPTER 01" (red, T1, zero-padded across the route's chapters, 01–20 in chronological), title "PHASE ONE" (T1, 150 px), facts line "2008 – 2012 ▪ 6 TITLES ▪ 4 OWNED ▪ 1 WATCHED". The red ▪ separators are images. "WATCHED" turns fg when the whole chapter is watched.
- **"INTRODUCING"** plus up to **14 faces** (124 px pitch). Each face:
  - circular portrait (grey variant unless met)
  - red ring when met
  - initials fallback underneath
  - name (T1 small)
  - debut title (skin font, ellipsis)
- States, as upstream:
  - **met**: debut node watched → colour plus red ring, name fg
  - **locked**: debut node missing → grey at 50% brightness, name dim
  - **unmet**: grey at 75%, name muted
- If a chapter has more than 14 debuts (release *Phase Four* has 32), the 14th slot becomes "+N more".
- **Focus behaviour:** the header row is focusable (it lifts slightly). **Select opens `CastDialog`** for that chapter: a focusable panel grid of all its debuts. Selecting a face opens that debut title's `DetailDialog`, matching upstream's `onselect(d.node)`.
- **Portrait source:** curated `Image` → `/Doomsday/api/art/tmdb/{file}`; else library `PersonId` → `/Items/{PersonId}/Images/Primary?fillWidth=240`; else `/Doomsday/api/art/person/{ActorSlug}`. This is upstream's `characterPhotoUrl` order.

### 7.6 Stop rows: the map (F11)

A list item layout `step` = 280 px high (`kind == stop`). One stop per row; the whole route is a single vertical `list` (id 50) containing, in order: chapter header, stops, chapter header, stops, …, finale.

Per row:

- **Road strip** `ListItem.Art(road)` across the full map width, behind everything.
- **Stop group** in lane `ListItem.Property(lane)`, rotated ±2.5° by parity (`ListItem.Property(tilt) = l|r`), scaled 1.12 when next-up:
  - card background `#141416`, soft shadow
  - **Owned:** poster `/Items/{id}/Images/Primary?fillWidth=300&quality=85`, rounded mask, bottom dark gradient, `saturate(.9)` ignored
  - **Missing:** locked poster `/Doomsday/api/art/poster/{type}/{tmdb}` (grey variant, §6.3), dotted halftone overlay, circular padlock badge, dashed frame
  - **Frame** by status:
    - owned: white 40%
    - watched: white, 3 px
    - in progress / next: red, 3.5 px
    - missing: white 14%, dashed (a pre-rendered dashed-frame PNG)
    - focused: white, 3.5 px
  - **Watched seal** (white circle with black check) at the top right
  - **In-progress episode bar** (5 px, red over black 70%) for TV nodes
  - **Ribbon** above the tile: red "UP NEXT" or "CONTINUE" when this is the next-up stop
- **Label** beside the tile (left when the lane is right of centre): the title image (≤3 lines, uppercase T1, dim when missing). Below it, the meta line "2008 · SERIES · WATCHED" built from a year image (or skin font), an optional "· SERIES" image, and a status word image. Status word colours: watched/owned muted; in progress or next red.
- **Focus:** the focused stop's frame turns white and zooms 106%. Select opens `DetailDialog`; Play plays (§8).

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
  - **Play route from here**: queues this node and everything after it on the route
  - **Close** (Back also closes)
- Optional (Phase 7): **Open in Jellyfin for Kodi / library** when an adapter is available.

### 7.8 Cast dialog (F10 adapted)

A full-screen dark overlay titled "INTRODUCING · PHASE FOUR" (or "· ALL CHAPTERS" when opened from the hero's "characters met"). It holds a panel grid of faces (6 per row, scrolling) with the same met/unmet/locked states and the "first appears in *Title* (Year)" caption. Select opens that title's detail.

### 7.9 Hero / map transition

When focus enters the map list (`Control.HasFocus(50)`), the hero, ticker and controls slide up off screen (`slide 0,-860`, 300 ms) and the list grows to full height. Moving focus up from the first map row (or pressing Back in the map) slides them back and focuses the route tabs. This matches the web page scrolling, with TV-style focus.

### 7.10 Finale (F13)

The last list item (`kind == finale`, about 900 px):

- Curated backdrop `/Doomsday/api/art/tmdb/{Backdrop}` (1280 px source; scaled to fill), top-aligned, 78% opacity, with a radial mask PNG plus a darkening gradient and halftone.
- Content: "THE ROAD ENDS HERE" (doom), "AVENGERS: DOOMSDAY" (T1, about 170 px), "**11** DAYS · IN THEATERS DEC 18, 2026", "INTRODUCING", then Doctor Doom's costume portrait (148 px circle, doom ring and glow, shown as-is), with name (doom) and actor.
- **Released state** (`daysUntil ≤ 0`): the day count disappears, the ticker shows "OUT NOW", and non-costume faces lose the green tint. This matches upstream.
- *(Post-release, optional S-D)*: if the finale title is in the library, add a **Watch** button.

The finale row is focusable, but only so the list can scroll to it.

### 7.11 Loading, error, empty and sign-in states (F17, F14)

- **Loading:** centred "LOADING YOUR PATH" (T1), pulsing. Shown only when there is no cached state (§11.2).
- **Error:** eyebrow "DOOMSDAY", "SOMETHING WENT WRONG", the message (skin font), and a **Try again** button. Specific messages:
  - server unreachable
  - Doomsday plugin missing (`/Doomsday/api/packs` → 404): "Install Doomsday on your Jellyfin server", with the manifest URL
  - Jellyfin version below 12.4 (from `/System/Info/Public`)
  - no packs
- **401** from any call clears the token and opens sign-in (upstream `fail()` behaviour).
- **Sign-in window** (§9): Emblem (rasterized from `Emblem.svelte` SVG), "DOOMSDAY", "YOUR ROAD TO THE FINALE", and the lede "Sign in with your Jellyfin account. The map lights up with what you own and what you've watched."

### 7.12 Kodi integration (F16)

- The add-on appears under **Add-ons → Video add-ons** and **Program add-ons**.
- Docs show how to pin it:
  - **Favourites:** context menu → Add to favourites
  - **Estuary home** (Add-ons row, or a custom main-menu entry in skins that support it)
  - **A remote button**, via a keymap (`<key>…</key>` → `RunScript(script.doomsday)`)
- **Widgets (Phase 7):** `plugin://script.doomsday/widget/upnext` returns the next 10 playable items on the last route, with art and progress. `…/widget/countdown` returns a single item whose label is "11 days to Avengers: Doomsday". Skins such as Estuary, Arctic Fuse and AZ2 can show these on the home screen.

### 7.13 Settings (`resources/settings.xml`, Kodi settings format v1)

| Category | Setting | Default |
|----------|---------|---------|
| Server | Server address (with **Find servers…** action: UDP discovery, §9.3) | empty |
| Server | Signed in as (read-only) / **Sign out** action | — |
| Map | Default route (Release / Chronological / Road to Doomsday) | last used |
| Map | Pack (only shown when the server has more than 1 pack) | `mcu` |
| Playback | Playback method: **Auto** / Direct (built-in) / Jellyfin for Kodi / JellyCon | Auto (§10.1) |
| Playback | Ask to resume | on |
| Appearance | Reduce motion | off |
| Appearance | Greyscale method: Auto / On device / Server / Dim only | Auto |
| Advanced | Image quality (poster width 240/300/400) | 300 |
| Advanced | Debug logging (never logs tokens) | off |
| Advanced | Clear Doomsday image cache | action |

---

## 8. Navigation and remote control

### 8.1 Focus graph (home)

```
[Hero: Resume] ⇄ [Hero: Details]
       ↓
[Tab Release] ⇄ [Tab Chronological] ⇄ [Tab Essentials] ⇄ [Save playlist] ⇄ [Play route] ⇄ [Missing]
       ↓
[Map list 50]  (Up from the first row → back to the tabs)
```

### 8.2 Key mapping

| Remote | Kodi action | Context | Behaviour |
|--------|-------------|---------|-----------|
| D-pad Up/Down | `ACTION_MOVE_UP/DOWN` | map | Previous / next row (chapter headers included) |
| D-pad Left/Right | `ACTION_MOVE_LEFT/RIGHT` | map | **Jump to the previous / next chapter header.** Rows have no horizontal focus targets, so these keys are free. |
| Select | `ACTION_SELECT_ITEM` | stop | Open detail |
| Select | | chapter header | Open cast dialog |
| Play/Pause | `ACTION_PLAYER_PLAY` / `ACTION_PLAYER_PLAYPAUSE` | stop / hero | Play immediately (resume prompt if relevant) |
| Long-press Select / Menu | `ACTION_CONTEXT_MENU` | stop | Context menu: Play, Play route from here, Details, Mark watched/unwatched (Jellyfin `UserPlayedItems`), Refresh |
| Info (if mapped) | `ACTION_SHOW_INFO` | stop | Detail |
| Back | `ACTION_NAV_BACK` | dialog | Close |
| Back | | map | Return to tabs (hero slides in) |
| Back | | top | Exit the add-on |
| FF/RW (if present) | `ACTION_PAGE_DOWN/UP` | map | Next / previous chapter (same as Left/Right) |

### 8.3 "Up next" jump

On load, focus sits on the hero **Resume/Watch** button. Moving Down then Down lands on the map **already scrolled to the next-up stop** (`Container(50).SetFocus(index)` via `xbmc.executebuiltin('Control.SetFocus(50,idx)')`), so a 62-stop route never needs 40 presses.

---

## 9. Authentication and session

### 9.1 Sign-in methods (in order of preference on TV)

1. **Quick Connect** (port of `startQuickConnect`):
   - `GET /QuickConnect/Enabled`
   - `POST /QuickConnect/Initiate` → show the 6-character code in big digits
   - poll `GET /QuickConnect/Connect?secret=` every 3 s for up to 10 min (cancel on Back)
   - `POST /Users/AuthenticateWithQuickConnect {Secret}`
   - Instructions: "On your phone, open Jellyfin → Settings → Quick Connect, and enter this code."
2. **Username and password**: Kodi on-screen keyboard (`Dialog().input`, hidden option for the password), then `POST /Users/AuthenticateByName {Username, Pw}`.
3. **Reuse an existing Jellyfin-for-Kodi sign-in** (convenience, like upstream reading `jellyfin_credentials`): if `plugin.video.jellyfin` is installed, read its `addon_data/plugin.video.jellyfin/data.json` (server address, user id, `AccessToken`) and validate with `/Doomsday/api/me`. This is **not a public contract**: wrap it in try/except and fall back silently. Offer it as a "Use Jellyfin for Kodi's sign-in" button only when detected. Note that the token then belongs to that add-on's device entry.

### 9.2 Session storage

- Token, user id, user name and server URL go in add-on settings (`special://profile/addon_data/script.doomsday/settings.xml`). Each Kodi profile gets its own Jellyfin user.
- **Device id:** a UUID generated once and stored.
- **Sign out:** `POST /Sessions/Logout` (best effort), then clear the token.
- **Never log tokens.** The logger scrubs `Token="…"` and `ApiKey=` patterns.

### 9.3 Server discovery and validation

- **Find servers…**: UDP broadcast "Who is JellyfinServer?" to port 7359, collect replies for 3 s, and list `Name — Address`. This requires the server's auto-discovery setting, which is on by default.
- **Manual entry**: normalize the scheme, strip a trailing `/`, and keep any base URL path (e.g. `/jellyfin`).
- **Validate**:
  - `GET /System/Info/Public` → must be version ≥ 12.4.0, else show an error
  - `GET /Doomsday/api/packs` with the token → 404 means "plugin not installed"
  - optional `GET /Doomsday/api/version` (S-A)

### 9.4 Request authentication on Jellyfin 12

- Every request sends `Authorization: MediaBrowser Client="Doomsday for Kodi", Device="<Kodi device name, e.g. SHIELD Android TV>", DeviceId="<uuid>", Version="<addon version>", Token="<token>"`. This is upstream's `authHeader()` with a different client name.
- **Do not use** `X-Emby-Token`, `X-Emby-Authorization`, `X-MediaBrowser-Token` or `?api_key=`. Jellyfin 12 removed or disabled these "legacy" methods by default (jellyfin/jellyfin#15559, and several client breakages reported in 2026).
- **Anonymous image URLs** (`/Items/{id}/Images/*`, `/Doomsday/api/art/*`) need no token, so Kodi can load them as plain URLs.
- **Stream URLs** need auth. Pass the header through Kodi's pipe syntax: `…/Videos/{id}/stream?static=true&mediaSourceId=…&playSessionId=…|Authorization=MediaBrowser%20Token%3D%22<token>%22` (URL-encoded). Spike S1 verifies this on 12.4; the fallback is the `ApiKey` query parameter if 12.4 accepts it.
- Every 401 → clear the token and open sign-in.

---

## 10. Playback and watch-state sync

The author's promise is that watched state comes from Jellyfin, whatever the client. Every playback path must therefore end with Jellyfin knowing the position and whether the item was played.

### 10.1 Playback method selection ("Auto")

1. **Direct (built-in)**: the default and always available.
2. **JellyCon** adapter, if the user picked it and `plugin.video.jellycon` is installed: hand off to its play URL (format verified in spike S6). JellyCon reports progress itself.
3. **Jellyfin for Kodi** adapter, if the user picked it, `plugin.video.jellyfin` is installed, and the item exists in Kodi's library: find it by TMDB `uniqueid` through JSON-RPC (`VideoLibrary.GetMovies` / `GetEpisodes` with `uniqueid`), then `Player.Open {movieid|episodeid}`. Jellyfin for Kodi syncs progress back. Its Jellyfin 12 support is **unconfirmed** (no 12.x mention found as of Dec 2026), so it is opt-in.

### 10.2 Direct playback (built-in)

1. `POST /Items/{id}/PlaybackInfo?userId=` with a permissive `DeviceProfile` (direct play everything the SHIELD decodes, `MaxStreamingBitrate` high, no transcoding profiles). Take `MediaSources[0]` (or ask, if several versions exist) and `PlaySessionId`.
2. Build the stream URL (static, header pipe, §9.4). Create a `ListItem` with title, art, `InfoTagVideo` (title, year, plot if fetched, `setResumePoint`), and external subtitles. Kodi can't pass headers on `setSubtitles` URLs reliably, so download `.srt`/`.ass` streams to `special://temp/doomsday/subs/` first.
3. **Resume prompt:** if `PlaybackPositionTicks > 0` and "Ask to resume" is on, use `Dialog().contextmenu(["Resume from 00:42:10", "Play from beginning"])`.
4. Start with `xbmc.Player().play(url, listitem)`. Movie playback from a `plugin://…/play?id=` path uses `setResolvedUrl`.
5. **ProgressReporter** (an `xbmc.Player` subclass running in the add-on's service thread):
   - `onAVStarted` → `POST /Sessions/Playing` (ItemId, MediaSourceId, PlaySessionId, PositionTicks, CanSeek, PlayMethod=DirectStream)
   - every 10 s, and on pause, resume and seek → `POST /Sessions/Playing/Progress` (IsPaused, PositionTicks)
   - `onPlayBackStopped` / `onPlayBackEnded` → `POST /Sessions/Playing/Stopped` with the final PositionTicks
   - The server decides played/resume using its own thresholds, exactly as for any Jellyfin client.
   - If the stopped call fails (network), queue it in `addon_data/pending.json` and retry on the next launch.
6. **After playback:** when the home window regains focus (`onPlayBackStopped` sets a flag; `HomeWindow.onFocus`), re-fetch the route state. The tile lights up, the road extends, the next-up ribbon moves, and characters gain colour.

**Script lifetime.** The progress reporter must outlive the home window. Run playback from a `plugin://` resolve so Kodi keeps the add-on's Python invoker alive during playback, or add a small `xbmc.service` extension (`service.py`) that owns the reporter. Spike S8 decides; a service is the robust choice.

### 10.3 Movies

The primary action plays (or resumes) the movie item `ItemId`.

### 10.4 TV nodes (seasons-scoped)

Upstream's TV nodes cover **specific seasons only** (e.g. `loki-s1` vs `loki-s2`).

- `GET /Shows/{seriesId}/Episodes?userId=&season=<n>&fields=UserData,Overview&isMissing=false` for each season in `node.Seasons` (all seasons if none are listed). Sort by (season, episode).
- **Watch/Continue** plays the first in-progress episode, else the first unplayed, else (Watch again) the first episode. Then it queues the remaining episodes of the node in order.
- **Choose episode…** opens a `Dialog().select` list with thumbs and ✓ markers.

### 10.5 Play this route / Play route from here (F22)

- **MVP (upstream server):** call the existing `POST …/routes/{r}/playlist`, then `GET /Playlists/{PlaylistId}/Items?userId=&fields=UserData` to get the server's ordered item list (movies plus the right episodes). This is exactly upstream's `GetPlayableItems`.
  - Side effect: the user's private Jellyfin playlist is created or updated, which is what "Save as playlist" does anyway. The UI says so ("Also saved as your Jellyfin playlist").
- **With S-C:** `GET …/playable` instead, with no side effect.
- Build a Kodi video playlist (`xbmc.PlayList(xbmc.PLAYLIST_VIDEO)`) of `plugin://script.doomsday/play?id=<itemId>` items, starting at the next-up item (or the selected node's first item). Each entry resolves lazily (PlaybackInfo + URL) when Kodi reaches it, so tokens and play sessions stay fresh.
- Skip items already played when starting from next-up. Playing from a specific node plays from there regardless.

---

## 11. Data, caching and performance

### 11.1 Requests per screen

| Moment | Calls |
|--------|-------|
| Launch | `/Doomsday/api/me` (validate the token), `/Doomsday/api/packs`, `/routes/{last}` |
| Route switch | `/routes/{id}` |
| After playback | `/routes/{id}` |
| Detail (TV) | `/Shows/{id}/Episodes` (per season) |
| Images | Anonymous image URLs, cached by Kodi |

### 11.2 Cache-first paint

- Store the last `PathState` per route in `addon_data/cache/<pack>-<route>.json` with a timestamp.
- On open, render the cached state immediately (no "Loading" screen), fetch fresh state in the background, and diff by node `Key`. Only re-set the properties of rows that changed, so focus is never lost.
- Refresh triggers: window open, route switch, return from playback, the context-menu "Refresh", and every 5 min while the window is visible.

### 11.3 Images on the SHIELD

| Image | Request size | Notes |
|-------|--------------|-------|
| Posters | `fillWidth=300` (setting) | 1.33× the 225 px tile height region for sharpness on 1080p GUI |
| Backdrops (hero, chapters) | 1920 / 1600 | |
| Logos | 800 | |
| Faces | 240 | |

- Locked posters and TMDB faces are 342/185 px from the plugin cache, which is fine.
- All dynamic images use `<texture background="true">` and fade in on load (`<fadetime>200</fadetime>`).
- **Pre-warm** the next and previous chapter's posters by setting them on off-screen list items. Kodi lists already load items just outside view, so only tune if testing shows pop-in.
- **Greyscale via Pillow (D5a):** process in a worker thread, write `gray/<sha1(url)>.jpg`, then swap the item's art path when done. The coloured or dim variant shows meanwhile. Cap the cache (for example 300 files, LRU) and add a "Clear Doomsday image cache" action.

### 11.4 Python and XML budget

- Never run Python per frame. The only periodic Python is the 1 s countdown tick, the 10 s progress report during playback, and the 5 min refresh.
- Build all list items in one `addItems` call. Set every property up front.
- Each list row has L lane variants, but only one is visible per row, and Kodi skips rendering invisible controls. The cost is condition evaluation, which spike S2 measures.
- Generated XML is checked into `resources/skins` (so a release zip needs no build tools), and CI regenerates it to confirm the checked-in copy matches.

---

## 12. Repository layout and build pipeline

### 12.1 Layout (additions only; upstream files untouched)

```
Jellyfin-doomsday-kodi/
├─ (upstream tree: src/, web/, packs/, tests/, docs/, dev/, …)
├─ docs/kodi/PORTING_PLAN.md                 ← this document
├─ kodi/
│  ├─ script.doomsday/                       ← the add-on (zip root)
│  │  ├─ addon.xml  default.py  plugin.py  service.py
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
│  │  ├─ gen_skin.py        (Jinja2 templates → lane-expanded XML)
│  │  ├─ build_assets.py    (orchestrates; writes assets/manifest.json with pack hash)
│  │  └─ package.py         (zip, version stamp, checksum)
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
4. `bake_road.py`: for each route, the lanes, strips (3 variants), chapter leads and tails, and `road_index.json` (node key → lane, tilt, strip ids).
5. `gen_skin.py`: expands XML templates (lanes, digit slots), writes the generated XML, and records hashes.
6. `package.py`: produces `script.doomsday-<version>.zip` with an exact folder root. Excludes tests and tools.

### 12.3 CI (`.github/workflows/kodi.yml`)

- **Lint:** `ruff`, `mypy --strict` on `core`/`api`.
- **Test:** `pytest` (with `kodistubs` plus small fakes for `xbmc`/`xbmcgui`).
- `build_assets.py --check`: regenerating produces no git diff.
- `kodi-addon-checker --branch omega` (and `piers` once published).
- Package the zip as a workflow artifact. On a tag `kodi-v*`, attach it to a (private) GitHub release.
- Upstream's existing `build.yml` keeps running unchanged.

### 12.4 Pack drift

- The add-on's `assets/manifest.json` stores the pack ids, versions and a hash of sorted node keys and titles from build time.
- At runtime the add-on compares them with `/api/version` (S-A) or with node keys seen in `/routes`. If a route contains unknown keys:
  - those stops use skin-font labels and a plain straight-road strip
  - a one-time notification says "New titles found; update Doomsday for Kodi for full artwork"
- Upstream sync is a documented `git fetch upstream && git merge upstream/main`. CI regenerates assets whenever `packs/` changes.

---

## 13. Testing strategy

### 13.1 Unit tests (off-device, pytest)

| Area | Cases |
|------|-------|
| `core.chapters` | Contiguous grouping with repeats (chronological has 20 chapters with phases recurring); offsets; "The saga" default |
| `core.hero` | featured = next-up, else last owned; tag text; meta builder |
| `core.saga` | %, owned and watched counts; characters met excludes the finale; segment states |
| `core.countdown` | Local-midnight target; D/H/M/S split; zero clamp; 3-digit days; DST transition days; "released" flag |
| `core.road` | Lane quantization; label side; lit variant per row for: nothing watched, partial, last watched in the middle, whole chapter watched (tail lit), missing stops in between |
| `core.wrap` | Parity with upstream `wrap()` (≤3 lines, ellipsis) for the longest title, "Doctor Strange in the Multiverse of Madness" |
| `api` | Header format (no legacy headers, ever); 401 → `AuthError`; PascalCase parsing with omitted nulls; base-URL paths; Quick Connect polling and cancel; timeouts |
| `playback` | Resume ticks ↔ seconds; reporter call sequence; offline queue; route-queue start index; TV next-episode choice |
| Status parity | Port upstream `StatusRulesTests` cases to verify the Python models interpret server statuses identically (also future-proofs option B) |

A fake Jellyfin server fixture (`http.server` in a thread) serves recorded JSON captured from the dev server (`dev/up.sh` → Jellyfin 12.4 on :8097 with placeholder media, login `dev/dev`).

### 13.2 Integration (desktop Kodi)

- Kodi 21.3 and 22 (Linux or Windows) pointed at `dev/up.sh`'s server. The add-on is symlinked into `~/.kodi/addons/`, and `ReloadSkin()` speeds up iteration.
- Scripted smoke test through Kodi JSON-RPC (`Addons.ExecuteAddon`, `Input.Down`/`Select`, `GUI.GetProperties`) plus screenshots (`TakeScreenshot`) compared with reference PNGs (tolerance-based) for the hero, a chapter, the map, the detail dialog and the finale.

### 13.3 Device test checklist (SHIELD TV Pro)

1. Install from zip on a clean Kodi 21.3. Sign in with Quick Connect from a phone.
2. Cold launch to an interactive map in under 3 s with cache, and under 6 s without (target).
3. Scroll the 62-stop release route top to bottom: ≥ 50 fps (Kodi debug overlay `ToggleDebug`), no texture pop-in visible at normal speed.
4. Left/Right chapter jumps. Back behaviour. Focus is visible from 3 m.
5. Locked posters and unmet faces are greyscale (D5 method noted). Met faces are colour with a red ring.
6. Play a movie (Direct). Stop at 30%: tile shows in progress, server shows a resume point, and the web UI agrees. Finish it: the tile is watched, the road lights up, characters gain colour, next-up moves.
7. Play a TV node: correct season scope, episode bar updates.
8. "Play this route" from next-up; the queue continues across movie → episodes.
9. Save as playlist; the playlist plays in order in another Jellyfin client.
10. Countdown matches upstream web to the second, in the SHIELD's time zone. Simulate release (clock or test flag): "OUT NOW", finale state.
11. 4K HDR10 and Dolby Vision title direct-plays (no server transcode in the Jellyfin dashboard).
12. Network loss during playback, then the stopped report is retried. Server restart. Token revoked → sign-in.
13. Kodi 22 RC/final: repeat 1–6.
14. Overscan or safe area on the user's TV. Reduce-motion setting.

---

## 14. SHIELD development loop and deployment

### 14.1 One-time setup

1. SHIELD: *Settings → Device Preferences → About*. Click **Build** 7 times. In *Developer options*, turn on **Network debugging**. Note the IP address.
2. Kodi: *Settings → System → Add-ons → Unknown sources* = on. *Settings → Services → Control → Allow remote control via HTTP* = on, with a username and password, for JSON-RPC test scripts. *Settings → System → Logging → Enable debug logging* while developing.
3. Dev machine: `adb connect <shield-ip>:5555`.

### 14.2 Iteration

| Step | Command |
|------|---------|
| Fast push (skin and Python only) | `adb push kodi/script.doomsday /sdcard/Android/data/org.xbmc.kodi/files/.kodi/addons/` (verify that Android 11's scoped storage allows it with adb; otherwise use the zip route) |
| Reload | JSON-RPC `{"method":"Addons.ExecuteAddon","params":{"addonid":"script.doomsday"}}`, or the `ReloadSkin()` builtin |
| Logs | `adb shell tail -f /sdcard/Android/data/org.xbmc.kodi/files/.kodi/temp/kodi.log`, or `adb logcat -s Kodi` |
| Screenshot | `adb exec-out screencap -p > shot.png` |

### 14.3 Installing builds

- **Zip install:** `adb push script.doomsday-x.y.z.zip /sdcard/Download/`, then in Kodi *Add-ons → Install from zip file → Download*.
- **Private repo caveat:** a Kodi repository add-on can't pull from a **private** GitHub repo, because raw URLs need auth. Options:
  - (a) zip install as above
  - (b) a **LAN Kodi repository** (`kodi/tools/serve_repo.py` serves `addons.xml`, its md5 and zips over HTTP on the dev machine), which gives auto-updates on the SHIELD
  - (c) a separate public "binary-only" repo, which is not recommended while personal (GPL source obligations apply when distributing)

### 14.4 Server prerequisites

- Jellyfin **12.4+** with the **Doomsday** plugin (upstream manifest, or this repo's build if S-A/S-B/S-C are adopted).
- **Quick Connect** enabled (*Dashboard → General*).
- Libraries with TMDB ids (the default metadata providers), which upstream also requires.
- For direct play, the SHIELD must reach the server URL. Prefer a LAN address. Use HTTPS if exposed.

---

## 15. Phased delivery and acceptance criteria

Each phase ends with a tagged build installed on the SHIELD and a short checklist run (§13.3 subset). Parity IDs refer to §3.

### 15.1 Fast-track slice (optional, before Dec 18)

If having *something* on the SHIELD before release matters more than fidelity, do this vertical slice first, then continue at Phase 2:

- Phase 0 spikes **S1** (auth and streaming) and **S2-lite** (one static list layout).
- Sign-in (Quick Connect), route tabs, **hero with Up next and Resume**, **ticker countdown**, and a simple vertical list of stops (poster, title, status, no road) with Direct play and progress reporting.

That covers the rewatch use case: what's next, play it, progress syncs, countdown visible. The road, chapters and finale follow.

### 15.2 Phases

| Phase | Scope | Exit criteria |
|-------|-------|---------------|
| **0. Spikes and scaffolding** | Repo scaffolding (`kodi/` tree, CI skeleton, addon.xml, pytest); SHIELD dev loop (§14). Spikes, each a throwaway add-on with a written result in `docs/kodi/spikes/`: **S1** Jellyfin 12.4 auth header, static stream via header pipe, PlaybackInfo, progress endpoints, `UserPlayedItems`; **S2** container with L lane variants and conditional item layouts: FPS on the SHIELD at L = 16/24; **S3** `import PIL` on the SHIELD (Kodi 21 and 22); **S4** confirm add-on fonts aren't loadable; **S5** multiple item layouts with different heights in one list on 21 and 22; **S6** `script` + `pluginsource` in one add-on, plus JellyCon and Jellyfin-for-Kodi play URL formats; **S7** missing-logo fallback; **S8** reporter lifetime (resolve vs service) | All spikes have a pass/fail result and a chosen path; D4 and D5 resolved; the plan is updated |
| **1. Core and API** | `core/*` ported with tests; `JellyfinClient`, `DoomsdayApi`, models; Quick Connect, password and discovery; settings; cache; error mapping; debug list window (skin-font only) showing route data | F1, F2, F3, F14, F17 work in a plain list on the SHIELD; unit coverage of core ≥ 90% |
| **2. Asset pipeline and tokens** | `render_text`, `render_textures`, digit sprites, tokens include, `gen_skin` framework, packaging; CI `--check` | Zip contains all T1 assets for the 3 routes; addon-checker passes; zip under 25 MB |
| **3. Home top: hero, saga, ticker and controls** | Hero with backdrop/logo/title fallback, tag, meta, episode bar, buttons; saga bar; characters met; ticker plus live countdown; route tabs; Save playlist; Missing dialog; hero/map transition | F4–F9, F21 match the upstream screenshots side by side (reviewed by the owner) |
| **4. The map** | Road baking; lane-generated stop layouts; statuses, frames, seal, ribbon, episode bars, labels; chapter headers with faces; cast dialog; finale; chapter jump; animations; greyscale (D5 method) | F10, F11, F13, F18 match; scroll ≥ 50 fps on the SHIELD; release, chronological and essentials all render correctly |
| **5. Detail and playback** | Detail dialog; Direct playback; resume; ProgressReporter (+ service); TV node episodes; Play route / from here; refresh after playback; context menu; mark watched | F12, F22; checklist items 6–9 and 11–12 pass |
| **6. Polish and hardening** | Reduce motion; strings.po; icon and fanart; safe-area pass; performance tuning; error copy; pack-drift fallback; Kodi 22 pass; README for SHIELD install | Full §13.3 checklist passes on 21.3 and 22 |
| **7. Optional extensions** | Server additions S-A…S-D (with tests, offered upstream); widgets; JellyCon and Jellyfin-for-Kodi adapters; standalone data source (option B); post-release finale playback | Each item behind a setting; no regressions |
| **8. Maintenance** | Upstream merge procedure; release tagging; LAN repo | Documented in `kodi/README.md` |

---

## 16. Risks and mitigations

| # | Risk | Likelihood / impact | Mitigation |
|---|------|---------------------|------------|
| R1 | Jellyfin 12 auth changes break stream URLs handed to Kodi's player | Medium / High | Spike S1 first; header pipe; `ApiKey` query fallback; JellyCon adapter as an escape hatch |
| R2 | Lane-variant XML is too heavy for smooth scrolling on the SHIELD | Medium / High | Spike S2; fewer lanes; Python "camera" layout alternative; reduce per-variant control count by sharing non-positional controls |
| R3 | No true greyscale on device (no Pillow) | Medium / Medium | Server endpoints S-B in this repo (offered upstream); dim fallback documented |
| R4 | Fonts can't be loaded, so dynamic display text looks off | High (expected) / Medium | Pre-render everything static; digit sprites; skin-font fallback only for truly dynamic or new text |
| R5 | Pack drift between server and add-on build | Medium / Low | Manifest hash check; graceful fallback; CI regenerates on `packs/` change |
| R6 | Jellyfin for Kodi / JellyCon incompatible with Jellyfin 12 | Medium / Low | Direct playback is the default; adapters are opt-in |
| R7 | Kodi 22 changes skin or Python behaviour | Medium / Medium | Test every phase on the 22 RC/final; avoid deprecated APIs (`ListItem.setInfo` → `InfoTagVideo`) |
| R8 | Progress lost if the add-on process exits during playback | Medium / High | Service-owned reporter (S8); offline retry queue |
| R9 | Countdown wrong due to time zone or clock | Low / Medium | Local-midnight rule identical to upstream; test across DST; uses the device clock (NTP on the SHIELD) |
| R10 | Private repo means no Kodi-repo auto-update | Certain / Low | LAN repo (§14.3) |
| R11 | Upstream evolves (new routes, packs, API changes) | Medium / Medium | Track `upstream`; API contract tests against recorded fixtures; `ApiLevel` check (S-A) |
| R12 | The date: Dec 18 arrives before the full port | High / Low–Medium | Fast-track slice (§15.1); the finale and ticker handle the "released" state |
| R13 | Asset count and zip size grow (road strips × routes) | Medium / Low | Dedupe by hash; 8-bit PNG; strips cropped to the map column; size budget in CI |
| R14 | Reading another add-on's token file (`data.json`) breaks | Medium / Low | Convenience only; silent fallback to Quick Connect |

---

## 17. Open questions for the owner

1. **Kodi version on the SHIELD:** 21.3 Omega from Google Play, or the 22 Piers RC? (The plan supports both; 21.3 is the floor.)
2. **Current Jellyfin client in Kodi:** Jellyfin for Kodi (native or add-on mode), JellyCon, or none? This decides whether the adapters matter.
3. **Server:** is it on Jellyfin 12.4+ with Doomsday installed? Are you willing to run this repo's build of the server plugin (for server-side greyscale and the extra endpoints) instead of the upstream catalog version?
4. **Skin:** Estuary (default) or another (Arctic Fuse, AZ2…)? This affects body fonts and home widgets.
5. **Fast-track:** do you want the §15.1 slice on the SHIELD before Dec 18, or go straight for the full-fidelity phases?
6. **Distribution:** personal only, or might this be shared (with tjklint, or publicly)? This affects the license tasks, a public binary repo, and offering S-A…S-D upstream.
7. **Multiple viewers:** the author and their partner each tracked their own rewatch. Do you need fast **user switching** on the SHIELD (Kodi profiles vs. an in-add-on "Switch user")?

---

## 18. Licensing, attribution and content rules

- Upstream is **GPL-3.0-only**, so the add-on is GPL-3.0-only as a derivative. It ships `LICENSE.txt`, and `addon.xml` declares `<license>GPL-3.0-only</license>`. The source stays available if a build is ever distributed (a private repo for personal use is fine).
- **Attribution:** `addon.xml` description and `kodi/README.md` credit *Doomsday by tjklint* with the upstream link.
- **Fonts:** SIL OFL 1.1 (Big Shoulders Display, Inter). Include the OFL text in `kodi/LICENSES/`. Fonts are used only at build time; the rendered images are permitted.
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
| `GET /Doomsday/api/art/poster/{movie|tv}/{tmdb}` | anonymous | JPEG (pack titles only; 404 otherwise) |
| `GET /Doomsday/api/art/person/{actorSlug}` | anonymous | JPEG |
| `GET /Doomsday/api/art/tmdb/{file}` | anonymous | JPEG/PNG (pack-curated files only) |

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
- **Countdown:** target = local midnight at the start of `ReleaseDate`. Parts = days, hours % 24, minutes % 60, seconds % 60. "Out now" at 0. `daysUntil` floors whole days (11 days 22 hours shows as 11).
- **Playlist:** private, named `"{Pack.Name} · {Route.Name}"`, rebuilt in full each sync, owned items only, TV nodes expand to the episodes of the listed seasons in (season, episode) order.

### Appendix C — Route and chapter facts (pack v1, plugin 1.0.1)

| Route | Nodes | Chapters | Max debuts in one chapter |
|-------|-------|----------|---------------------------|
| release | 62 | 6 (Phase One–Six) | 32 (Phase Four) |
| chronological | 62 | 20 (phases recur; some chapters have 1 title and 0 debuts) | 18 |
| essentials ("Road to Doomsday") | 20 | 6 | 12 |

The longest title is "Doctor Strange in the Multiverse of Madness" (43 chars), which drives label wrapping and hero title sizes.

---

## Revision log

| Date | Author | Change |
|------|--------|--------|
| 2026-12-07 | Claude | Initial plan from a full review of upstream @ `27f6331` and the author's Reddit post |
