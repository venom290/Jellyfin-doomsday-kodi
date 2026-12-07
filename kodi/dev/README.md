# Desktop Kodi test harness

Runs Kodi (Linux desktop build) under Xvfb so the add-on can be driven and
screenshotted without a TV. Several instances can run at once: set `KODI_INST`
(0-9) to get a separate display, JSON-RPC port (8080 + N) and profile.

```bash
python3 kodi/tools/fake_server.py --port 8096 &      # stand-in Jellyfin + Doomsday plugin
KODI_INST=1 kodi/dev/jf4k_profile.sh                 # pretend Jellyfin for Kodi is signed in
KODI_INST=1 kodi/dev/start.sh                        # Kodi with Doomsday linked from the tree
KODI_INST=1 kodi/dev/builtin.sh 'RunScript(script.doomsday)'   # open the map (RunAddon does too; the widget menu is plugin://script.doomsday/widgets/)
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
