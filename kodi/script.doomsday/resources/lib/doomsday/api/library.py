"""The user's played state on the Jellyfin server (F24: Mark watched / unwatched).

    POST   /UserPlayedItems/{itemId}?userId=   marks an item played
    DELETE /UserPlayedItems/{itemId}?userId=   marks it unplayed (and clears its resume point)

Only the server is written to. Jellyfin for Kodi picks the change up through
its own sync, so nothing here touches its files or Kodi's library. Pure
Python, no Kodi imports.
"""

import urllib.parse
from typing import Any, Dict, List, Optional, Sequence

from ..core.models import NodeState
from ..playback.queue import node_episodes, played, position_s
from .http import HttpError, JellyfinClient

Episode = Dict[str, Any]


class LibraryApi:
    def __init__(self, client: JellyfinClient):
        self.c = client

    def set_played(self, item_id: str, user_id: str, watched: bool = True) -> None:
        path = "/UserPlayedItems/{}".format(urllib.parse.quote(item_id, safe=""))
        params = {"userId": user_id}
        if watched:
            self.c.post(path, params=params)
        else:
            self.c.request("DELETE", path, params=params)

    def set_played_all(self, item_ids: Sequence[str], user_id: str, watched: bool = True) -> List[str]:
        """Mark each item; returns the ids the server refused. Stops at the
        first one that gets no answer at all (HttpError with status 0 is raised)."""
        failed = []
        for item_id in item_ids:
            try:
                self.set_played(item_id, user_id, watched)
            except HttpError as e:
                if e.status == 0:
                    raise
                failed.append(item_id)
        return failed


def episodes_to_mark(episodes: Sequence[Episode], seasons: Optional[Sequence[int]], watched: bool) -> List[Episode]:
    """The episodes of a series node that marking changes, in order: inside the
    node's seasons (as the server counts them), the unwatched ones for "Mark
    watched", the watched or started ones for "Mark unwatched"."""
    eps = node_episodes(episodes, seasons)
    if watched:
        return [e for e in eps if not played(e) and e.get("Id")]
    return [e for e in eps if (played(e) or position_s(e) > 0) and e.get("Id")]


def series_name(node: NodeState) -> str:
    """"Loki (Season 1)" as it is, "WandaVision" -> "WandaVision season 1"."""
    if node.seasons and "season" not in node.title.lower():
        return "{} season {}".format(node.title, ", ".join(str(s) for s in node.seasons))
    return node.title


def confirm_text(node: NodeState, count: int, watched: bool) -> str:
    """"Mark 8 episodes of Loki season 1 watched?"."""
    return "Mark {} {} of {} {}?".format(count, "episode" if count == 1 else "episodes", series_name(node),
                                       "watched" if watched else "unwatched")


def done_text(node: NodeState, watched: bool, failed: int = 0) -> str:
    word = "watched" if watched else "unwatched"
    if failed:
        return "Couldn’t mark {} {} of {} {}.".format(failed, "episode" if failed == 1 else "episodes",
                                                     series_name(node), word)
    return "Marked {} {}.".format(series_name(node), word)
