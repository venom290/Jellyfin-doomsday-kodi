"""The background service: the start-up countdown and the widget refresh after playback."""

import datetime as dt
import json
import os
import shutil

import pytest
import xbmc
import xbmcgui
from dialog_script import DialogScript

from doomsday import service as svc
from doomsday import widgets as w
from doomsday.api import session as sess
from doomsday.core.models import Finale, NodeState, PackSummary, PathState, Progress, RouteSummary
from doomsday.kodi import util
from doomsday.ui import app as appmod

USER = "4a6f686e2d446f652d55736572000001"


def test_notify_setting_and_once_a_day():
    assert svc.notify_enabled("true") and svc.notify_enabled("") and not svc.notify_enabled("false")
    assert svc.should_notify(True, "", "2026-12-07", False)
    assert svc.should_notify(True, "2026-12-06", "2026-12-07", False)
    assert not svc.should_notify(True, "2026-12-07", "2026-12-07", False)  # already today
    assert not svc.should_notify(False, "", "2026-12-07", False)
    assert not svc.should_notify(True, "", "2026-12-07", True)  # don't cover a film


def data(next_up=True, release="2026-12-18"):
    nodes = [NodeState("a", "Iron Man", 2008, "movie", 1, "watched", item_id="ia"),
             NodeState("b", "Guardians of the Galaxy", 2014, "movie", 2, "owned", item_id="ib")]
    fin = Finale("Avengers: Doomsday", "movie", release)
    st = PathState("mcu", RouteSummary("release", "Release order", 2), nodes, Progress(2, 2, 1),
                   next_up_key="b" if next_up else None, finale=fin)
    return w.Data(None, None, PackSummary("mcu", "MCU", [], finale=fin), "release", st)


def test_startup_text_days_and_released():
    # The same whole days as the map (UX-10): 10 at 20:50 on Dec 7.
    assert svc.startup_text(data(), dt.datetime(2026, 12, 7, 20, 50)) == \
        "10 days until Avengers: Doomsday · Up next: Guardians of the Galaxy"
    assert svc.startup_text(data(), dt.date(2026, 12, 16)) == \
        "1 day until Avengers: Doomsday · Up next: Guardians of the Galaxy"
    assert svc.startup_text(data(), dt.date(2026, 12, 17)) == \
        "Avengers: Doomsday is out tomorrow · Up next: Guardians of the Galaxy"
    assert svc.startup_text(data(next_up=False), dt.date(2026, 12, 18)) == "Avengers: Doomsday is out now"
    assert svc.startup_text(data(), dt.date(2026, 12, 25)) == \
        "Avengers: Doomsday is out now · Up next: Guardians of the Galaxy"


def test_memory(tmp_path):
    m = svc.Memory(str(tmp_path / "x" / "service.json"))
    assert m.get("notified") == ""
    m.set("notified", "2026-12-07")
    m.set("other", "1")
    assert m.get("notified") == "2026-12-07" and svc.Memory(m.path).get("other") == "1"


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


# -- start-up notification end to end (fake server) -------------------------------------------

@pytest.fixture
def home(monkeypatch, tmp_path):
    jf4k_dir = os.path.join(util.translate("special://profile/addon_data/"), sess.JF4K_ID)
    shutil.rmtree(w.cache_folder(), ignore_errors=True)
    monkeypatch.setattr(appmod, "PROBE_TIMEOUT_S", 3.0)
    monkeypatch.setattr(svc, "_setting", lambda key: {"startup_notify": "true"}.get(key, ""))
    script = DialogScript(monkeypatch)
    yield jf4k_dir, svc.Memory(str(tmp_path / "service.json")), script
    script.done()
    assert all(m == "notification" for m, _, _ in script.calls)
    p = os.path.join(jf4k_dir, "data.json")
    if os.path.exists(p):
        os.remove(p)
    shutil.rmtree(w.cache_folder(), ignore_errors=True)


def write_jf4k(folder, address, token):
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "data.json"), "w") as f:
        json.dump({"Servers": [{"AccessToken": token, "UserId": USER, "Id": "srv", "address": address,
                                "DateLastAccessed": "2026-12-06T20:00:00Z"}]}, f)


def test_startup_notification_once_a_day(fake_server, home):
    jf4k_dir, memory, script = home
    write_jf4k(jf4k_dir, fake_server.url, fake_server.token)
    svc.startup_notification(memory, xbmc.Player())
    shown = script.shown("notification")
    assert len(shown) == 1
    heading, text = shown[0][0][:2]
    assert heading == "Doomsday" and "Avengers: Doomsday" in text and "Up next: " in text
    assert memory.get("notified") == dt.date.today().isoformat()
    requests = len(fake_server.seen)
    svc.startup_notification(memory, xbmc.Player())
    assert len(script.shown("notification")) == 1 and len(fake_server.seen) == requests  # not again today


def test_startup_notification_off_means_no_network(fake_server, home, monkeypatch):
    jf4k_dir, memory, script = home
    write_jf4k(jf4k_dir, fake_server.url, fake_server.token)
    monkeypatch.setattr(svc, "_setting", lambda key: "false")
    svc.startup_notification(memory, xbmc.Player())
    assert fake_server.seen == [] and script.shown("notification") == [] and memory.get("notified") == ""


def test_startup_notification_without_sign_in_is_quiet(fake_server, home):
    _, memory, script = home
    svc.startup_notification(memory, xbmc.Player())
    assert fake_server.seen == [] and script.shown("notification") == [] and memory.get("notified") == ""
