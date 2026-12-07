#!/bin/bash
# kodi/dev/focus.sh   print the focused window and control
"$(dirname "$0")/rpc.sh" GUI.GetProperties '{"properties":["currentwindow","currentcontrol"]}'
