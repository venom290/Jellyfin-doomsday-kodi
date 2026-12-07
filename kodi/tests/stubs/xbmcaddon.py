"""Stand-in for Kodi's xbmcaddon module (tests only).

Addon() without an id is script.doomsday from the working tree; its profile
lives in the stub Kodi home (see xbmcvfs). Settings are kept in memory per
add-on id (`settings[id]`), starting from the defaults in its settings.xml.
"""

import os
import xml.etree.ElementTree as ET

from _generic import fallback

HERE = os.path.dirname(os.path.abspath(__file__))
ADDON_DIR = os.path.abspath(os.path.join(HERE, "..", "..", "script.doomsday"))
DEFAULT_ID = "script.doomsday"

settings = {}  # addon id -> {key: str}


def _defaults(addon_dir: str):
    out = {}
    path = os.path.join(addon_dir, "resources", "settings.xml")
    if not os.path.exists(path):
        return out
    for s in ET.parse(path).getroot().iter("setting"):
        d = s.find("default")
        if s.get("id"):
            out[s.get("id")] = (d.text or "") if d is not None else ""
    return out


def _version(addon_dir: str) -> str:
    try:
        return ET.parse(os.path.join(addon_dir, "addon.xml")).getroot().get("version") or "0.0.0"
    except (OSError, ET.ParseError):
        return "0.0.0"


class Addon:
    def __init__(self, id: str = None):  # noqa: A002 - Kodi's parameter name
        self._id = id or DEFAULT_ID
        self._dir = ADDON_DIR if self._id == DEFAULT_ID else os.path.join(HERE, "_missing", self._id)
        if self._id not in settings:
            settings[self._id] = _defaults(self._dir)

    def getAddonInfo(self, key: str) -> str:
        return {
            "id": self._id,
            "name": "Doomsday" if self._id == DEFAULT_ID else self._id,
            "version": _version(self._dir),
            "path": self._dir,
            "profile": "special://profile/addon_data/{}/".format(self._id),
            "author": "",
            "icon": os.path.join(self._dir, "icon.png"),
            "fanart": os.path.join(self._dir, "fanart.jpg"),
        }.get(key, "")

    def getSetting(self, key: str) -> str:
        return settings[self._id].get(key, "")

    def setSetting(self, key: str, value: str) -> None:
        settings[self._id][key] = str(value)

    def getSettingBool(self, key: str) -> bool:
        return self.getSetting(key).lower() == "true"

    def setSettingBool(self, key: str, value: bool) -> bool:
        self.setSetting(key, "true" if value else "false")
        return True

    def getSettingInt(self, key: str) -> int:
        return int(self.getSetting(key) or 0)

    def setSettingInt(self, key: str, value: int) -> bool:
        self.setSetting(key, str(int(value)))
        return True

    def getSettingString(self, key: str) -> str:
        return self.getSetting(key)

    def setSettingString(self, key: str, value: str) -> bool:
        self.setSetting(key, value)
        return True

    def getLocalizedString(self, string_id: int) -> str:
        return ""

    def openSettings(self) -> None:
        pass


def __getattr__(name):
    return fallback(__name__, name)
