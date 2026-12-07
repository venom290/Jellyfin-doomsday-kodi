"""Doomsday Lists: Doomsday's widget lists (plugin://plugin.video.doomsday/).

A separate add-on so that Doomsday itself (script.doomsday) is a plain
program: Kodi opens a video plugin in its Videos window, which showed for a
moment whenever Doomsday was opened from Video add-ons or a RunAddon
shortcut. The code, settings, sign-in and cache all belong to script.doomsday;
this add-on only runs its widgets module.
"""

import os
import sys

import xbmc
import xbmcaddon
import xbmcgui
import xbmcplugin
import xbmcvfs

CORE_ID = "script.doomsday"


def _core_lib():
    try:
        core = xbmcaddon.Addon(CORE_ID)
    except RuntimeError:  # Doomsday isn't installed (or is disabled)
        return None
    return os.path.join(xbmcvfs.translatePath(core.getAddonInfo("path")), "resources", "lib")


def _no_core(argv):
    """One item that installs Doomsday; selecting it asks Kodi to install it."""
    handle = int(argv[1]) if len(argv) > 1 and argv[1].lstrip("-").isdigit() else -1
    if "action=install" in (argv[2] if len(argv) > 2 else ""):
        if handle >= 0:
            xbmcplugin.setResolvedUrl(handle, False, xbmcgui.ListItem(offscreen=True))
        xbmc.executebuiltin("InstallAddon({})".format(CORE_ID))
        return
    if handle < 0:
        return
    li = xbmcgui.ListItem(label="Install Doomsday", offscreen=True)
    li.setProperty("IsPlayable", "false")
    xbmcplugin.addDirectoryItem(handle, "plugin://plugin.video.doomsday/?action=install", li, False)
    xbmcplugin.endOfDirectory(handle, succeeded=True, cacheToDisc=False)


lib = _core_lib()
if lib is None:
    _no_core(sys.argv)
else:
    sys.path.insert(0, lib)
    from doomsday import widgets  # noqa: E402

    widgets.run(sys.argv)
