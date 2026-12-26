"""The home screen: one generated WindowXML per route (kodi/CONTRACT.md).

bind.py computes every property; this window applies them (only what changed),
loads the artwork further down the page while the remote rests, runs the
countdown, and answers the remote. Construct with
    HomeWindow("script-doomsday-home-<route>.xml", util.ADDON_PATH, "Default", "1080i")
then call setup(HomeContext(...)) before doModal(). After doModal returns,
`result` says why it closed and shutdown() stops its threads.
"""

import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

import xbmc
import xbmcgui

from ..api import library
from ..api.doomsday import next_episode
from ..api.http import HttpError
from ..core import countdown as cdown
from ..core import logic
from ..core.models import OWNED, Features, NodeState, PackSummary, PathState
from ..kodi import util
from . import actions, bind, detail, ids
from .signin import ask

BACK_ACTIONS = (xbmcgui.ACTION_PREVIOUS_MENU, xbmcgui.ACTION_NAV_BACK)
MOVE_ACTIONS = tuple(getattr(xbmcgui, a, -1) for a in (
    "ACTION_MOVE_LEFT", "ACTION_MOVE_RIGHT", "ACTION_MOVE_UP", "ACTION_MOVE_DOWN", "ACTION_PAGE_UP",
    "ACTION_PAGE_DOWN", "ACTION_MOUSE_WHEEL_UP", "ACTION_MOUSE_WHEEL_DOWN", "ACTION_MOUSE_MOVE"))
# Kodi action ids (xbmcgui names them too; the numbers are Kodi's own and never change).
ACTION_MOVE_LEFT, ACTION_MOVE_RIGHT = 1, 2
ACTION_PAGE_UP, ACTION_PAGE_DOWN = 5, 6
ACTION_PAUSE, ACTION_PLAYER_PLAY, ACTION_PLAYER_PLAYPAUSE = 12, 79, 229
ACTION_PLAYER_FORWARD, ACTION_PLAYER_REWIND = 77, 78
ACTION_CHANNEL_UP, ACTION_CHANNEL_DOWN = 184, 185
PLAY_ACTIONS = (ACTION_PLAYER_PLAY, ACTION_PLAYER_PLAYPAUSE, ACTION_PAUSE)
PLAYER_KEYS = PLAY_ACTIONS + (ACTION_PLAYER_FORWARD, ACTION_PLAYER_REWIND)   # left alone while a video plays
PREV_CHAPTER = (ACTION_PAGE_UP, ACTION_CHANNEL_UP, ACTION_PLAYER_REWIND)
NEXT_CHAPTER = (ACTION_PAGE_DOWN, ACTION_CHANNEL_DOWN, ACTION_PLAYER_FORWARD)
MAX_TABS = 8
REFRESH_AFTER_PLAYBACK = (3, 10)   # seconds after playback stops
S_JUMP = "down_to_current"         # setting: Down from the route tabs jumps to the up-next title

# The skin shows only the rows near the focus, and a row's textures load on
# Kodi's render thread when it first shows. Loading the others while the remote
# rests (_ahead_loop) keeps scrolling smooth.
FIRST_LOAD_S = 1.5       # after the window opens: let the hero's animation finish
SETTLE_S = 0.5           # no focus change for this long
ROW_LOAD_S = 0.08        # per row: a few frames
IDLE_S = 5.0             # nothing left to load

# Results (HomeWindow.result)
CLOSED = "closed"
ROUTE = "route"          # (ROUTE, route id, PathState, pre-built HomeWindow or None)
SIGN_OUT = "signout"


def home_xml(route: str) -> str:
    return "script-doomsday-home-{}.xml".format(route)


def new_window(route: str) -> "HomeWindow":
    """Load a route's window (parses its XML; raises RuntimeError if it is missing)."""
    return HomeWindow(home_xml(route), util.ADDON_PATH, "Default", "1080i")


@contextmanager
def busy():
    """Kodi's busy spinner around a blocking call (the GUI keeps rendering)."""
    xbmc.executebuiltin("ActivateWindow(busydialognocancel)")
    try:
        yield
    finally:
        xbmc.executebuiltin("Dialog.Close(busydialognocancel)")


def describe_error(e: Exception, borrowed: bool = False, server: str = "") -> str:
    """A sentence for the user. Never contains a token (HttpError carries paths only)."""
    if isinstance(e, HttpError):
        if e.status == 0:
            return "Can’t reach your Jellyfin server{}.".format(" at " + server if server else "")
        if e.unauthorized:
            if borrowed:
                return "The server refused Jellyfin for Kodi’s sign-in. Sign in again there, then try again."
            return "The server refused the sign-in."
        if e.not_found:
            return "The Doomsday plugin didn’t answer. Is it installed on your Jellyfin server?"
        return "The server answered with an error ({}).".format(e.status)
    return str(e) or e.__class__.__name__


@dataclass
class HomeContext:
    app: Any                      # ui.app.App (session, client, api, sign_out)
    playback: Any                 # playback.player.Playback, or None
    pack: PackSummary
    route: str
    state: PathState
    layout: Dict[str, Any]
    manifest: Dict[str, Any]
    user: str = ""
    tabs: List[str] = field(default_factory=list)   # route id of tab TAB_BASE + i
    focus_tab: bool = False       # opened from a route tab: focus that tab, not the hero
    features: Features = field(default_factory=Features)   # what this user may do on the server (2.x)


class _Settings(xbmc.Monitor):
    """Calls back when the add-on's settings were changed."""

    def __init__(self, on_change: Callable[[], None]):
        super().__init__()
        self._on_change = on_change

    def onSettingsChanged(self) -> None:
        self._on_change()


class HomeWindow(xbmcgui.WindowXML):

    def setup(self, ctx: HomeContext) -> None:
        self.ctx = ctx
        self.state = ctx.state
        self.result = (CLOSED,)
        self._lock = threading.RLock()          # guards _full/_applied/_progress/_faces
        self._fetch_lock = threading.Lock()     # one route fetch at a time
        self._stop = threading.Event()
        self._monitor = _Settings(self._settings_changed)
        self._threads = []                      # type: List[threading.Thread]
        self._full = {}                         # type: Dict[str, str]
        self._applied = {}                      # type: Dict[str, str]
        self._progress = {}                     # type: Dict[int, int]
        self._faces = {}                        # type: Dict[int, List[bind.Face]]
        self._rows = bind.page_rows(ctx.layout)
        self._row = 0                           # the focused row
        self._loaded = set(bind.near_rows(self._rows, 0))    # rows shown before: textures loaded
        self._moved = threading.Event()         # the focus moved (wakes _ahead_loop)
        self._user_focus = 0                    # focus the user (or we) chose; Kodi's init-time focus doesn't count
        self._inited = False
        self._pl_busy = False
        self._pl_result = None
        self._pl_error = False

    # -- lifecycle -------------------------------------------------------------------

    def onInit(self) -> None:
        if self._inited:
            # Back from fullscreen video (Kodi re-inits the window): make sure
            # everything is still there, and keep the focus where it was.
            self._reapply()
            return
        self._inited = True
        self._apply_model(self._model(self.state))
        self._default_focus()
        self._spawn(self._ahead_loop, "ahead")
        if self.state.finale:
            self._spawn(self._tick_loop, "countdown")

    def shutdown(self, wait: float = 2.0) -> None:
        """Stop the window's threads (call after doModal returns). Workers in
        the middle of a request finish it on their own; nothing is applied
        after this."""
        self._stop.set()
        self._moved.set()
        end = time.time() + wait
        for t in self._threads:
            if t is not threading.current_thread():
                t.join(max(0.0, end - time.time()))
        self._threads = []

    def _close(self, result=(CLOSED,)) -> None:
        self.result = result
        self._stop.set()
        self._moved.set()
        self.close()

    def _spawn(self, fn: Callable[[], None], name: str) -> None:
        def run():
            try:
                fn()
            except Exception as e:  # a worker must never take the window down
                util.log("{} failed: {!r}".format(name, e), xbmc.LOGERROR)
        t = threading.Thread(target=run, name="doomsday-" + name)
        t.daemon = True
        self._threads = [x for x in self._threads if x.is_alive()] + [t]
        t.start()

    def _sleep(self, seconds: float) -> bool:
        """Wait; True if the window closed or Kodi is quitting meanwhile."""
        end = time.time() + seconds
        while True:
            left = end - time.time()
            if left <= 0:
                return self._stop.is_set()
            if self._stop.wait(min(0.5, left)) or self._monitor.abortRequested():
                return True

    # -- properties ------------------------------------------------------------------

    def _model(self, state: PathState) -> bind.HomeModel:
        c = self.ctx
        return bind.home(state, c.layout, c.manifest, c.app.api, user=c.user, now=time.time(),
                         playlist=self._playlist_props(state), jump=util.setting_on(S_JUMP))

    def _settings_changed(self) -> None:
        """Down from the tabs follows its setting at once, not from the next visit."""
        if self._inited and not self._stop.is_set():
            self._update({ids.NEXT_STOP: bind.jump_target(self.state, self.ctx.layout, util.setting_on(S_JUMP))})

    def _set(self, changed: Dict[str, str]) -> None:
        """Set properties (lock held). dd.ready goes last so the loading overlay
        lifts only once everything else is in place."""
        ready = changed.get(ids.READY)
        for k, v in changed.items():
            if k != ids.READY:
                self.setProperty(k, v)
                self._applied[k] = v
        if ready is not None:
            self.setProperty(ids.READY, ready)
            self._applied[ids.READY] = ready

    def _apply_model(self, model: bind.HomeModel) -> None:
        with self._lock:
            self._full = dict(model.props)
            self._set(bind.diff(self._applied, self._full))
            self._apply_progress(model.progress)
            self._apply_faces(model.faces)

    def _apply_progress(self, progress: Dict[int, int]) -> None:
        for cid, pct in progress.items():
            if self._progress.get(cid, 0) == pct:
                # Progress controls start at 0: a 0 we never changed needs no call
                # (and the skin may not even have a bar on that stop).
                self._progress[cid] = pct
                continue
            self._progress[cid] = pct
            try:
                self.getControl(cid).setPercent(pct)
            except (RuntimeError, TypeError, AttributeError):
                pass

    def _apply_faces(self, faces: Dict[int, List[bind.Face]]) -> None:
        for c, new in faces.items():
            old = self._faces.get(c)
            if old == new or (not new and not old):
                # Nothing to change (a chapter without debuts has no list in the skin).
                self._faces[c] = new
                continue
            try:
                ctl = self.getControl(ids.chapter_faces(c))
            except (RuntimeError, TypeError):
                self._faces[c] = new
                continue
            if old is not None and bind.same_faces(old, new) and ctl.size() == len(new):
                # Same people: update in place so a focused list keeps its position.
                for i, f in enumerate(new):
                    if old[i] != f:
                        detail.update_face_item(ctl.getListItem(i), f)
            else:
                ctl.reset()
                if new:
                    ctl.addItems(detail.face_items(new))
            self._faces[c] = new

    def _reapply(self) -> None:
        with self._lock:
            if self.getProperty(ids.READY) != "1":
                # Properties normally survive a re-init; if they didn't, set them all again.
                applied, self._applied = self._applied, {}
                self._set(applied)
            # A fullscreen video freed this window's textures.
            self._loaded = set(bind.near_rows(self._rows, self._row))
            self._moved.set()
            progress, self._progress = self._progress, {}
            self._apply_progress(progress)
            faces, self._faces = self._faces, {}
            for c, f in faces.items():
                if not f:
                    continue
                try:
                    if self.getControl(ids.chapter_faces(c)).size() == len(f):
                        self._faces[c] = f      # still there: leave the list alone
                except (RuntimeError, TypeError):
                    self._faces[c] = f
            self._apply_faces(faces)
        # Kodi re-applies the skin's default control on re-init; put the focus
        # back where the user left it.
        target = self._user_focus
        if target and self._focused() != target and self._focus_survives(target):
            self._focus(target, tries=5)

    # -- focus, and loading ahead -------------------------------------------------------

    def _focused(self) -> int:
        try:
            return self.getFocusId()
        except (RuntimeError, TypeError):
            return 0

    def _default_focus(self) -> None:
        p = self._full
        tabs = self.ctx.tabs
        if self.ctx.focus_tab and self.ctx.route in tabs[:MAX_TABS]:
            target = ids.TAB_BASE + tabs.index(self.ctx.route)
        elif p.get(ids.HERO_PLAY):
            target = ids.BTN_PLAY
        elif not p.get(ids.HERO_EMPTY):
            target = ids.BTN_DETAILS
        else:
            target = ids.TAB_BASE  # CONTRACT.md: the first tab
        if not self._focus(target) and target != ids.TAB_BASE:
            self._focus(ids.TAB_BASE)

    def _focus(self, control_id: int, tries: int = 10) -> bool:
        ok = detail.focus_control(self, control_id, tries)
        if ok:
            self._user_focus = control_id
            self._follow_focus(control_id)
        return ok

    def _follow_focus(self, control_id: int) -> None:
        # Runs on every move, also with the key held: no Kodi calls here, each
        # would wait for the frame being drawn.
        if not control_id:
            return
        row = bind.row_of(control_id, self._rows)
        if row != self._row:
            self._row = row
            self._loaded.update(bind.near_rows(self._rows, row))
            self._moved.set()

    def _next_to_load(self) -> int:
        """The nearest row that hasn't been shown yet, those below first; -1 when all have."""
        todo = [i for i in range(len(self._rows)) if i not in self._loaded]
        return min(todo, key=lambda i: (abs(i - self._row), i < self._row)) if todo else -1

    def _ahead_loop(self) -> None:
        """While the focus rests, switch the other rows on one after the other,
        out of sight, so that their textures are loaded before they are needed."""
        pause = FIRST_LOAD_S
        while not self._stop.is_set() and not self._monitor.abortRequested():
            if self._moved.wait(pause):
                self._moved.clear()
                pause = SETTLE_S
                continue
            if xbmc.getCondVisibility("VideoPlayer.IsFullscreen"):
                pause = SETTLE_S
                continue
            row = self._next_to_load()
            self._loaded.add(row)
            self._update({ids.LOAD: str(row) if row >= 0 else ""})
            pause = ROW_LOAD_S if row >= 0 else IDLE_S

    def onFocus(self, control_id: int) -> None:
        self._follow_focus(control_id)

    # -- remote ------------------------------------------------------------------------

    def onAction(self, action) -> None:
        """Kodi has already moved the focus (the skin's navigation) when this runs.
        The key map is in kodi/CONTRACT.md ("Remote keys")."""
        aid = action.getId()
        if aid in MOVE_ACTIONS:
            self._user_focus = self._focused() or self._user_focus
        if aid in PLAYER_KEYS and xbmc.getCondVisibility("Player.HasVideo"):
            return  # the player's keys keep their meaning while a video plays
        if aid in BACK_ACTIONS:
            self._back()
        elif aid == xbmcgui.ACTION_CONTEXT_MENU:
            self._context_menu()
        elif aid == xbmcgui.ACTION_SHOW_INFO:
            cid = self._focused()
            node = self._node_for_control(cid)
            if node:
                self._detail(node)
            elif cid == ids.FINALE_BTN:
                self._finale_info()
        elif aid in PLAY_ACTIONS:
            self._play_key()
        elif aid in PREV_CHAPTER or aid in NEXT_CHAPTER:
            self._jump(-1 if aid in PREV_CHAPTER else 1)
        elif aid in (ACTION_MOVE_LEFT, ACTION_MOVE_RIGHT) and self._on_road():
            # Stops and header buttons have no horizontal neighbours: Left/Right jump chapters.
            self._jump(-1 if aid == ACTION_MOVE_LEFT else 1)
        elif aid in MOVE_ACTIONS:
            self._follow_focus(self._focused())

    def onClick(self, control_id: int) -> None:
        cid = control_id
        self._user_focus = cid
        if cid == ids.BTN_PLAY:
            nu = logic.next_up(self.state)
            if nu and nu.item_id:
                self._play(nu)
        elif cid == ids.BTN_DETAILS:
            feat = logic.featured(self.state)
            if feat:
                self._detail(feat)
        elif cid == ids.BTN_ONMAP:
            self._focus_on_map()
        elif ids.TAB_BASE <= cid < ids.TAB_BASE + MAX_TABS:
            self._switch_route(cid - ids.TAB_BASE)
        elif cid == ids.BTN_PLAYLIST:
            self._sync_playlist()
        elif cid == ids.BTN_PLAYROUTE:
            self._play_route()
        elif cid == ids.BTN_OPTIONS:
            self._options()
        elif cid == ids.FINALE_BTN:
            self._finale_info()
        elif ids.stop_index(cid) >= 0 or ids.chapter_index(cid) >= 0:
            c = ids.chapter_index(cid)
            if c >= 0 and cid == ids.chapter_button(c):
                chapters = self.ctx.layout.get("chapters") or []
                if c < len(chapters):
                    self._focus(ids.stop_button(int(chapters[c]["offset"])), tries=3)
                return
            node = self._node_for_control(cid)
            if node:
                self._detail(node)

    def _node_for_control(self, cid: int) -> Optional[NodeState]:
        n = ids.stop_index(cid)
        if n >= 0:
            stops = self.ctx.layout.get("stops") or []
            return self.state.node(stops[n]["key"]) if n < len(stops) else None
        c = ids.chapter_index(cid)
        if c >= 0 and cid == ids.chapter_faces(c):
            try:
                item = self.getControl(cid).getSelectedItem()
            except (RuntimeError, TypeError):
                return None
            return self.state.node(item.getProperty(ids.FACE_KEY)) if item else None
        if cid in (ids.BTN_DETAILS, ids.BTN_PLAY, ids.BTN_ONMAP):
            return logic.featured(self.state)
        return None

    def _on_road(self) -> bool:
        cid = self._focused()
        c = ids.chapter_index(cid)
        return ids.stop_index(cid) >= 0 or (c >= 0 and cid == ids.chapter_button(c))

    def _tab_id(self) -> int:
        tabs = self.ctx.tabs
        if self.ctx.route in tabs[:MAX_TABS]:
            return ids.TAB_BASE + tabs.index(self.ctx.route)
        return ids.TAB_BASE

    # -- remote --------------------------------------------------------------------------

    def _back(self) -> None:
        """Back on the map returns to the route tabs; Back at the top leaves Doomsday."""
        if bind.on_map(self._focused()) and self._focus(self._tab_id(), tries=3):
            return
        self._close((CLOSED,))

    def _jump(self, step: int) -> None:
        """Previous (-1) / next (+1) chapter header."""
        target = bind.chapter_jump(self._focused(), self.ctx.layout, step, bool(self.ctx.layout.get("finale")))
        if target == ids.CONTROLS_ROW:
            target = self._tab_id()
        if target:
            self._focus(target, tries=5)

    def _play_key(self) -> None:
        cid = self._focused()
        if cid == ids.FINALE_BTN:
            node = self._finale_node()
            if node is not None:
                self._play(node)
            return
        node = self._node_for_control(cid)
        if node is not None:
            self._play(node)

    def _context_menu(self) -> None:
        """On a stop, a face or the hero: that title's actions; anywhere else: the options."""
        node = self._node_for_control(self._focused())
        if node is None:
            self._options()
        else:
            self._title_menu(node)

    # -- actions -----------------------------------------------------------------------

    def _actions(self, node: NodeState, in_detail: bool = False) -> List[actions.Action]:
        f = self.ctx.features
        return actions.title_actions(node, in_library=self._in_library(node),
                                     can_play=self.ctx.playback is not None, in_detail=in_detail,
                                     can_mark_seen=f.can_mark_seen, can_request=f.can_request)

    def _title_menu(self, node: NodeState) -> None:
        acts = self._actions(node)
        i = xbmcgui.Dialog().contextmenu(actions.labels(acts))
        if 0 <= i < len(acts):
            self._do(node, acts[i][0])

    def _do(self, node: NodeState, action: str) -> None:
        if action == actions.PLAY:
            self._play(node)
        elif action == actions.PLAY_FROM_START:
            self._play(node, from_start=True)
        elif action == actions.CHOOSE_EPISODE:
            self._play(node, episodes=True)
        elif action == actions.ROUTE_FROM_HERE:
            self._play_route(node)
        elif action in (actions.MARK_WATCHED, actions.MARK_UNWATCHED):
            self._mark(node, action == actions.MARK_WATCHED)
        elif action == actions.OPEN_IN_LIBRARY:
            self._open_in_library(node)
        elif action in (actions.SEEN, actions.UNSEEN):
            self._seen(node, action == actions.SEEN)
        elif action == actions.REQUEST:
            self._request(node)
        elif action == actions.DETAILS:
            self._detail(node)
        elif action == actions.OPTIONS:
            self._options()

    def _detail(self, node: NodeState) -> bool:
        """The title's sheet; carries out what was chosen there. False when the
        sheet was closed without a choice. Back from its episode list opens
        the sheet again."""
        focus = 0
        while True:
            model = bind.detail(node, self.state, self.ctx.manifest, self.ctx.app.api)
            choice = detail.show(model, self._actions(node, in_detail=True), self._next_episode_job(node, model),
                                 focus)
            if not choice:
                return False
            if choice == actions.CHOOSE_EPISODE and self._play(node, episodes=True) is None:
                focus = ids.D_EPISODES
                continue
            if choice != actions.CHOOSE_EPISODE:
                self._do(node, choice)
            return True

    def _next_episode_job(self, node: NodeState, model: bind.DetailModel) -> Optional[Callable[[], Dict[str, str]]]:
        """For a series with episodes left: work for the sheet to run once it is
        open, adding the episode WATCH plays to its episode line."""
        eps = node.episodes
        if not (node.type == "tv" and node.owned and model.props.get(ids.D_EPSTEXT) and eps
                and eps.watched < eps.owned):
            return None
        app = self.ctx.app

        def job() -> Dict[str, str]:
            ep = next_episode(app.api.episodes(node.item_id, app.session.user_id), node.seasons)
            return {ids.D_EPSTEXT: bind.detail_eps_text(node, ep)}
        return job

    def _in_library(self, node: NodeState) -> bool:
        """Jellyfin for Kodi synced the title into Kodi's library (read-only lookup)."""
        if not node.owned:
            return False
        try:
            from ..playback.player import library_item
            return library_item(node.item_id) is not None
        except Exception as e:  # never let a lookup problem break a menu
            util.log("library lookup failed: {!r}".format(e), xbmc.LOGWARNING)
            return False

    def _play(self, node: NodeState, episodes: bool = False, from_start: bool = False) -> Optional[bool]:
        """True if playback started, None if the user backed out of the episode list."""
        pb = self.ctx.playback
        if pb is None:
            util.notify("Playback isn’t available in this build.")
            return False
        try:
            if episodes:
                return pb.choose_episode(node)
            return pb.play(node, resume=True, from_start=from_start)
        except Exception as e:
            util.log("playback failed for {}: {!r}".format(node.key, e), xbmc.LOGERROR)
            util.notify("Couldn’t start {}.".format(node.title), icon=xbmcgui.NOTIFICATION_ERROR)
            return False

    def _play_route(self, node: Optional[NodeState] = None) -> None:
        """PLAY ROUTE (node None): from the up-next title, leaving out what is
        watched. Play route from here: from `node`, everything owned."""
        pb = self.ctx.playback
        if pb is None:
            util.notify("Playback isn’t available in this build.")
            return
        st = self.state
        if node is None:
            start, skip_watched = logic.next_up(st), True
            if start is None:
                owned = [n for n in st.nodes if n.owned]
                if not owned:
                    util.notify(bind.PL_NOTHING_OWNED)
                    return
                if not xbmcgui.Dialog().yesno("Doomsday", "You’ve watched everything on this route that’s in your "
                                                          "library. Play it again from the start?",
                                              nolabel="Close", yeslabel="Play"):
                    return
                start, skip_watched = owned[0], False
        else:
            if not node.owned:
                util.notify("{} isn’t in your Jellyfin library yet.".format(node.title))
                return
            start, skip_watched = node, False
        try:
            with busy():
                res = pb.play_route(st.nodes, start.key, skip_watched)
        except Exception as e:
            util.log("play route failed: {!r}".format(e), xbmc.LOGERROR)
            util.notify("Couldn’t start the route.", icon=xbmcgui.NOTIFICATION_ERROR)
            return
        if res is None:
            return
        if not res.started:
            if res.skipped:
                xbmcgui.Dialog().ok("Doomsday", "None of these titles can play in Kodi yet.[CR]Let Jellyfin for Kodi "
                                                "finish syncing your library, then try again.")
            else:
                util.notify("Nothing left to play on this route from {}.".format(start.title))
            return
        util.notify(res.summary, 6000)

    def _mark(self, node: NodeState, watched: bool) -> None:
        """Mark watched / unwatched on the server (a series: each episode of its
        seasons, after a confirm), then refresh the map in place."""
        app = self.ctx.app
        uid = app.session.user_id
        lib = library.LibraryApi(app.client)
        try:
            if node.type == "tv":
                with busy():
                    eps = app.api.episodes(node.item_id, uid)
                targets = library.episodes_to_mark(eps, node.seasons, watched)
                if not targets:
                    util.notify("{} is already {}.".format(library.series_name(node),
                                                          "watched" if watched else "unwatched"))
                    self._spawn(lambda: self.refresh(silent=True), "refresh")
                    return
                # Opens on Mark: the user has just chosen this action.
                if not ask("Doomsday", library.confirm_text(node, len(targets), watched),
                           nolabel="Cancel", yeslabel="Mark"):
                    return
                item_ids = [str(e["Id"]) for e in targets]
            else:
                item_ids = [str(node.item_id)]
            with busy():
                failed = lib.set_played_all(item_ids, uid, watched)
                self.refresh(silent=True)
        except HttpError as e:
            util.log("marking {} failed: {}".format(node.key, e), xbmc.LOGWARNING)
            util.notify(describe_error(e, app.session.borrowed), icon=xbmcgui.NOTIFICATION_ERROR)
            # Some episodes may have been marked before the connection dropped.
            self._spawn(lambda: self.refresh(silent=True), "refresh")
            return
        util.log("marked {} {} ({} of {} refused)".format(node.key, "watched" if watched else "unwatched",
                                                          len(failed), len(item_ids)))
        if node.type == "tv":
            util.notify(library.done_text(node, watched, len(failed)),
                        icon=xbmcgui.NOTIFICATION_WARNING if failed else xbmcgui.NOTIFICATION_INFO)
        elif failed:
            util.notify("The server didn’t mark {} {}.".format(node.title, "watched" if watched else "unwatched"),
                        icon=xbmcgui.NOTIFICATION_WARNING)
        else:
            util.notify("Marked {} {}.".format(node.title, "watched" if watched else "unwatched"), 2500)

    def _seen(self, node: NodeState, watched: bool) -> None:
        """Mark a title watched by hand (seen outside Jellyfin), or take the mark
        back. The server counts it on every route the title is on."""
        app = self.ctx.app
        try:
            with busy():
                app.api.mark_seen(self.ctx.pack.id, node.key, watched)
                self.refresh(silent=True)
        except HttpError as e:
            util.log("marking {} seen={} failed: {}".format(node.key, watched, e), xbmc.LOGWARNING)
            util.notify(describe_error(e, app.session.borrowed), icon=xbmcgui.NOTIFICATION_ERROR)
            return
        util.log("marked {} {}".format(node.key, "seen elsewhere" if watched else "not seen"))
        util.notify("Marked {} watched.".format(node.title) if watched
                    else "{} is no longer marked watched.".format(node.title), 2500)

    def _request(self, node: NodeState) -> None:
        """Where the title stands in Seerr; if it can be requested, offer to."""
        app = self.ctx.app
        try:
            with busy():
                status = app.api.request_status(self.ctx.pack.id, node.key)
        except HttpError as e:
            util.log("Seerr lookup for {} failed: {}".format(node.key, e), xbmc.LOGWARNING)
            util.notify(describe_error(e, app.session.borrowed), icon=xbmcgui.NOTIFICATION_ERROR)
            return
        if status.requestable:
            text = "Request {} in Seerr?".format(node.title)
            if status.state != "None":
                text = actions.seerr_text(node.title, status) + "[CR][CR]" + text
            if not ask("Doomsday", text, nolabel="Cancel", yeslabel=actions.request_label(status)):
                return
            try:
                with busy():
                    status = app.api.request(self.ctx.pack.id, node.key)
            except HttpError as e:
                util.log("Seerr request for {} failed: {}".format(node.key, e), xbmc.LOGWARNING)
                util.notify("Couldn't send the request. Try again.", icon=xbmcgui.NOTIFICATION_ERROR)
                return
            util.log("requested {} in Seerr: {}".format(node.key, status.state))
        xbmcgui.Dialog().ok("Doomsday", actions.seerr_text(node.title, status))

    def _save_collection(self) -> None:
        c = self.ctx
        try:
            with busy():
                result = c.app.api.sync_collection(c.pack.id, c.route)
        except HttpError as e:
            util.log("collection sync failed: {}".format(e), xbmc.LOGWARNING)
            util.notify(describe_error(e, c.app.session.borrowed), icon=xbmcgui.NOTIFICATION_ERROR)
            return
        text = bind.collection_done_text(result)
        util.notify(text or "Nothing on this route is in your library yet.", 5000)

    def _open_in_library(self, node: NodeState) -> None:
        pb = self.ctx.playback
        if pb is None:
            util.notify("Playback isn’t available in this build.")
            return
        try:
            pb.open_in_library(node)
        except Exception as e:
            util.log("open in library failed for {}: {!r}".format(node.key, e), xbmc.LOGERROR)

    def _focus_on_map(self) -> None:
        node = logic.next_up(self.state) or logic.featured(self.state)
        n = bind.stop_of_key(self.ctx.layout, node.key if node else None)
        if n < 0:
            util.notify("That title isn’t on this map yet. Check for a new build.")
            return
        self._focus(ids.stop_button(n))

    def _switch_route(self, i: int) -> None:
        tabs = self.ctx.tabs
        if i >= len(tabs) or tabs[i] == self.ctx.route:
            return
        rid = tabs[i]
        if rid not in [r.id for r in self.ctx.pack.routes]:
            util.notify("Your server doesn’t have that route.")
            return
        try:
            with busy():
                state = self.ctx.app.api.route(self.ctx.pack.id, rid)
                # Parse the next window's XML now, so the gap between closing
                # this window and opening that one stays a frame or two.
                try:
                    nxt = new_window(rid)
                except Exception as e:  # Kodi raises RuntimeError for a missing or broken XML
                    util.log("no window for route {}: {!r}".format(rid, e), xbmc.LOGWARNING)
                    nxt = None
        except HttpError as e:
            util.log("route {} failed: {}".format(rid, e), xbmc.LOGWARNING)
            util.notify(describe_error(e, self.ctx.app.session.borrowed), icon=xbmcgui.NOTIFICATION_ERROR)
            return
        if nxt is None:
            util.notify("This build has no map for that route. Check for a new build.")
            return
        self._close((ROUTE, rid, state, nxt))

    def _finale_node(self) -> Optional[NodeState]:
        """The finale as a playable title once the server has it in the library (Finale.item_id)."""
        fin = self.state.finale
        item_id = getattr(fin, "item_id", None) if fin else None
        if not item_id:
            return None
        try:
            year = int(str(fin.release_date)[:4])
        except ValueError:
            year = 0
        return NodeState(key="finale", title=fin.title, year=year, type=fin.type or "movie", tmdb=int(fin.tmdb or 0),
                         status=OWNED, item_id=str(item_id))

    def _finale_info(self) -> None:
        fin = self.state.finale
        if not fin:
            return
        try:
            when = fin.release_word + " " + cdown.format_date(fin.release_date)
            days = cdown.days_until(fin.release_date)
            out = cdown.released(fin.release_date)
        except (AttributeError, TypeError, ValueError):  # no date yet (or null)
            when, days, out = "", None, False
        if days is None:
            line = "Release date not announced yet."
        elif days > 0:
            line = "{} {} to go.".format(days, "day" if days == 1 else "days")
        else:
            line = "Out now." if out else "Out tomorrow."
        text = "{}[CR]{}".format(when, line) if when else line
        node = self._finale_node()
        if node is not None and self.ctx.playback is not None:
            text = "{}[CR]It’s in your library.".format(text)
            if xbmcgui.Dialog().yesno(fin.title, text, nolabel="Close", yeslabel="Play"):
                self._play(node)
            return
        xbmcgui.Dialog().ok(fin.title, text)

    # -- refresh -----------------------------------------------------------------------

    def refresh(self, silent: bool = True) -> bool:
        """Fetch the route again and apply only what changed (focus stays put).
        Blocking: call from a worker thread, or from a callback inside busy()."""
        with self._fetch_lock:
            try:
                state = self.ctx.app.api.route(self.ctx.pack.id, self.ctx.route)
            except HttpError as e:
                util.log("refresh failed: {}".format(e), xbmc.LOGWARNING)
                if not silent:
                    util.notify(describe_error(e, self.ctx.app.session.borrowed), icon=xbmcgui.NOTIFICATION_ERROR)
                return False
            if self._stop.is_set():
                return False
            self.state = state
            self._apply_model(self._model(state))
        if not self._focus_survives(self._focused() or self._user_focus):
            self._default_focus()
        return True

    def _focus_survives(self, cid: int) -> bool:
        """False when a refresh hid the focused control (the hero buttons
        depend on our properties; everything else stays)."""
        p = self._full
        if cid == ids.BTN_PLAY:
            return bool(p.get(ids.HERO_PLAY))
        if cid == ids.BTN_DETAILS:
            return not p.get(ids.HERO_EMPTY)
        if cid == ids.BTN_ONMAP:
            return p.get(ids.HERO_TAG) in ("upnext", "continue")
        if cid == ids.BTN_PLAYROUTE:
            return not p.get(ids.HERO_EMPTY)
        return bool(cid)

    def on_playback_stopped(self) -> None:
        """Playback we started has ended (called on Kodi's player thread)."""
        if self._stop.is_set():
            return

        def later():
            waited = 0
            for at in REFRESH_AFTER_PLAYBACK:
                if self._sleep(at - waited):
                    return
                waited = at
                self.refresh(silent=True)
        self._spawn(later, "after-playback")

    # -- countdown ---------------------------------------------------------------------

    def _tick_loop(self) -> None:
        while True:
            # Wake just after the next whole second; closing the window wakes it at once.
            if self._stop.wait(1.0 - (time.time() % 1.0) + 0.01) or self._monitor.abortRequested():
                return
            if xbmc.getCondVisibility("VideoPlayer.IsFullscreen"):
                continue
            now = time.time()
            self._tick(now)
            if bind.countdown_over(self.state.finale, now):
                return  # OUT NOW: nothing on the page changes any more

    def _tick(self, now: float) -> None:
        self._update(bind.countdown(self.state.finale, self.ctx.manifest, now))

    def _update(self, props: Dict[str, str]) -> None:
        with self._lock:
            if self._stop.is_set():
                return
            self._full.update(props)
            self._set({k: v for k, v in props.items() if self._applied.get(k) != v})

    # -- playlist ----------------------------------------------------------------------

    def _playlist_props(self, state: PathState) -> Dict[str, str]:
        return bind.playlist_props(state.progress.owned, busy=self._pl_busy, result=self._pl_result,
                                   error=self._pl_error)

    def _show_playlist(self) -> None:
        self._update(self._playlist_props(self.state))

    def _sync_playlist(self) -> None:
        if self._pl_busy:
            return
        if self.state.progress.owned <= 0:
            self._pl_error = False
            self._show_playlist()
            return
        self._pl_busy = True
        self._pl_error = False
        self._show_playlist()
        c = self.ctx

        def work():
            try:
                self._pl_result = c.app.api.sync_playlist(c.pack.id, c.route)
                self._pl_error = False
            except HttpError as e:
                util.log("playlist sync failed: {}".format(e), xbmc.LOGWARNING)
                self._pl_error = True
            finally:
                self._pl_busy = False
            if not self._stop.is_set():
                self._show_playlist()
                done = bind.playlist_done_text(self._pl_result) if not self._pl_error else ""
                if done:
                    util.notify(done, 5000)
        self._spawn(work, "playlist")

    # -- options -----------------------------------------------------------------------

    def _options(self) -> None:
        missing = logic.missing(self.state)
        menu = [("refresh", "Refresh"), ("missing", "Not in your library ({})".format(len(missing)))]
        if self.ctx.features.can_manage_collections:
            menu.append(("collection", "Save as collection"))
        menu += [("check", "Connection check"), ("update", "Check for a new build"), ("settings", "Settings"),
                 ("signout", "Sign out")]
        i = xbmcgui.Dialog().select(actions.OPTIONS_HEADING, [label for _, label in menu])
        choice = menu[i][0] if 0 <= i < len(menu) else None
        if choice == "refresh":
            with busy():
                ok = self.refresh(silent=False)
            if ok:
                util.notify("Up to date.", 2000)
        elif choice == "missing":
            self._missing(missing)
        elif choice == "collection":
            self._save_collection()
        elif choice == "check":
            from . import check
            check.run()
        elif choice == "update":
            from . import updates
            updates.check_now()
        elif choice == "settings":
            xbmc.executebuiltin("Addon.OpenSettings({})".format(util.ADDON_ID))
        elif choice == "signout":
            self._sign_out()

    def _missing(self, missing: List[NodeState]) -> None:
        """The titles not in the library; closing a title's sheet comes back
        to the list, on the same row."""
        if not missing:
            xbmcgui.Dialog().ok("Doomsday", "Everything on this route is in your library.")
            return
        items = []
        for n in missing:
            li = xbmcgui.ListItem(label=n.title, label2="{}{}".format(n.year, " · Series" if n.type == "tv" else ""))
            li.setArt({"thumb": self.ctx.app.api.poster(n, bind.POSTER_W)})
            items.append(li)
        at = 0
        while True:
            i = xbmcgui.Dialog().select("Not in your library yet", items, preselect=at, useDetails=True)
            if not 0 <= i < len(missing) or self._detail(missing[i]):
                return
            at = i

    def _sign_out(self) -> None:
        s = self.ctx.app.session
        if s.borrowed:
            xbmcgui.Dialog().ok("Doomsday", "Doomsday uses Jellyfin for Kodi’s sign-in.[CR]"
                                            "Sign out in Jellyfin for Kodi to use a different account.")
            return
        if not xbmcgui.Dialog().yesno("Doomsday", "Sign out of {}?".format(s.server_name or s.server)):
            return
        self.ctx.app.sign_out()
        self._close((SIGN_OUT,))
