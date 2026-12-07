#!/bin/bash
# kodi/dev/builtin.sh 'Builtin(args)' ...   run Kodi builtins via the ddhelper add-on
args=$(python3 -c 'import json,sys; print(json.dumps(sys.argv[1:]))' "$@")
"$(dirname "$0")/rpc.sh" Addons.ExecuteAddon "{\"addonid\":\"script.ddhelper\",\"params\":$args}"
