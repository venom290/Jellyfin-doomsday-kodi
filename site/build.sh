#!/usr/bin/env bash
# Builds the website into OUT_DIR (default _site): the pages from site/build.py, then a 1200x630
# social image per franchise rendered from the og/*.html it writes, and the home page's demo video.
# Needs python3, ffmpeg, and chromium or chrome.
# Usage: site/build.sh [OUT_DIR]
set -euo pipefail
cd "$(dirname "$0")/.."
out=$(realpath -m "${1:-_site}")
browser=${CHROME:-$(command -v chromium || command -v google-chrome || command -v chromium-browser || true)}
[ -n "$browser" ] || { echo "site/build.sh needs chromium or google-chrome (or set CHROME)" >&2; exit 1; }

python3 site/build.py "$out"

# The README's 4 MB demo GIF as a small looping video, with its first frame as the poster.
ffmpeg -loglevel error -y -i docs/media/demo.gif -movflags +faststart -pix_fmt yuv420p -c:v libx264 -crf 26 \
  -vf "scale=trunc(iw/2)*2:trunc(ih/2)*2" "$out/media/demo.mp4"
ffmpeg -loglevel error -y -i docs/media/demo.gif -frames:v 1 -q:v 3 "$out/media/demo.jpg"

tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
for src in "$out"/og/*.html; do
  id=$(basename "$src" .html)
  # CI runners (Ubuntu 24.04) don't allow Chrome's sandbox; the page is our own file.
  "$browser" ${CI:+--no-sandbox} --headless=new --hide-scrollbars --allow-file-access-from-files \
    --user-data-dir="$tmp/profile-$id" --virtual-time-budget=3000 --window-size=1200,630 \
    --screenshot="$out/og/$id.png" "file://$src" 2>"$tmp/$id.log" \
    || { cat "$tmp/$id.log" >&2; echo "couldn't render og/$id.png" >&2; exit 1; }
  rm "$src"
done
echo "rendered $(ls "$out"/og/*.png | wc -l) social images"
