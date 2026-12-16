#!/usr/bin/env bash
# Adds an emblem from game-icons.net (CC BY 3.0) to web/public/emblems and credits its artist.
# Usage: scripts/emblem.sh <artist>/<icon>   e.g. scripts/emblem.sh lorc/skull-crack
# Then set "theme": { "emblem": "skull-crack" } in the pack. Browse icons at https://game-icons.net.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ ${1:-} =~ ^([a-z0-9-]+)/([a-z0-9-]+)$ ]] || { echo "usage: $0 <artist>/<icon>, e.g. lorc/skull-crack" >&2; exit 2; }
artist=${BASH_REMATCH[1]} icon=${BASH_REMATCH[2]}
# lorc -> Lorc, carl-olsen -> Carl Olsen. awk, not sed's \u, which macOS sed lacks.
by=$(awk -F- -v OFS=' ' '{ for (i = 1; i <= NF; i++) $i = toupper(substr($i, 1, 1)) substr($i, 2) } 1' <<<"$artist")
out=web/public/emblems/$icon.svg
credits=web/public/emblems/CREDITS.md
line="- \`$icon\`: [$icon](https://game-icons.net/1x1/$artist/$icon.html) by $by, [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/)"

if [ -e "$out" ]; then
  grep -qF -- "$line" "$credits" && { echo "$icon is already here"; exit 0; }
  echo "web/public/emblems/$icon.svg already exists; pick another icon" >&2; exit 1
fi

svg=$(curl -fsSL "https://raw.githubusercontent.com/game-icons/icons/master/$artist/$icon.svg") \
  || { echo "no such icon: $artist/$icon (see https://game-icons.net)" >&2; exit 1; }
# game-icons draws white on a black square; the app uses emblems as masks, so keep only the shape.
printf '%s\n' "$svg" | sed -e 's#<path d="M0 0h512v512H0z"/>##' -e 's# fill="[^"]*"##g' > "$out"
printf '%s\n' "$line" >> "$credits"
echo "wrote $out; use \"emblem\": \"$icon\""
