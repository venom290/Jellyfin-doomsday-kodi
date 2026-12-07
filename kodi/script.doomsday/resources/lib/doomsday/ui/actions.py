"""The action list for one title (the context menu on a stop, a face or the
hero, and MORE in the detail dialog; PORTING_PLAN §8.2, F22–F24).

Pure Python, no Kodi imports: ui/home.py shows the list and carries out the
chosen action; kodi/tests/test_actions.py checks which actions each state gets.
"""

from typing import List, Optional, Tuple

from ..core.models import IN_PROGRESS, WATCHED, NodeState

# Action ids (also what detail.show() returns).
PLAY = "play"                    # resume / play (a series: its next episode)
PLAY_FROM_START = "restart"      # without resuming (a series: from its first episode)
CHOOSE_EPISODE = "episodes"
ROUTE_FROM_HERE = "route"        # this title and everything owned after it
MARK_WATCHED = "watched"
MARK_UNWATCHED = "unwatched"
OPEN_IN_LIBRARY = "library"      # Kodi's own info dialog (Jellyfin for Kodi synced it)
DETAILS = "details"
OPTIONS = "options"              # the map's options menu (refresh, missing titles, ...)

OPTIONS_LABEL = "Options…"        # the MORE button keeps its label; this is the list item
OPTIONS_HEADING = "Options"       # the options menu's heading

Action = Tuple[str, str]  # (id, label)


def title_actions(node: Optional[NodeState], in_library: bool = False, can_play: bool = True,
                  in_detail: bool = False) -> List[Action]:
    """The list for `node`, in this order: Resume, Watch or Watch again (the
    buttons' words); Play from the beginning (when started); Choose episode
    (series); Play route from here; Mark watched / Mark unwatched; Open in
    Kodi library (when synced); Details (not from the detail dialog itself);
    Options…."""
    out: List[Action] = []
    if node is None:
        return [(OPTIONS, OPTIONS_LABEL)]
    owned = node.owned
    tv = node.type == "tv"
    if owned and can_play:
        started = node.status == IN_PROGRESS
        out.append((PLAY, "Resume" if started else ("Watch again" if node.status == WATCHED else "Watch")))
        if started:
            out.append((PLAY_FROM_START, "Play from the beginning"))
        if tv:
            out.append((CHOOSE_EPISODE, "Choose episode"))
        out.append((ROUTE_FROM_HERE, "Play route from here"))
    if owned:
        if node.status != WATCHED:
            out.append((MARK_WATCHED, "Mark watched"))
        if node.status in (WATCHED, IN_PROGRESS):
            out.append((MARK_UNWATCHED, "Mark unwatched"))
        if in_library:
            out.append((OPEN_IN_LIBRARY, "Open in Kodi library"))
    if not in_detail:
        out.append((DETAILS, "Details"))
    out.append((OPTIONS, OPTIONS_LABEL))
    return out


def labels(actions: List[Action]) -> List[str]:
    return [label for _, label in actions]
