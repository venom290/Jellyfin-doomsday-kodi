#!/bin/bash
# kodi/dev/rpc.sh METHOD ['PARAMS_JSON']   (uses KODI_INST)
. "$(dirname "$0")/env.sh"
curl -s -m 30 --noproxy '*' -H 'Content-Type: application/json' \
  -d "{\"jsonrpc\":\"2.0\",\"id\":1,\"method\":\"$1\",\"params\":${2:-{\}}}" "http://127.0.0.1:$KODI_PORT/jsonrpc"; echo
