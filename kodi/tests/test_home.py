"""The map window's pieces that run without a window (HomeWindow methods on a stand-in)."""

from types import SimpleNamespace

import pytest
from dialog_script import DialogScript

from doomsday.ui import home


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
