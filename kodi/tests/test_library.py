"""Mark watched / unwatched (api/library.py): which episodes change, the texts,
and the calls against a fake server of its own (marks change its library, so
the session-wide fake server stays untouched)."""

import json
import os
import sys
import threading
from http.server import ThreadingHTTPServer

import pytest

from doomsday.api import library as L
from doomsday.api.doomsday import DoomsdayApi
from doomsday.api.http import HttpError, JellyfinClient
from doomsday.core.models import NodeState

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(os.path.dirname(HERE), "tools")
REPO = os.path.dirname(os.path.dirname(HERE))
USER = "4a6f686e2d446f652d55736572000001"


def ep(n, season=1, played=False, pos_s=0, with_id=True):
    e = {"ParentIndexNumber": season, "IndexNumber": n,
         "UserData": {"Played": played, "PlaybackPositionTicks": int(pos_s * 10_000_000)}}
    if with_id:
        e["Id"] = "s{}e{}".format(season, n)
    return e


def series(title="Loki", seasons=(1,)):
    return NodeState(key="x", title=title, year=2021, type="tv", tmdb=1, status="inProgress",
                     seasons=list(seasons) if seasons else None, item_id="sid")


# -- which episodes ----------------------------------------------------------------------

EPS = [ep(3), ep(1, played=True), ep(2, pos_s=120), ep(4, with_id=False), ep(1, season=2, played=True),
       ep(1, season=0)]


def test_mark_watched_takes_the_unwatched_episodes_of_the_node_seasons_in_order():
    assert [e["Id"] for e in L.episodes_to_mark(EPS, [1], True)] == ["s1e2", "s1e3"]


def test_mark_unwatched_takes_watched_and_started_episodes():
    assert [e["Id"] for e in L.episodes_to_mark(EPS, [1], False)] == ["s1e1", "s1e2"]


def test_without_seasons_every_season_but_specials():
    assert [e["Id"] for e in L.episodes_to_mark(EPS, None, False)] == ["s1e1", "s1e2", "s2e1"]
    assert [e["Id"] for e in L.episodes_to_mark(EPS, None, True)] == ["s1e2", "s1e3"]


def test_nothing_to_mark():
    assert L.episodes_to_mark([ep(1, played=True)], [1], True) == []
    assert L.episodes_to_mark([ep(1)], [1], False) == []
    assert L.episodes_to_mark([], [1], True) == []


# -- texts -------------------------------------------------------------------------------

def test_texts():
    wv = series("WandaVision")
    assert L.series_name(wv) == "WandaVision season 1"
    assert L.series_name(series("Loki (Season 1)")) == "Loki (Season 1)"
    assert L.series_name(series("Daredevil: Born Again", seasons=None)) == "Daredevil: Born Again"
    assert L.series_name(series("What If...?", seasons=(1, 2))) == "What If...? season 1, 2"
    assert L.confirm_text(series("Loki"), 8, True) == "Mark 8 episodes of Loki season 1 watched?"
    assert L.confirm_text(wv, 1, False) == "Mark 1 episode of WandaVision season 1 unwatched?"
    assert L.done_text(wv, True) == "Marked WandaVision season 1 watched."
    assert L.done_text(wv, False, failed=2) == "Couldn’t mark 2 episodes of WandaVision season 1 unwatched."


# -- the server calls --------------------------------------------------------------------

@pytest.fixture(scope="module")
def server():
    pytest.importorskip("PIL")
    if TOOLS not in sys.path:
        sys.path.insert(0, TOOLS)
    import fake_server

    with open(os.path.join(REPO, "packs", "mcu.json"), encoding="utf-8") as f:
        lib = fake_server.Library(json.load(f))
    seen = []

    class Own(fake_server.Handler):
        def log_message(self, fmt, *args):
            pass

        def do_POST(self):
            seen.append(("POST", self.path))
            super().do_POST()

        def do_DELETE(self):
            seen.append(("DELETE", self.path))
            super().do_DELETE()

    Own.lib, Own.token, Own.cache, Own.issued, Own.qc = lib, "library-test-token", {}, set(), {}
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Own)
    httpd.daemon_threads = True
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    url = "http://127.0.0.1:{}".format(httpd.server_port)
    yield url, Own.token, seen
    httpd.shutdown()
    httpd.server_close()


def client(server, token=None):
    url, tok, _ = server
    return JellyfinClient(url, token or tok, borrowed=True)


def nodes(c):
    return {n.key: n for n in DoomsdayApi(c).route("mcu", "release").nodes}


def test_mark_a_movie_watched_and_unwatched(server):
    c = client(server)
    api = L.LibraryApi(c)
    movie = next(n for n in nodes(c).values() if n.type == "movie" and n.status == "owned")
    api.set_played(movie.item_id, USER, True)
    assert server[2][-1] == ("POST", "/UserPlayedItems/{}?userId={}".format(movie.item_id, USER))
    assert nodes(c)[movie.key].status == "watched"
    api.set_played(movie.item_id, USER, False)
    assert server[2][-1] == ("DELETE", "/UserPlayedItems/{}?userId={}".format(movie.item_id, USER))
    assert nodes(c)[movie.key].status == "owned"


def test_mark_a_series_episode_by_episode(server):
    c = client(server)
    api = L.LibraryApi(c)
    show = next(n for n in nodes(c).values() if n.type == "tv" and n.status == "owned")
    eps = DoomsdayApi(c).episodes(show.item_id, USER)
    todo = L.episodes_to_mark(eps, show.seasons, True)
    assert todo
    assert api.set_played_all([e["Id"] for e in todo], USER, True) == []
    after = nodes(c)[show.key]
    assert after.status == "watched"
    assert L.episodes_to_mark(DoomsdayApi(c).episodes(show.item_id, USER), show.seasons, True) == []
    undo = L.episodes_to_mark(DoomsdayApi(c).episodes(show.item_id, USER), show.seasons, False)
    assert api.set_played_all([e["Id"] for e in undo[:1]], USER, False) == []
    assert nodes(c)[show.key].status == "inProgress"


def test_refused_items_are_returned_and_no_answer_raises(server):
    api = L.LibraryApi(client(server))
    assert api.set_played_all(["00000000000000000000000000000bad"], USER, True) == ["00000000000000000000000000000bad"]
    with pytest.raises(HttpError):
        api.set_played("00000000000000000000000000000bad", USER, False)
    dead = L.LibraryApi(JellyfinClient("http://127.0.0.1:9", "t", borrowed=True))
    with pytest.raises(HttpError) as e:
        dead.set_played_all(["a", "b"], USER, True)
    assert e.value.status == 0


def test_wrong_token_is_refused(server):
    api = L.LibraryApi(client(server, token="nope"))
    with pytest.raises(HttpError) as e:
        api.set_played("abc", USER, True)
    assert e.value.status == 401
