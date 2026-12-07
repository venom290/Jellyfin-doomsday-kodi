#!/usr/bin/env bash
# Starts the dev Jellyfin with the current plugin build and runs first-time setup.
# Build first: dotnet build -c Release (from the repo root).
set -euo pipefail
cd "$(dirname "$0")"

# Pre-create mount points as you; otherwise Docker creates them as root and
# Jellyfin (running as you) can't write to /config/plugins.
mkdir -p data/config/plugins/Doomsday_0.1.0.0 data/cache data/media/movies data/media/shows
./seed-media.sh

export UID GID=$(id -g)
docker compose up -d
./setup.sh
