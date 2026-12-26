"""The map window's pieces that run without a window (HomeWindow methods on a stand-in)."""

import time
from types import SimpleNamespace

import pytest
from dialog_script import DialogScript

from doomsday.ui import bind, home, ids, main
from doomsday.core.models import Finale, PackSummary


@pytest.mark.parametrize("date, line", [
    ("", "Release date not announced yet."),
    ("TBA", "Release date not announced yet."),
    (None, "Release date not announced yet."),
    ("2001-01-01", "Out now."),
    ("2999-01-01", "days to go."),
])
def test_finale_info_says_out_now_only_when_it_is(monkeypatch, date, line):
    fin = Finale(title="The finale", type="movie", release_date=date)
    window = SimpleNamespace(state=SimpleNamespace(finale=fin), ctx=SimpleNamespace(playback=None),
                             _finale_node=lambda: None)
    script = DialogScript(monkeypatch).expect("ok", True)
    home.HomeWindow._finale_info(window)
    script.done()
    (args, _), = script.shown("ok")
    assert args[0] == "The finale" and line in args[1]


def test_pack_choice_is_the_pack_the_map_was_drawn_for():
    """Another pack may have a "release" route too: the map must not open with its titles."""
    other, mcu = PackSummary("star-wars", "Star Wars", []), PackSummary("mcu", "MCU", [])
    assert main._pick_pack([other, mcu], {"pack": "mcu"}) is mcu
    assert main._pick_pack([other], {"pack": "mcu"}) is None


# -- loading ahead ---------------------------------------------------------------------------------

LAYOUT = {"finale": True, "stops": [{"key": "k{}".format(n)} for n in range(40)],
          "chapters": [{"c": c, "offset": 10 * c, "count": 10, "debuts": c % 2} for c in range(4)]}


@pytest.fixture
def window(monkeypatch):
    for name, value in (("FIRST_LOAD_S", 0.02), ("SETTLE_S", 0.02), ("ROW_LOAD_S", 0.001), ("IDLE_S", 0.05)):
        monkeypatch.setattr(home, name, value)
    w = home.HomeWindow()
    w.setup(SimpleNamespace(state=None, layout=LAYOUT))
    w.log = []
    put = w.setProperty
    w.setProperty = lambda k, v: (w.log.append((k, v)), put(k, v))
    yield w
    w.shutdown()


def near(w, control):
    return set(bind.near_rows(w._rows, bind.row_of(control, w._rows)))


def settle(w):
    end = time.time() + 5
    while time.time() < end and w.log[-1:] != [(ids.LOAD, "")]:
        time.sleep(0.01)


def test_moving_the_focus_costs_no_kodi_calls(window):
    for n in range(40):
        window._follow_focus(ids.stop_button(n))
    assert window.log == []


def test_the_other_rows_load_while_the_focus_rests(window):
    shown = near(window, ids.BTN_PLAY) | near(window, ids.stop_button(20))
    window._follow_focus(ids.stop_button(20))
    window._spawn(window._ahead_loop, "ahead")
    settle(window)
    # Each row that hasn't been shown is loaded once, the nearest first.
    assert {k for k, _ in window.log} == {ids.LOAD}
    loaded = [int(v) for _, v in window.log[:-1]]
    assert sorted(loaded) == [i for i in range(len(window._rows)) if i not in shown]
    at = bind.row_of(ids.stop_button(20), window._rows)
    assert [abs(i - at) for i in loaded] == sorted(abs(i - at) for i in loaded)
    del window.log[:]
    time.sleep(0.1)
    assert window.log == []   # and then it is quiet


def test_loading_ahead_waits_while_the_focus_moves(window, monkeypatch):
    monkeypatch.setattr(home, "SETTLE_S", 0.3)
    window._moved.set()
    window._spawn(window._ahead_loop, "ahead")
    for n in range(20):
        window._follow_focus(ids.stop_button(n))
        time.sleep(0.005)
    assert window.log == []


def test_loading_ahead_stops_with_the_window(window):
    window._spawn(window._ahead_loop, "ahead")
    thread = window._threads[-1]
    window.shutdown()
    assert not thread.is_alive()


def test_a_changed_setting_applies_while_the_map_is_open(window, monkeypatch):
    value = {"on": False}
    monkeypatch.setattr(home.util, "setting_on", lambda key: value["on"])
    monkeypatch.setattr(bind, "jump_target", lambda state, layout, jump: "2020" if jump else "")
    window._inited = True
    value["on"] = True
    window._monitor.onSettingsChanged()
    assert window.getProperty(ids.NEXT_STOP) == "2020"
    value["on"] = False
    window._monitor.onSettingsChanged()
    assert window.getProperty(ids.NEXT_STOP) == ""


@pytest.mark.parametrize("streaming, word", [(False, "In theaters"), (True, "Streaming")])
def test_finale_info_says_where_it_premieres(monkeypatch, streaming, word):
    fin = Finale(title="The finale", type="movie", release_date="2999-01-01", streaming=streaming)
    window = SimpleNamespace(state=SimpleNamespace(finale=fin), ctx=SimpleNamespace(playback=None),
                             _finale_node=lambda: None)
    script = DialogScript(monkeypatch).expect("ok", True)
    home.HomeWindow._finale_info(window)
    script.done()
    (args, _), = script.shown("ok")
    assert (word + " Jan 1, 2999") in args[1]


class _SeerrApi:
    def __init__(self, state, after="Pending"):
        self.state, self.after, self.sent = state, after, []

    def request_status(self, pack, key):
        from doomsday.core.models import SeerrStatus
        return SeerrStatus(state=self.state)

    def request(self, pack, key):
        from doomsday.core.models import SeerrStatus
        self.sent.append((pack, key))
        return SeerrStatus(state=self.after)


def _seerr_window(api):
    app = SimpleNamespace(api=api, session=SimpleNamespace(borrowed=False))
    return SimpleNamespace(ctx=SimpleNamespace(app=app, pack=SimpleNamespace(id="mcu")))


def _node():
    from doomsday.core.models import NodeState
    return NodeState(key="eternals", title="Eternals", year=2021, type="movie", tmdb=524434, status="missing")


def test_request_asks_first_then_sends(monkeypatch):
    api = _SeerrApi("None")
    script = DialogScript(monkeypatch).expect("yesno", True).expect("ok", True)
    home.HomeWindow._request(_seerr_window(api), _node())
    script.done()
    assert api.sent == [("mcu", "eternals")]
    (args, _), = script.shown("ok")
    assert args[1] == "Eternals is requested. It's waiting for approval in Seerr."


def test_request_cancelled_sends_nothing(monkeypatch):
    api = _SeerrApi("None")
    script = DialogScript(monkeypatch).expect("yesno", False)
    home.HomeWindow._request(_seerr_window(api), _node())
    script.done()
    assert api.sent == []


def test_request_already_pending_only_says_so(monkeypatch):
    api = _SeerrApi("Pending")
    script = DialogScript(monkeypatch).expect("ok", True)
    home.HomeWindow._request(_seerr_window(api), _node())
    script.done()
    assert api.sent == []


def test_seen_marks_then_refreshes(monkeypatch):
    calls = []
    api = SimpleNamespace(mark_seen=lambda pack, key, watched: calls.append((pack, key, watched)))
    window = _seerr_window(api)
    window.refresh = lambda silent=False: calls.append("refresh")
    DialogScript(monkeypatch)
    home.HomeWindow._seen(window, _node(), True)
    assert calls == [("mcu", "eternals", True), "refresh"]
