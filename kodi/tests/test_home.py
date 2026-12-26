"""The map window's pieces that run without a window (HomeWindow methods on a stand-in)."""

from types import SimpleNamespace

import pytest
from dialog_script import DialogScript

from doomsday.core.models import Finale
from doomsday.ui import home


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
