<div align="center">

# DOOMSDAY for Kodi

**The whole MCU as a road map on your TV, counting down to *Avengers: Doomsday*.**

A Kodi add-on version of [Doomsday](https://github.com/tjklint/jellyfin-doomsday) by [tjklint](https://github.com/tjklint).

![Kodi 21](https://img.shields.io/badge/Kodi-21%20Omega-17b2e7?style=for-the-badge&logo=kodi&logoColor=white)
![Jellyfin 12.4+](https://img.shields.io/badge/Jellyfin-12.4%2B-00a4dc?style=for-the-badge&logo=jellyfin&logoColor=white)
![Status: early development](https://img.shields.io/badge/status-early%20development-e23636?style=for-the-badge)

</div>

## What it is

Doomsday is a Jellyfin plugin. It draws the Marvel Cinematic Universe as a road of posters, phase by phase. Your progress, the characters you've met and a countdown to Dec 18, 2026 appear along the way, with Doctor Doom waiting at the end. The plugin shows this as a web page.

This project brings that experience to Kodi as a full-screen add-on (`script.doomsday`), designed for a TV remote. It is built and tested for an NVIDIA SHIELD running Kodi 21.

- **Same map, same data.** The add-on reads everything from the Doomsday plugin on your Jellyfin server: routes, progress, character debuts, artwork and playlists. Your progress is the same in Kodi, the web page and every other Jellyfin app.
- **Plays from your Kodi library.** If [Jellyfin for Kodi](https://github.com/jellyfin/jellyfin-kodi) syncs your library, Doomsday plays titles from there. Resume points and watched status work as usual.
- **No extra sign-in.** Doomsday reuses Jellyfin for Kodi's sign-in. Without it, you can sign in with Quick Connect or your password.
- **Updates itself.** Test builds come from a Kodi repository served by this repo's GitHub Pages site. Kodi installs new builds as they are published.

<img src="docs/kodi/screenshots/tour.gif" alt="Doomsday in Kodi: the hero and countdown, then down the road from Loki and chapter by chapter through Phase Four and Phase Five" width="720">

<sub>Doomsday in Kodi 21 with the Altus skin. The artwork is temporary, for these pictures only (see [Screenshots](#screenshots)). Here is [the original web version](docs/media/demo.gif) it recreates.</sub>

## Screenshots

Doomsday in Kodi 21 with the Altus skin, at 1080p, signed in to a test library: 25 of 62 titles watched, *Loki* in progress.

| | |
|---|---|
| [![The hero: Loki (Season 1) to continue, progress, characters met and the countdown](docs/kodi/screenshots/01-map.jpg)](docs/kodi/screenshots/01-map.jpg)<br><sub>The map opens on what to watch next, with the countdown to the finale.</sub> | [![The route tabs and the Play route, Save as playlist and More buttons](docs/kodi/screenshots/02-routes.jpg)](docs/kodi/screenshots/02-routes.jpg)<br><sub>Routes: release order, chronological, or the short road to Doomsday.</sub> |
| [![Phase Four: the characters it introduces, met ones ringed in red](docs/kodi/screenshots/03-chapter.jpg)](docs/kodi/screenshots/03-chapter.jpg)<br><sub>Each chapter introduces its characters. The ones you've met are ringed in red.</sub> | [![The road: watched titles ticked, Loki marked Continue](docs/kodi/screenshots/04-road.jpg)](docs/kodi/screenshots/04-road.jpg)<br><sub>The road: watched, in progress, ready.</sub> |
| [![Spider-Man: No Way Home locked as not in your library](docs/kodi/screenshots/05-not-in-library.jpg)](docs/kodi/screenshots/05-not-in-library.jpg)<br><sub>Titles missing from your library are locked.</sub> | [![Loki's details: episodes watched, Resume, Episodes, Play route from here](docs/kodi/screenshots/06-details-series.jpg)](docs/kodi/screenshots/06-details-series.jpg)<br><sub>Details for a series: resume, pick an episode, or play the route from here.</sub> |
| [![Black Widow's details: Watch, Play route from here, the characters it introduces](docs/kodi/screenshots/07-details-film.jpg)](docs/kodi/screenshots/07-details-film.jpg)<br><sub>Details for a film.</sub> | [![The title menu: Resume, Play from the beginning, Choose episode, Mark watched](docs/kodi/screenshots/08-title-menu.jpg)](docs/kodi/screenshots/08-title-menu.jpg)<br><sub>The remote's menu key on any title.</sub> |
| [![Doomsday Lists in Kodi's Videos window: Next on the route, Hawkeye focused](docs/kodi/screenshots/09-doomsday-lists.jpg)](docs/kodi/screenshots/09-doomsday-lists.jpg)<br><sub>Doomsday Lists, for home-screen widgets.</sub> | [![Switching between the three routes](docs/kodi/screenshots/routes.gif)](docs/kodi/screenshots/routes.gif)<br><sub>Each route keeps its own progress.</sub> |

The add-on ships no artwork: on your TV, posters, backdrops and faces come from your own Jellyfin server. For these pictures a stand-in server (`kodi/tools/fake_server.py --demo-art`) served temporary artwork from Wikipedia, TVmaze and TMDB, fetched by `kodi/dev/demo_art.py` into a folder outside the add-ons. It belongs to Marvel Studios and Disney and isn't in any build. Sources are listed in [docs/kodi/screenshots/CREDITS.md](docs/kodi/screenshots/CREDITS.md).

## Status

This is early development. Builds are published often for testing on the SHIELD.

| Part | State |
|---|---|
| Install and auto-update from the Kodi repository | Working |
| Map screen: hero, countdown, saga bar, routes, chapters with character debuts, road, finale | Ready to test on the SHIELD |
| Details, playback through the Kodi library (with resume), episode picker, saving a route as a playlist | Ready to test on the SHIELD |
| Jellyfin for Kodi sign-in reuse; Doomsday's own Quick Connect or password sign-in | Ready to test on the SHIELD |
| Connection check (Jellyfin for Kodi, server, plugin, library mapping) | Working |
| Play route (from up next or any title), action menu per title, mark watched/unwatched, open in the Kodi library, remote shortcuts | Ready to test on the SHIELD |
| Home-screen widgets (Up next, Continue watching, Next on the route, Not in your library), start-up countdown | Ready to test on the SHIELD |
| With Doomsday 2.x on the server: backdrops for titles not in your library, *Mark watched (seen elsewhere)*, *Request in Seerr*, *Save as collection*, finales that premiere on streaming | Ready to test on the SHIELD |
| Upstream's other franchises (Doomsday 2.x has 20 packs) | Not yet: Kodi shows the MCU only |
| Server extras: greyscale art for locked titles, finale playable once owned | Planned |

The full design is in [docs/kodi/PORTING_PLAN.md](docs/kodi/PORTING_PLAN.md).

## Install

You need:
- **Jellyfin 12.4+** with the **Doomsday** plugin. This repository publishes its own build of it. In *Dashboard → Plugins → Repositories*, add `https://venom290.github.io/Jellyfin-doomsday-kodi/jellyfin/manifest.json`, then install **Doomsday** from the catalog and restart. Upstream's plugin also works; see [kodi/INSTALL.md](kodi/INSTALL.md#the-jellyfin-plugin) for how the two relate.
- **Kodi 21** (Omega). **Jellyfin for Kodi** is recommended.

Then, in Kodi:
1. Go to *Settings → System → Add-ons* and turn on **Unknown sources**.
2. Go to *Settings → File manager → Add source* and enter `https://venom290.github.io/Jellyfin-doomsday-kodi/`.
3. Go to *Settings → Add-ons → Install from zip file*, open that source and choose `repository.doomsday-1.0.0.zip`.
4. Go to *Install from repository → Doomsday repository → Program add-ons → Doomsday → Install*.

New builds then install automatically. Doomsday also checks for one each time it opens. [kodi/INSTALL.md](kodi/INSTALL.md) has the full guide: rolling back a build, troubleshooting and where Kodi's log lives.

## Develop

Everything for Kodi is in [`kodi/`](kodi/):

| Path | What |
|---|---|
| `kodi/script.doomsday/` | The add-on (Python 3.8+, no dependencies) |
| `kodi/plugin.video.doomsday/` | Doomsday Lists: the widget lists, run from the add-on's code (installed with it) |
| `kodi/tools/build_assets.py`, `gen_skin.py` | Pre-render display text, digits, textures and road strips, then generate one window per route. Kodi add-ons can't ship fonts, so display text is drawn into images. |
| `kodi/tools/build_repo.py`, `publish_repo.py`, `serve_repo.py` | Build the Kodi repository, publish it to the `gh-pages` branch, or serve it on your LAN |
| `kodi/tools/publish_plugin.py` | Build the Jellyfin plugin and publish it as a Jellyfin plugin repository under `jellyfin/` on `gh-pages` |
| `kodi/tools/fake_server.py` | A stand-in Jellyfin server with the Doomsday API, for testing without a real server |
| `kodi/dev/` | A desktop Kodi test harness. It runs headless Kodi instances, drives them over JSON-RPC and takes screenshots. |
| `kodi/tests/` | pytest suite |
| `kodi/CONTRACT.md` | How the generated skin and the Python code fit together |

Building the assets needs Python 3 with Pillow:

```bash
python3 kodi/tools/build_assets.py && python3 kodi/tools/gen_skin.py
python3 -m pytest kodi/tests -q
python3 kodi/tools/publish_repo.py --branch gh-pages --base-url https://venom290.github.io/Jellyfin-doomsday-kodi/
```

The rest of this repository is the Jellyfin plugin (`src/`, `web/`, `packs/`, `tests/`), kept in step with upstream. Its build and development notes are in the [upstream README](https://github.com/tjklint/jellyfin-doomsday#develop). `kodi/tools/publish_plugin.py` builds it and publishes it to the plugin repository on `gh-pages`.

## Credits and license

- [Doomsday](https://github.com/tjklint/jellyfin-doomsday) is by [tjklint](https://github.com/tjklint): the design, the curated packs and debuts, and the server plugin this add-on depends on. If it made your rewatch better, you can [sponsor them on GitHub](https://github.com/sponsors/tjklint).
- Display type is [Big Shoulders Display](https://fonts.google.com/specimen/Big+Shoulders+Display), under the SIL Open Font License (see `kodi/fonts/OFL.txt`).
- No Marvel artwork ships with the add-on. Posters, logos and photos come from your own Jellyfin server. The screenshots above use temporary artwork, credited in [docs/kodi/screenshots/CREDITS.md](docs/kodi/screenshots/CREDITS.md).

[GPL-3.0](LICENSE), like the original.
