"""The background service: the widget refresh after playback and library changes."""

import xbmcgui

from doomsday import service as svc
from doomsday import widgets as w


class FakeTimer:
    made = []

    def __init__(self, delay, fn):
        self.delay, self.fn, self.cancelled, self.started = delay, fn, False, False
        FakeTimer.made.append(self)

    def start(self):
        self.started = True

    def cancel(self):
        self.cancelled = True

    def fire(self):
        if not self.cancelled:
            self.fn()


def test_debounce_replaces_pending_runs():
    FakeTimer.made = []
    runs = []
    d = svc.Debounce(lambda: runs.append(1), (3.0, 10.0), timer=FakeTimer)
    d.trigger()
    first = list(FakeTimer.made)
    d.trigger()
    assert [t.delay for t in FakeTimer.made] == [3.0, 10.0, 3.0, 10.0]
    assert all(t.cancelled for t in first) and all(t.started for t in FakeTimer.made)
    for t in FakeTimer.made:
        t.fire()
    assert runs == [1, 1]
    d.cancel()
    assert all(t.cancelled for t in FakeTimer.made)


def test_playback_stop_invalidates_then_refreshes(monkeypatch):
    FakeTimer.made = []
    calls = []
    r = svc.Refresher(lambda hold: calls.append(("invalidate", hold)), lambda v: calls.append(("property", v)),
                      clock=lambda: 1796626439.7)
    r.after_stop = svc.Debounce(r.refresh, svc.REFRESH_AFTER_STOP_S, timer=FakeTimer)
    r.playback_stopped()
    assert calls == [("invalidate", svc.HOLD_AFTER_STOP_S)]  # nothing fetched before the refresh is kept
    assert [t.delay for t in FakeTimer.made] == list(svc.REFRESH_AFTER_STOP_S)
    FakeTimer.made[0].fire()
    assert calls[1:] == [("invalidate", 0.0), ("property", "1796626439")]


def test_player_reports_video_stops_only():
    stops = []
    p = svc._Player(lambda: stops.append(1))
    p.playing = True  # a video
    p.onAVStarted()
    p.playing = False
    p.onPlayBackStopped()
    assert stops == [1]
    p.onPlayBackEnded()  # no second report for the same playback
    assert stops == [1]
    music = svc._Player(lambda: stops.append(2))
    music.isPlayingVideo = lambda: False
    music.onAVStarted()
    music.onPlayBackEnded()
    assert stops == [1]
    failed = svc._Player(lambda: stops.append(3))   # a stream that fails partway
    failed.playing = True
    failed.onAVStarted()
    failed.onPlayBackError()
    assert stops == [1, 3]


def test_library_updates_are_debounced():
    seen = []
    m = svc._Monitor(lambda: seen.append(1))
    m.onNotification("xbmc", "VideoLibrary.OnUpdate", "{}")
    m.onNotification("xbmc", "Player.OnPlay", "{}")
    assert seen == [1]


def test_home_property(monkeypatch):
    windows = {}

    class Window(xbmcgui.Window):
        def __init__(self, wid):
            super().__init__()
            self._props = windows.setdefault(wid, {})

    monkeypatch.setattr(svc.xbmcgui, "Window", Window)
    svc._set_home_property("123")
    assert windows == {10000: {"doomsday.updated": "123"}}


def test_invalidate_marks_the_widget_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(w, "cache_folder", lambda: str(tmp_path))
    c = w.make_cache()
    c.write("packs", "s", [1])
    svc._invalidate(0.0)
    assert c.read("packs", "s") is None


def test_nothing_is_shown_or_fetched_at_start_up(monkeypatch, fake_server):
    waits = []

    class Monitor(svc._Monitor):
        def waitForAbort(self, timeout=-1):
            waits.append(timeout)
            return len(waits) > 1

    monkeypatch.setattr(svc, "_Monitor", Monitor)
    svc.run()
    assert waits == [svc.TICK_S, svc.TICK_S]
    assert xbmcgui.notifications == [] and fake_server.seen == []
