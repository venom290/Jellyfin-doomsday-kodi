"""Models for the Doomsday plugin's JSON API.

They mirror web/src/lib/types.ts. The server writes PascalCase keys and leaves
out null fields, so every optional field has a default.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

MISSING = "missing"
OWNED = "owned"
IN_PROGRESS = "inProgress"
WATCHED = "watched"
STATUSES = (MISSING, OWNED, IN_PROGRESS, WATCHED)


@dataclass
class Character:
    name: str
    actor: str
    actor_slug: str
    person_id: Optional[str] = None
    image: Optional[str] = None

    @classmethod
    def from_json(cls, d: Dict[str, Any]) -> "Character":
        return cls(
            name=d.get("Name", ""),
            actor=d.get("Actor", ""),
            actor_slug=d.get("ActorSlug", ""),
            person_id=d.get("PersonId"),
            image=d.get("Image"),
        )


CUSTOM_ROUTE = "mine"  # the person's own watch order (made in the web map's order editor)


@dataclass
class RouteSummary:
    id: str
    name: str
    count: int
    description: Optional[str] = None
    custom: bool = False         # the person's own order, not one of the pack's
    base: Optional[str] = None   # for a custom order, the pack route it started from

    @classmethod
    def from_json(cls, d: Dict[str, Any]) -> "RouteSummary":
        return cls(id=d.get("Id", ""), name=d.get("Name", ""), count=int(d.get("Count", 0)),
                   description=d.get("Description"), custom=bool(d.get("Custom")), base=d.get("Base"))


@dataclass
class Finale:
    title: str
    type: str
    release_date: str  # yyyy-mm-dd
    tmdb: Optional[int] = None
    backdrop: Optional[str] = None
    streaming: bool = False  # premieres on a streaming service rather than in theaters

    @property
    def release_word(self) -> str:
        """'Streaming' or 'In theaters', before the date."""
        return "Streaming" if self.streaming else "In theaters"

    @classmethod
    def from_json(cls, d: Dict[str, Any]) -> "Finale":
        return cls(
            title=d.get("Title", ""),
            type=d.get("Type", "movie"),
            release_date=d.get("ReleaseDate", ""),
            tmdb=d.get("Tmdb"),
            backdrop=d.get("Backdrop"),
            streaming=bool(d.get("Streaming")),
        )


@dataclass
class PackSummary:
    id: str
    name: str
    routes: List[RouteSummary]
    finale: Optional[Finale] = None
    short_name: str = ""   # server 2.x: the label for tabs and buttons ("MCU")
    server_2x: bool = False  # the server sent 2.x fields (it has TMDB backdrops, marks, requests)

    @classmethod
    def from_json(cls, d: Dict[str, Any]) -> "PackSummary":
        fin = d.get("Finale")
        return cls(
            id=d.get("Id", ""),
            name=d.get("Name", ""),
            routes=[RouteSummary.from_json(r) for r in d.get("Routes") or []],
            finale=Finale.from_json(fin) if fin else None,
            short_name=d.get("ShortName") or d.get("Name", ""),
            server_2x="ShortName" in d,
        )


@dataclass
class Episodes:
    watched: int
    owned: int


@dataclass
class NodeState:
    key: str
    title: str
    year: int
    type: str
    tmdb: int
    status: str
    group: Optional[str] = None
    seasons: Optional[List[int]] = None
    item_id: Optional[str] = None
    episodes: Optional[Episodes] = None
    has_backdrop: bool = False
    has_logo: bool = False
    introduces: List[Character] = field(default_factory=list)
    # Server 2.x: watched only because the person marked it by hand (seen outside
    # Jellyfin). Such a title can be "watched" without being in the library.
    marked_watched: bool = False

    @property
    def owned(self) -> bool:
        return bool(self.item_id) and self.status != MISSING

    @property
    def in_library(self) -> bool:
        """In the Jellyfin library, whatever its status (the server's Progress.Owned)."""
        return bool(self.item_id)

    @classmethod
    def from_json(cls, d: Dict[str, Any]) -> "NodeState":
        eps = d.get("Episodes")
        art = d.get("Art") or {}
        status = d.get("Status", MISSING)
        return cls(
            key=d.get("Key", ""),
            title=d.get("Title", ""),
            year=int(d.get("Year", 0)),
            type=d.get("Type", "movie"),
            tmdb=int(d.get("Tmdb", 0)),
            status=status if status in STATUSES else MISSING,
            group=d.get("Group"),
            seasons=list(d["Seasons"]) if d.get("Seasons") else None,
            item_id=d.get("ItemId"),
            episodes=Episodes(int(eps.get("Watched", 0)), int(eps.get("Owned", 0))) if eps else None,
            has_backdrop=bool(art.get("Backdrop")),
            has_logo=bool(art.get("Logo")),
            introduces=[Character.from_json(c) for c in d.get("Introduces") or []],
            marked_watched=bool(d.get("MarkedWatched")),
        )


@dataclass
class Progress:
    total: int
    owned: int
    watched: int


@dataclass
class PathState:
    pack_id: str
    route: RouteSummary
    nodes: List[NodeState]
    progress: Progress
    next_up_key: Optional[str] = None
    finale: Optional[Finale] = None
    finale_introduces: List[Character] = field(default_factory=list)

    def node(self, key: Optional[str]) -> Optional[NodeState]:
        if not key:
            return None
        for n in self.nodes:
            if n.key == key:
                return n
        return None

    @classmethod
    def from_json(cls, d: Dict[str, Any]) -> "PathState":
        p = d.get("Progress") or {}
        fin = d.get("Finale")
        return cls(
            pack_id=d.get("PackId", ""),
            route=RouteSummary.from_json(d.get("Route") or {}),
            nodes=[NodeState.from_json(n) for n in d.get("Nodes") or []],
            progress=Progress(int(p.get("Total", 0)), int(p.get("Owned", 0)), int(p.get("Watched", 0))),
            next_up_key=d.get("NextUpKey"),
            finale=Finale.from_json(fin) if fin else None,
            finale_introduces=[Character.from_json(c) for c in d.get("FinaleIntroduces") or []],
        )


@dataclass
class PlaylistSyncResult:
    name: str
    item_count: int
    outcome: str  # created | updated | nothingOwned
    playlist_id: Optional[str] = None

    @classmethod
    def from_json(cls, d: Dict[str, Any]) -> "PlaylistSyncResult":
        return cls(
            name=d.get("Name", ""),
            item_count=int(d.get("ItemCount", 0)),
            outcome=d.get("Outcome", "nothingOwned"),
            playlist_id=d.get("PlaylistId"),
        )


# Where a title stands in Seerr for the signed-in user (server 2.x, Seerr set up).
SEERR_REQUESTABLE = ("None", "Partial", "Refused")
SEERR_REQUESTED = ("Pending", "Processing")


@dataclass
class SeerrStatus:
    state: str   # Off | NoAccount | Unknown | None | Pending | Processing | Partial | Available | Blocked | Refused | Error
    message: Optional[str] = None

    @property
    def requestable(self) -> bool:
        return self.state in SEERR_REQUESTABLE

    @classmethod
    def from_json(cls, d: Dict[str, Any]) -> "SeerrStatus":
        return cls(state=str(d.get("State") or "Unknown"), message=d.get("Message"))


@dataclass
class Features:
    """What the signed-in user may do on this server (/Doomsday/api/me). An older
    server (1.x) has neither, so both default to off."""
    can_request: bool = False             # request missing titles in Seerr
    can_manage_collections: bool = False  # save a route as a collection
    can_mark_seen: bool = False           # mark titles watched by hand (any 2.x server)

    @classmethod
    def from_json(cls, d: Dict[str, Any]) -> "Features":
        return cls(can_request=bool(d.get("CanRequest")), can_manage_collections=bool(d.get("CanManageCollections")),
                   can_mark_seen="CanManageCollections" in d)
