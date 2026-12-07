import json
import os
import stat

import pytest
import xbmc
import xbmcgui
from dialog_script import DialogScript

from doomsday.api import session as sess
from doomsday.api.doomsday import DoomsdayApi
from doomsday.api.http import HttpError, JellyfinClient
from doomsday.kodi import util
from doomsday.ui import signin


@pytest.fixture
def profile():
    """Our profile in the stub Kodi home, emptied before and after."""
    def clean():
        for name in ("session.json", "device_id"):
            try:
                os.remove(os.path.join(util.PROFILE, name))
            except OSError:
                pass
        util.set_setting("server_url", "")
    clean()
    yield util.PROFILE
    clean()


def own(fake_server, token=None):
    return JellyfinClient(fake_server.url, token, device_id="dev-1", device_name="SHIELD", version="0.1.0")


# -- addresses ----------------------------------------------------------------------

@pytest.mark.parametrize("typed, expected", [
    ("192.168.1.10:8096", ["http://192.168.1.10:8096"]),
    (" 192.168.1.10:8096/ ", ["http://192.168.1.10:8096"]),
    ("192.168.1.10", ["http://192.168.1.10:8096", "http://192.168.1.10"]),
    ("jellyfin.lan/jf", ["http://jellyfin.lan:8096/jf", "http://jellyfin.lan/jf"]),
    ("http://192.168.1.10", ["http://192.168.1.10"]),
    ("HTTPS://jf.example.com/jellyfin/", ["https://jf.example.com/jellyfin"]),
    ("http://192.168.1.10:8096/web/#/home.html", ["http://192.168.1.10:8096"]),
    ("192.168.1.10:8096/web/index.html?x=1", ["http://192.168.1.10:8096"]),
    ("[fe80::1]:8096", ["http://[fe80::1]:8096"]),
    ("[fe80::1]", ["http://[fe80::1]:8096", "http://[fe80::1]"]),
    ("", []),
    ("   ", []),
    ("http://", []),
])
def test_address_candidates(typed, expected):
    assert signin.address_candidates(typed) == expected


def test_display_address_and_version():
    assert signin.display_address("http://192.168.1.10:8096/") == "192.168.1.10:8096"
    assert signin.display_address("https://jf.example") == "https://jf.example"
    assert signin.version_tuple("12.4.0") == (12, 4, 0)
    assert signin.version_tuple("10.11.2-rc1") == (10, 11, 2)
    assert signin.version_tuple(None) == ()
    assert signin.version_tuple("12.4.0")[:2] >= signin.MIN_VERSION > signin.version_tuple("10.11")


def test_jf4k_addresses_even_without_tokens(tmp_path):
    d = tmp_path / sess.JF4K_ID
    d.mkdir()
    (d / "data.json").write_text(json.dumps({"Servers": [
        {"ManualAddress": "http://old:8096", "DateLastAccessed": "2024-01-01T00:00:00Z"},
        {"address": "http://new:8096/", "DateLastAccessed": "2026-12-01T00:00:00Z"},
        {"LocalAddress": "http://new:8096"},
        "garbage",
    ]}))
    assert signin.jf4k_addresses(str(tmp_path)) == ["http://new:8096", "http://old:8096"]
    assert signin.jf4k_addresses(str(tmp_path / "none")) == []
    (d / "data.json").write_text("[]")
    assert signin.jf4k_addresses(str(tmp_path)) == []


def test_prefill_order(monkeypatch, tmp_path, profile):
    monkeypatch.setattr(util, "translate", lambda p: str(tmp_path))
    assert signin.prefill_address() == ""
    d = tmp_path / sess.JF4K_ID
    d.mkdir()
    (d / "data.json").write_text(json.dumps({"Servers": [{"address": "http://jf4k:8096"}]}))
    assert signin.prefill_address() == "http://jf4k:8096"
    sess.save_own(profile, sess.Session("http://ours:8096", "u", "t", "own"))
    assert signin.prefill_address() == "http://ours:8096"
    util.set_setting("server_url", "10.0.0.9:8096")
    assert signin.prefill_address() == "10.0.0.9:8096"


# -- protocol against the fake server -------------------------------------------------

def test_find_server(fake_server):
    port = fake_server.url.rsplit(":", 1)[1]
    client, info = signin.find_server("127.0.0.1:" + port, lambda b: JellyfinClient(b, device_id="d"))
    assert client.base_url == fake_server.url and info["Version"].startswith("12.")


def test_find_server_reports_the_most_telling_error():
    class Fake:
        def __init__(self, base):
            self.base_url = base

        def get(self, path, *a, **kw):
            raise HttpError(0 if self.base_url.endswith(":8096") else 200, "GET", path, "x")

    with pytest.raises(HttpError) as ei:
        signin.find_server("somehost", Fake)
    assert ei.value.status == 200  # the bare host answered (not Jellyfin); :8096 did not
    with pytest.raises(HttpError):
        signin.find_server("", Fake)


def test_quick_connect(fake_server):
    c = own(fake_server)
    assert signin.quick_connect_enabled(c)
    qc = signin.QuickConnect(c)
    code = qc.initiate()
    assert len(code) == 6 and code.isdigit()
    with pytest.raises(HttpError) as early:
        qc.authenticate()
    assert early.value.unauthorized
    assert [qc.approved() for _ in range(3)] == [False, False, True]
    s = signin.session_from_auth(c.base_url, qc.authenticate(), {"ServerName": "Fake Jellyfin", "Id": "sid"})
    assert (s.source, s.user_name, s.server, s.server_name, s.server_id) == \
        ("own", "tester", fake_server.url, "Fake Jellyfin", "sid")
    assert DoomsdayApi(own(fake_server, s.token)).me()["Name"] == "tester"
    # Every sign-in call carried our client fields.
    for method, path, header in fake_server.seen:
        assert 'DeviceId="dev-1"' in header and 'Client="Doomsday for Kodi"' in header, path


def test_quick_connect_needs_our_client_fields(fake_server):
    borrowed_style = JellyfinClient(fake_server.url, "x", borrowed=True)
    with pytest.raises(HttpError) as ei:
        signin.QuickConnect(borrowed_style).initiate()
    assert ei.value.unauthorized


def test_quick_connect_unknown_secret(fake_server):
    qc = signin.QuickConnect(own(fake_server))
    qc.initiate()
    fake_server.handler.qc.clear()  # the server forgot it (expired)
    with pytest.raises(HttpError) as ei:
        qc.approved()
    assert ei.value.not_found


def test_password_sign_in(fake_server):
    c = own(fake_server)
    assert [u["Name"] for u in signin.public_users(c)] == ["tester"]
    s = signin.session_from_auth(c.base_url, signin.authenticate_by_name(c, "Tester", "doomsday"), {})
    assert s.user_name == "tester" and s.token
    with pytest.raises(HttpError) as ei:
        signin.authenticate_by_name(c, "tester", "wrong-pass-123")
    assert ei.value.unauthorized and "wrong-pass-123" not in str(ei.value)


def test_session_from_auth_needs_a_token():
    with pytest.raises(HttpError):
        signin.session_from_auth("http://h", {"User": {"Id": "u"}}, {})
    with pytest.raises(HttpError):
        signin.session_from_auth("http://h", {"AccessToken": "t", "User": {}}, {})


# -- the dialogs, scripted ------------------------------------------------------------

def test_quick_connect_dialog_flow(fake_server, monkeypatch, profile):
    monkeypatch.setattr(signin, "QC_POLL_S", 0.0)
    progress = []

    class Progress(xbmcgui.DialogProgress):
        def update(self, percent, message=""):
            progress.append((percent, message))

    monkeypatch.setattr(xbmcgui, "DialogProgress", Progress)
    port = fake_server.url.rsplit(":", 1)[1]
    script = DialogScript(monkeypatch)
    script.expect("input", "127.0.0.1:" + port).expect("select", 0)
    s = signin.sign_in()
    script.done()
    assert s is not None and s.source == "own" and s.server == fake_server.url
    code = next(c for c in fake_server.handler.qc.values()) if fake_server.handler.qc else None
    assert code is None  # the server consumed the request
    assert any("[B]" in m and "Quick Connect" in m for _, m in progress)
    saved = sess.load_own(profile)
    assert saved == s
    assert stat.S_IMODE(os.stat(os.path.join(profile, "session.json")).st_mode) == 0o600
    assert util.setting("server_url") == fake_server.url
    # Busy spinner opened and closed in pairs.
    assert xbmc.builtins.count("ActivateWindow(busydialognocancel)") == \
        xbmc.builtins.count("Dialog.Close(busydialognocancel)")
    for _, msg in xbmc.logged:
        assert s.token not in msg


def test_quick_connect_cancel(fake_server, monkeypatch, profile):
    class Cancelled(xbmcgui.DialogProgress):
        def iscanceled(self):
            return True

    monkeypatch.setattr(xbmcgui, "DialogProgress", Cancelled)
    port = fake_server.url.rsplit(":", 1)[1]
    script = DialogScript(monkeypatch)
    # Cancel the code, back out of the method list, back out of the address.
    script.expect("input", "127.0.0.1:" + port).expect("select", 0).expect("select", -1).expect("input", "")
    assert signin.sign_in() is None
    script.done()
    assert sess.load_own(profile) is None


def test_password_dialog_flow(fake_server, monkeypatch, profile):
    port = fake_server.url.rsplit(":", 1)[1]
    script = DialogScript(monkeypatch)
    (script.expect("input", "127.0.0.1:" + port)
           .expect("select", 1)                        # User name and password
           .expect("select", 0)                        # tester (from /Users/Public)
           .expect("input", "nope")                    # wrong password
           .expect("yesno", True)                      # Try again
           .expect("input", "doomsday"))
    s = signin.sign_in()
    script.done()
    assert s is not None and s.user_name == "tester"
    pw_prompts = [k for a, k in script.shown("input") if str(a[0]).startswith("Password")]
    assert len(pw_prompts) == 2 and all(k.get("option") == xbmcgui.ALPHANUM_HIDE_INPUT for k in pw_prompts)
    shown = script.text()
    assert "doomsday" not in shown.replace("Doomsday", "") and "nope" not in shown
    assert sess.load_own(profile) == s


def test_unreachable_address(monkeypatch, profile):
    import socket
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    script = DialogScript(monkeypatch)
    script.expect("input", "127.0.0.1:{}".format(port)).expect("yesno", False)
    assert signin.sign_in() is None
    script.done()
    (args, _), = script.shown("yesno")
    assert "isn't answering" in args[1] and "127.0.0.1:{}".format(port) in args[1]


def test_intro_close(monkeypatch, profile):
    script = DialogScript(monkeypatch)
    script.expect("yesno", False)
    assert signin.sign_in(intro="Why we need to sign in") is None
    script.done()
