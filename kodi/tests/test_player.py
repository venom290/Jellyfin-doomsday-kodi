import os
import sqlite3
import threading

import pytest
import xbmc
import xbmcgui
from dialog_script import DialogScript

from doomsday.api import session as sess
from doomsday.api.doomsday import DoomsdayApi
from doomsday.api.http import JellyfinClient
from doomsday.kodi import util
from doomsday.playback import jf4k, player
from doomsday.playback.player import Playback, Tracker
from doomsday.ui.app import App

USER = "4a6f686e2d446f652d55736572000001"
JF4K = "System.HasAddon(plugin.video.jellyfin)"


# -- Tracker ------------------------------------------------------------------------

class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def test_our_playback_start_and_stop():
    t = Tracker()
    t.arm()
    assert t.started() and t.ours
    gen = t.stopped(ended=False)
    assert gen is not None and t.settle(gen)


def test_unrelated_playback_is_ignored():
    t = Tracker()
    assert not t.started()
    assert t.stopped() is None and t.stopped(ended=True) is None


def test_stop_before_av_started_still_counts():
    t = Tracker()
    t.arm()
    gen = t.stopped()  # e.g. the file failed to open
    assert gen is not None and t.settle(gen)
    assert not t.started()  # a late start event of that attempt is not ours


def test_duplicate_start_events():
    t = Tracker()
    t.arm()
    assert t.started() and t.started()  # onPlayBackStarted, then onAVStarted
    gen = t.stopped()
    assert t.settle(gen)


def test_previous_video_stopping_for_ours_is_not_our_stop():
    t = Tracker()
    t.arm(playing_now=True)
    assert t.stopped() is None  # the old video made way
    assert t.started()
    assert t.stopped() is not None


def test_stop_while_still_playing_is_not_the_end():
    t = Tracker()
    t.arm()
    t.started()
    assert t.stopped(ended=True, playing_now=True) is None  # playlist moved on
    assert t.ours


def test_ended_then_next_item_continues_ours():
    clock = Clock()
    t = Tracker(clock)
    t.arm()
    t.started()
    gen = t.stopped(ended=True)
    clock.t += 3  # Up Next starts the next episode
    assert t.started()
    assert not t.settle(gen)  # not the end of viewing yet
    gen2 = t.stopped(ended=False)
    assert t.settle(gen2)


def test_stopped_by_user_does_not_chain():
    clock = Clock()
    t = Tracker(clock)
    t.arm()
    t.started()
    t.stopped(ended=False)
    clock.t += 3
    assert not t.started()


def test_chain_window_and_arm_expire():
    clock = Clock()
    t = Tracker(clock)
    t.arm()
    t.started()
    t.stopped(ended=True)
    clock.t += player.CHAIN_S + 1
    assert not t.started()
    t.arm()
    clock.t += player.ARM_S + 1
    assert not t.armed and not t.started()


def test_disarm():
    t = Tracker()
    t.arm()
    t.disarm()
    assert not t.started() and t.stopped() is None


# -- Playback ---------------------------------------------------------------------------

@pytest.fixture
def app(fake_server):
    s = sess.Session(fake_server.url, USER, fake_server.token, "jf4k", user_name="tester")
    c = JellyfinClient(s.server, s.token, borrowed=True)
    return App(s, c, DoomsdayApi(c))


@pytest.fixture
def route(app):
    return app.api.route("mcu", "release")


@pytest.fixture
def jdb():
    """jellyfin.db in the stub special://database/, empty unless a test maps items."""
    path = util.translate("special://database/jellyfin.db")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        os.remove(path)
    c = sqlite3.connect(path)
    c.execute("CREATE TABLE jellyfin(jellyfin_id TEXT UNIQUE, media_type TEXT, kodi_id INTEGER)")
    c.commit()

    def add(item_id, media_type, kodi_id):
        c.execute("INSERT INTO jellyfin VALUES (?, ?, ?)", (jf4k.normalize_id(item_id), media_type, kodi_id))
        c.commit()

    yield add
    c.close()
    os.remove(path)


def opens():
    return [r["params"] for r in xbmc.rpc_calls if r["method"] == "Player.Open"]


def first(route, **kw):
    for n in route.nodes:
        if all(getattr(n, k) == v for k, v in kw.items()):
            return n
    raise AssertionError("no node {}".format(kw))


def test_movie_in_library_opens_the_kodi_item(app, route, jdb):
    movie = first(route, type="movie", status="owned")
    jdb(movie.item_id, "movie", 107)
    pb = Playback(app, lambda: None)
    assert pb.play(movie)
    assert opens() == [{"item": {"movieid": 107}, "options": {"resume": True}}]
    assert pb.tracker.armed and xbmc.played == []
    assert pb.play(movie, resume=False)
    assert opens()[-1]["options"] == {"resume": False}


def test_series_plays_next_episode_in_its_seasons(app, route, jdb):
    show = first(route, type="tv", status="inProgress") if any(
        n.type == "tv" and n.status == "inProgress" for n in route.nodes) else first(route, type="tv", status="owned")
    eps = app.api.episodes(show.item_id, USER)
    from doomsday.api.doomsday import next_episode
    nxt = next_episode(eps, show.seasons)
    jdb(nxt["Id"], "episode", 5001)
    pb = Playback(app, lambda: None)
    assert pb.play(show)
    assert opens() == [{"item": {"episodeid": 5001}, "options": {"resume": True}}]


def test_not_synced_goes_through_jellyfin_for_kodi(app, route, jdb):
    xbmc.cond_visibility[JF4K] = True
    watching = first(route, type="movie", status="inProgress")
    pb = Playback(app, lambda: None)
    assert pb.play(watching)
    assert opens() == []
    assert xbmc.played == [jf4k.plugin_url(watching.item_id) + "&timestamp=1500"]  # 25 min from the server
    assert pb.play(watching, resume=False)
    assert xbmc.played[-1].endswith("&timestamp=0")
    assert "mode=play&id=" + jf4k.normalize_id(watching.item_id) in xbmc.played[-1]


def test_no_jellyfin_for_kodi_explains(app, route, jdb, monkeypatch):
    movie = first(route, type="movie", status="owned")
    script = DialogScript(monkeypatch)
    script.expect("ok", True)
    assert not Playback(app, lambda: None).play(movie)
    script.done()
    assert "Jellyfin for Kodi" in script.shown("ok")[0][0][1]
    assert opens() == [] and xbmc.played == []


def test_missing_node_does_not_play(app, route, jdb):
    missing = first(route, status="missing")
    assert not Playback(app, lambda: None).play(missing)
    assert opens() == [] and xbmc.played == []
    assert xbmcgui.notifications and missing.title in xbmcgui.notifications[-1][1]
    assert not Playback(app, lambda: None).play(None)


def test_player_open_error(app, route, jdb, monkeypatch):
    movie = first(route, type="movie", status="owned")
    jdb(movie.item_id, "movie", 107)

    def refuse(req):
        raise RuntimeError("Invalid params")

    monkeypatch.setattr(xbmc, "rpc_handler", refuse)
    script = DialogScript(monkeypatch)
    script.expect("ok", True)
    pb = Playback(app, lambda: None)
    assert not pb.play(movie)
    script.done()
    assert not pb.tracker.armed
    assert len(opens()) == 1 and xbmc.played == []


def test_stale_library_id_falls_back_to_jellyfin_for_kodi(app, route, jdb, monkeypatch):
    xbmc.cond_visibility[JF4K] = True
    movie = first(route, type="movie", status="owned")
    jdb(movie.item_id, "movie", 107)

    def refuse(req):
        raise RuntimeError("Invalid params")

    monkeypatch.setattr(xbmc, "rpc_handler", refuse)
    pb = Playback(app, lambda: None)
    assert pb.play(movie, resume=False)
    assert len(opens()) == 1
    assert xbmc.played == [jf4k.plugin_url(movie.item_id) + "&timestamp=0"]
    assert pb.tracker.armed


def test_choose_episode(app, route, jdb, monkeypatch):
    xbmc.cond_visibility[JF4K] = True
    show = first(route, type="tv", status="owned")
    picked = {}

    def choose(heading, items, preselect=-1, useDetails=False, **kw):
        picked.update(heading=heading, labels=[i.getLabel() for i in items],
                      label2=[i.getLabel2() for i in items], preselect=preselect, details=useDetails)
        return 3

    script = DialogScript(monkeypatch)
    script.expect("select", choose)
    assert Playback(app, lambda: None).choose_episode(show)
    script.done()
    season = (show.seasons or [1])[0]
    assert picked["details"] and picked["heading"].startswith(show.title)
    assert picked["heading"].lower().count("season") == 1
    assert picked["labels"][:2] == ["S{}E1 · Episode 1".format(season), "S{}E2 · Episode 2".format(season)]
    assert picked["preselect"] == 0 and set(picked["label2"]) == {""}
    eps = player.episode_list(app.api.episodes(show.item_id, USER), show.seasons)
    assert xbmc.played == [jf4k.plugin_url(eps[3]["Id"]) + "&timestamp=0"]


class FakeApi:
    def __init__(self, episodes):
        self._eps = episodes

    def episodes(self, series_id, user_id):
        return self._eps


def test_choose_episode_marks_watched_and_preselects_next(monkeypatch, jdb):
    from doomsday.core.models import NodeState
    eps = [{"Id": "e{}".format(i), "ParentIndexNumber": 2, "IndexNumber": i, "Name": "Ep {}".format(i),
            "UserData": {"Played": i <= 2, "PlaybackPositionTicks": 9 * 10_000_000 if i == 3 else 0}}
           for i in range(1, 6)] + [{"Id": "x", "ParentIndexNumber": 1, "IndexNumber": 1}]
    jdb("e3", "episode", 77)
    s = sess.Session("http://h", USER, "t", "own")
    fake_app = type("A", (), {"api": FakeApi(eps), "session": s, "client": None})()
    node = NodeState(key="loki-s2", title="Loki", year=2023, type="tv", tmdb=1, status="inProgress",
                     seasons=[2], item_id="series")
    seen = {}

    def choose(heading, items, preselect=-1, useDetails=False, **kw):
        seen.update(items=items, preselect=preselect)
        return preselect

    script = DialogScript(monkeypatch)
    script.expect("select", choose)
    assert Playback(fake_app, lambda: None).choose_episode(node)
    items = seen["items"]
    assert [i.getLabel() for i in items] == ["S2E{} · Ep {}".format(i, i) for i in range(1, 6)]
    assert [i.getLabel2() for i in items] == ["Watched", "Watched", "In progress", "", ""]
    tick = os.path.join(util.ADDON_PATH, "resources", "skins", "Default", "media", "ui", "seal.png")
    if os.path.exists(tick):
        assert items[0].getArt("icon") == tick and items[2].getArt("icon") == ""
    assert seen["preselect"] == 2
    assert opens() == [{"item": {"episodeid": 77}, "options": {"resume": True}}]


def test_choose_episode_cancel(app, route, monkeypatch):
    show = first(route, type="tv", status="owned")
    script = DialogScript(monkeypatch)
    script.expect("select", -1)
    assert not Playback(app, lambda: None).choose_episode(show)
    assert opens() == [] and xbmc.played == []


def test_episode_list_filter_and_labels():
    eps = [{"Id": "b", "ParentIndexNumber": 1, "IndexNumber": 2, "Name": "Two"},
           {"Id": "s", "ParentIndexNumber": 0, "IndexNumber": 1},
           {"Id": "a", "ParentIndexNumber": 1, "IndexNumber": 1, "Name": "One"},
           {"Id": "c", "ParentIndexNumber": 2, "IndexNumber": 1}]
    assert [e["Id"] for e in player.episode_list(eps, None)] == ["a", "b", "c"]
    assert [e["Id"] for e in player.episode_list(eps, [2])] == ["c"]
    assert [e["Id"] for e in player.episode_list(eps, [0, 1])] == ["s", "a", "b"]
    assert player.episode_label(eps[0]) == "S1E2 · Two"
    assert player.episode_label({}) == "S0E0 · Episode"


def wait_for(event, timeout=2.0):
    assert event.wait(timeout), "timed out"


def test_on_stopped_for_our_playback_only(app, route, jdb, monkeypatch):
    monkeypatch.setattr(player, "SETTLE_S", 0.01)
    movie = first(route, type="movie", status="owned")
    jdb(movie.item_id, "movie", 107)
    calls = []
    done = threading.Event()

    def stopped():
        calls.append(1)
        done.set()

    pb = Playback(app, stopped)
    kp = pb._player
    # Unrelated playback: nothing.
    kp.playing = True
    kp.onPlayBackStarted()
    kp.onAVStarted()
    kp.playing = False
    kp.onPlayBackStopped()
    # Ours: started, then stopped.
    assert pb.play(movie)
    kp.playing = True
    kp.onPlayBackStarted()
    kp.onAVStarted()
    kp.playing = False
    kp.onPlayBackEnded()
    wait_for(done)
    assert calls == [1]
    # Ours again, stopped before the picture came up.
    done.clear()
    assert pb.play(movie)
    kp.onPlayBackStopped()
    wait_for(done)
    assert calls == [1, 1]
    # After stop_listening: nothing more.
    pb.stop_listening()
    kp.playing = True
    kp.onAVStarted()
    kp.playing = False
    kp.onPlayBackStopped()
    assert pb.on_stopped is None and calls == [1, 1]
