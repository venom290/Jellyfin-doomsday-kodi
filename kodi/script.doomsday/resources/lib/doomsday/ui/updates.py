"""Pull new builds quickly while testing.

Kodi checks repositories at most once a day by itself. Doomsday reads its own
repository's addons.xml (through Kodi's file access, the way Kodi reads it)
shortly after it starts, at most every few minutes. Only when that lists a newer
build does it ask Kodi to refresh the repositories, which makes Kodi fetch all of
them. Kodi installs the build when "Install updates automatically" is on (the
default); otherwise it shows up under My add-ons as an available update.

"Check for a new build" in the menu asks Kodi right away. It reads addons.xml
too, so it can say at once when there is nothing newer instead of waiting for
an install that never comes.
"""

import gzip
import os
import re
import threading
import time
import xml.etree.ElementTree as ET
from typing import Callable, Dict, Optional, Tuple

import xbmc
import xbmcaddon
import xbmcgui
import xbmcvfs

from ..kodi import util

MIN_GAP_S = 120
START_DELAY_S = 8    # at launch: let the map open and its artwork load first
REPO_ID = "repository.doomsday"
WAIT_S = 30          # Check for a new build: how long to wait for Kodi when the repository can't be read
INSTALL_WAIT_S = 60  # ... and once the repository shows a newer build, for Kodi to install it
POLL_S = 2          # how often to ask Kodi which version is installed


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


def _refresh_and_wait(timeout_s: float, stop: threading.Event) -> Optional[str]:
    """Ask Kodi to refresh repositories; return the new version if one lands."""
    before = util.VERSION
    xbmc.executebuiltin("UpdateAddonRepos")
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        if stop.wait(POLL_S):
            return None
        v = installed_version()
        if v and v != before:
            return v
    return None


def background_enabled() -> bool:
    """Settings > Advanced > "Check for new builds when Doomsday starts" (on unless turned off)."""
    return util.setting("dev_updates").strip().lower() != "false"


def check_in_background() -> Callable[[], None]:
    """At launch: look for a newer build without blocking, and tell the user if
    Kodi installs one. Returns a function that ends the check (Doomsday closes)."""
    stop = threading.Event()
    if not background_enabled() or time.time() - _last() < MIN_GAP_S:
        return stop.set

    def work():
        if stop.wait(START_DELAY_S):
            return
        _mark()
        latest = server_version()
        if stop.is_set() or not latest or not newer(latest, util.VERSION):
            return
        v = _refresh_and_wait(INSTALL_WAIT_S, stop)
        if v:
            util.notify("Updated to {}. Close and reopen Doomsday to use it.".format(v), 8000)

    threading.Thread(target=work, name="doomsday-update-check", daemon=True).start()
    return stop.set


# -- the repository's own list -------------------------------------------------------------

def version_key(version: str) -> Tuple[int, ...]:
    """'0.1.9124' -> (0, 1, 9124), for comparing builds."""
    out = []
    for part in str(version or "").split("."):
        m = re.match(r"\d+", part)
        out.append(int(m.group()) if m else 0)
    return tuple(out)


def newer(version: str, than: str) -> bool:
    a, b = version_key(version), version_key(than)
    width = max(len(a), len(b))   # 0.2 and 0.2.0 are the same build
    return a + (0,) * (width - len(a)) > b + (0,) * (width - len(b))


def repo_index(addon_xml: str) -> Tuple[str, bool]:
    """(addons.xml address, gzip-compressed) from a repository add-on's addon.xml; ("", False) if none."""
    root = ET.fromstring(addon_xml)
    for info in root.iter("info"):
        url = (info.text or "").strip()
        if url:
            return url, info.get("compressed", "").strip().lower() == "true"
    return "", False


def listed_version(index_xml: str, addon_id: str = util.ADDON_ID) -> Optional[str]:
    """The version of `addon_id` in a repository's addons.xml (the newest, if listed twice)."""
    found = [a.get("version") or "" for a in ET.fromstring(index_xml).iter("addon") if a.get("id") == addon_id]
    return max(found, key=version_key) if found else None


def server_version() -> Optional[str]:
    """The newest build the Doomsday repository offers; None if that can't be
    read (repository not installed, as with a development copy, or offline).
    Blocking: one request."""
    if not util.has_addon(REPO_ID):  # asking Kodi for it anyway logs an error
        return None
    try:
        path = xbmcaddon.Addon(REPO_ID).getAddonInfo("path")
    except RuntimeError:  # not installed or disabled
        return None
    try:
        with open(os.path.join(util.translate(path), "addon.xml"), encoding="utf-8") as f:
            url, compressed = repo_index(f.read())
        if not url:
            return None
        if compressed and not url.endswith(".gz"):
            url += ".gz"
        f = xbmcvfs.File(url)
        try:
            data = f.readBytes()
        finally:
            f.close()
        if not data:
            return None
        raw = bytes(data)
        if compressed:
            raw = gzip.decompress(raw)
        return listed_version(raw.decode("utf-8", "replace"))
    except Exception as e:  # best effort: without it, check_now waits for Kodi as before
        util.log("reading the repository failed: {!r}".format(e), xbmc.LOGWARNING)
        return None


# -- Options > Check for a new build -----------------------------------------------------------

def check_now() -> None:
    """Ask Kodi to refresh its repositories and wait, with Cancel, until the
    new build is installed. Stops waiting as soon as the repository shows
    there is nothing newer (or Kodi won't install it by itself)."""
    before = util.VERSION
    monitor = xbmc.Monitor()
    dlg = xbmcgui.DialogProgress()
    dlg.create("Doomsday", "Checking for a new build…")
    xbmc.executebuiltin("UpdateAddonRepos")
    _mark()
    found: Dict[str, Optional[str]] = {}
    reader = threading.Thread(target=lambda: found.update(v=server_version()), name="doomsday-build-check")
    reader.daemon = True
    reader.start()
    start = time.time()
    wait = WAIT_S
    message = "Checking for a new build…"
    latest = None       # the repository's build, once read ("" if it couldn't be)
    installed = None    # the new version, once Kodi has installed it
    auto = True
    next_poll = 0.0
    try:
        while time.time() - start < wait:
            if monitor.waitForAbort(0.25) or dlg.iscanceled():
                return  # Cancel or Back: stop waiting, nothing to report
            if time.time() >= next_poll:
                next_poll = time.time() + POLL_S
                v = installed_version()
                if v and v != before:
                    installed = v
                    break
            if latest is None and "v" in found:
                latest = found["v"] or ""
                if latest and not newer(latest, before):
                    break   # nothing newer: no need to wait for Kodi
                if latest:
                    auto = auto_updates_on()
                    if not auto:
                        break
                    wait = INSTALL_WAIT_S
                    message = "Installing build {}…".format(latest)
            dlg.update(min(99, int(100 * (time.time() - start) / wait)), message)
    finally:
        dlg.close()
    ok = xbmcgui.Dialog().ok
    if installed:
        ok("Doomsday", "Updated to {}.[CR]Close and reopen Doomsday to use it.".format(installed))
    elif latest and newer(latest, before) and not auto:
        ok("Doomsday", "Build {} is available.[CR]Kodi won’t install it by itself: update Doomsday from "
                       "Add-ons > My add-ons, or turn on Settings > System > Add-ons > Updates > "
                       "Install updates automatically.".format(latest))
    elif latest and newer(latest, before):
        ok("Doomsday", "Build {} is available.[CR]Kodi hasn’t installed it yet. Try again in a minute, or "
                       "update Doomsday from Add-ons > My add-ons.".format(latest))
    elif latest:
        ok("Doomsday", "You have the latest build ({}).".format(before))
    elif not auto_updates_on():
        ok("Doomsday", "Kodi is set not to install updates automatically.[CR]"
                       "Update Doomsday from Add-ons > My add-ons, or turn on Settings > System > "
                       "Add-ons > Updates > Install updates automatically.")
    else:
        ok("Doomsday", "No new build arrived. You have {}.".format(before))
