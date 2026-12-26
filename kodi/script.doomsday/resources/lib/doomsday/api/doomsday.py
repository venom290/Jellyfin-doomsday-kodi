"""The Doomsday server plugin's API, plus the few Jellyfin calls the add-on needs."""

import urllib.parse
from typing import Any, Dict, List, Optional

from ..core.models import Character, Features, NodeState, PackSummary, PathState, PlaylistSyncResult, SeerrStatus
from .http import HttpError, JellyfinClient


def _q(s: str) -> str:
    return urllib.parse.quote(s, safe="")


class DoomsdayApi:
    def __init__(self, client: JellyfinClient):
        self.c = client
        # The server has TMDB backdrops for titles without one in the library (2.x).
        # The map sets this from the pack list (PackSummary.server_2x).
        self.tmdb_backdrops = True

    # -- plugin endpoints -------------------------------------------------------

    def me(self) -> Dict[str, Any]:
        return self.c.get("/Doomsday/api/me") or {}

    def features(self) -> Features:
        return Features.from_json(self.me())

    def packs(self) -> List[PackSummary]:
        return [PackSummary.from_json(p) for p in self.c.get("/Doomsday/api/packs") or []]

    def route_json(self, pack: str, route: str) -> Dict[str, Any]:
        return self.c.get("/Doomsday/api/packs/{}/routes/{}".format(_q(pack), _q(route))) or {}

    def route(self, pack: str, route: str) -> PathState:
        return PathState.from_json(self.route_json(pack, route))

    def sync_playlist(self, pack: str, route: str) -> PlaylistSyncResult:
        d = self.c.post("/Doomsday/api/packs/{}/routes/{}/playlist".format(_q(pack), _q(route)), timeout=60)
        return PlaylistSyncResult.from_json(d or {})

    # Server 2.x. An older server answers 404.

    def sync_collection(self, pack: str, route: str) -> PlaylistSyncResult:
        """The route as an ordered collection (needs Features.can_manage_collections)."""
        d = self.c.post("/Doomsday/api/packs/{}/routes/{}/collection".format(_q(pack), _q(route)), timeout=60)
        return PlaylistSyncResult.from_json(d or {})

    def _title(self, pack: str, key: str, what: str) -> str:
        return "/Doomsday/api/me/packs/{}/titles/{}/{}".format(_q(pack), _q(key), what)

    def mark_seen(self, pack: str, key: str, watched: bool = True) -> None:
        """Mark a title watched by hand (seen outside Jellyfin), or take the mark back.
        It counts on every route the title is on, in the library or not."""
        if watched:
            self.c.put(self._title(pack, key, "watched"))
        else:
            self.c.delete(self._title(pack, key, "watched"))

    def request_status(self, pack: str, key: str) -> SeerrStatus:
        return SeerrStatus.from_json(self.c.get(self._title(pack, key, "request"), timeout=20) or {})

    def request(self, pack: str, key: str) -> SeerrStatus:
        """Request a missing title in Seerr, as the signed-in user."""
        return SeerrStatus.from_json(self.c.post(self._title(pack, key, "request"), timeout=30) or {})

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

    def scene(self, node: NodeState, width: int = 1920) -> str:
        """A backdrop for a title: the library's own when it has one, else the
        plugin's cached TMDB backdrop (server 2.x; "" from an older server)."""
        if node.item_id and node.has_backdrop:
            return self.backdrop(node.item_id, width)
        if not self.tmdb_backdrops:
            return ""
        return self.c.url("/Doomsday/api/art/backdrop/{}/{}".format(node.type, node.tmdb))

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
