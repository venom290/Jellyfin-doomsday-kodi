#!/bin/bash
# kodi/dev/jf4k_profile.sh [SERVER_URL] [TOKEN]
# Fake a signed-in Jellyfin for Kodi in the test profile (data.json + jellyfin.db
# mapping every movie of packs/mcu.json to Kodi movie ids 100+), pointing at
# kodi/tools/fake_server.py. Run with Kodi stopped or restart Kodi afterwards.
DEV=$(cd "$(dirname "$0")" && pwd)
. "$DEV/env.sh"
URL=${1:-http://127.0.0.1:8096}; TOKEN=${2:-devtoken}
mkdir -p "$KODI_USERDATA/addon_data/plugin.video.jellyfin" "$KODI_USERDATA/Database"
cat > "$KODI_USERDATA/addon_data/plugin.video.jellyfin/data.json" <<JSON
{"Servers": [{"AccessToken": "$TOKEN", "DateLastAccessed": "2026-12-06T20:00:00Z",
  "Id": "f00dfeedf00dfeedf00dfeedf00dfeed", "Name": "Fake Jellyfin",
  "UserId": "4a6f686e2d446f652d55736572000001",
  "Users": [{"Id": "4a6f686e2d446f652d55736572000001", "IsSignedInOffline": true}],
  "address": "$URL"}]}
JSON
python3 - "$KODI_USERDATA/Database/jellyfin.db" "$DEV/../../packs/mcu.json" <<'PY'
import hashlib, json, sqlite3, sys, uuid
gid = lambda *p: str(uuid.UUID(hashlib.md5("|".join(map(str, p)).encode()).hexdigest()))
c = sqlite3.connect(sys.argv[1])
c.execute("CREATE TABLE IF NOT EXISTS jellyfin(jellyfin_id TEXT UNIQUE, media_folder TEXT, jellyfin_type TEXT, media_type TEXT, kodi_id INTEGER, kodi_fileid INTEGER, kodi_pathid INTEGER, parent_id INTEGER, checksum INTEGER, jellyfin_parent_id TEXT)")
for i, n in enumerate(json.load(open(sys.argv[2]))["nodes"]):
    if n["type"] == "movie":
        c.execute("INSERT OR REPLACE INTO jellyfin(jellyfin_id, media_type, kodi_id) VALUES (?, 'movie', ?)", (gid("item", n["key"]).replace("-", ""), 100 + i))
c.commit()
PY
echo "fake Jellyfin for Kodi sign-in written to $KODI_USERDATA"
