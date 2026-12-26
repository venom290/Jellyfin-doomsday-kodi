"""Rules ported from the upstream web app (App.svelte, Hero.svelte, Chapter.svelte,
SagaBar.svelte, PathMap.svelte, NodeCard.svelte). Pure Python, no Kodi imports."""

from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

from .models import IN_PROGRESS, MISSING, OWNED, WATCHED, Character, NodeState, PathState

DEFAULT_GROUP = "The saga"

# PathMap.svelte statusText
STATUS_TEXT = {
    WATCHED: "Watched",
    IN_PROGRESS: "In progress",
    OWNED: "Ready",
    MISSING: "Not in library",
}


@dataclass
class Chapter:
    index: int
    title: str
    nodes: List[NodeState]
    offset: int  # route index of the first node

    @property
    def years(self) -> str:
        ys = [n.year for n in self.nodes]
        lo, hi = min(ys), max(ys)
        # Upstream uses an en dash with spaces.
        return str(lo) if lo == hi else "{} – {}".format(lo, hi)

    @property
    def watched(self) -> int:
        return sum(1 for n in self.nodes if n.status == WATCHED)

    @property
    def owned(self) -> int:
        return sum(1 for n in self.nodes if n.in_library)

    @property
    def scene(self) -> Optional[NodeState]:
        """Last owned title with a backdrop sets the scene."""
        for n in reversed(self.nodes):
            if n.item_id and n.has_backdrop:
                return n
        return None


def chapters(nodes: Sequence[NodeState]) -> List[Chapter]:
    """Contiguous runs of the same group become chapters, in route order."""
    out: List[Chapter] = []
    for i, node in enumerate(nodes):
        title = node.group or DEFAULT_GROUP
        if out and out[-1].title == title:
            out[-1].nodes.append(node)
        else:
            out.append(Chapter(index=len(out), title=title, nodes=[node], offset=i))
    return out


def chapter_keys(groups: Sequence[Optional[str]]) -> List[Tuple[str, int, int]]:
    """(title, offset, length) per chapter, from just the groups in route order.
    Used by the build tools, which know the pack but not any user's state."""
    out: List[List] = []
    for i, g in enumerate(groups):
        title = g or DEFAULT_GROUP
        if out and out[-1][0] == title:
            out[-1][2] += 1
        else:
            out.append([title, i, 1])
    return [(t, o, n) for t, o, n in out]


def next_up(state: PathState) -> Optional[NodeState]:
    return state.node(state.next_up_key)


def featured(state: PathState) -> Optional[NodeState]:
    """The next title; with nothing left to watch, the most recent owned title."""
    nu = next_up(state)
    if nu:
        return nu
    for n in reversed(state.nodes):
        if n.item_id and n.status != MISSING:
            return n
    return None


def hero_tag(state: PathState) -> Optional[str]:
    """'continue' | 'upnext' | 'caughtup' | None (nothing owned)."""
    nu = next_up(state)
    if nu:
        return "continue" if nu.status == IN_PROGRESS else "upnext"
    return "caughtup" if featured(state) else None


def heroes_met(state: PathState) -> Tuple[int, int]:
    """A character is met once you've watched the title they debut in. Node debuts only."""
    statuses = [n.status for n in state.nodes for _ in n.introduces]
    return sum(1 for s in statuses if s == WATCHED), len(statuses)


def saga_percent(state: PathState) -> int:
    total = len(state.nodes)
    watched = sum(1 for n in state.nodes if n.status == WATCHED)
    # Math.round in JS rounds .5 up; Python's round() is banker's rounding.
    return int((watched * 100.0 / total) + 0.5) if total else 0


def counts(state: PathState) -> Tuple[int, int, int]:
    """(watched, owned, total) for the saga bar. Owned is "in your library", as the
    server counts it: a title marked watched by hand is watched but not owned."""
    watched = sum(1 for n in state.nodes if n.status == WATCHED)
    owned = sum(1 for n in state.nodes if n.in_library)
    return watched, owned, len(state.nodes)


def missing(state: PathState) -> List[NodeState]:
    """Titles still to get: not in the library and not marked as seen elsewhere."""
    return [n for n in state.nodes if n.status == MISSING]


def hero_meta(n: NodeState) -> str:
    bits = [str(n.year), n.group]
    if n.type == "tv" and n.seasons:
        bits.append("Season " + ", ".join(str(s) for s in n.seasons))
    return "  ·  ".join(b for b in bits if b)


def card_meta(n: NodeState) -> str:
    """NodeCard.svelte meta line."""
    s = str(n.year)
    if n.group:
        s += " · " + n.group
    if n.seasons:
        s += " · Season " + ", ".join(str(x) for x in n.seasons)
    if n.type == "tv":
        s += " · Series"
    return s


def card_status_line(n: NodeState) -> str:
    """NodeCard.svelte statusLine."""
    if n.status == WATCHED:
        return "Watched elsewhere" if n.marked_watched else "Watched"
    if n.status == IN_PROGRESS:
        return "{} of {} episodes watched".format(n.episodes.watched, n.episodes.owned) if n.episodes else "In progress"
    if n.status == OWNED:
        return "{} episodes ready".format(n.episodes.owned) if n.episodes else "Ready to watch"
    return "Not in your library yet"


def play_label(n: NodeState) -> str:
    if n.status == WATCHED:
        return "Watch again"
    if n.status == IN_PROGRESS:
        return "Continue"
    return "Watch"


def character_state(node: NodeState) -> str:
    """'met' | 'locked' | 'unmet' for a debut, from the debut title's status."""
    if node.status == WATCHED:
        return "met"
    if node.status == MISSING:
        return "locked"
    return "unmet"


def initials(name: str) -> str:
    return "".join(w[0] for w in name.split() if w)[:2].upper()


def road_variants(statuses: Sequence[str]) -> List[str]:
    """Lit state of each stop row in one chapter: 'unlit', 'in' or 'full'.

    Upstream lights the road from the chapter top through the last watched stop
    (even with unwatched stops before it), and through the tail when the
    chapter's last stop is watched. Row k covers the road from halfway to the
    previous stop to halfway to the next one, so:
      k < last watched           -> full
      k == last watched (not end) -> in   (lit from the row top to the stop)
      k == last watched == end    -> full (the tail is lit too)
      k > last watched           -> unlit
    """
    last = -1
    for k, s in enumerate(statuses):
        if s == WATCHED:
            last = k
    out = []
    n = len(statuses)
    for k in range(n):
        if k < last:
            out.append("full")
        elif k == last:
            out.append("full" if last == n - 1 else "in")
        else:
            out.append("unlit")
    return out
