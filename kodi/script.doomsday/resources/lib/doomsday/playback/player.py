"""Playing a node from Doomsday.

Movies play the node's item; series nodes play the next episode inside the
node's seasons (api.doomsday.next_episode), or one the user picks. The item is
opened as the Kodi library item Jellyfin for Kodi synced (looked up read-only
in its jellyfin.db), so that add-on reports progress and watched state to
Jellyfin as for any library playback. Items it has not synced go through its
own play route (plugin://plugin.video.jellyfin/?mode=play&id=...). Without
Jellyfin for Kodi there is nothing to play with yet: this version does not
stream by itself.

When playback we started stops or ends, `on_stopped` is called (once per
playback, after a short settle so a queued next item counts as the same
viewing). It runs on a background thread. Playback we did not start is ignored.
"""

import os
import threading
import time
from typing import TYPE_CHECKING, Any, Callable, Dict, List, Optional

import xbmc
import xbmcgui

from ..api.doomsday import next_episode
from ..api.http import HttpError
from ..core.models import MISSING, NodeState
from ..kodi import util
from . import jf4k

if TYPE_CHECKING:  # pragma: no cover
    from ..ui.app import App

SETTLE_S = 2.0    # after a stop, wait this long before reporting it (a queued item may start)
CHAIN_S = 15.0    # playback starting this soon after ours ended continues ours (playlist, Up Next)
ARM_S = 120.0     # how long a play request waits for its playback to start
TICKS_PER_S = 10_000_000


class Tracker:
    """Which playback is ours. Pure state, fed by the player callbacks.

    * arm() when we ask Kodi to play; the next start is ours.
    * A stop or end of ours (or of an armed request that never started, e.g.
      the file failed to open or the user stopped it before the picture came
      up) returns a generation to settle; settle(gen) is True when nothing of
      ours started since, and the caller then reports the stop.
    * A stop while something is still playing is not an end of viewing
      (playlist moving on, or the previous video making way for ours).
    * If something else was playing when we armed, its stop may arrive before
      our start: the first such stop is ignored.
    """

    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self._lock = threading.Lock()
        self._clock = clock
        self.armed_until = 0.0
        self.ignore_stops = 0
        self.ours = False
        self.chain_until = 0.0
        self.gen = 0

    def arm(self, playing_now: bool = False) -> None:
        with self._lock:
            self.armed_until = self._clock() + ARM_S
            self.ignore_stops = 1 if playing_now else 0

    def disarm(self) -> None:
        with self._lock:
            self.armed_until = 0.0
            self.ignore_stops = 0

    @property
    def armed(self) -> bool:
        return self._clock() < self.armed_until

    def started(self) -> bool:
        """A playback started. True if it is ours."""
        with self._lock:
            now = self._clock()
            if self.ours or now < self.armed_until or now < self.chain_until:
                self.ours = True
                self.armed_until = 0.0
                self.chain_until = 0.0
                self.ignore_stops = 0
                self.gen += 1
                return True
            return False

    def stopped(self, ended: bool = False, playing_now: bool = False) -> Optional[int]:
        """A playback stopped (ended=True when it ran to the end). Returns a
        generation to settle if this may be the end of our viewing."""
        with self._lock:
            now = self._clock()
            if playing_now:
                return None
            if self.ours:
                self.ours = False
                self.chain_until = now + CHAIN_S if ended else 0.0
                return self.gen
            if now < self.armed_until:
                if self.ignore_stops:
                    self.ignore_stops -= 1
                    return None
                self.armed_until = 0.0
                return self.gen
            return None

    def settle(self, gen: int) -> bool:
        with self._lock:
            return self.gen == gen and not self.ours


class _Player(xbmc.Player):
    def __init__(self, owner: "Playback"):
        super().__init__()
        self.owner: Optional["Playback"] = owner

    def _start(self) -> None:
        o = self.owner
        if o is not None:
            o._on_start(self.isPlaying())

    def _stop(self, ended: bool) -> None:
        o = self.owner
        if o is not None:
            o._on_stop(ended, self.isPlaying())

    def onPlayBackStarted(self) -> None:
        self._start()

    def onAVStarted(self) -> None:
        self._start()

    def onPlayBackStopped(self) -> None:
        self._stop(False)

    def onPlayBackEnded(self) -> None:
        self._stop(True)

    def onPlayBackError(self) -> None:
        self._stop(False)


def episode_list(episodes: List[Dict[str, Any]], seasons: Optional[List[int]]) -> List[Dict[str, Any]]:
    """The node's episodes in order: same filter as api.doomsday.next_episode
    (the node's seasons; without seasons, everything but specials)."""
    def season(e):
        return int(e.get("ParentIndexNumber") or 0)

    eps = [e for e in episodes if (season(e) in seasons if seasons else season(e) > 0)]
    eps.sort(key=lambda e: (season(e), int(e.get("IndexNumber") or 0)))
    return eps


def episode_label(e: Dict[str, Any]) -> str:
    return "S{}E{} · {}".format(e.get("ParentIndexNumber") or 0, e.get("IndexNumber") or 0,
                                e.get("Name") or "Episode")


def _played(e: Dict[str, Any]) -> bool:
    return bool((e.get("UserData") or {}).get("Played"))


def _position_s(data: Optional[Dict[str, Any]]) -> Optional[float]:
    if not data:
        return None
    ticks = (data.get("UserData") or {}).get("PlaybackPositionTicks")
    try:
        return max(0.0, float(ticks or 0) / TICKS_PER_S)
    except (TypeError, ValueError):
        return None


class Playback:
    def __init__(self, app: "App", on_stopped: Callable[[], None]):
        self.app = app
        self.on_stopped: Optional[Callable[[], None]] = on_stopped
        self.tracker = Tracker()
        self._timers: List[threading.Timer] = []
        self._lock = threading.Lock()
        self._player: Optional[_Player] = _Player(self)

    # -- public ----------------------------------------------------------------

    def play(self, node: NodeState, resume: bool = True) -> bool:
        """Play the node (next episode for a series). False if nothing started."""
        if not self._playable(node):
            return False
        try:
            if node.type == "tv":
                eps = self.app.api.episodes(node.item_id, self.app.session.user_id)
                ep = next_episode(eps, node.seasons)
                if not ep or not ep.get("Id"):
                    self._no_episodes(node)
                    return False
                return self._play_item(str(ep["Id"]), "{} {}".format(node.title, episode_label(ep)), resume, ep)
            return self._play_item(str(node.item_id), node.title, resume, None)
        except HttpError as e:
            self._server_problem(node, e)
            return False

    def choose_episode(self, node: NodeState) -> bool:
        """Pick an episode of the node's seasons, then play it."""
        if not self._playable(node):
            return False
        if node.type != "tv":
            return self.play(node)
        try:
            eps = episode_list(self.app.api.episodes(node.item_id, self.app.session.user_id), node.seasons)
        except HttpError as e:
            self._server_problem(node, e)
            return False
        if not eps:
            self._no_episodes(node)
            return False
        nxt = next_episode(eps, node.seasons)
        tick = os.path.join(util.ADDON_PATH, "resources", "skins", "Default", "media", "ui", "seal.png")
        tick = tick if os.path.exists(tick) else ""
        items = []
        for e in eps:
            if _played(e):
                status = "Watched"
            elif (_position_s(e) or 0) > 0:
                status = "In progress"
            else:
                status = ""
            li = xbmcgui.ListItem(label=episode_label(e), label2=status)
            if status == "Watched" and tick:
                li.setArt({"icon": tick, "thumb": tick})
            items.append(li)
        pre = eps.index(nxt) if nxt in eps else 0
        heading = node.title
        if node.seasons and "season" not in heading.lower():  # pack titles often say "(Season 1)"
            heading += " · Season " + ", ".join(str(s) for s in node.seasons)
        i = xbmcgui.Dialog().select(heading, items, preselect=pre, useDetails=True)
        if i < 0:
            return False
        e = eps[i]
        if not e.get("Id"):
            return False
        try:
            return self._play_item(str(e["Id"]), "{} {}".format(node.title, episode_label(e)), True, e)
        except HttpError as err:
            self._server_problem(node, err)
            return False

    def stop_listening(self) -> None:
        """Stop reporting playback (call when the window closes)."""
        with self._lock:
            self.on_stopped = None
            for t in self._timers:
                t.cancel()
            self._timers = []
            if self._player is not None:
                self._player.owner = None
            self._player = None

    # -- playing ----------------------------------------------------------------

    def _playable(self, node: Optional[NodeState]) -> bool:
        if node is None:
            return False
        if node.status == MISSING or not node.item_id:
            util.notify("{} isn't in your Jellyfin library yet.".format(node.title))
            return False
        return True

    def _play_item(self, item_id: str, label: str, resume: bool, data: Optional[Dict[str, Any]]) -> bool:
        player = self._player
        if player is None:
            return False
        jf4k_installed = util.has_addon(jf4k.JF4K_ID)
        found = jf4k.lookup(util.translate("special://database/jellyfin.db"), item_id)
        target = jf4k.player_item(found[0], found[1]) if found else None
        if target:
            self.tracker.arm(player.isPlaying())
            try:
                util.jsonrpc("Player.Open", {"item": target, "options": {"resume": bool(resume)}})
                util.log("playing {} from the Kodi library ({} {})".format(label, found[0], found[1]))
                return True
            except Exception as e:  # JSON-RPC error: Kodi doesn't have that library id (stale map?)
                self.tracker.disarm()
                util.log("Player.Open {} failed: {}".format(target, e), xbmc.LOGERROR)
                if not jf4k_installed:
                    xbmcgui.Dialog().ok("Doomsday", "Kodi couldn't play {}.[CR]Check that Jellyfin for Kodi has "
                                                    "finished syncing your library.".format(label))
                    return False
        if jf4k_installed:
            url = jf4k.plugin_url(item_id)
            start = self._resume_point(item_id, data) if resume else 0.0
            if start is not None:
                # Jellyfin for Kodi's play route starts here (0 = from the beginning).
                url += "&timestamp={}".format(int(start))
            self.tracker.arm(player.isPlaying())
            player.play(url)
            util.log("playing {} through Jellyfin for Kodi's play route: {}".format(label, url))
            return True
        util.log("cannot play {}: not in the Kodi library and Jellyfin for Kodi is not installed".format(label))
        xbmcgui.Dialog().ok("Doomsday", "{} isn't in Kodi's library, and Jellyfin for Kodi isn't installed.[CR]"
                                        "Doomsday plays your titles through Jellyfin for Kodi: install it from the "
                                        "Jellyfin repository and let it sync your libraries.".format(label))
        return False

    def _resume_point(self, item_id: str, data: Optional[Dict[str, Any]]) -> Optional[float]:
        """Seconds to resume from, from the server's own record; None if unknown."""
        pos = _position_s(data)
        if pos is not None:
            return pos
        try:
            item = self.app.client.get("/Items/{}".format(jf4k.normalize_id(item_id)),
                                       {"userId": self.app.session.user_id}, timeout=8)
        except HttpError:
            return None
        return _position_s(item if isinstance(item, dict) else None)

    def _no_episodes(self, node: NodeState) -> None:
        seasons = " season " + ", ".join(str(s) for s in node.seasons) if node.seasons else ""
        util.notify("No episodes of {}{} are in your library.".format(node.title, seasons))

    def _server_problem(self, node: NodeState, e: HttpError) -> None:
        util.log("playing {}: {}".format(node.title, e), xbmc.LOGWARNING)
        if e.status == 0:
            util.notify("Can't reach your Jellyfin server.", icon=xbmcgui.NOTIFICATION_WARNING)
        else:
            util.notify("The server couldn't list the episodes of {} ({}).".format(node.title, e.status),
                        icon=xbmcgui.NOTIFICATION_WARNING)

    # -- callbacks (Kodi's callback thread) ----------------------------------------

    def _on_start(self, playing_now: bool) -> None:
        if not playing_now and not self.tracker.armed and not self.tracker.ours:
            return
        if self.tracker.started():
            util.debug("our playback started")

    def _on_stop(self, ended: bool, playing_now: bool) -> None:
        gen = self.tracker.stopped(ended, playing_now)
        if gen is None:
            return
        t = threading.Timer(SETTLE_S, self._settled, (gen,))
        t.daemon = True
        with self._lock:
            if self.on_stopped is None:
                return
            self._timers = [x for x in self._timers if x.is_alive()] + [t]
        t.start()

    def _settled(self, gen: int) -> None:
        if not self.tracker.settle(gen):
            return
        cb = self.on_stopped
        if cb is None:
            return
        util.log("our playback stopped")
        try:
            cb()
        except Exception as e:  # never let a refresh problem kill Kodi's callback thread
            util.log("on_stopped failed: {!r}".format(e), xbmc.LOGERROR)
