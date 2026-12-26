"""The map window's pieces that run without a window (HomeWindow methods on a stand-in)."""

import time
from types import SimpleNamespace

import pytest
from dialog_script import DialogScript

from doomsday.core.models import PackSummary
from doomsday.ui import bind, home, ids, main


@pytest.mark.parametrize("date, line", [
    ("", "Release date not announced yet."),
    ("TBA", "Release date not announced yet."),
    (None, "Release date not announced yet."),
    ("2001-01-01", "Out now."),
    ("2999-01-01", "days to go."),
])
def test_finale_info_says_out_now_only_when_it_is(monkeypatch, date, line):
    fin = SimpleNamespace(title="The finale", release_date=date, item_id=None)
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
