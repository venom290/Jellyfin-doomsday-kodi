"""Top-level flow: sign in, load the user's route, show its map; a route tab
closes the map and opens the other route's; Back leaves Doomsday."""

import json
import os
from typing import Any, Callable, Dict, List, Optional

import xbmc
import xbmcgui

from ..api.http import HttpError
from ..core.models import Features, PackSummary
from ..kodi import util
from . import bind
from .home import ROUTE, SIGN_OUT, HomeContext, busy, describe_error, home_xml, new_window

SKIN = os.path.join(util.ADDON_PATH, "resources", "skins", "Default")
LAYOUTS = os.path.join(util.ADDON_PATH, "resources", "layout")


def _load_json(path: str) -> Optional[Dict[str, Any]]:
    try:
        with open(path, "r", encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


def load_manifest() -> Dict[str, Any]:
    return _load_json(os.path.join(SKIN, "media", "manifest.json")) or {}


def load_layout(route: str) -> Optional[Dict[str, Any]]:
    return _load_json(os.path.join(LAYOUTS, route + ".json"))


def has_screen(route: str) -> bool:
    return os.path.exists(os.path.join(SKIN, "1080i", home_xml(route)))


class _SignInAgain(Exception):
    pass


class _Holder:
    """The open home window, for the player callback (another thread)."""
    window = None  # the open HomeWindow

    def on_stopped(self) -> None:
        w = self.window
        if w is not None:
            w.on_playback_stopped()


def requested_route(argv: List[str]) -> str:
    """`route=ID` from RunScript(script.doomsday,route=ID): open on that route."""
    for arg in argv:
        key, _, value = arg.partition("=")
        if key.strip() == "route" and value.strip():
            return value.strip()
    return ""


def run(argv: List[str]) -> None:
    wanted = requested_route(argv)
    from . import updates
    stop_check = updates.check_in_background()
    try:
        _run(wanted)
    finally:
        stop_check()


def _run(wanted: str) -> None:
    from .app import App
    manifest = load_manifest()
    holder = _Holder()
    while True:
        app = App.start()
        if app is None:
            return
        playback = _playback(app, holder.on_stopped)
        try:
            outcome = _session(app, playback, manifest, holder, wanted)
        except _SignInAgain:
            # Only raised for our own refused session; a borrowed one is
            # never signed out here (Jellyfin for Kodi owns it).
            if not app.session.borrowed:
                app.sign_out()
            outcome = SIGN_OUT
        finally:
            if playback is not None:
                playback.stop_listening()
        if outcome != SIGN_OUT:
            return
        wanted = ""  # signed in again: back to the last route


def _playback(app, on_stopped: Callable[[], None]):
    try:
        from ..playback.player import Playback
    except ImportError as e:
        util.log("playback unavailable: {!r}".format(e), xbmc.LOGERROR)
        return None
    return Playback(app, on_stopped)


def _session(app, playback, manifest: Dict[str, Any], holder: _Holder, wanted: str = "") -> Optional[str]:
    """Map windows for one signed-in session. Returns SIGN_OUT or None (leave)."""
    packs = _fetch(app, app.api.packs)
    if packs is None:
        return None
    if not packs:
        xbmcgui.Dialog().ok("Doomsday", "No path packs are installed on your Jellyfin server.")
        return None
    pack = _pick_pack(packs, manifest)
    if pack is None:
        xbmcgui.Dialog().ok("Doomsday", "Your Jellyfin server doesn’t offer you the pack this map is drawn for.[CR]"
                                        "An administrator can turn it on in the Doomsday plugin’s settings.")
        return None
    app.api.tmdb_backdrops = pack.server_2x
    route_ids = [r.id for r in pack.routes]
    if not route_ids:
        xbmcgui.Dialog().ok("Doomsday", "The '{}' pack has no routes.".format(pack.name))
        return None
    # The route asked for, else the last one, else the first this build has a screen for.
    usable = [r for r in route_ids if has_screen(r)]
    route = wanted if wanted in usable else util.setting("last_route")
    if route not in usable:
        route = usable[0] if usable else route_ids[0]
    tabs = bind.tab_routes(manifest) or route_ids
    user = _user_name(app)
    features = _features(app)
    state = None
    win = None  # the next HomeWindow, pre-built by a route tab
    focus_tab = False
    while True:
        layout = load_layout(route)
        if layout is None or not has_screen(route):
            _no_screen(route)
            return None
        if state is None:
            state = _fetch(app, lambda: app.api.route(pack.id, route))
            if state is None:
                return None
        util.set_setting("last_route", route)
        if win is None:
            win = new_window(route)
        win.setup(HomeContext(app=app, playback=playback, pack=pack, route=route, state=state, layout=layout,
                              manifest=manifest, user=user, tabs=tabs, focus_tab=focus_tab, features=features))
        holder.window = win
        try:
            win.doModal()
        finally:
            holder.window = None
        result = win.result
        if result[0] == ROUTE:
            # Open the next route's window right away; this one's workers stop by themselves.
            win.shutdown(wait=0)
            route, state, focus_tab, win = result[1], result[2], True, result[3]
            continue
        win.shutdown()
        del win
        if result[0] == SIGN_OUT:
            return SIGN_OUT
        return None


def _pick_pack(packs: List[PackSummary], manifest: Dict[str, Any]) -> Optional[PackSummary]:
    """The pack this build's screens were drawn for. Another pack can have
    routes with the same ids, which would fill this map with its titles."""
    for p in packs:
        if p.id == manifest.get("pack"):
            return p
    return None


def _user_name(app) -> str:
    name = getattr(app.session, "user_name", "") or ""
    if name:
        return name
    try:
        return str(app.api.me().get("Name") or "")
    except HttpError:
        return ""


def _features(app) -> Features:
    """What this user may do on the server; all off if it can't say (1.x, or offline)."""
    try:
        return app.api.features()
    except HttpError:
        return Features()


def _fetch(app, fn: Callable[[], Any]) -> Any:
    """Run a request under the busy spinner; on failure ask Try again /
    Connection check / Close. Returns None when the user closes."""
    from . import check
    while True:
        try:
            with busy():
                return fn()
        except HttpError as e:
            util.log("request failed: {}".format(e), xbmc.LOGWARNING)
            borrowed = app.session.borrowed
            own_refused = e.unauthorized and not borrowed
            msg = describe_error(e, borrowed, app.session.server)
            choice = _ask("Something went wrong", msg, "Connection check", "Close",
                          "Sign in again" if own_refused else "Try again")
            if choice == 1:
                if own_refused:
                    raise _SignInAgain()
                continue
            if choice == 2:
                check.run()
                continue
            return None


def _ask(heading: str, message: str, custom: str, no: str, yes: str) -> int:
    """yesnocustom with the yes button focused: 1 yes, 0 no, 2 custom, -1 cancelled."""
    d = xbmcgui.Dialog()
    try:
        return d.yesnocustom(heading, message, custom, no, yes, defaultbutton=xbmcgui.DLG_YESNO_YES_BTN)
    except (TypeError, AttributeError):  # Kodi 19: no defaultbutton
        return d.yesnocustom(heading, message, custom, no, yes)


def _no_screen(route: str) -> None:
    xbmcgui.Dialog().ok(
        "Doomsday",
        "This build has no map screen for the route '{}'.[CR]"
        "The screens are generated when the add-on is built, so this install is incomplete or older than "
        "the pack on your server. Check for a new build from the next menu.".format(route))
    menu()


def menu() -> None:
    """The plain menu: what is left when there is no map to show."""
    from . import check, updates
    while True:
        choice = xbmcgui.Dialog().select(
            "Doomsday {}".format(util.VERSION), ["Connection check", "Check for a new build", "Close"])
        if choice == 0:
            check.run()
        elif choice == 1:
            updates.check_now()
        else:
            break
