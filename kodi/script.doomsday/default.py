"""Doomsday for Kodi: entry point."""

import os
import sys

import xbmcaddon
import xbmcvfs

sys.path.insert(0, os.path.join(xbmcvfs.translatePath(xbmcaddon.Addon().getAddonInfo("path")), "resources", "lib"))

from doomsday.ui import main  # noqa: E402

main.run(sys.argv[1:])
