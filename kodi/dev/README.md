# Desktop Kodi test harness

Runs Kodi (Linux desktop build) under Xvfb so the add-on can be driven and
screenshotted without a TV. Several instances can run at once: set `KODI_INST`
(0-9) to get a separate display, JSON-RPC port (8080 + N) and profile.

```bash
python3 kodi/tools/fake_server.py --port 8096 &      # stand-in Jellyfin + Doomsday plugin
KODI_INST=1 kodi/dev/jf4k_profile.sh                 # pretend Jellyfin for Kodi is signed in
KODI_INST=1 kodi/dev/start.sh                        # Kodi with Doomsday linked from the tree
KODI_INST=1 kodi/dev/builtin.sh 'RunScript(script.doomsday)'   # open the map (the widget lists: plugin://plugin.video.doomsday/)
KODI_INST=1 kodi/dev/rpc.sh Input.Down               # drive it (Input.Up/Left/Right/Select/Back)
KODI_INST=1 kodi/dev/focus.sh                        # what has focus
KODI_INST=1 kodi/dev/shot.sh /tmp/shot.png 50        # screenshot at 50%
KODI_INST=1 kodi/dev/builtin.sh 'ActivateWindow(filemanager)'   # any Kodi builtin
```

Notes learned the hard way:
- Stop a stray Kodi before starting another on the same instance, or the old one
  keeps answering JSON-RPC. `start.sh` does this.
- Kodi rewrites guisettings.xml and sources.xml when it exits: edit them with Kodi stopped.
- Audio is forced to ALSA (no device): the PipeWire sink can crash Kodi under Xvfb.
- Python changes need the add-on re-run, not a Kodi restart. Skin XML is re-read
  each time a window opens.

## Kodi 21 and third-party skins

`start21.sh` runs Ubuntu 26.04's Kodi 21.3 (the SHIELD's version) in a chroot
with the same conventions, for skins that need Kodi 21. Build the chroot once
with `kodi/dev/start21.sh --build`. A skin and its dependencies go in the
instance's `addons` folder; Kodi's add-on mirror may be unreachable, so fetch
them from GitHub (`xbmc/repo-scripts`, branch `matrix`, has the
`script.module.*` libraries).

```bash
KODI_INST=7 KODI_HOME_ROOT=/opt/k21/root kodi/dev/jf4k_profile.sh
KODI_INST=7 kodi/dev/start21.sh
KODI_INST=7 kodi/dev/rpc.sh Settings.SetSettingValue '{"setting":"lookandfeel.skin","value":"skin.altus"}'
```

- Add-ons copied in by hand start disabled: enable them with `Addons.SetAddonEnabled`.
  Kodi then asks to enable them and to keep a new skin. Answer within 10 s, or it reverts.
- To test updates the way a device gets them, install the published build and
  `repository.doomsday` by hand, start `NO_LINK=1`, and set the add-on's `origin` to
  `repository.doomsday` in `Database/Addons33.db` (Kodi stopped). Kodi only
  auto-updates add-ons from the repository they came from. Then serve a new
  build with `serve_repo.py --port 8099` (built with `--base-url http://127.0.0.1:8099/`)
  and run `builtin.sh UpdateAddonRepos`.

## Skin preview

`kodi/tools/gen_skin.py` writes the home windows (one per route) and the detail
dialog from `media/manifest.json` and `resources/layout/*.json`; run
`build_assets.py` first. `script.ddpreview` opens those windows filled with
sample properties, with no runtime, sign-in or playback involved, so you can
check the skin on its own:

```bash
python3 kodi/tools/build_assets.py && python3 kodi/tools/gen_skin.py   # prints control counts
python3 kodi/tools/fake_server.py --port 8102 &                        # images for the samples
python3 kodi/dev/script.ddpreview/make_sample.py                       # samples/<route>.json (--watched N, --route R)
KODI_INST=2 kodi/dev/start.sh
KODI_INST=2 kodi/dev/preview.sh home release                           # or chronological / essentials
KODI_INST=2 kodi/dev/preview.sh detail release 9                       # detail dialog for stop 9
KODI_INST=2 kodi/dev/preview.sh xml script-doomsday-home-release.xml /path/to/sample.json
KODI_INST=2 python3 kodi/dev/script.ddpreview/navtest.py release       # hero -> finale -> hero, checks every row
```

- `preview.sh` links the add-on into the instance's profile the first time.
- While a home window is open, the preview re-reads its sample file whenever it
  changes and applies only the properties that differ. Edit the JSON (for
  example `hero.tag` or `s12.status`) to try states live.
- Selecting a stop opens its detail dialog. `kodi.log` records the open time.
- `navtest.py` presses Down through every row and back Up, comparing the focused
  control with the row plan in `gen_skin.Home.plan_rows`.
- Kodi caches textures between window opens. After rebuilding `media/`, restart
  Kodi (`start.sh`). XML changes only need the window to be reopened.

## Example screenshots

The README's screenshots (`docs/kodi/screenshots/`) come from Kodi 21 with the
Altus skin, against the stand-in server with temporary artwork. The artwork is
fetched into `~/.cache/doomsday-demo-art`, outside the add-ons, and is never
committed or shipped; only the pictures are.

```bash
python3 kodi/dev/demo_art.py                       # Wikipedia, TVmaze and TMDB images, no API key
python3 kodi/tools/fake_server.py --port 8096 --watched 25 --demo-art ~/.cache/doomsday-demo-art &
KODI_INST=7 kodi/dev/start21.sh                    # Altus; open the map with builtin.sh as above
KODI_INST=7 kodi/dev/shot.sh /tmp/raw.png          # 1920x1080; the README uses 1280x720 JPEGs
python3 kodi/dev/demo_art.py --credits docs/kodi/screenshots/CREDITS.md
```

- `--watched 25` makes *Loki (Season 1)* the title in progress, so the hero
  gets a sharp TVmaze backdrop (film backdrops are crops of small posters).
- Kodi keeps images in its texture cache. After changing the artwork, stop
  Kodi, then delete `userdata/Thumbnails/*` and `Database/Textures13.db`.
- GIFs: record the display while sending keys with `rpc.sh`, then make a
  palette and scale to 960 px wide at 12 fps:

  ```bash
  ffmpeg -f x11grab -video_size 1920x1080 -framerate 24 -draw_mouse 0 -i :106 -t 20 \
    -c:v libx264 -preset ultrafast -crf 10 -pix_fmt yuv444p tour.mkv
  ffmpeg -i tour.mkv -vf "fps=12,scale=960:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=192:stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle" tour.gif
  ```
