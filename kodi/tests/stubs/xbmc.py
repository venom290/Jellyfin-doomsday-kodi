"""Stand-in for Kodi's xbmc module (tests only).

Records what the add-on asks Kodi to do (`logged`, `builtins`, `rpc_calls`,
`played`) so tests can assert on it. `rpc_handler` answers JSON-RPC requests
and `cond_visibility` holds boolean conditions; tests replace either.
"""

import json
import time

from _generic import Stub, fallback

LOGDEBUG, LOGINFO, LOGWARNING, LOGERROR, LOGFATAL, LOGNONE = 0, 1, 2, 3, 4, 5

logged = []        # (level, message)
builtins = []      # builtin command strings
rpc_calls = []     # decoded JSON-RPC request dicts
played = []        # what Player.play() was given
cond_visibility = {}
info_labels = {"System.FriendlyName": "Kodi", "System.BuildVersion": "21.0 (stub)"}


def rpc_handler(request: dict):
    """Return a JSON-RPC result value (or raise to return an error)."""
    return "OK"


def reset() -> None:
    for lst in (logged, builtins, rpc_calls, played):
        del lst[:]
    cond_visibility.clear()


def log(msg: str, level: int = LOGDEBUG) -> None:
    logged.append((level, msg))


def getCondVisibility(condition: str) -> bool:
    return bool(cond_visibility.get(condition, False))


def getInfoLabel(label: str) -> str:
    return info_labels.get(label, "")


def executebuiltin(command: str, wait: bool = False) -> None:
    builtins.append(command)


def executeJSONRPC(raw: str) -> str:
    req = json.loads(raw)
    rpc_calls.append(req)
    try:
        result = rpc_handler(req)
    except Exception as e:  # noqa: BLE001 - mirror Kodi: errors come back as JSON
        return json.dumps({"id": req.get("id"), "jsonrpc": "2.0", "error": {"code": -32602, "message": str(e)}})
    return json.dumps({"id": req.get("id"), "jsonrpc": "2.0", "result": result})


def sleep(ms: int) -> None:
    time.sleep(min(ms, 10) / 1000.0)


def getSkinDir() -> str:
    return "skin.estuary"


def getLanguage(*args, **kwargs) -> str:
    return "English"


def translatePath(path: str) -> str:  # removed from xbmc in Kodi 19; kept for old code
    import xbmcvfs
    return xbmcvfs.translatePath(path)


class Monitor(Stub):
    def abortRequested(self) -> bool:
        return False

    def waitForAbort(self, timeout: float = 0) -> bool:
        time.sleep(min(timeout or 0, 0.01))
        return False


class Player(Stub):
    """Never actually plays; `playing` can be set by tests."""

    playing = False

    def play(self, item="", listitem=None, windowed=False, startpos=-1) -> None:
        played.append(item)

    def stop(self) -> None:
        pass

    def isPlaying(self) -> bool:
        return self.playing

    def isPlayingVideo(self) -> bool:
        return self.playing

    def isPlayingAudio(self) -> bool:
        return False

    def getTime(self) -> float:
        return 0.0

    def getTotalTime(self) -> float:
        return 0.0

    def getPlayingFile(self) -> str:
        return ""


class InfoTagVideo(Stub):
    pass


def __getattr__(name):
    return fallback(__name__, name)
