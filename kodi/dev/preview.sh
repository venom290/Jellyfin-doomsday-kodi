#!/bin/bash
# Open a Doomsday window in the test Kodi with sample properties (no runtime, no sign-in).
#   KODI_INST=2 kodi/dev/preview.sh [home] [release|chronological|essentials] [sample.json]
#   KODI_INST=2 kodi/dev/preview.sh detail release 9     # detail dialog for stop 9
# Links kodi/dev/script.ddpreview into the instance profile on first use. Regenerate
# the samples with kodi/dev/script.ddpreview/make_sample.py.
DEV=$(cd "$(dirname "$0")" && pwd)
. "$DEV/env.sh"
dest="$KODI_HOME/.kodi/addons/script.ddpreview"
if [ ! -e "$dest" ]; then
  ln -sfn "$DEV/script.ddpreview" "$dest"
  "$DEV/builtin.sh" 'UpdateLocalAddons' >/dev/null
  sleep 2
fi
"$DEV/rpc.sh" Addons.SetAddonEnabled '{"addonid":"script.ddpreview","enabled":true}' >/dev/null
args=$(python3 -c 'import json,sys; print(json.dumps(sys.argv[1:] or ["home", "release"]))' "$@")
"$DEV/rpc.sh" Addons.ExecuteAddon "{\"addonid\":\"script.ddpreview\",\"params\":$args}"
