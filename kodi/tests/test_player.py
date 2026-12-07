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
                      label2=[i.getLabel2() for i in items], preselect=preselect, details=useDetails,
                      builtins=list(xbmc.builtins))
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
    # The episodes were fetched under the busy spinner, closed before the list opened.
    assert picked["builtins"] == ["ActivateWindow(busydialognocancel)", "Dialog.Close(busydialognocancel)"]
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
    assert Playback(app, lambda: None).choose_episode(show) is None   # backed out (the sheet reopens)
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


# -- Play route (F22), from the beginning, open in Kodi's library (F23) ----------------------

from doomsday.playback import queue as rq  # noqa: E402


class KodiRpc:
    """Answers JSON-RPC like Kodi for the library ids it knows (others: Invalid params)."""

    def __init__(self, movies=(), episodes=(), resume=None, details=None):
        self.movies, self.episodes = set(movies), set(episodes)
        self.resume = resume or {}
        self.details = details or {}

    def __call__(self, req):
        m, p = req["method"], req.get("params") or {}
        if m == "Playlist.Add":
            item = p["item"]
            if ("movieid" in item and item["movieid"] not in self.movies) or \
                    ("episodeid" in item and item["episodeid"] not in self.episodes):
                raise RuntimeError("Invalid params")
        if m in ("VideoLibrary.GetMovieDetails", "VideoLibrary.GetEpisodeDetails"):
            key, kind = ("movieid", "movie") if "movieid" in p else ("episodeid", "episode")
            if p[key] not in (self.movies if kind == "movie" else self.episodes):
                raise RuntimeError("Invalid params")
            d = dict(self.details.get(p[key], {}), resume={"position": self.resume.get(p[key], 0), "total": 600})
            return {kind + "details": d}
        if m == "VideoLibrary.GetTVShowDetails":
            return {"tvshowdetails": self.details.get(p["tvshowid"], {"title": "Show"})}
        return "OK"


def playlist_calls():
    return [(r["method"], r["params"]) for r in xbmc.rpc_calls
            if r["method"].startswith("Playlist.") or r["method"] == "Player.Open"]


class Tag:
    def __init__(self, dbid, media_type="movie"):
        self.dbid = dbid
        self.media_type = media_type

    def getDbId(self):
        return self.dbid

    def getMediaType(self):
        return self.media_type


def route_after(route, key, **kw):
    """Owned nodes after `key` matching kw, in route order."""
    keys = [n.key for n in route.nodes]
    return [n for n in route.nodes[keys.index(key) + 1:] if n.owned and all(getattr(n, k) == v for k, v in kw.items())]


def test_play_route_queues_library_items_in_route_order(app, route, jdb, monkeypatch):
    nu = route.node(route.next_up_key)
    assert nu.type == "movie" and nu.status == "inProgress"
    movie2 = route_after(route, nu.key, type="movie", status="owned")[0]
    show = route_after(route, nu.key, type="tv", status="owned")[0]
    eps = [e for e in rq.node_episodes(app.api.episodes(show.item_id, USER), show.seasons) if not rq.played(e)]
    jdb(nu.item_id, "movie", 301)
    jdb(movie2.item_id, "movie", 302)
    jdb(eps[0]["Id"], "episode", 401)
    jdb(eps[1]["Id"], "episode", 402)
    monkeypatch.setattr(xbmc, "rpc_handler", KodiRpc(movies=[301, 302], episodes=[401, 402], resume={301: 40}))
    pb = Playback(app, lambda: None)
    res = pb.play_route(route.nodes, nu.key, skip_watched=True)

    order = sorted([(nu, [{"movieid": 301}]), (movie2, [{"movieid": 302}]),
                    (show, [{"episodeid": 401}, {"episodeid": 402}])],
                   key=lambda x: [n.key for n in route.nodes].index(x[0].key))
    expected = [("Playlist.Clear", {"playlistid": 1})]
    for _, items in order:
        expected += [("Playlist.Add", {"playlistid": 1, "item": i}) for i in items]
    expected.append(("Player.Open", {"item": {"playlistid": 1, "position": 0}}))
    assert playlist_calls() == expected
    assert [e.item_id for e in res.started][0] == nu.item_id and len(res.started) == 4
    owned_after = rq.build(route.nodes, nu.key, True, lambda n: app.api.episodes(n.item_id, USER),
                           lambda e: {"x": 1}, limit=10_000)
    assert res.skipped == len(owned_after.entries) - 4 and not res.more   # only what Kodi plays counts to the cap
    assert res.summary.startswith("Playing 3 titles from up next, skipping what you’ve watched")
    assert "skipped, not in the Kodi library yet" in res.summary
    assert pb.tracker.armed and xbmc.played == []

    # The first item resumes once its picture is up (playlists start from 0), once.
    kp = pb._player
    seeks = []
    monkeypatch.setattr(kp, "getVideoInfoTag", lambda: Tag(301), raising=False)
    monkeypatch.setattr(kp, "seekTime", seeks.append, raising=False)
    kp.playing = True
    kp.onPlayBackStarted()
    kp.onAVStarted()
    kp.onAVStarted()
    assert seeks == [40.0]


def test_play_route_seek_only_for_the_first_item(app, route, jdb, monkeypatch):
    nu = route.node(route.next_up_key)
    jdb(nu.item_id, "movie", 301)
    monkeypatch.setattr(xbmc, "rpc_handler", KodiRpc(movies=[301], resume={301: 40}))
    pb = Playback(app, lambda: None)
    assert pb.play_route(route.nodes, nu.key, skip_watched=True).started
    kp = pb._player
    seeks = []
    monkeypatch.setattr(kp, "getVideoInfoTag", lambda: Tag(999), raising=False)   # something else plays
    monkeypatch.setattr(kp, "seekTime", seeks.append, raising=False)
    kp.playing = True
    kp.onAVStarted()
    assert seeks == []
    # Movie and episode ids overlap: episode 301 is not movie 301.
    pb.play_route(route.nodes, nu.key, skip_watched=True)
    monkeypatch.setattr(kp, "getVideoInfoTag", lambda: Tag(301, "episode"), raising=False)
    kp.onAVStarted()
    assert seeks == []
    # No resume point: no seek pending.
    monkeypatch.setattr(xbmc, "rpc_handler", KodiRpc(movies=[301]))
    pb.play_route(route.nodes, nu.key, skip_watched=True)
    assert pb._seek is None


def test_play_route_unknown_resume_point_adds_no_timestamp(app, route, jdb, monkeypatch):
    """The server didn't say where to resume: leave it to Jellyfin for Kodi (no &timestamp=0)."""
    xbmc.cond_visibility[JF4K] = True
    nu = route.node(route.next_up_key)
    monkeypatch.setattr(xbmc, "rpc_handler", KodiRpc())
    pb = Playback(app, lambda: None)
    monkeypatch.setattr(pb, "_resume_point", lambda *a: None)
    assert pb.play_route(route.nodes, nu.key, skip_watched=True).started
    adds = [p["item"] for m, p in playlist_calls() if m == "Playlist.Add"]
    assert adds[0] == {"file": jf4k.plugin_url(nu.item_id)}


@pytest.mark.parametrize("refused", ["Playlist.Clear", "Player.Open"])
def test_play_route_kodi_refusing_the_playlist_is_not_a_sync_problem(app, route, jdb, monkeypatch, refused):
    nu = route.node(route.next_up_key)
    jdb(nu.item_id, "movie", 301)
    rpc = KodiRpc(movies=[301], resume={301: 40})

    def handler(req):
        if req["method"] == refused:
            raise RuntimeError("busy")
        return rpc(req)

    monkeypatch.setattr(xbmc, "rpc_handler", handler)
    pb = Playback(app, lambda: None)
    assert pb.play_route(route.nodes, nu.key, skip_watched=True) is None   # reported already
    assert "playlist" in xbmcgui.notifications[-1][1] and "sync" not in xbmcgui.notifications[-1][1]
    assert pb._seek is None and not pb.tracker.armed


def test_play_route_through_jellyfin_for_kodi(app, route, jdb, monkeypatch):
    """Unsynced titles and stale ids go through Jellyfin for Kodi's play route; the first resumes."""
    xbmc.cond_visibility[JF4K] = True
    nu = route.node(route.next_up_key)
    jdb(nu.item_id, "movie", 999)              # stale: Kodi refuses it
    monkeypatch.setattr(xbmc, "rpc_handler", KodiRpc())
    pb = Playback(app, lambda: None)
    res = pb.play_route(route.nodes, nu.key, skip_watched=True)
    adds = [p["item"] for m, p in playlist_calls() if m == "Playlist.Add"]
    assert adds[0] == {"movieid": 999}
    assert adds[1] == {"file": jf4k.plugin_url(nu.item_id) + "&timestamp=1500"}   # 25 min from the server
    assert all("timestamp" not in a["file"] for a in adds[2:])
    assert len(res.started) == len(adds) - 1 and res.skipped == 0
    assert len(res.started) <= rq.MAX_ITEMS
    assert pb._seek is None and playlist_calls()[-1][0] == "Player.Open"


def test_play_route_from_here_keeps_watched_titles(app, route, jdb, monkeypatch):
    watched = route.nodes[0]
    assert watched.status == "watched" and watched.type == "movie"
    jdb(watched.item_id, "movie", 300)
    monkeypatch.setattr(xbmc, "rpc_handler", KodiRpc(movies=[300]))
    pb = Playback(app, lambda: None)
    res = pb.play_route(route.nodes, watched.key, skip_watched=False)
    assert [e.item_id for e in res.started] == [watched.item_id]
    assert ("Playlist.Add", {"playlistid": 1, "item": {"movieid": 300}}) in playlist_calls()
    # From up next, the watched title is left out: nothing queued, nothing opened.
    del xbmc.rpc_calls[:]
    res = pb.play_route(route.nodes, watched.key, skip_watched=True)
    assert res.started == [] and res.skipped > 0
    assert playlist_calls() == []


def test_play_route_with_nothing_playable(app, route, jdb):
    nu = route.node(route.next_up_key)
    pb = Playback(app, lambda: None)
    res = pb.play_route(route.nodes, nu.key, skip_watched=True)
    assert res.started == [] and res.skipped > 0 and res.summary == ""
    assert playlist_calls() == [] and not pb.tracker.armed


def test_play_from_the_beginning(app, route, jdb, monkeypatch):
    show = first(route, type="tv", status="owned")
    eps = rq.node_episodes(app.api.episodes(show.item_id, USER), show.seasons)
    jdb(eps[0]["Id"], "episode", 501)
    pb = Playback(app, lambda: None)
    assert pb.play(show, from_start=True)
    assert opens() == [{"item": {"episodeid": 501}, "options": {"resume": False}}]
    movie = first(route, type="movie", status="inProgress")
    jdb(movie.item_id, "movie", 107)
    assert pb.play(movie, from_start=True)
    assert opens()[-1] == {"item": {"movieid": 107}, "options": {"resume": False}}


def test_open_in_kodi_library(app, route, jdb, monkeypatch):
    shown = []
    monkeypatch.setattr(xbmcgui.Dialog, "info", lambda self, li: shown.append(li), raising=False)
    movie = first(route, type="movie", status="owned")
    show = first(route, type="tv", status="owned")
    jdb(movie.item_id, "movie", 301)
    jdb(show.item_id, "tvshow", 21)
    details = {301: {"title": "A Movie", "file": "/media/a.mkv", "art": {"poster": "image://p/"}, "year": 2014}}
    monkeypatch.setattr(xbmc, "rpc_handler", KodiRpc(movies=[301], details=details))
    pb = Playback(app, lambda: None)
    assert pb.open_in_library(movie)
    assert shown[-1].getLabel() == "A Movie" and shown[-1].getPath() == "/media/a.mkv"
    assert shown[-1].getArt("poster") == "image://p/"
    req = [r for r in xbmc.rpc_calls if r["method"] == "VideoLibrary.GetMovieDetails"][-1]["params"]
    assert req["movieid"] == 301 and "plot" in req["properties"] and "cast" in req["properties"]
    assert pb.open_in_library(show)
    assert shown[-1].getPath() == "videodb://tvshows/titles/21/"
    # Not synced, or a stale id: a notification, no dialog.
    other = first(route, type="movie", status="watched")
    assert not pb.open_in_library(other)
    jdb(other.item_id, "movie", 777)
    assert not pb.open_in_library(other)
    assert len(shown) == 2 and "library" in xbmcgui.notifications[-1][1]
    assert player.library_item(other.item_id) == ("movie", 777)
    assert player.library_item(None) is None


def test_info_item_fills_the_tag_on_kodi_20():
    calls = {}

    class FakeTag:
        def __getattr__(self, name):
            return lambda *a: calls.setdefault(name, a)

    class LI(xbmcgui.ListItem):
        def getVideoInfoTag(self):
            return FakeTag()

    orig = xbmcgui.ListItem
    xbmcgui.ListItem = LI
    try:
        li = player.info_item("episode", 9, {"title": "Pilot", "plot": "P", "season": 1, "episode": 2,
                                             "genre": ["Drama"], "rating": 7.5, "votes": 10,
                                             "resume": {"position": 30, "total": 60}, "file": "/x.mkv",
                                             "cast": [{"name": "A", "role": "B"}]})
    finally:
        xbmcgui.ListItem = orig
    assert isinstance(li, LI)
    assert calls["setDbId"] == (9,) and calls["setMediaType"] == ("episode",)
    assert calls["setTitle"] == ("Pilot",) and calls["setSeason"] == (1,) and calls["setEpisode"] == (2,)
    assert calls["setGenres"] == (["Drama"],) and calls["setRating"][:2] == (7.5, 10)
    assert calls["setResumePoint"] == (30.0, 60.0) and calls["setFilenameAndPath"] == ("/x.mkv",)
