"""Playing a node from Doomsday.

Movies play the node's item; series nodes play the next episode inside the
node's seasons (api.doomsday.next_episode), or one the user picks. The item is
opened as the Kodi library item Jellyfin for Kodi synced (looked up read-only
in its jellyfin.db), so that add-on reports progress and watched state to
Jellyfin as for any library playback. Items it has not synced go through its
own play route (plugin://plugin.video.jellyfin/?mode=play&id=...). Without
Jellyfin for Kodi there is nothing to play with yet: this version does not
stream by itself.

"Play route" (play_route) fills Kodi's video playlist with the route's
library items in order (playback/queue.py decides which) and starts it; the
first item resumes where it was left. open_in_library shows Kodi's own info
dialog for a title Jellyfin for Kodi synced.

When playback we started stops or ends, `on_stopped` is called (once per
playback, after a short settle so a queued next item counts as the same
viewing). It runs on a background thread. Playback we did not start is ignored.
"""

import os
import threading
import time
from typing import TYPE_CHECKING, Any, Callable, Dict, List, Optional, Sequence, Tuple

import xbmc
import xbmcgui

from ..api.doomsday import next_episode
from ..api.http import HttpError
from ..core.models import MISSING, NodeState
from ..kodi import util
from . import jf4k
from . import queue as rq

if TYPE_CHECKING:  # pragma: no cover
    from ..ui.app import App

VIDEO_PLAYLIST = 1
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

    def _start(self, av: bool = False) -> None:
        o = self.owner
        if o is not None:
            o._on_start(self.isPlaying(), av)

    def _stop(self, ended: bool) -> None:
        o = self.owner
        if o is not None:
            o._on_stop(ended, self.isPlaying())

    def onPlayBackStarted(self) -> None:
        self._start()

    def onAVStarted(self) -> None:
        self._start(av=True)

    def onPlayBackStopped(self) -> None:
        self._stop(False)

    def onPlayBackEnded(self) -> None:
        self._stop(True)

    def onPlayBackError(self) -> None:
        self._stop(False)


# The node's episodes in order (same filter as api.doomsday.next_episode: the
# node's seasons; without seasons, everything but specials), and their labels.
episode_list = rq.node_episodes
episode_label = rq.episode_label


def library_item(item_id: Optional[str]) -> Optional[Tuple[str, int]]:
    """(media_type, kodi id) of a Jellyfin item Jellyfin for Kodi synced into
    Kodi's library (movie, tvshow or episode), else None. Read-only lookup."""
    if not item_id:
        return None
    found = jf4k.lookup(util.translate("special://database/jellyfin.db"), item_id)
    if found and found[0] in LIBRARY_DETAILS:
        return found
    return None


# media type -> (JSON-RPC method, id parameter, result key, properties)
LIBRARY_DETAILS = {
    "movie": ("VideoLibrary.GetMovieDetails", "movieid", "moviedetails",
              ["title", "plot", "tagline", "year", "genre", "director", "writer", "studio", "mpaa", "runtime",
               "rating", "votes", "userrating", "cast", "art", "file", "premiered", "playcount", "resume",
               "uniqueid", "trailer", "country", "originaltitle", "dateadded", "lastplayed", "tag"]),
    "tvshow": ("VideoLibrary.GetTVShowDetails", "tvshowid", "tvshowdetails",
               ["title", "plot", "year", "genre", "studio", "mpaa", "rating", "votes", "userrating", "cast",
                "art", "file", "premiered", "playcount", "uniqueid", "episode", "watchedepisodes", "season",
                "originaltitle", "dateadded", "lastplayed", "tag"]),
    "episode": ("VideoLibrary.GetEpisodeDetails", "episodeid", "episodedetails",
                ["title", "plot", "showtitle", "season", "episode", "firstaired", "runtime", "director",
                 "writer", "rating", "votes", "userrating", "cast", "art", "file", "playcount", "resume",
                 "uniqueid", "tvshowid", "dateadded", "lastplayed"]),
}


def info_item(media_type: str, kodi_id: int, d: Dict[str, Any]) -> xbmcgui.ListItem:
    """A ListItem carrying a library item's details, for Dialog().info().
    Kodi's info dialog shows what the item carries (it does not reload it from
    the database), so everything it displays is copied over."""
    path = d.get("file") or ""
    if media_type == "tvshow":
        path = "videodb://tvshows/titles/{}/".format(kodi_id)
    li = xbmcgui.ListItem(label=d.get("title") or d.get("label") or "", path=path, offscreen=True)
    art = {k: v for k, v in (d.get("art") or {}).items() if isinstance(v, str)}
    if art:
        li.setArt(art)
    cast = d.get("cast") or []
    tag = li.getVideoInfoTag() if hasattr(li, "getVideoInfoTag") else None
    if tag is None or not hasattr(tag, "setDbId"):  # Kodi 19
        info = {"dbid": kodi_id, "mediatype": media_type, "title": d.get("title") or "", "plot": d.get("plot") or "",
                "year": d.get("year") or 0, "genre": d.get("genre") or [], "studio": d.get("studio") or [],
                "rating": d.get("rating") or 0.0, "playcount": d.get("playcount") or 0}
        for k in ("tagline", "mpaa", "premiered", "trailer", "originaltitle", "showtitle", "season", "episode",
                  "director", "writer", "country", "votes"):
            if d.get(k) not in (None, "", []):
                info[k] = d[k]
        if d.get("runtime"):
            info["duration"] = d["runtime"]
        li.setInfo("video", info)
        li.setCast([{"name": c.get("name", ""), "role": c.get("role", ""), "thumbnail": c.get("thumbnail", "")}
                    for c in cast])
        if media_type == "tvshow" and hasattr(li, "setIsFolder"):
            li.setIsFolder(True)
        return li

    def call(name, *args):
        fn = getattr(tag, name, None)
        if fn is None:
            return
        try:
            fn(*args)
        except (TypeError, ValueError, RuntimeError) as e:
            util.debug("InfoTagVideo.{}: {!r}".format(name, e))

    call("setDbId", int(kodi_id))
    call("setMediaType", media_type)
    for key, setter in (("title", "setTitle"), ("plot", "setPlot"), ("tagline", "setTagLine"),
                        ("originaltitle", "setOriginalTitle"), ("mpaa", "setMpaa"), ("premiered", "setPremiered"),
                        ("firstaired", "setFirstAired"), ("trailer", "setTrailer"), ("showtitle", "setTvShowTitle"),
                        ("dateadded", "setDateAdded"), ("lastplayed", "setLastPlayed")):
        if d.get(key):
            call(setter, str(d[key]))
    for key, setter in (("year", "setYear"), ("season", "setSeason"), ("episode", "setEpisode"),
                        ("playcount", "setPlaycount"), ("userrating", "setUserRating"), ("runtime", "setDuration")):
        if media_type == "tvshow" and key in ("season", "episode"):
            continue  # counts for a show, not its position
        if isinstance(d.get(key), int):
            call(setter, d[key])
    for key, setter in (("genre", "setGenres"), ("director", "setDirectors"), ("writer", "setWriters"),
                        ("studio", "setStudios"), ("country", "setCountries"), ("tag", "setTags")):
        if d.get(key):
            call(setter, [str(x) for x in d[key]])
    if d.get("rating"):
        call("setRating", float(d["rating"]), int(d.get("votes") or 0), "default", True)
    uniq = {k: str(v) for k, v in (d.get("uniqueid") or {}).items() if v}
    if uniq:
        call("setUniqueIDs", uniq, "tmdb" if "tmdb" in uniq else next(iter(uniq)))
    res = d.get("resume") or {}
    if res.get("position"):
        call("setResumePoint", float(res["position"]), float(res.get("total") or 0))
    if path and media_type != "tvshow":
        call("setFilenameAndPath", path)
    if cast and hasattr(xbmc, "Actor"):
        actors = []
        for i, c in enumerate(cast):
            try:
                actors.append(xbmc.Actor(c.get("name", ""), c.get("role", ""), int(c.get("order", i)),
                                         c.get("thumbnail", "")))
            except (TypeError, RuntimeError):
                pass
        call("setCast", actors)
    if media_type == "tvshow" and hasattr(li, "setIsFolder"):
        li.setIsFolder(True)
    return li


class RouteResult:
    """What play_route queued: `started` (entries in the playlist, in order),
    `skipped` (count of videos Kodi can't play), `more` (stopped at the cap)."""

    def __init__(self, started: List[rq.Entry], skipped: int, more: bool, skip_watched: bool = False):
        self.started = started
        self.skipped = skipped
        self.more = more
        self.skip_watched = skip_watched

    @property
    def summary(self) -> str:
        return rq.summary(self.started, self.skipped, self.more, self.skip_watched)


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
        self._seek: Optional[Tuple[float, str, int, float]] = None   # (until, media type, kodi id, seconds): the queue's first item

    # -- public ----------------------------------------------------------------

    def play(self, node: NodeState, resume: bool = True, from_start: bool = False) -> bool:
        """Play the node (next episode for a series). from_start: from the
        beginning, without resuming (a series: its first episode). False if
        nothing started."""
        if not self._playable(node):
            return False
        if from_start:
            resume = False
        try:
            if node.type == "tv":
                eps = self._episodes(node)
                ep = next_episode(eps, node.seasons)
                if from_start:
                    ordered = episode_list(eps, node.seasons)
                    ep = ordered[0] if ordered else None
                if not ep or not ep.get("Id"):
                    self._no_episodes(node)
                    return False
                return self._play_item(str(ep["Id"]), "{} {}".format(node.title, episode_label(ep)), resume, ep)
            return self._play_item(str(node.item_id), node.title, resume, None)
        except HttpError as e:
            self._server_problem(node, e)
            return False

    def choose_episode(self, node: NodeState) -> Optional[bool]:
        """Pick an episode of the node's seasons, then play it. False if
        nothing started, None if the user backed out of the list."""
        if not self._playable(node):
            return False
        if node.type != "tv":
            return self.play(node)
        try:
            eps = episode_list(self._episodes(node), node.seasons)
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
            return None
        e = eps[i]
        if not e.get("Id"):
            return False
        try:
            return self._play_item(str(e["Id"]), "{} {}".format(node.title, episode_label(e)), True, e)
        except HttpError as err:
            self._server_problem(node, err)
            return False

    def play_route(self, nodes: Sequence[NodeState], start_key: str, skip_watched: bool) -> Optional[RouteResult]:
        """Fill Kodi's video playlist from `start_key` on (playback/queue.py
        rules) and start it. Library items go in as {"movieid"}/{"episodeid"};
        titles Jellyfin for Kodi hasn't synced go through its play route when
        it is installed, and are skipped otherwise. The first item resumes.
        Returns what was queued (started is empty when nothing could be), or
        None after a problem was already reported. Blocking: run inside busy()."""
        player = self._player
        if player is None:
            return None
        jf_installed = util.has_addon(jf4k.JF4K_ID)
        user_id = self.app.session.user_id
        listed: Dict[str, List[Dict[str, Any]]] = {}

        def episodes_of(node: NodeState) -> List[Dict[str, Any]]:
            sid = str(node.item_id)
            if sid not in listed:
                try:
                    listed[sid] = self.app.api.episodes(sid, user_id)
                except HttpError as e:
                    if e.status == 0:
                        raise
                    util.log("episodes of {} failed: {}".format(node.title, e), xbmc.LOGWARNING)
                    listed[sid] = []
            return listed[sid]

        def resolve(entry: rq.Entry) -> Optional[Dict[str, Any]]:
            found = library_item(entry.item_id)
            target = jf4k.player_item(found[0], found[1]) if found else None
            if target:
                return target
            if jf_installed:
                return {"file": jf4k.plugin_url(entry.item_id)}
            return None

        try:
            q = rq.build(nodes, start_key, skip_watched, episodes_of, resolve)
        except HttpError as e:
            util.log("play route: {}".format(e), xbmc.LOGWARNING)
            util.notify("Can't reach your Jellyfin server.", icon=xbmcgui.NOTIFICATION_WARNING)
            return None
        if not q.entries:
            return RouteResult([], len(q.skipped), False)
        try:
            util.jsonrpc("Playlist.Clear", {"playlistid": VIDEO_PLAYLIST})
        except Exception as e:  # noqa: BLE001 - JSON-RPC error
            util.log("Playlist.Clear failed: {}".format(e), xbmc.LOGERROR)
            self._playlist_problem()
            return None
        started: List[rq.Entry] = []
        first_item: Optional[Dict[str, Any]] = None
        failed = 0
        for entry, item in zip(q.entries, q.items):
            tries = [item]
            if "file" not in item and jf_installed:
                tries.append({"file": jf4k.plugin_url(entry.item_id)})   # a stale map: Jellyfin for Kodi plays it
            for candidate in tries:
                if "file" in candidate and first_item is None:
                    # The first item resumes: a plugin item through Jellyfin for
                    # Kodi's timestamp (a library item seeks once it plays, below).
                    # Unknown (the server didn't answer): no timestamp, as _play_item does.
                    start = self._resume_point(entry.item_id, entry.episode)
                    if start is not None:
                        candidate = dict(candidate, file=candidate["file"] + "&timestamp={}".format(int(start)))
                try:
                    util.jsonrpc("Playlist.Add", {"playlistid": VIDEO_PLAYLIST, "item": candidate})
                except Exception as e:  # noqa: BLE001 - Kodi doesn't know that library id (stale map)
                    util.log("Playlist.Add {} ({}) failed: {}".format(candidate, entry.label, e), xbmc.LOGWARNING)
                    continue
                started.append(entry)
                if first_item is None:
                    first_item = candidate
                break
            else:
                failed += 1
        util.log("route queue from {}: {} added, {} not playable, {} refused by Kodi{}".format(
            start_key, len(started), len(q.skipped), failed, " (capped)" if q.more else ""))
        util.debug("route queue: " + ", ".join(e.label for e in started))
        result = RouteResult(started, len(q.skipped) + failed, q.more, skip_watched)
        if not started:
            return result
        self._seek = None
        if first_item is not None and "file" not in first_item:
            kind = "movie" if "movieid" in first_item else "episode"
            kodi_id = int(first_item.get("movieid") or first_item.get("episodeid"))
            pos = self._library_resume(kind, kodi_id)
            if pos > 0:
                self._seek = (time.monotonic() + ARM_S, kind, kodi_id, pos)
        self.tracker.arm(player.isPlaying())
        try:
            util.jsonrpc("Player.Open", {"item": {"playlistid": VIDEO_PLAYLIST, "position": 0}})
        except Exception as e:  # noqa: BLE001
            self.tracker.disarm()
            self._seek = None
            util.log("Player.Open playlist failed: {}".format(e), xbmc.LOGERROR)
            self._playlist_problem()
            return None
        return result

    @staticmethod
    def _playlist_problem() -> None:
        """Kodi itself refused the playlist (not a sync problem): say so."""
        util.notify("Kodi couldn't start the route's playlist. Try again in a moment.",
                    icon=xbmcgui.NOTIFICATION_ERROR)

    def open_in_library(self, node: NodeState) -> bool:
        """Kodi's own info dialog for the title Jellyfin for Kodi synced: the
        movie, or the TV show of a series node (its Browse button opens the
        seasons). False if it isn't in Kodi's library."""
        found = library_item(node.item_id) if node.owned else None
        if not found:
            util.notify("{} isn't in Kodi's library yet.".format(node.title))
            return False
        media_type, kodi_id = found
        method, key, result_key, props = LIBRARY_DETAILS[media_type]
        try:
            d = (util.jsonrpc(method, {key: kodi_id, "properties": props}) or {}).get(result_key) or {}
        except Exception as e:  # noqa: BLE001 - JSON-RPC error: a stale map
            util.log("{} {} failed: {}".format(method, kodi_id, e), xbmc.LOGWARNING)
            util.notify("Kodi's library doesn't have {} any more. Let Jellyfin for Kodi sync.".format(node.title))
            return False
        util.log("opening {} {} ({}) in Kodi's library".format(media_type, kodi_id, node.title))
        xbmcgui.Dialog().info(info_item(media_type, kodi_id, d))
        return True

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

    def _episodes(self, node: NodeState) -> List[Dict[str, Any]]:
        """The series' episodes from the server, under Kodi's busy spinner
        (a slow server would otherwise make the press look ignored)."""
        xbmc.executebuiltin("ActivateWindow(busydialognocancel)")
        try:
            return self.app.api.episodes(node.item_id, self.app.session.user_id)
        finally:
            xbmc.executebuiltin("Dialog.Close(busydialognocancel)")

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
        self._seek = None  # a single title resumes by itself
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

    def _library_resume(self, media_type: str, kodi_id: int) -> float:
        """Kodi's resume point for a library item (what Player.Open resumes from), 0 if none."""
        method, key, result_key, _ = LIBRARY_DETAILS[media_type]
        try:
            d = (util.jsonrpc(method, {key: kodi_id, "properties": ["resume"]}) or {}).get(result_key) or {}
            return max(0.0, float((d.get("resume") or {}).get("position") or 0))
        except Exception as e:  # noqa: BLE001
            util.debug("resume point of {} {}: {}".format(media_type, kodi_id, e))
            return 0.0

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

    def _on_start(self, playing_now: bool, av: bool = False) -> None:
        if not playing_now and not self.tracker.armed and not self.tracker.ours:
            return
        if self.tracker.started():
            util.debug("our playback started")
            if av:
                self._seek_first()

    def _seek_first(self) -> None:
        """Resume the route queue's first item once its picture is up (once)."""
        pending, self._seek = self._seek, None
        player = self._player
        if pending is None or player is None:
            return
        until, kind, kodi_id, seconds = pending
        if time.monotonic() > until:
            return
        try:
            tag = player.getVideoInfoTag()
            playing = (tag.getMediaType(), tag.getDbId())   # movie and episode ids overlap
        except (RuntimeError, AttributeError, TypeError):
            playing = ("", -1)
        if playing != (kind, kodi_id):
            util.log("not resuming: library {} {} is playing, not {} {}".format(playing[0], playing[1], kind, kodi_id))
            return
        util.log("resuming the first item of the queue at {:.0f} s".format(seconds))
        player.seekTime(seconds)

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
