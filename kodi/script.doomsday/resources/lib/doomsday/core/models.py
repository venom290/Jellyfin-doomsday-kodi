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


@dataclass
class RouteSummary:
    id: str
    name: str
    count: int
    description: Optional[str] = None

    @classmethod
    def from_json(cls, d: Dict[str, Any]) -> "RouteSummary":
        return cls(id=d.get("Id", ""), name=d.get("Name", ""), count=int(d.get("Count", 0)), description=d.get("Description"))


@dataclass
class Finale:
    title: str
    type: str
    release_date: str  # yyyy-mm-dd
    tmdb: Optional[int] = None
    backdrop: Optional[str] = None

    @classmethod
    def from_json(cls, d: Dict[str, Any]) -> "Finale":
        return cls(
            title=d.get("Title", ""),
            type=d.get("Type", "movie"),
            release_date=d.get("ReleaseDate", ""),
            tmdb=d.get("Tmdb"),
            backdrop=d.get("Backdrop"),
        )


@dataclass
class PackSummary:
    id: str
    name: str
    routes: List[RouteSummary]
    finale: Optional[Finale] = None

    @classmethod
    def from_json(cls, d: Dict[str, Any]) -> "PackSummary":
        fin = d.get("Finale")
        return cls(
            id=d.get("Id", ""),
            name=d.get("Name", ""),
            routes=[RouteSummary.from_json(r) for r in d.get("Routes") or []],
            finale=Finale.from_json(fin) if fin else None,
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

    @property
    def owned(self) -> bool:
        return bool(self.item_id) and self.status != MISSING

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
