"""Doomsday for Kodi: background service (start-up countdown, widget refresh)."""

import os
import sys

import xbmcaddon
import xbmcvfs

sys.path.insert(0, os.path.join(xbmcvfs.translatePath(xbmcaddon.Addon().getAddonInfo("path")), "resources", "lib"))

from doomsday import service  # noqa: E402

service.run()
