"""What "Play route" puts in Kodi's video playlist, in order (F22, PORTING_PLAN §10.5).

Pure Python, no Kodi imports: playback/player.py supplies the episode lists
(from the server) and the Kodi item for each Jellyfin id (from Jellyfin for
Kodi's jellyfin.db), and kodi/tests/test_queue.py checks the rules:

* Play route (from up next): the up-next title and every owned title after it,
  in route order, leaving out titles and episodes already watched.
* Play route from here: the chosen title and every owned title after it,
  watched or not. A series there starts at its next episode (all of it when
  it is watched); series after it play from their first episode.
* A series node plays only the episodes of its own seasons (as the server
  counts them), in season and episode order. Missing titles are skipped.
* At most MAX_ITEMS videos: the route can be pressed again later.
"""

from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence

from ..core.models import MISSING, WATCHED, NodeState

MAX_ITEMS = 50
TICKS_PER_S = 10_000_000

Episode = Dict[str, Any]
Item = Dict[str, Any]   # a Kodi Playlist.Add item: {"movieid": N}, {"episodeid": N} or {"file": url}


# -- episodes ----------------------------------------------------------------------


def season_of(e: Episode) -> int:
    return int(e.get("ParentIndexNumber") or 0)


def played(e: Episode) -> bool:
    return bool((e.get("UserData") or {}).get("Played"))


def position_s(e: Optional[Episode]) -> float:
    """The server's resume position in seconds (0 when none)."""
    if not e:
        return 0.0
    try:
        return max(0.0, float((e.get("UserData") or {}).get("PlaybackPositionTicks") or 0) / TICKS_PER_S)
    except (TypeError, ValueError):
        return 0.0


def node_episodes(episodes: Sequence[Episode], seasons: Optional[Sequence[int]]) -> List[Episode]:
    """The node's episodes in order: inside its seasons (without seasons, all
    but specials), sorted by season and episode, as api.doomsday.next_episode."""
    eps = [e for e in episodes if (season_of(e) in seasons if seasons else season_of(e) > 0)]
    eps.sort(key=lambda e: (season_of(e), int(e.get("IndexNumber") or 0)))
    return eps


def next_index(eps: Sequence[Episode]) -> int:
    """Index of the first unwatched episode; 0 when all are watched (watch again)."""
    for i, e in enumerate(eps):
        if not played(e):
            return i
    return 0


def episode_label(e: Episode) -> str:
    return "S{}E{} · {}".format(e.get("ParentIndexNumber") or 0, e.get("IndexNumber") or 0,
                                e.get("Name") or "Episode")


# -- the queue ---------------------------------------------------------------------


@dataclass
class Entry:
    node: NodeState
    item_id: str                       # the movie's or the episode's Jellyfin id
    label: str
    episode: Optional[Episode] = None  # None for a movie


@dataclass
class Queue:
    entries: List[Entry] = field(default_factory=list)    # what goes into the playlist, in order
    items: List[Item] = field(default_factory=list)       # the Kodi item for each entry
    skipped: List[Entry] = field(default_factory=list)    # owned, but Kodi has no way to play it
    more: bool = False                                    # stopped at MAX_ITEMS with more to come

    def titles(self, entries: Optional[Sequence[Entry]] = None) -> List[NodeState]:
        """Distinct nodes, in order."""
        out, seen = [], set()
        for e in self.entries if entries is None else entries:
            if e.node.key not in seen:
                seen.add(e.node.key)
                out.append(e.node)
        return out


def playable(node: NodeState) -> bool:
    return bool(node.item_id) and node.status != MISSING


def route_nodes(nodes: Sequence[NodeState], start_key: str, skip_watched: bool) -> List[NodeState]:
    """Owned nodes from `start_key` on, in route order ([] if it isn't on the route)."""
    keys = [n.key for n in nodes]
    if start_key not in keys:
        return []
    out = []
    for n in nodes[keys.index(start_key):]:
        if not playable(n):
            continue
        if skip_watched and n.status == WATCHED:
            continue
        out.append(n)
    return out


def node_entries(node: NodeState, episodes: Sequence[Episode], first: bool, skip_watched: bool) -> List[Entry]:
    if node.type != "tv":
        return [Entry(node, str(node.item_id), node.title)]
    eps = node_episodes(episodes, node.seasons)
    if skip_watched:
        eps = [e for e in eps if not played(e)]
    elif first:
        eps = eps[next_index(eps):]
    return [Entry(node, str(e["Id"]), "{} {}".format(node.title, episode_label(e)), e) for e in eps if e.get("Id")]


def build(nodes: Sequence[NodeState], start_key: str, skip_watched: bool,
          episodes_of: Callable[[NodeState], Sequence[Episode]],
          resolve: Callable[[Entry], Optional[Item]], limit: int = MAX_ITEMS) -> Queue:
    """The queue from `start_key`. episodes_of(node) lists a series node's
    episodes (only called while there is room); resolve(entry) gives its Kodi
    item, or None when Kodi can't play it."""
    q = Queue()
    todo = route_nodes(nodes, start_key, skip_watched)
    for i, node in enumerate(todo):
        if len(q.items) >= limit:
            q.more = True
            break
        eps = episodes_of(node) if node.type == "tv" else []
        for e in node_entries(node, eps, first=i == 0, skip_watched=skip_watched):
            if len(q.items) >= limit:
                q.more = True
                break
            item = resolve(e)
            if item is None:
                q.skipped.append(e)
            else:
                q.entries.append(e)
                q.items.append(item)
    return q


def summary(started: Sequence[Entry], skipped: int, more: bool, skip_watched: bool = False) -> str:
    """The notification once the queue plays: "Playing 12 titles from Guardians
    of the Galaxy" (Play route from here), or "Playing 12 titles from up next,
    skipping what you’ve watched" (PLAY ROUTE, skip_watched)."""
    if not started:
        return ""
    titles = []
    for e in started:
        if e.node.key not in [t.key for t in titles]:
            titles.append(e.node)
    n = len(titles)
    text = "Playing {} {} from {}".format(n, "title" if n == 1 else "titles",
                                          "up next" if skip_watched else titles[0].title)
    if more:
        text += " (the first {} videos)".format(len(started))
    if skip_watched:
        text += ", skipping what you’ve watched"
    if skipped:
        text += " · {} skipped, not in the Kodi library yet".format(skipped)
    return text
