#!/bin/bash
# Kodi 21 (Omega) for the harness: Ubuntu 26.04's Kodi 21.3 in a chroot, for
# skins that need Kodi 21 (xbmc.gui 5.17). Same conventions as start.sh: pick
# an instance with KODI_INST; display, JSON-RPC port and helper add-on are the
# same, so rpc.sh, builtin.sh, focus.sh and shot.sh work unchanged.
#
#   kodi/dev/start21.sh --build            # once (root): debootstrap + apt install kodi (~1 GB)
#   KODI_INST=7 kodi/dev/start21.sh        # start (or restart); profile /root/inst$KODI_INST in the chroot
#   KODI_INST=7 KODI_HOME_ROOT=/opt/k21/root kodi/dev/jf4k_profile.sh   # fake Jellyfin for Kodi sign-in
#
# The chroot sees this repository at /repo, so Doomsday is linked from the tree
# unless NO_LINK is set. Extra add-ons (a skin and its dependencies) go in
#   $K21_ROOT/root/inst$KODI_INST/.kodi/addons (then enable them, e.g. with Addons.SetAddonEnabled)
# The archive is fetched over plain HTTP without the proxy; if apt fails with
# 405, unset http_proxy for it.
set -e
DEV=$(cd "$(dirname "$0")" && pwd)
ROOT=${K21_ROOT:-/opt/k21}
KODI_HOME_ROOT=${KODI_HOME_ROOT:-$ROOT/root}   # so jf4k_profile.sh can write there too
. "$DEV/env.sh"
REPO=$(cd "$DEV/../.." && pwd)

mounts() {
  for m in proc sys dev dev/pts; do mountpoint -q "$ROOT/$m" || mount --bind "/$m" "$ROOT/$m"; done
  mkdir -p "$ROOT/repo" "$ROOT/tmp/.X11-unix" /tmp/.X11-unix
  mountpoint -q "$ROOT/repo" || mount --bind "$REPO" "$ROOT/repo"
  # Read-only: when Kodi updates a linked add-on it empties the folder behind the link.
  mount -o remount,ro,bind "$ROOT/repo"
  mountpoint -q "$ROOT/tmp/.X11-unix" || mount --bind /tmp/.X11-unix "$ROOT/tmp/.X11-unix"
}

if [ "$1" = "--build" ]; then
  command -v debootstrap >/dev/null || apt-get install -y -q debootstrap
  mkdir -p "$ROOT"
  debootstrap --variant=minbase --components=main,universe --include=ca-certificates \
    resolute "$ROOT" http://archive.ubuntu.com/ubuntu /usr/share/debootstrap/scripts/gutsy
  echo "deb http://archive.ubuntu.com/ubuntu resolute main universe" > "$ROOT/etc/apt/sources.list"
  cp /etc/resolv.conf "$ROOT/etc/resolv.conf"
  mounts
  chroot "$ROOT" /usr/bin/env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin DEBIAN_FRONTEND=noninteractive bash -c \
    'apt-get update -q && apt-get install -y -q --no-install-recommends kodi python3 curl libgl1-mesa-dri sqlite3'
  exit 0
fi

[ -x "$ROOT/usr/lib/x86_64-linux-gnu/kodi/kodi.bin" ] || { echo "no Kodi 21 chroot at $ROOT: run $0 --build" >&2; exit 1; }
mounts
CHOME=/root/inst$KODI_INST
H=$KODI_HOME
pkill -9 -f "kodi.bin inst$KODI_INST" 2>/dev/null || true
pkill -9 -f "Xvfb $KODI_DISPLAY " 2>/dev/null || true
sleep 1
rm -f /tmp/.X$((99 + KODI_INST))-lock
[ "$1" = "--fresh" ] && rm -rf "$H/.kodi/userdata" "$H/.kodi/temp"
U=$H/.kodi/userdata
mkdir -p "$U" "$H/.kodi/addons"
if [ ! -f "$U/guisettings.xml" ]; then
cat > "$U/guisettings.xml" <<XML
<settings version="2">
  <setting id="services.webserver">true</setting>
  <setting id="services.webserverport">$KODI_PORT</setting>
  <setting id="services.webserverauthentication">false</setting>
  <setting id="addons.unknownsources">true</setting>
</settings>
XML
fi
echo '<advancedsettings version="1.0"><loglevel>1</loglevel></advancedsettings>' > "$U/advancedsettings.xml"
ln -sfn /repo/kodi/dev/script.ddhelper "$H/.kodi/addons/script.ddhelper"
if [ -z "$NO_LINK" ]; then
  for a in script.doomsday plugin.video.doomsday; do
    if [ -d "$H/.kodi/addons/$a" ] && [ ! -L "$H/.kodi/addons/$a" ]; then
      echo "$H/.kodi/addons/$a is an installed copy: move it away, or set NO_LINK=1" >&2; exit 1
    fi
    ln -sfn "/repo/kodi/$a" "$H/.kodi/addons/$a"
  done
fi
Xvfb "$KODI_DISPLAY" -screen 0 1920x1080x24 >/dev/null 2>&1 &
sleep 1
chroot "$ROOT" /usr/bin/env -i PATH=/usr/sbin:/usr/bin:/sbin:/bin HOME="$CHOME" DISPLAY="$KODI_DISPLAY" \
  LIBGL_ALWAYS_SOFTWARE=1 KODI_AE_SINK=ALSA \
  nohup -- bash -c 'exec -a "kodi.bin inst'"$KODI_INST"'" /usr/lib/x86_64-linux-gnu/kodi/kodi.bin --standalone --windowing=x11' \
  > "$H/kodi.out" 2>&1 &
for i in $(seq 1 60); do
  sleep 1
  if curl -s -m 2 --noproxy '*' -H 'Content-Type: application/json' \
      -d '{"jsonrpc":"2.0","id":1,"method":"JSONRPC.Ping"}' "http://127.0.0.1:$KODI_PORT/jsonrpc" | grep -q pong; then
    break
  fi
done
"$DEV/rpc.sh" Addons.SetAddonEnabled '{"addonid":"script.ddhelper","enabled":true}' >/dev/null
"$DEV/rpc.sh" Addons.SetAddonEnabled '{"addonid":"script.doomsday","enabled":true}' >/dev/null
"$DEV/rpc.sh" Input.Back >/dev/null; sleep 0.5; "$DEV/rpc.sh" Input.Back >/dev/null
echo "Kodi 21 instance $KODI_INST: display $KODI_DISPLAY, JSON-RPC http://127.0.0.1:$KODI_PORT/jsonrpc, log $H/.kodi/temp/kodi.log"
