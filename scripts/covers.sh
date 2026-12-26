#!/usr/bin/env bash
# Renders the playlist (square) and collection (poster) covers from docs/brand/cover.html.
# Usage: scripts/covers.sh [pack...]   (default: every pack; needs chromium or chrome, and ffmpeg)
# CI runs this before building, so contributors don't need to: covers aren't committed.
set -euo pipefail
cd "$(dirname "$0")/.."
out=src/Jellyfin.Plugin.Doomsday/Covers
browser=${CHROME:-$(command -v chromium || command -v google-chrome || command -v chromium-browser || true)}
[ -n "$browser" ] || { echo "covers.sh needs chromium or google-chrome (or set CHROME)" >&2; exit 1; }
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
mkdir -p "$out"
packs=("$@")
[ ${#packs[@]} -gt 0 ] || packs=($(ls packs/*.json | grep -v schema.json | xargs -n1 basename | sed 's/\.json$//'))

render() {  # pack route shape height
  set -euo pipefail
  local png="$tmp/$1-$2-$3.png"
  # CI runners (Ubuntu 24.04) don't allow Chrome's sandbox; the page is our own file.
  "$browser" ${CI:+--no-sandbox} --headless=new --hide-scrollbars --allow-file-access-from-files --user-data-dir="$tmp/profile-$1-$2-$3" \
    --virtual-time-budget=4000 --window-size=1000,"$4" --screenshot="$png" \
    "file://$PWD/docs/brand/cover.html?pack=$1&route=$2&shape=$3" 2>"$tmp/$1-$2-$3.log" \
    || { cat "$tmp/$1-$2-$3.log" >&2; echo "couldn't render $1/$2/$3" >&2; exit 1; }
  # -q:v 5 keeps each cover around 100 KB.
  ffmpeg -loglevel error -y -i "$png" -q:v 5 "$out/$1-$2-$3.jpg"
  echo "wrote $out/$1-$2-$3.jpg"
}
export -f render; export browser tmp out

for pack in "${packs[@]}"; do
  for route in $(jq -r '.routes | keys[]' "packs/$pack.json"); do
    printf '%s %s square 1000\n%s %s poster 1500\n' "$pack" "$route" "$pack" "$route"
  done
done | xargs -r -P "$(nproc)" -L1 bash -c 'render "$@"' _
