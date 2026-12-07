#!/usr/bin/env bash
# Runs the first-start wizard on the dev Jellyfin through its Startup API and adds a
# Movies library. Dev-only credentials: user "dev", password "dev".
set -euo pipefail
base=${JELLYFIN_URL:-http://localhost:8097}
hdr='Content-Type: application/json'

until curl -sf "$base/System/Info/Public" >/dev/null; do sleep 2; done

if curl -sf "$base/System/Info/Public" | grep -q '"StartupWizardCompleted":true'; then
  echo "already set up"; exit 0
fi

curl -sf -X POST "$base/Startup/Configuration" -H "$hdr" \
  -d '{"UICulture":"en-US","MetadataCountryCode":"US","PreferredMetadataLanguage":"en"}'
curl -sf "$base/Startup/User" >/dev/null   # creates the initial user record
curl -sf -X POST "$base/Startup/User" -H "$hdr" -d '{"Name":"dev","Password":"dev"}'
curl -sf -X POST "$base/Startup/RemoteAccess" -H "$hdr" -d '{"EnableRemoteAccess":true}'
curl -sf -X POST "$base/Startup/Complete"

auth='Authorization: MediaBrowser Client="doomsday-dev", Device="setup", DeviceId="doomsday-dev-setup", Version="0.1.0"'
token=$(curl -sf -X POST "$base/Users/AuthenticateByName" -H "$hdr" -H "$auth" \
  -d '{"Username":"dev","Pw":"dev"}' | python3 -c 'import json,sys;print(json.load(sys.stdin)["AccessToken"])')

curl -sf -X POST "$base/Library/VirtualFolders?name=Movies&collectionType=movies&refreshLibrary=true" \
  -H "$hdr" -H "$auth, Token=\"$token\"" \
  -d '{"LibraryOptions":{"PathInfos":[{"Path":"/media/movies"}]}}'

curl -sf -X POST "$base/Library/VirtualFolders?name=Shows&collectionType=tvshows&refreshLibrary=false" \
  -H "$hdr" -H "$auth, Token=\"$token\"" \
  -d '{"LibraryOptions":{"PathInfos":[{"Path":"/media/shows"}]}}'

# Creating the library doesn't always start a scan on a fresh server; ask for one.
curl -sf -X POST "$base/Library/Refresh" -H "$auth, Token=\"$token\""

echo "done: $base (dev / dev). The library scan takes about 30 seconds."
