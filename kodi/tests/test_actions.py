"""Which actions a title's context menu offers in each state (ui/actions.py)."""

import pytest

from doomsday.core.models import NodeState, SeerrStatus
from doomsday.ui import actions as A


def node(status, type="movie"):  # noqa: A002
    return NodeState(key="k", title="T", year=2020, type=type, tmdb=1, status=status,
                     seasons=[1] if type == "tv" else None, item_id=None if status == "missing" else "id")


def ids(lst):
    return [a for a, _ in lst]


def test_owned_movie():
    acts = A.title_actions(node("owned"), in_library=True)
    assert ids(acts) == [A.PLAY, A.ROUTE_FROM_HERE, A.MARK_WATCHED, A.OPEN_IN_LIBRARY, A.DETAILS, A.OPTIONS]
    assert A.labels(acts) == ["Watch", "Play route from here", "Mark watched", "Open in Kodi library", "Details",
                              "Options…"]


def test_movie_in_progress():
    acts = A.title_actions(node("inProgress"))
    assert ids(acts) == [A.PLAY, A.PLAY_FROM_START, A.ROUTE_FROM_HERE, A.MARK_WATCHED, A.MARK_UNWATCHED,
                         A.DETAILS, A.OPTIONS]
    assert A.labels(acts)[:2] == ["Resume", "Play from the beginning"]


def test_watched_series():
    acts = A.title_actions(node("watched", "tv"), in_library=True)
    assert ids(acts) == [A.PLAY, A.CHOOSE_EPISODE, A.ROUTE_FROM_HERE, A.MARK_UNWATCHED, A.OPEN_IN_LIBRARY,
                         A.DETAILS, A.OPTIONS]
    assert A.labels(acts)[0] == "Watch again"


def test_series_in_progress_has_everything_in_order():
    acts = A.title_actions(node("inProgress", "tv"), in_library=True)
    assert ids(acts) == [A.PLAY, A.PLAY_FROM_START, A.CHOOSE_EPISODE, A.ROUTE_FROM_HERE, A.MARK_WATCHED,
                         A.MARK_UNWATCHED, A.OPEN_IN_LIBRARY, A.DETAILS, A.OPTIONS]


def test_missing_title_only_has_details_and_options():
    assert ids(A.title_actions(node("missing"), in_library=True)) == [A.DETAILS, A.OPTIONS]
    assert ids(A.title_actions(node("missing", "tv"))) == [A.DETAILS, A.OPTIONS]


def test_not_in_kodi_library_leaves_out_open():
    assert A.OPEN_IN_LIBRARY not in ids(A.title_actions(node("owned"), in_library=False))


def test_without_playback_marks_still_work():
    acts = A.title_actions(node("inProgress", "tv"), in_library=True, can_play=False)
    assert ids(acts) == [A.MARK_WATCHED, A.MARK_UNWATCHED, A.OPEN_IN_LIBRARY, A.DETAILS, A.OPTIONS]


@pytest.mark.parametrize("status", ["owned", "inProgress", "watched", "missing"])
def test_in_the_detail_dialog_there_is_no_details_item(status):
    acts = ids(A.title_actions(node(status), in_detail=True))
    assert A.DETAILS not in acts and acts[-1] == A.OPTIONS


def test_no_title_opens_options():
    assert A.title_actions(None) == [(A.OPTIONS, A.OPTIONS_LABEL)]


def test_ids_are_distinct():
    all_ids = [A.PLAY, A.PLAY_FROM_START, A.CHOOSE_EPISODE, A.ROUTE_FROM_HERE, A.MARK_WATCHED, A.MARK_UNWATCHED,
               A.OPEN_IN_LIBRARY, A.DETAILS, A.OPTIONS]
    assert len(set(all_ids)) == len(all_ids)


# -- server 2.x: seen elsewhere, Seerr -------------------------------------------------------

def seen(status="watched", owned=False):
    n = node(status)
    n.marked_watched = True
    if not owned:
        n.item_id = None
    return n


def test_missing_title_gets_request_and_seen_elsewhere_from_a_2x_server():
    acts = A.title_actions(node("missing"), can_mark_seen=True, can_request=True)
    assert ids(acts) == [A.REQUEST, A.SEEN, A.DETAILS, A.OPTIONS]
    assert A.labels(acts)[:2] == ["Request in Seerr", "Mark watched (seen elsewhere)"]
    assert ids(A.title_actions(node("missing"), can_mark_seen=True)) == [A.SEEN, A.DETAILS, A.OPTIONS]


def test_a_title_marked_seen_can_be_taken_back_and_not_requested():
    assert ids(A.title_actions(seen(), can_mark_seen=True, can_request=True)) == [A.UNSEEN, A.DETAILS, A.OPTIONS]
    assert A.labels(A.title_actions(seen(), can_mark_seen=True))[0] == "Not watched yet"


def test_an_owned_title_marked_seen_offers_not_watched_yet_instead_of_mark_unwatched():
    acts = ids(A.title_actions(seen(owned=True), in_library=True, can_mark_seen=True))
    assert A.UNSEEN in acts and A.MARK_UNWATCHED not in acts and A.MARK_WATCHED not in acts
    assert acts[0] == A.PLAY   # it can still be played from the library


@pytest.mark.parametrize("state, words", [
    ("Pending", "waiting for approval"), ("Processing", "approved"), ("Partial", "Request the rest"),
    ("Available", "next library scan"), ("Blocked", "blocked"), ("NoAccount", "import you into Seerr"),
    ("Off", "aren't set up"), ("None", "isn't requested yet"), ("Unknown", "couldn't say"),
])
def test_seerr_text(state, words):
    assert words in A.seerr_text("Thor", SeerrStatus(state))


def test_seerr_refusal_passes_on_seerrs_message():
    assert A.seerr_text("Thor", SeerrStatus("Refused", "Quota reached")) == "Quota reached"
    assert A.seerr_text("Thor", SeerrStatus("Error")) == "Seerr didn't accept the request."
    assert A.request_label(SeerrStatus("Partial")) == "Request the rest"
    assert A.request_label(SeerrStatus("None")) == "Request"
    assert SeerrStatus("Refused").requestable and not SeerrStatus("Pending").requestable
