#!/bin/bash
# Start (or restart) desktop Kodi under Xvfb with an isolated profile, JSON-RPC on
# 127.0.0.1:$KODI_PORT, the ddhelper add-on (runs builtins), and Doomsday linked in.
#   KODI_INST=1 kodi/dev/start.sh [--fresh]
set -e
DEV=$(cd "$(dirname "$0")" && pwd)
. "$DEV/env.sh"
export HOME=$KODI_HOME
pkill -9 -f "kodi.bin.*inst$KODI_INST" 2>/dev/null || true
pkill -9 -f "Xvfb $KODI_DISPLAY " 2>/dev/null || true
sleep 1
rm -f /tmp/.X$((99 + KODI_INST))-lock
[ "$1" = "--fresh" ] && rm -rf "$KODI_HOME"
mkdir -p "$KODI_USERDATA" "$HOME/.kodi/addons"
if [ ! -f "$KODI_USERDATA/guisettings.xml" ]; then
cat > "$KODI_USERDATA/guisettings.xml" <<XML
<settings version="2">
  <setting id="services.webserver">true</setting>
  <setting id="services.webserverport">$KODI_PORT</setting>
  <setting id="services.webserverauthentication">false</setting>
  <setting id="addons.unknownsources">true</setting>
</settings>
XML
fi
echo '<advancedsettings version="1.0"><loglevel>1</loglevel></advancedsettings>' > "$KODI_USERDATA/advancedsettings.xml"
ln -sfn "$DEV/script.ddhelper" "$HOME/.kodi/addons/script.ddhelper"
# Doomsday from the working tree (symlink) unless an installed copy is wanted.
[ -n "$NO_LINK" ] || ln -sfn "$(cd "$DEV/.." && pwd)/script.doomsday" "$HOME/.kodi/addons/script.doomsday"
Xvfb $KODI_DISPLAY -screen 0 1920x1080x24 >/dev/null 2>&1 &
sleep 1
# The instance tag in argv lets pkill find this instance.
DISPLAY=$KODI_DISPLAY LIBGL_ALWAYS_SOFTWARE=1 KODI_AE_SINK=ALSA \
  nohup -- bash -c 'exec -a "kodi.bin inst'$KODI_INST'" /usr/lib/x86_64-linux-gnu/kodi/kodi.bin --standalone --windowing=x11' \
  > "$KODI_HOME/kodi.out" 2>&1 &
for i in $(seq 1 40); do
  sleep 1
  if curl -s -m 2 --noproxy '*' -H 'Content-Type: application/json' \
      -d '{"jsonrpc":"2.0","id":1,"method":"JSONRPC.Ping"}' "http://127.0.0.1:$KODI_PORT/jsonrpc" | grep -q pong; then
    break
  fi
done
"$DEV/rpc.sh" Addons.SetAddonEnabled '{"addonid":"script.ddhelper","enabled":true}' >/dev/null
"$DEV/rpc.sh" Addons.SetAddonEnabled '{"addonid":"script.doomsday","enabled":true}' >/dev/null
# Dismiss first-run dialogs.
"$DEV/rpc.sh" Input.Back >/dev/null; sleep 0.5; "$DEV/rpc.sh" Input.Back >/dev/null
echo "Kodi instance $KODI_INST: display $KODI_DISPLAY, JSON-RPC http://127.0.0.1:$KODI_PORT/jsonrpc, log $KODI_HOME/.kodi/temp/kodi.log"
