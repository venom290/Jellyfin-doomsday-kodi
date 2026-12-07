"""Doomsday for Kodi: plugin entry (home-screen widgets, plugin://script.doomsday/)."""

import os
import sys

import xbmcaddon
import xbmcvfs

sys.path.insert(0, os.path.join(xbmcvfs.translatePath(xbmcaddon.Addon().getAddonInfo("path")), "resources", "lib"))

from doomsday import widgets  # noqa: E402

widgets.run(sys.argv)
