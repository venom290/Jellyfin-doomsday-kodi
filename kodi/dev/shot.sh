#!/bin/bash
# kodi/dev/shot.sh OUT.png [scale%]   screenshot of the instance's display
. "$(dirname "$0")/env.sh"
DISPLAY=$KODI_DISPLAY import -window root "$1"
[ -n "$2" ] && convert "$1" -resize "$2%" "$1"
true
