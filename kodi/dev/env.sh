# Desktop Kodi test harness settings. Source this; pick an instance with KODI_INST=0..9
# so several test Kodis can run side by side (own display, port and profile).
KODI_INST=${KODI_INST:-0}
KODI_DISPLAY=:$((99 + KODI_INST))
KODI_PORT=$((8080 + KODI_INST))
KODI_HOME=${KODI_HOME_ROOT:-/tmp/doomsday-kodi}/inst$KODI_INST
KODI_USERDATA=$KODI_HOME/.kodi/userdata
