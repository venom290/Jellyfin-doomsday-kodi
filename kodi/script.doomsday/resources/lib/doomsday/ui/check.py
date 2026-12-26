"""Connection check: everything the add-on relies on, in one readable report.

Shown from the Options menu, and on its own in early builds. It never shows or
logs a token.
"""

import platform
import sys
import time
from typing import List, Optional

import xbmc
import xbmcaddon
import xbmcgui

from ..api import session as sess
from ..api.doomsday import DoomsdayApi, next_episode
from ..api.http import HttpError, JellyfinClient
from ..kodi import util
from ..playback import jf4k


def _client(s: sess.Session) -> JellyfinClient:
    return JellyfinClient(s.server, s.token, borrowed=s.borrowed,
                          device_id=sess.device_id(util.PROFILE), device_name=util.friendly_name(),
                          version=util.VERSION, timeout=10)


OK = "[COLOR FF5CE39A]OK[/COLOR]    "


def signed_in(s: sess.Session) -> str:
    """'Signed in to Home at http://… as Anna'; the user id only when no name is known."""
    return "Signed in to {} at {} as {}".format(s.server_name or "a server", s.server, s.user_name or s.user_id)


def report() -> str:
    lines: List[str] = []
    ok = lambda m: lines.append(OK + m)  # noqa: E731
    bad = lambda m: lines.append("[COLOR FFFF6B5E]FAIL[/COLOR]  " + m)  # noqa: E731
    info = lambda m: lines.append("      " + m)  # noqa: E731
    head = lambda m: lines.append("\n[B]{}[/B]".format(m))  # noqa: E731

    head("Device")
    info("Doomsday {}  ·  Kodi {}".format(util.VERSION, util.kodi_version()))
    info("Python {}  ·  {} {}".format(sys.version.split()[0], platform.system(), platform.machine()))
    info("Skin: {}  ·  Screen: {}".format(xbmc.getSkinDir(), xbmc.getInfoLabel("System.ScreenResolution")))
    try:
        import PIL  # noqa: F401
        ok("Pillow available ({}): true greyscale art is possible".format(getattr(PIL, "__version__", "?")))
    except Exception:
        info("Pillow not available: locked posters will be dimmed, not greyscale")

    head("Jellyfin for Kodi")
    if not util.has_addon(sess.JF4K_ID):
        bad("plugin.video.jellyfin is not installed")
    else:
        try:
            a = xbmcaddon.Addon(sess.JF4K_ID)
            mode = a.getSetting("useDirectPaths")
            ok("Installed, version {}  ·  playback mode: {}".format(
                a.getAddonInfo("version"), {"0": "add-on paths", "1": "native (direct) paths"}.get(mode, mode or "?")))
        except Exception as e:  # disabled add-ons raise here
            bad("Installed but not readable: {}".format(e))
    borrowed = sess.load_jf4k(util.translate("special://profile/addon_data/"))
    first_jf4k = len(lines)   # the line of borrowed[0]; its user name comes from the server below
    if borrowed:
        for s in borrowed:
            ok(signed_in(s))
    else:
        bad("No signed-in server found in Jellyfin for Kodi's data.json")
    db = util.translate("special://database/jellyfin.db")
    n = jf4k.count_synced(db)
    if n is None:
        bad("Library map (jellyfin.db) not found: titles will play through the add-on, not the library")
    else:
        ok("Library map: {} synced items".format(n))

    own = sess.load_own(util.PROFILE)
    sessions = borrowed + ([own] if own else [])
    if not sessions:
        head("Server")
        bad("Nothing to connect with yet")
        return "\n".join(lines)

    # Doomsday uses the first sign-in that works, so check them in that order.
    for i, s in enumerate(sessions):
        head("Server ({})".format("borrowed from Jellyfin for Kodi" if s.borrowed else "Doomsday's own sign-in"))
        api = _check_sign_in(s, lines, first_jf4k + i, ok, bad)
        if api:
            _check_route(api, s, db, ok, bad, info)
            break
    return "\n".join(lines)


def _check_sign_in(s: sess.Session, lines: List[str], line: int, ok, bad) -> Optional[DoomsdayApi]:
    """The server's API if this sign-in works. lines[line] is a borrowed sign-in's line in the report."""
    api = DoomsdayApi(_client(s))
    try:
        t0 = time.time()
        si = api.system_info()
        ok("{} {} answered in {} ms".format(si.get("ServerName", "Jellyfin"), si.get("Version", "?"),
                                            int((time.time() - t0) * 1000)))
    except HttpError as e:
        bad("Server unreachable at {}: {}".format(s.server, e))
        return None
    try:
        me = api.me()
        name = str(me.get("Name") or "")
        if name and s.borrowed and not s.user_name:
            # Jellyfin for Kodi's data.json keeps only the user id: show the name instead.
            s.user_name = name
            lines[line] = OK + signed_in(s)
        ok("Doomsday plugin answered; signed in as {}".format(name or me.get("UserId")))
    except HttpError as e:
        if e.not_found:
            bad("Doomsday plugin not found on the server (install it from the plugin catalogue)")
        elif e.unauthorized:
            bad("The server refused the sign-in ({}). Sign in again {}.".format(
                e.status, "in Jellyfin for Kodi" if s.borrowed else "in Doomsday"))
        else:
            bad(str(e))
        return None
    return api


def _check_route(api: DoomsdayApi, s: sess.Session, db: str, ok, bad, info) -> None:
    """The packs on the server, and whether the title up next can be played."""
    try:
        packs = api.packs()
        for p in packs:
            ok("Pack '{}': {}".format(p.name, ", ".join("{} ({})".format(r.name, r.count) for r in p.routes)))
        if packs and packs[0].routes:
            p = packs[0]
            st = api.route(p.id, p.routes[0].id)
            w, o, t = st.progress.watched, st.progress.owned, st.progress.total
            ok("Route '{}': {} of {} watched, {} in your library".format(st.route.name, w, t, o))
            nu = st.node(st.next_up_key)
            if nu:
                info("Up next: {} ({}), {}".format(nu.title, nu.year, nu.status))
                target = nu.item_id
                if nu.type == "tv" and nu.item_id:
                    ep = next_episode(api.episodes(nu.item_id, s.user_id), nu.seasons)
                    if ep:
                        target = ep.get("Id")
                        info("Next episode: S{}E{} {}".format(ep.get("ParentIndexNumber"), ep.get("IndexNumber"),
                                                              ep.get("Name", "")))
                m = jf4k.lookup(db, target or "")
                if m:
                    ok("It is in your Kodi library ({} #{}), so it plays from there".format(m[0], m[1]))
                else:
                    info("Not found in the Kodi library map: it would play through Jellyfin for Kodi directly")
            else:
                info("Nothing up next on this route")
    except HttpError as e:
        bad(str(e))


def run() -> None:
    dlg = xbmcgui.DialogProgress()
    dlg.create("Doomsday", "Checking your setup…")
    try:
        text = report()
    except Exception as e:  # keep the report useful even if something unexpected breaks
        util.log("connection check crashed: {!r}".format(e), xbmc.LOGERROR)
        text = "The check stopped with an error: {!r}".format(e)
    finally:
        dlg.close()
    with open(util.profile_path("check.txt"), "w", encoding="utf-8") as f:
        f.write(text)
    util.log("connection check:\n" + text)
    xbmcgui.Dialog().textviewer("Doomsday · connection check", text)
