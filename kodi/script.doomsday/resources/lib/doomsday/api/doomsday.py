"""The Doomsday server plugin's API, plus the few Jellyfin calls the add-on needs."""

import urllib.parse
from typing import Any, Dict, List, Optional

from ..core.models import Character, NodeState, PackSummary, PathState, PlaylistSyncResult
from .http import HttpError, JellyfinClient


def _q(s: str) -> str:
    return urllib.parse.quote(s, safe="")


class DoomsdayApi:
    def __init__(self, client: JellyfinClient):
        self.c = client

    # -- plugin endpoints -------------------------------------------------------

    def me(self) -> Dict[str, Any]:
        return self.c.get("/Doomsday/api/me") or {}

    def packs(self) -> List[PackSummary]:
        return [PackSummary.from_json(p) for p in self.c.get("/Doomsday/api/packs") or []]

    def route_json(self, pack: str, route: str) -> Dict[str, Any]:
        return self.c.get("/Doomsday/api/packs/{}/routes/{}".format(_q(pack), _q(route))) or {}

    def route(self, pack: str, route: str) -> PathState:
        return PathState.from_json(self.route_json(pack, route))

    def sync_playlist(self, pack: str, route: str) -> PlaylistSyncResult:
        d = self.c.post("/Doomsday/api/packs/{}/routes/{}/playlist".format(_q(pack), _q(route)), timeout=60)
        return PlaylistSyncResult.from_json(d or {})

    # -- Jellyfin ---------------------------------------------------------------

    def system_info(self) -> Dict[str, Any]:
        return self.c.get("/System/Info/Public", timeout=8) or {}

    def episodes(self, series_id: str, user_id: str) -> List[Dict[str, Any]]:
        d = self.c.get("/Shows/{}/Episodes".format(series_id),
                       {"userId": user_id, "enableUserData": "true", "fields": "UserData", "isMissing": "false"}) or {}
        return d.get("Items") or []

    # -- art --------------------------------------------------------------------

    def poster(self, node: NodeState, width: int = 300) -> str:
        if node.item_id and node.owned:
            return self.c.image(node.item_id, "Primary", width)
        return self.c.url("/Doomsday/api/art/poster/{}/{}".format(node.type, node.tmdb))

    def backdrop(self, item_id: str, width: int = 1920) -> str:
        return self.c.image(item_id, "Backdrop", width, quality=82, index=0)

    def logo(self, item_id: str, width: int = 800) -> str:
        return self.c.image(item_id, "Logo", width, quality=90)

    def curated(self, file: str) -> str:
        return self.c.url("/Doomsday/api/art/tmdb/{}".format(_q(file)))

    def character_photo(self, ch: Character, width: int = 240) -> str:
        if ch.image:
            return self.curated(ch.image)
        if ch.person_id:
            return self.c.image(ch.person_id, "Primary", width)
        return self.c.url("/Doomsday/api/art/person/{}".format(_q(ch.actor_slug)))


def next_episode(episodes: List[Dict[str, Any]], seasons: Optional[List[int]]) -> Optional[Dict[str, Any]]:
    """The first unwatched episode inside the node's seasons, in order; if all
    are watched, the first one (watch again). Specials (season 0) are skipped
    unless the node names season 0."""
    def season(e):
        return int(e.get("ParentIndexNumber") or 0)

    eps = [e for e in episodes if (season(e) in seasons if seasons else season(e) > 0)]
    eps.sort(key=lambda e: (season(e), int(e.get("IndexNumber") or 0)))
    for e in eps:
        if not (e.get("UserData") or {}).get("Played"):
            return e
    return eps[0] if eps else None


__all__ = ["DoomsdayApi", "HttpError", "next_episode"]
