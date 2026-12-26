"""Doomsday on the home screen: the lists behind Doomsday Lists
(plugin.video.doomsday, plugin://plugin.video.doomsday/).

That add-on is only an entry point (its plugin.py runs `run`); the code,
settings, sign-in and cache are script.doomsday's. Doomsday itself has no
plugin part, so opening it never goes through Kodi's Videos window.

    plugin://plugin.video.doomsday/                        menu: the lists, the routes (open the map), Countdown
    plugin://plugin.video.doomsday/?list=upnext            the title up next
    plugin://plugin.video.doomsday/?list=continue          titles in progress
    plugin://plugin.video.doomsday/?list=next              owned, unwatched titles after up next
    plugin://plugin.video.doomsday/?list=missing           titles not in your library
    plugin://plugin.video.doomsday/?list=countdown         one item: "Avengers: Doomsday in 11 days"
    plugin://plugin.video.doomsday/?list=route&route=ID    every stop of a route

The lists follow the route chosen under Settings > Home screen, else the last
route opened in Doomsday. `&route=ID` pins one widget to a route. Other
parameters are ignored, so skins can add `&refresh=$INFO[...]`.

Rules for plugin mode: no modal dialogs; sign-in is non-interactive only
(Jellyfin for Kodi's sign-in or our saved one, else one "Sign in to Doomsday"
item); every request has a short timeout; route data is cached in the profile
for CACHE_TTL_S so the widgets of one home screen share one fetch. The
service (doomsday.service) marks the cache stale when playback stops.

Playing: a stop is an IsPlayable item. When Kodi asks us to resolve it, we
find the title exactly as the map does (the next episode for a series; the
Kodi library item Jellyfin for Kodi synced, via its jellyfin.db, else its own
play route), tell Kodi we resolved nothing, and start that item ourselves
(Player.Open on the library item). Kodi then plays the library item itself:
Kodi's own resume point, and Jellyfin for Kodi reports progress as for any
library playback. Titles you don't own, the routes and the countdown open
Doomsday (`?action=open[&route=ID]`, which runs RunScript(script.doomsday,route=ID)).
"""

import datetime as _dt
import json
import os
import re
import time
import urllib.parse
from contextlib import contextmanager
from typing import Any, Callable, Dict, Iterator, List, NamedTuple, Optional, Sequence, Tuple

from .api import session as sess
from .api.doomsday import DoomsdayApi, next_episode
from .api.http import HttpError, JellyfinClient
from .core import countdown as cdown
from .core import logic
from .core.models import IN_PROGRESS, OWNED, WATCHED, NodeState, PackSummary, PathState
from .playback import jf4k

ADDON_ID = "script.doomsday"
PLUGIN_ID = "plugin.video.doomsday"     # Doomsday Lists, which runs this module
BASE_URL = "plugin://{}/".format(PLUGIN_ID)
OPEN_BUILTIN = "RunScript({})".format(ADDON_ID)
MENU_TITLE = "Doomsday Lists"  # skins label the parent-folder item with it; "Doomsday" read as the map
PACKS_PATH = "/Doomsday/api/packs"

CACHE_TTL_S = 60.0       # widgets on one screen share one fetch
TIMEOUT_S = 8.0          # per request; and how long a widget waits for another one's fetch
FAIL_TTL_S = 30.0        # after a failed fetch, widgets don't retry for this long (unless invalidated)
LOCK_STALE_S = 25.0      # a fetch lock older than this was left behind
DEFAULT_PACK = "mcu"
DEFAULT_NEXT_COUNT = 10
MAX_NEXT_COUNT = 25
RELEASE_PAUSE_MS = 150
POSTER_W = 400
FANART_W = 1280
TICKS_PER_S = 10_000_000

# Settings (resources/settings.xml)
S_ROUTE = "widget_route"        # LAST_USED or a route id
S_COUNT = "widget_next_count"
S_LAST_ROUTE = "last_route"     # written by the map
LAST_USED = "last"

# Lists
UPNEXT, CONTINUE, NEXT, MISSING, ROUTE, COUNTDOWN = "upnext", "continue", "next", "missing", "route", "countdown"
LISTS = (UPNEXT, CONTINUE, NEXT, MISSING, ROUTE, COUNTDOWN)
TITLE_LISTS = ((UPNEXT, "Up next"), (CONTINUE, "Continue watching"), (NEXT, "Next on the route"),
               (MISSING, "Not in your library"))

# Why a listing can't be filled
SIGN_IN = "sign_in"       # no saved sign-in, or the server refused every one
OFFLINE = "offline"       # the server did not answer
NO_PLUGIN = "no_plugin"   # Jellyfin answered, the Doomsday plugin did not
FAILED = "failed"         # any other error answer
EMPTY = "empty"           # no packs or routes on the server


class Problem(Exception):
    def __init__(self, kind: str, detail: str = ""):
        super().__init__("{}{}".format(kind, ": " + detail if detail else ""))
        self.kind = kind


# -- choosing what to list (pure) ---------------------------------------------------

def clamp_count(value: Any, default: int = DEFAULT_NEXT_COUNT) -> int:
    try:
        n = int(value)
    except (TypeError, ValueError):
        return default
    return max(1, min(MAX_NEXT_COUNT, n))


def select(state: PathState, which: str, count: int = DEFAULT_NEXT_COUNT) -> List[NodeState]:
    """The stops a list shows, in route order."""
    nu = logic.next_up(state)
    if which == UPNEXT:
        return [nu] if nu else []
    if which == CONTINUE:
        return [n for n in state.nodes if n.status == IN_PROGRESS and n.owned]
    if which == NEXT:
        start = 0
        if nu is not None:
            start = next(i for i, n in enumerate(state.nodes) if n.key == nu.key) + 1
        ahead = [n for n in state.nodes[start:] if n.owned and n.status in (OWNED, IN_PROGRESS)]
        return ahead[:max(0, count)]
    if which == MISSING:
        return logic.missing(state)
    if which == ROUTE:
        return list(state.nodes)
    return []


def role(state: PathState, node: NodeState) -> str:
    nu = logic.next_up(state)
    if nu is not None and nu.key == node.key:
        return "Continue watching" if node.status == IN_PROGRESS else "Up next"
    return logic.card_status_line(node)


def plot_line(state: PathState, node: NodeState) -> str:
    """'Phase Two · Up next'."""
    return " · ".join(b for b in (node.group, role(state, node)) if b)


def pick_route(route_ids: Sequence[str], requested: str = "", pinned: str = "", last: str = "") -> str:
    """The widget's own route, else the pinned one, else the last one opened, else the first."""
    for r in (requested, "" if pinned == LAST_USED else pinned, last):
        if r and r in route_ids:
            return r
    return route_ids[0] if route_ids else ""


def pick_pack(packs: Sequence[PackSummary], wanted: str = DEFAULT_PACK) -> Optional[PackSummary]:
    for p in packs:
        if p.id == wanted:
            return p
    return packs[0] if packs else None


def days_left(release_date: str, today: _dt.date) -> int:
    """Whole days left, counted as the map counts them (countdown.days_until,
    floored): 10 on Dec 7 for a Dec 18 release. 0 on the last day before it,
    -1 from the release date on. `today` is a date (today's date stands for
    now) or a datetime (countdown.moment)."""
    now = cdown.moment(today)
    if cdown.released(release_date, now):
        return -1
    return cdown.days_until(release_date, now)


def countdown_label(title: str, release_date: str, today: _dt.date) -> str:
    """The countdown as a list item: 'Avengers: Doomsday in 10 days', '… tomorrow',
    '…: out now'. Title first and short, so it reads like the other items and fits a widget."""
    try:
        n = days_left(release_date, today)
    except (ValueError, AttributeError, OverflowError):
        return ""
    if n < 0:
        return "{}: out now".format(title)
    if n == 0:
        return "{} tomorrow".format(title)
    return "{} in {} day{}".format(title, n, "" if n == 1 else "s")


def countdown_text(title: str, release_date: str, today: _dt.date) -> str:
    """'10 days until Avengers: Doomsday', '1 day until …', '… is out tomorrow', '… is out now'."""
    try:
        n = days_left(release_date, today)
    except (ValueError, AttributeError, OverflowError):
        return ""
    if n < 0:
        return "{} is out now".format(title)
    if n == 0:
        return "{} is out tomorrow".format(title)
    return "{} day{} until {}".format(n, "" if n == 1 else "s", title)


def notification_text(title: str, release_date: str, today: _dt.date, up_next: str = "") -> str:
    """'10 days until Avengers: Doomsday · Up next: Guardians of the Galaxy'."""
    bits = [countdown_text(title, release_date, today) if title else "",
            "Up next: " + up_next if up_next else ""]
    return " · ".join(b for b in bits if b)


# -- the profile cache (pure apart from files) ---------------------------------------

def scope_of(s: sess.Session) -> str:
    """Whose data a cache entry is: server and user."""
    return "{}|{}".format(s.server, s.user_id)


def route_key(pack: str, route: str) -> str:
    return "route-{}-{}".format(pack, route)


class Cache:
    """JSON files in a profile folder. An entry is fresh for `ttl` seconds after
    its fetch started, unless invalidate() was called later. invalidate(hold)
    also keeps entries fetched in the next `hold` seconds stale (the server may
    not have caught up yet). read(since=t) also accepts an entry written at or
    after t: a fetch that finished after a widget asked is as new as its own,
    unless that fetch started before the last invalidate()."""

    MARK = "invalidated"
    FAILURE = "failure"

    def __init__(self, folder: str, ttl: float = CACHE_TTL_S, clock: Callable[[], float] = time.time):
        self.folder = folder
        self.ttl = ttl
        self.clock = clock

    def _path(self, key: str) -> str:
        return os.path.join(self.folder, re.sub(r"[^\w.-]", "_", key) + ".json")

    def _mark(self) -> Tuple[float, float]:
        """(until, at): entries fetched before `until` are stale; invalidate() ran at `at`."""
        try:
            with open(os.path.join(self.folder, self.MARK), "r") as f:
                parts = [float(x) for x in f.read().split()]
        except (OSError, ValueError):
            return 0.0, 0.0
        if not parts:
            return 0.0, 0.0
        return parts[0], parts[1] if len(parts) > 1 else parts[0]

    def invalidated_at(self) -> float:
        return self._mark()[0]

    def invalidate(self, hold: float = 0.0) -> None:
        now = self.clock()
        self._write_text(os.path.join(self.folder, self.MARK), "{!r} {!r}".format(now + max(0.0, hold), now))

    def fresh(self, saved: float) -> bool:
        age = self.clock() - saved
        return 0 <= age < self.ttl and saved >= self.invalidated_at()

    def _raw(self, key: str, scope: str) -> Optional[Tuple[float, float, Any]]:
        """(saved, written, data), or None."""
        try:
            with open(self._path(key), "r", encoding="utf-8") as f:
                d = json.load(f)
        except (OSError, ValueError):
            return None
        if not isinstance(d, dict) or d.get("scope") != scope or "data" not in d:
            return None
        try:
            saved = float(d.get("saved", 0))
            return saved, float(d.get("written", saved)), d["data"]
        except (TypeError, ValueError):
            return None

    def read(self, key: str, scope: str, fresh_only: bool = True, since: Optional[float] = None) -> Optional[Any]:
        raw = self._raw(key, scope)
        if raw is None:
            return None
        saved, written, data = raw
        if fresh_only and not self.fresh(saved) and not (
                since is not None and written >= since and saved >= self._mark()[1]):
            return None
        return data

    def note_failure(self, kind: str) -> None:
        """The server could not be reached (or failed): widgets loading in the
        next FAIL_TTL_S use what they have instead of each waiting on it."""
        self.write(self.FAILURE, "", kind)

    def failure(self, since: Optional[float] = None) -> str:
        """The kind of a recent failed fetch (not older than FAIL_TTL_S nor
        than the last invalidate()), or of one after `since`; else ''."""
        raw = self._raw(self.FAILURE, "")
        if raw is None or not isinstance(raw[2], str):
            return ""
        at = raw[1]
        if since is not None:
            return raw[2] if at >= since else ""
        age = self.clock() - at
        return raw[2] if 0 <= age < FAIL_TTL_S and at >= self.invalidated_at() else ""

    def write(self, key: str, scope: str, data: Any, saved: Optional[float] = None) -> None:
        """saved: when the fetch started (default now)."""
        now = self.clock()
        body = json.dumps({"saved": now if saved is None else saved, "written": now, "scope": scope, "data": data})
        self._write_text(self._path(key), body)

    def _write_text(self, path: str, text: str) -> None:
        try:
            os.makedirs(self.folder, exist_ok=True)
            tmp = "{}.{}.tmp".format(path, os.getpid())
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(text)
            os.replace(tmp, path)
        except OSError:
            pass


class FetchLock:
    """One widget fetches while the others wait for its result (a lock file
    holding when it was taken and by whom)."""

    def __init__(self, path: str, stale_after: float = LOCK_STALE_S, clock: Callable[[], float] = time.time):
        self.path = path
        self.stale_after = stale_after
        self.clock = clock
        self.token = ""

    def _read(self) -> Tuple[float, str]:
        try:
            with open(self.path, "r") as f:
                text = f.read().strip()
            return float(text.split(" ", 1)[0] or 0), text
        except (OSError, ValueError):
            return 0.0, ""

    def acquire(self) -> bool:
        for _ in range(2):
            try:
                os.makedirs(os.path.dirname(self.path), exist_ok=True)
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            except FileExistsError:
                since, _ = self._read()
                if self.clock() - since < self.stale_after:
                    return False
                try:
                    os.remove(self.path)  # left behind by a fetch that died
                except OSError:
                    return False
                continue
            except OSError:
                return False
            token = "{!r} {} {}".format(self.clock(), os.getpid(), id(self))
            try:
                os.write(fd, token.encode())
            finally:
                os.close(fd)
            self.token = token
            return True
        return False

    def release(self) -> None:
        token, self.token = self.token, ""
        if token and self._read()[1] == token:  # not if another widget took over a stale lock
            try:
                os.remove(self.path)
            except OSError:
                pass


# -- loading route data ----------------------------------------------------------------

class Data(NamedTuple):
    session: sess.Session
    api: DoomsdayApi
    pack: PackSummary
    route: str
    state: Optional[PathState]
    stale: bool = False


class Request(NamedTuple):
    route: str = ""       # the widget's own &route=
    pinned: str = ""      # setting widget_route
    last: str = ""        # setting last_route
    pack: str = DEFAULT_PACK
    want_state: bool = True


def problem_for(attempts: Sequence[Any]) -> str:
    """What to tell the user when no saved sign-in worked (ui.app outcomes)."""
    outcomes = {getattr(a, "outcome", "") for a in attempts}
    if not outcomes or outcomes == {"refused"}:
        return SIGN_IN
    if "unreachable" in outcomes:
        return OFFLINE
    if "no_plugin" in outcomes:
        return NO_PLUGIN
    if "failed" in outcomes:
        return FAILED
    return SIGN_IN


def problem_for_error(e: HttpError) -> str:
    if e.unauthorized:
        return SIGN_IN
    if e.not_found:
        return NO_PLUGIN
    return OFFLINE if e.status == 0 else FAILED


class Source:
    """Route data for widgets: the profile cache, else one fetch shared by the
    widgets loading at the same time, else (server down) the last data we had.

    candidates(): saved sessions, from local files only (no network).
    connect(): (app, attempts) like ui.app.App.try_saved: non-interactive.
    make_client(session): a JellyfinClient for building art URLs (no network).
    """

    def __init__(self, cache: Cache, lock: FetchLock, candidates: Callable[[], List[sess.Session]],
                 connect: Callable[[], Tuple[Any, List[Any]]], make_client: Callable[[sess.Session], JellyfinClient],
                 timeout: float = TIMEOUT_S, sleep: Callable[[float], None] = time.sleep,
                 clock: Callable[[], float] = time.time):
        self.cache = cache
        self.lock = lock
        self.candidates = candidates
        self.connect = connect
        self.make_client = make_client
        self.timeout = timeout
        self.sleep = sleep
        self.clock = clock

    def load(self, req: Request) -> Data:
        asked = self.clock()
        cands = self.candidates()
        if not cands:
            raise Problem(SIGN_IN)
        hit = self._cached(cands, req, fresh_only=True)
        if hit:
            return hit
        kind = self.cache.failure()
        if kind:
            return self._fallback(cands, req, Problem(kind, "the last fetch failed moments ago"))
        with self._turn(lambda: self._cached(cands, req, fresh_only=True, since=asked),
                        lambda: bool(self.cache.failure(since=asked))) as hit:
            if hit:
                return hit
            kind = self.cache.failure(since=asked)
            if kind:  # the widget we waited for found the server down
                return self._fallback(cands, req, Problem(kind, "the fetch we waited for failed"))
            try:
                return self._fetch(req)
            except Problem as p:
                if p.kind in (OFFLINE, FAILED):
                    self.cache.note_failure(p.kind)
                return self._fallback(cands, req, p)

    def _fallback(self, cands: List[sess.Session], req: Request, p: Problem) -> Data:
        """Server down: the last data we had, marked stale; else the problem."""
        if p.kind in (OFFLINE, FAILED):
            old = self._cached(cands, req, fresh_only=False)
            if old:
                return old._replace(stale=True)
        raise p

    @contextmanager
    def _turn(self, check: Callable[[], Optional[Data]], failed: Callable[[], bool]) -> Iterator[Optional[Data]]:
        """Take the fetch lock; while another widget holds it, wait (up to the
        timeout) for its result, or its failure, to land in the cache."""
        got = self.lock.acquire()
        hit = None
        if not got:
            deadline = self.clock() + self.timeout
            while self.clock() < deadline:
                self.sleep(0.2)
                hit = check()
                if hit or failed():
                    break
                got = self.lock.acquire()
                if got:
                    hit = check()  # the other fetch may have finished just now
                    break
        try:
            yield hit
        finally:
            if got:
                self.lock.release()

    def _cached(self, cands: List[sess.Session], req: Request, fresh_only: bool,
                since: Optional[float] = None) -> Optional[Data]:
        for s in cands:
            scope = scope_of(s)
            packs_json = self.cache.read("packs", scope, fresh_only, since)
            if not isinstance(packs_json, list):
                continue
            packs = [PackSummary.from_json(p) for p in packs_json if isinstance(p, dict)]
            pack = pick_pack(packs, req.pack)
            if pack is None:
                continue
            route = pick_route([r.id for r in pack.routes], req.route, req.pinned, req.last)
            state = None
            if req.want_state and route:
                sj = self.cache.read(route_key(pack.id, route), scope, fresh_only, since)
                if not isinstance(sj, dict):
                    continue
                state = PathState.from_json(sj)
            return Data(s, DoomsdayApi(self.make_client(s)), pack, route, state)
        return None

    def _fetch(self, req: Request) -> Data:
        started = self.clock()
        app, attempts = self.connect()
        if app is None:
            raise Problem(problem_for(attempts))
        app.client.timeout = self.timeout
        scope = scope_of(app.session)
        try:
            packs_json = app.client.get(PACKS_PATH) or []
            packs = [PackSummary.from_json(p) for p in packs_json if isinstance(p, dict)]
            pack = pick_pack(packs, req.pack)
            if pack is None or not pack.routes:
                raise Problem(EMPTY)
            route = pick_route([r.id for r in pack.routes], req.route, req.pinned, req.last)
            state = None
            if req.want_state:
                sj = app.api.route_json(pack.id, route)
                state = PathState.from_json(sj)
                self.cache.write(route_key(pack.id, route), scope, sj, saved=started)
            self.cache.write("packs", scope, packs_json, saved=started)
        except HttpError as e:
            raise Problem(problem_for_error(e), str(e))
        return Data(app.session, app.api, pack, route, state)


# -- what a listing holds (pure) ---------------------------------------------------------

class Entry(NamedTuple):
    label: str
    url: str
    folder: bool = False
    playable: bool = False
    plot: str = ""
    art: Optional[Dict[str, str]] = None
    info: Optional[Dict[str, Any]] = None     # title, year, mediatype, playcount, tmdb
    props: Optional[Dict[str, str]] = None


def plugin_url(**params: str) -> str:
    return BASE_URL + ("?" + urllib.parse.urlencode(sorted(params.items())) if params else "")


def open_url(key: str = "", route: str = "") -> str:
    """Selecting this opens Doomsday (never plays anything), on `route` if given."""
    params = {k: v for k, v in (("key", key), ("route", route)) if v}
    return plugin_url(action="open", **params)


def open_builtin(route: str = "") -> str:
    """RunScript(script.doomsday[,route=ID]): the map, on that route."""
    if route and re.match(r"^[\w.-]+$", route):
        return "RunScript({},route={})".format(ADDON_ID, route)
    return OPEN_BUILTIN


def node_art(api: DoomsdayApi, node: NodeState, addon_fanart: str = "", tmdb_backdrops: bool = False) -> Dict[str, str]:
    """`tmdb_backdrops`: the server (2.x) has a backdrop for titles without one in the library."""
    poster = api.poster(node, POSTER_W)
    art = {"poster": poster, "thumb": poster, "icon": poster}
    if (node.item_id and node.owned and node.has_backdrop) or tmdb_backdrops:
        art["fanart"] = art["landscape"] = api.scene(node, FANART_W)
    elif addon_fanart:
        art["fanart"] = addon_fanart
    if node.item_id and node.owned and node.has_logo:
        art["clearlogo"] = api.logo(node.item_id)
    return art


def node_entry(data: Data, node: NodeState, addon_fanart: str = "") -> Entry:
    state = data.state
    assert state is not None
    playable = node.owned
    url = plugin_url(action="play", route=data.route, key=node.key) if playable else open_url(node.key, data.route)
    info: Dict[str, Any] = {"title": node.title, "year": node.year, "tmdb": node.tmdb,
                            "mediatype": "tvshow" if node.type == "tv" else "movie",
                            "playcount": 1 if node.status == WATCHED else 0}
    props = {"Doomsday.Status": node.status, "Doomsday.Key": node.key, "Doomsday.Route": data.route}
    if node.episodes:
        props.update({"TotalEpisodes": str(node.episodes.owned), "WatchedEpisodes": str(node.episodes.watched),
                      "UnWatchedEpisodes": str(max(0, node.episodes.owned - node.episodes.watched))})
    return Entry(label=node.title, url=url, playable=playable, plot=plot_line(state, node),
                 art=node_art(data.api, node, addon_fanart, data.pack.server_2x), info=info, props=props)


def finale_art(data: Data) -> Dict[str, str]:
    fin = (data.state.finale if data.state else None) or data.pack.finale
    art: Dict[str, str] = {}
    if fin is None:
        return art
    if fin.tmdb:
        poster = data.api.c.url("/Doomsday/api/art/poster/{}/{}".format(
            "tv" if fin.type == "tv" else "movie", fin.tmdb))
        art.update({"poster": poster, "thumb": poster, "icon": poster})
    if fin.backdrop:
        art["fanart"] = art["landscape"] = data.api.curated(fin.backdrop)
    return art


def countdown_entry(data: Data, today: _dt.date) -> Optional[Entry]:
    fin = (data.state.finale if data.state else None) or data.pack.finale
    if fin is None or not fin.release_date:
        return None
    text = countdown_label(fin.title, fin.release_date, today)
    if not text:
        return None
    try:
        when = cdown.format_date(fin.release_date)
    except (ValueError, IndexError):
        when = ""
    nu = logic.next_up(data.state) if data.state else None
    plot = " · ".join(b for b in (when, "Up next: " + nu.title if nu else "") if b)
    return Entry(label=text, url=open_url(), plot=plot, art=finale_art(data),
                 info={"title": text, "mediatype": "video"},
                 props=countdown_props(fin.release_date, today))


def countdown_props(release_date: str, today: _dt.date) -> Dict[str, str]:
    """For skins: Doomsday.Countdown is the whole days left, as the map counts them
    (0 on the last day before release); Doomsday.Released is "true" from release day."""
    n = days_left(release_date, today)
    return {"Doomsday.Countdown": str(max(0, n)), "Doomsday.Released": "true" if n < 0 else "false"}


def list_plot(state: Optional[PathState], which: str, count: int) -> str:
    if state is None:
        return ""
    nodes = select(state, which, count)
    if which == UPNEXT:
        return nodes[0].title if nodes else "Nothing left to watch on this route"
    if not nodes:
        return "None"
    return "{} title{}: {}".format(len(nodes), "" if len(nodes) == 1 else "s", ", ".join(n.title for n in nodes[:4])
                                   + (", …" if len(nodes) > 4 else ""))


def root_entries(data: Data, today: _dt.date, count: int, addon_art: Optional[Dict[str, str]] = None) -> List[Entry]:
    """The lists (folders, for widgets), then one item per route that opens
    the map on it, then the countdown."""
    art = dict(addon_art or {})
    out: List[Entry] = []
    route_name = data.state.route.name if data.state else data.route
    for which, label in TITLE_LISTS:
        out.append(Entry(label=label, url=plugin_url(list=which), folder=True,
                         plot=" · ".join(b for b in (route_name, list_plot(data.state, which, count)) if b), art=art))
    for r in data.pack.routes:
        out.append(Entry(label=r.name or r.id, url=open_url(route=r.id),
                         plot=r.description or "Open Doomsday on this route.", art=art))
    cd = countdown_entry(data, today)
    if cd:
        out.append(cd)
    return out


def list_entries(data: Data, which: str, today: _dt.date, count: int, addon_fanart: str = "") -> List[Entry]:
    if which == COUNTDOWN:
        cd = countdown_entry(data, today)
        return [cd] if cd else []
    if data.state is None:
        return []
    return [node_entry(data, n, addon_fanart) for n in select(data.state, which, count)]


PROBLEM_TEXT = {
    SIGN_IN: ("Sign in to Doomsday", "Sign in with your Jellyfin account, or sign in to Jellyfin for Kodi, "
                                     "and your road to the finale shows up here."),
    OFFLINE: ("Doomsday: can't reach Jellyfin", "Your Jellyfin server didn't answer. Select to open Doomsday."),
    NO_PLUGIN: ("Doomsday: plugin not found", "Install the Doomsday plugin on your Jellyfin server "
                                              "(Dashboard > Plugins > Catalog), then restart Jellyfin."),
    FAILED: ("Doomsday: the server had a problem", "Jellyfin answered with an error. Select to open Doomsday."),
    EMPTY: ("Doomsday: no routes", "Your Jellyfin server has no Doomsday path packs."),
}


def problem_entry(kind: str, addon_art: Optional[Dict[str, str]] = None) -> Entry:
    label, plot = PROBLEM_TEXT.get(kind, PROBLEM_TEXT[FAILED])
    return Entry(label=label, url=open_url(), plot=plot, art=dict(addon_art or {}))


def parse_args(argv: Sequence[str]) -> Tuple[int, Dict[str, str]]:
    """(handle, params) from a plugin's sys.argv. `/widget/<list>` paths work too."""
    try:
        handle = int(argv[1]) if len(argv) > 1 else -1
    except ValueError:
        handle = -1
    query = argv[2] if len(argv) > 2 else ""
    params = {k: v[0] for k, v in urllib.parse.parse_qs(query.lstrip("?")).items() if v}
    path = urllib.parse.urlparse(argv[0] if argv else "").path.strip("/")
    m = re.match(r"^widget/(\w+)$", path)
    if m and "list" not in params and "action" not in params:
        params["list"] = m.group(1)
    return handle, params


# -- playing (Kodi side) -------------------------------------------------------------------

class Target(NamedTuple):
    item_id: str                         # the Jellyfin item to play (an episode for a series)
    label: str
    library: Optional[Dict[str, int]]    # {"movieid": n} / {"episodeid": n} when Jellyfin for Kodi synced it
    data: Optional[Dict[str, Any]]       # the episode's JSON (UserData), when we have it


def episode_label(e: Dict[str, Any]) -> str:
    return "S{}E{} · {}".format(e.get("ParentIndexNumber") or 0, e.get("IndexNumber") or 0, e.get("Name") or "Episode")


def find_target(api: DoomsdayApi, user_id: str, node: NodeState, db_path: str) -> Optional[Target]:
    """What playing this stop plays, as the map does. None if a series has no
    episodes in its seasons. Raises HttpError."""
    if node.type == "tv":
        ep = next_episode(api.episodes(str(node.item_id), user_id), node.seasons)
        if not ep or not ep.get("Id"):
            return None
        item_id, label, data = str(ep["Id"]), "{} {}".format(node.title, episode_label(ep)), ep
    else:
        item_id, label, data = str(node.item_id), node.title, None
    found = jf4k.lookup(db_path, item_id)
    return Target(item_id, label, jf4k.player_item(found[0], found[1]) if found else None, data)


def position_s(data: Optional[Dict[str, Any]]) -> Optional[float]:
    if not data:
        return None
    ticks = (data.get("UserData") or {}).get("PlaybackPositionTicks")
    try:
        return max(0.0, float(ticks or 0) / TICKS_PER_S)
    except (TypeError, ValueError):
        return None


# -- Kodi glue -------------------------------------------------------------------------------

def _kodi():
    import xbmc
    import xbmcgui
    import xbmcplugin
    from .kodi import util
    return xbmc, xbmcgui, xbmcplugin, util


def cache_folder() -> str:
    from .kodi import util
    return os.path.join(util.PROFILE, "widgets")


def make_cache() -> Cache:
    return Cache(cache_folder())


def make_source() -> Source:
    from .kodi import util
    from .ui import app as appmod

    def candidates() -> List[sess.Session]:
        borrowed = sess.load_jf4k(util.translate("special://profile/addon_data/"))
        own = sess.load_own(util.PROFILE)
        return borrowed + ([own] if own else [])

    folder = cache_folder()
    return Source(Cache(folder), FetchLock(os.path.join(folder, "fetch.lock")), candidates,
                  appmod.App.try_saved, lambda s: appmod.make_client(s, TIMEOUT_S))


def request_from_settings(route: str = "", want_state: bool = True) -> Request:
    from .kodi import util
    return Request(route=route, pinned=util.setting(S_ROUTE) or LAST_USED, last=util.setting(S_LAST_ROUTE),
                   pack=_manifest_pack(), want_state=want_state)


def _manifest_pack() -> str:
    from .kodi import util
    try:
        with open(os.path.join(util.ADDON_PATH, "resources", "skins", "Default", "media", "manifest.json"),
                  "r", encoding="utf-8") as f:
            return str(json.load(f).get("pack") or DEFAULT_PACK)
    except (OSError, ValueError, AttributeError):
        return DEFAULT_PACK


def _addon_art() -> Dict[str, str]:
    from .kodi import util
    icon = os.path.join(util.ADDON_PATH, "icon.png")
    fanart = os.path.join(util.ADDON_PATH, "fanart.jpg")
    return {"icon": icon, "thumb": icon, "poster": icon, "fanart": fanart}


def _set_info(li, info: Dict[str, Any], plot: str) -> None:
    try:
        tag = li.getVideoInfoTag()  # Kodi 20+
        tag.setTitle(str(info.get("title", "")))
        if info.get("year"):
            tag.setYear(int(info["year"]))
        tag.setPlot(plot)
        tag.setMediaType(str(info.get("mediatype", "video")))
        if "playcount" in info:
            tag.setPlaycount(int(info["playcount"]))
        if info.get("tmdb"):
            tag.setUniqueIDs({"tmdb": str(info["tmdb"])}, "tmdb")
    except AttributeError:  # Kodi 19
        li.setInfo("video", {k: v for k, v in (("title", info.get("title")), ("year", info.get("year")),
                                               ("plot", plot), ("mediatype", info.get("mediatype")),
                                               ("playcount", info.get("playcount"))) if v is not None})


def _list_item(xbmcgui, e: Entry):
    li = xbmcgui.ListItem(label=e.label, path=e.url, offscreen=True)
    if e.art:
        li.setArt(e.art)
    _set_info(li, e.info or {"title": e.label, "mediatype": "video"}, e.plot)
    li.setProperty("IsPlayable", "true" if e.playable else "false")
    for k, v in (e.props or {}).items():
        li.setProperty(k, v)
    if "action=open" not in e.url:
        li.addContextMenuItems([("Open Doomsday", open_builtin(
            (e.props or {}).get("Doomsday.Route", "")))])
    return li


def _render(handle: int, entries: List[Entry], category: str, content: str) -> None:
    _, xbmcgui, xbmcplugin, _u = _kodi()
    if handle < 0:
        return
    xbmcplugin.setPluginCategory(handle, category)
    if content:
        xbmcplugin.setContent(handle, content)
    # Route order first; the others only for browsing under Video add-ons.
    for m in ("SORT_METHOD_UNSORTED", "SORT_METHOD_LABEL", "SORT_METHOD_VIDEO_YEAR"):
        xbmcplugin.addSortMethod(handle, getattr(xbmcplugin, m))
    xbmcplugin.addDirectoryItems(handle, [(e.url, _list_item(xbmcgui, e), e.folder) for e in entries], len(entries))
    xbmcplugin.endOfDirectory(handle, succeeded=True, updateListing=False, cacheToDisc=False)


def _list(handle: int, params: Dict[str, str]) -> None:
    from .kodi import util
    which = params.get("list", "")
    which = which if which in LISTS else ""
    t0 = time.time()
    art = _addon_art()
    try:
        data = make_source().load(request_from_settings(params.get("route", "")))
    except Problem as p:
        util.log("widget {}: {}".format(which or "root", p))
        _render(handle, [problem_entry(p.kind, art)], MENU_TITLE, "")
        return
    count = clamp_count(util.setting(S_COUNT))
    today = _dt.date.today()
    if not which:
        entries = root_entries(data, today, count, art)
        category, content = MENU_TITLE, ""
    else:
        entries = list_entries(data, which, today, count, art.get("fanart", ""))
        label = dict(TITLE_LISTS).get(which) or ("Countdown" if which == COUNTDOWN else "")
        if which == ROUTE and data.state:
            label = data.state.route.name
        category, content = label, "movies" if which != COUNTDOWN else ""
    util.debug("widget {} ({}): {} items in {:.0f} ms{}".format(
        which or "root", data.route, len(entries), (time.time() - t0) * 1000, " (stale)" if data.stale else ""))
    _render(handle, entries, category, content)


def _release(handle: int) -> None:
    """When Kodi is waiting for us to resolve a path, end its wait: we start
    playback (or Doomsday) ourselves. Kodi logs the path as unplayable (an
    error line in kodi.log, nothing on screen); the short pause lets it finish
    that before our own request reaches it."""
    if handle >= 0:
        xbmc, xbmcgui, xbmcplugin, _u = _kodi()
        xbmcplugin.setResolvedUrl(handle, False, xbmcgui.ListItem(offscreen=True))
        xbmc.sleep(RELEASE_PAUSE_MS)


def _open(handle: int, route: str = "") -> None:
    xbmc, _g, _p, util = _kodi()
    _release(handle)
    util.log("widget: opening Doomsday" + (" on " + route if route else ""))
    xbmc.executebuiltin(open_builtin(route))




def _play(handle: int, params: Dict[str, str]) -> None:
    xbmc, xbmcgui, _p, util = _kodi()
    route, key = params.get("route", ""), params.get("key", "")
    try:
        data = make_source().load(request_from_settings(route))
    except Problem as p:
        util.log("widget play {}/{}: {}".format(route, key, p), xbmc.LOGWARNING)
        _release(handle)
        if p.kind == SIGN_IN:
            xbmc.executebuiltin(OPEN_BUILTIN)
        else:
            util.notify(PROBLEM_TEXT.get(p.kind, PROBLEM_TEXT[FAILED])[1], icon=xbmcgui.NOTIFICATION_WARNING)
        return
    node = data.state.node(key) if data.state and data.route == route else None
    if node is None or not node.owned:
        _open(handle, route)  # not in the library (any more): the map explains
        return
    try:
        target = find_target(data.api, data.session.user_id, node, util.translate("special://database/jellyfin.db"))
    except HttpError as e:
        util.log("widget play {}: {}".format(node.title, e), xbmc.LOGWARNING)
        _release(handle)
        util.notify("Can't reach your Jellyfin server." if e.status == 0 else
                    "The server couldn't list the episodes of {} ({}).".format(node.title, e.status),
                    icon=xbmcgui.NOTIFICATION_WARNING)
        return
    _release(handle)
    if target is None:
        seasons = " season " + ", ".join(str(s) for s in node.seasons) if node.seasons else ""
        util.notify("No episodes of {}{} are in your library.".format(node.title, seasons))
        return
    _start(target, data)


def _start(target: Target, data: Data) -> bool:
    xbmc, xbmcgui, _p, util = _kodi()
    if target.library:
        try:
            util.jsonrpc("Player.Open", {"item": target.library, "options": {"resume": True}})
            util.log("widget: playing {} from the Kodi library ({})".format(target.label, target.library))
            return True
        except Exception as e:  # Kodi doesn't have that library id (stale mapping)
            util.log("widget: Player.Open {} failed: {}".format(target.library, e), xbmc.LOGWARNING)
    if util.has_addon(jf4k.JF4K_ID):
        url = jf4k.plugin_url(target.item_id)
        start = position_s(target.data)
        if start is None:
            try:
                item = data.api.c.get("/Items/{}".format(jf4k.normalize_id(target.item_id)),
                                      {"userId": data.session.user_id}, timeout=TIMEOUT_S)
                start = position_s(item if isinstance(item, dict) else None)
            except HttpError:
                start = None
        if start is not None:
            url += "&timestamp={}".format(int(start))
        xbmc.Player().play(url)
        util.log("widget: playing {} through Jellyfin for Kodi: {}".format(target.label, url))
        return True
    util.log("widget: cannot play {}: not in the Kodi library and Jellyfin for Kodi is not installed".format(
        target.label))
    util.notify("{} isn't in Kodi's library, and Jellyfin for Kodi isn't installed.".format(target.label),
                icon=xbmcgui.NOTIFICATION_WARNING)
    return False


def run(argv: Sequence[str]) -> None:
    handle, params = parse_args(argv)
    action = params.get("action", "")
    if action == "play":
        _play(handle, params)
    elif action == "open":
        _open(handle, params.get("route", ""))
    else:
        _list(handle, params)
