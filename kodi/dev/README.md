# Desktop Kodi test harness

Runs Kodi (Linux desktop build) under Xvfb so the add-on can be driven and
screenshotted without a TV. Several instances can run at once: set `KODI_INST`
(0-9) to get a separate display, JSON-RPC port (8080 + N) and profile.

```bash
python3 kodi/tools/fake_server.py --port 8096 &      # stand-in Jellyfin + Doomsday plugin
KODI_INST=1 kodi/dev/jf4k_profile.sh                 # pretend Jellyfin for Kodi is signed in
KODI_INST=1 kodi/dev/start.sh                        # Kodi with Doomsday linked from the tree
KODI_INST=1 kodi/dev/rpc.sh Addons.ExecuteAddon '{"addonid":"script.doomsday"}'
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
