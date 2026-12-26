"""The action list for one title (the context menu on a stop, a face or the
hero, and MORE in the detail dialog; PORTING_PLAN §8.2, F22–F24).

Pure Python, no Kodi imports: ui/home.py shows the list and carries out the
chosen action; kodi/tests/test_actions.py checks which actions each state gets.
"""

from typing import List, Optional, Tuple

from ..core.models import IN_PROGRESS, MISSING, WATCHED, NodeState, SeerrStatus

# Action ids (also what detail.show() returns).
PLAY = "play"                    # resume / play (a series: its next episode)
PLAY_FROM_START = "restart"      # without resuming (a series: from its first episode)
CHOOSE_EPISODE = "episodes"
ROUTE_FROM_HERE = "route"        # this title and everything owned after it
MARK_WATCHED = "watched"
MARK_UNWATCHED = "unwatched"
OPEN_IN_LIBRARY = "library"      # Kodi's own info dialog (Jellyfin for Kodi synced it)
SEEN = "seen"                    # server 2.x: watched somewhere else (not in the library)
UNSEEN = "unseen"                # take that mark back
REQUEST = "request"              # server 2.x with Seerr: ask for a missing title
DETAILS = "details"
OPTIONS = "options"              # the map's options menu (refresh, missing titles, ...)

OPTIONS_LABEL = "Options…"        # the MORE button keeps its label; this is the list item
OPTIONS_HEADING = "Options"       # the options menu's heading

Action = Tuple[str, str]  # (id, label)


def title_actions(node: Optional[NodeState], in_library: bool = False, can_play: bool = True,
                  in_detail: bool = False, can_mark_seen: bool = False, can_request: bool = False) -> List[Action]:
    """The list for `node`, in this order: Resume, Watch or Watch again (the
    buttons' words); Play from the beginning (when started); Choose episode
    (series); Play route from here; Mark watched / Mark unwatched; Open in
    Kodi library (when synced); Details (not from the detail dialog itself);
    Options….

    A title not in the library gets, from a 2.x server, Request in Seerr (when
    `can_request`) and Mark watched (seen elsewhere); one marked that way gets
    Not watched yet instead of Mark unwatched (upstream's NodeCard)."""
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
        if node.marked_watched:
            out.append((UNSEEN, "Not watched yet"))
        elif node.status in (WATCHED, IN_PROGRESS):
            out.append((MARK_UNWATCHED, "Mark unwatched"))
        if in_library:
            out.append((OPEN_IN_LIBRARY, "Open in Kodi library"))
    elif node.marked_watched:
        out.append((UNSEEN, "Not watched yet"))
    elif node.status == MISSING:
        if can_request:
            out.append((REQUEST, "Request in Seerr"))
        if can_mark_seen:
            out.append((SEEN, "Mark watched (seen elsewhere)"))
    if not in_detail:
        out.append((DETAILS, "Details"))
    out.append((OPTIONS, OPTIONS_LABEL))
    return out


def labels(actions: List[Action]) -> List[str]:
    return [label for _, label in actions]


def seerr_text(title: str, status: SeerrStatus) -> str:
    """What Seerr said about a title, after looking it up or requesting it (NodeCard.svelte)."""
    st = status.state
    if st == "Pending":
        return "{} is requested. It's waiting for approval in Seerr.".format(title)
    if st == "Processing":
        return "{} is requested and approved. It shows up here once it lands in Jellyfin.".format(title)
    if st == "Partial":
        return "Some of {} is available already. Request the rest, or check Jellyfin.".format(title)
    if st == "Available":
        return "Seerr has {}. It shows up here after Jellyfin's next library scan.".format(title)
    if st == "Blocked":
        return "{} is blocked in Seerr, so it can't be requested.".format(title)
    if st == "NoAccount":
        return "To request titles, ask your Jellyfin admin to import you into Seerr."
    if st == "Off":
        return "Requests aren't set up on this server."
    if st in ("Refused", "Error"):
        return status.message or "Seerr didn't accept the request."
    if st == "None":
        return "{} isn't requested yet.".format(title)
    return status.message or "Seerr couldn't say where {} stands. Try again in a bit.".format(title)


def request_label(status: SeerrStatus) -> str:
    return "Request the rest" if status.state == "Partial" else "Request"
