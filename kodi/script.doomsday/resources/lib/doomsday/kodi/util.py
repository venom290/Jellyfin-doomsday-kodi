"""Thin wrappers over Kodi's modules so the rest of the add-on stays testable."""

import json
import os
from typing import Any, Dict, Optional

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

# Always Doomsday's own add-on, also when Doomsday Lists (plugin.video.doomsday)
# runs this code: settings, sign-in and cache live with script.doomsday.
ADDON = xbmcaddon.Addon("script.doomsday")
ADDON_ID = ADDON.getAddonInfo("id")
VERSION = ADDON.getAddonInfo("version")
ADDON_PATH = xbmcvfs.translatePath(ADDON.getAddonInfo("path"))
PROFILE = xbmcvfs.translatePath(ADDON.getAddonInfo("profile"))
NAME = "Doomsday"


def log(msg: str, level: int = xbmc.LOGINFO) -> None:
    xbmc.log("[{}] {}".format(ADDON_ID, msg), level)


def debug(msg: str) -> None:
    log(msg, xbmc.LOGDEBUG)


# An Addon object keeps the settings it read when it was made, and setSetting
# writes all of them back. So a fresh one each time: a long-lived one would
# not see what the settings dialog changed, and would undo it.

def setting(key: str) -> str:
    return xbmcaddon.Addon(ADDON_ID).getSetting(key)


def set_setting(key: str, value: str) -> None:
    addon = xbmcaddon.Addon(ADDON_ID)
    if addon.getSetting(key) != value:
        addon.setSetting(key, value)


def setting_on(key: str) -> bool:
    return setting(key).strip().lower() == "true"


def profile_path(*parts: str) -> str:
    if not os.path.isdir(PROFILE):
        os.makedirs(PROFILE, exist_ok=True)
    return os.path.join(PROFILE, *parts)


def translate(path: str) -> str:
    return xbmcvfs.translatePath(path)


def has_addon(addon_id: str) -> bool:
    return bool(xbmc.getCondVisibility("System.HasAddon({})".format(addon_id)))


def friendly_name() -> str:
    return xbmc.getInfoLabel("System.FriendlyName") or "Kodi"


def jsonrpc(method: str, params: Optional[Dict[str, Any]] = None) -> Any:
    req = {"jsonrpc": "2.0", "id": 1, "method": method}
    if params is not None:
        req["params"] = params
    raw = xbmc.executeJSONRPC(json.dumps(req))
    resp = json.loads(raw)
    if "error" in resp:
        raise RuntimeError("{}: {}".format(method, resp["error"].get("message", resp["error"])))
    return resp.get("result")


def notify(message: str, time_ms: int = 4000, icon: str = xbmcgui.NOTIFICATION_INFO) -> None:
    xbmcgui.Dialog().notification(NAME, message, icon, time_ms)


def kodi_version() -> str:
    return xbmc.getInfoLabel("System.BuildVersion")
