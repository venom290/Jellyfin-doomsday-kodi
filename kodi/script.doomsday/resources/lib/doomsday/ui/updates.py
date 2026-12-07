"""Pull new builds quickly while testing.

Kodi checks repositories at most once a day by itself. Doomsday asks Kodi to
refresh them when it starts (at most every few minutes) and from the menu, so a
new build is installed within seconds of being published. Kodi installs it
when "Install updates automatically" is on (the default); otherwise it shows
up under My add-ons as an available update.
"""

import threading
import time
from typing import Optional

import xbmc
import xbmcgui

from ..kodi import util

MIN_GAP_S = 120


def installed_version() -> Optional[str]:
    try:
        res = util.jsonrpc("Addons.GetAddonDetails", {"addonid": util.ADDON_ID, "properties": ["version"]})
        return res["addon"]["version"]
    except Exception:
        return None


def auto_updates_on() -> bool:
    try:
        return util.jsonrpc("Settings.GetSettingValue", {"setting": "general.addonupdates"})["value"] == 0
    except Exception:
        return True


def _last() -> float:
    try:
        with open(util.profile_path("last_update_check")) as f:
            return float(f.read().strip() or 0)
    except (OSError, ValueError):
        return 0.0


def _mark() -> None:
    try:
        with open(util.profile_path("last_update_check"), "w") as f:
            f.write(str(int(time.time())))
    except OSError:
        pass


def _refresh_and_wait(timeout_s: float, monitor: xbmc.Monitor) -> Optional[str]:
    """Ask Kodi to refresh repositories; return the new version if one lands."""
    before = util.VERSION
    xbmc.executebuiltin("UpdateAddonRepos")
    _mark()
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        if monitor.waitForAbort(2):
            return None
        v = installed_version()
        if v and v != before:
            return v
    return None


def background_enabled() -> bool:
    """Settings > Advanced > "Check for new builds when Doomsday starts" (on unless turned off)."""
    return util.setting("dev_updates").strip().lower() != "false"


def check_in_background() -> None:
    """At launch: refresh repositories without blocking, tell the user if an update lands."""
    if not background_enabled():
        return
    if time.time() - _last() < MIN_GAP_S:
        return

    def work():
        v = _refresh_and_wait(45, xbmc.Monitor())
        if v:
            util.notify("Updated to {}. Close and reopen Doomsday to use it.".format(v), 8000)

    threading.Thread(target=work, name="doomsday-update-check", daemon=True).start()


def check_now() -> None:
    dlg = xbmcgui.DialogProgress()
    dlg.create("Doomsday", "Checking for a new build…")
    try:
        v = _refresh_and_wait(30, xbmc.Monitor())
    finally:
        dlg.close()
    if v:
        xbmcgui.Dialog().ok("Doomsday", "Updated to {}.[CR]Close and reopen Doomsday to use it.".format(v))
    elif not auto_updates_on():
        xbmcgui.Dialog().ok("Doomsday", "Kodi is set not to install updates automatically.[CR]"
                                        "Update Doomsday from Add-ons > My add-ons, or turn on Settings > System > "
                                        "Add-ons > Updates > Install updates automatically.")
    else:
        xbmcgui.Dialog().ok("Doomsday", "You have the latest build ({}).".format(util.VERSION))
