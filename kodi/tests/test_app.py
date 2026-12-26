import json
import os
import socket

import pytest
import xbmc
from dialog_script import DialogScript

from doomsday.api import session as sess
from doomsday.api.http import JellyfinClient
from doomsday.kodi import util
from doomsday.ui import app as appmod, signin
from doomsday.ui.app import App

USER = "4a6f686e2d446f652d55736572000001"


@pytest.fixture
def home(monkeypatch):
    """Empty profile and no Jellyfin for Kodi data, before and after."""
    data_dir = os.path.join(util.translate("special://profile/addon_data/"), sess.JF4K_ID)

    def clean():
        for p in (os.path.join(util.PROFILE, "session.json"), os.path.join(data_dir, "data.json")):
            try:
                os.remove(p)
            except OSError:
                pass
        util.set_setting("server_url", "")
    clean()
    monkeypatch.setattr(appmod, "PROBE_TIMEOUT_S", 3.0)
    yield data_dir
    clean()


def write_jf4k(data_dir, address, token):
    os.makedirs(data_dir, exist_ok=True)
    path = os.path.join(data_dir, "data.json")
    with open(path, "w") as f:
        json.dump({"Servers": [{"AccessToken": token, "UserId": USER, "Id": "srv", "Name": "Fake Jellyfin",
                                "DateLastAccessed": "2026-12-06T20:00:00Z", "address": address,
                                "Users": [{"Id": USER, "IsSignedInOffline": True}]}]}, f)
    return path


def own_token(fake_server):
    c = JellyfinClient(fake_server.url, None, device_id="d", device_name="Kodi", version="1")
    return signin.authenticate_by_name(c, "tester", "doomsday")["AccessToken"]


def save_own(fake_server, token):
    s = sess.Session(fake_server.url, USER, token, "own", server_name="Fake Jellyfin")
    sess.save_own(util.PROFILE, s)
    return s


def dead_address():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return "http://127.0.0.1:{}".format(s.getsockname()[1])


def no_tokens_logged(*tokens):
    for _, msg in xbmc.logged:
        for t in tokens:
            assert t not in msg


def test_borrowed_session_is_used(fake_server, home, monkeypatch):
    path = write_jf4k(home, fake_server.url, fake_server.token)
    before = open(path, "rb").read()
    script = DialogScript(monkeypatch)
    a = App.start()
    script.done()
    assert a is not None and a.session.borrowed and a.session.user_name == "tester"
    assert a.client.borrowed and a.api.packs()
    assert a.client.timeout == appmod.CLIENT_TIMEOUT_S
    assert open(path, "rb").read() == before  # never written
    no_tokens_logged(fake_server.token)


def test_refused_borrowed_falls_back_to_own(fake_server, home, monkeypatch):
    write_jf4k(home, fake_server.url, "revoked-token")
    tok = own_token(fake_server)
    save_own(fake_server, tok)
    a = App.start()
    assert a is not None and not a.session.borrowed and a.session.token == tok
    assert not a.client.borrowed
    no_tokens_logged(tok, "revoked-token")


def test_refused_borrowed_without_own_explains(fake_server, home, monkeypatch):
    write_jf4k(home, fake_server.url, "revoked-token")
    script = DialogScript(monkeypatch)
    script.expect("yesnocustom", 0)  # Close
    assert App.start() is None
    script.done()
    (args, kw), = script.shown("yesnocustom")
    assert args[0] == "Sign-in not accepted" and "Jellyfin for Kodi" in args[1]
    assert os.path.exists(os.path.join(home, "data.json"))  # nothing cleared


def test_plugin_missing(fake_server, home, monkeypatch):
    write_jf4k(home, fake_server.url, fake_server.token)
    fake_server.handler.no_plugin = True
    script = DialogScript(monkeypatch)
    script.expect("yesnocustom", 0)
    assert App.start() is None
    script.done()
    (args, _), = script.shown("yesnocustom")
    assert args[0] == "Doomsday plugin not found"
    assert "Catalog" in args[1] and fake_server.url.replace("http://", "") in args[1]


def test_plugin_missing_then_installed(fake_server, home, monkeypatch):
    write_jf4k(home, fake_server.url, fake_server.token)
    fake_server.handler.no_plugin = True

    def install_and_retry(*a, **k):
        fake_server.handler.no_plugin = False
        return 1  # Try again

    script = DialogScript(monkeypatch)
    script.expect("yesnocustom", install_and_retry)
    a = App.start()
    script.done()
    assert a is not None and a.session.borrowed


def test_unreachable_offers_choices(home, fake_server, monkeypatch):
    addr = dead_address()
    write_jf4k(home, addr, fake_server.token)
    save_own(type("S", (), {"url": addr})(), "own-tok")
    script = DialogScript(monkeypatch)
    script.expect("select", 3)  # Close
    assert App.start() is None
    script.done()
    (args, _), = script.shown("select")
    assert args[0] == "Can't reach Jellyfin at " + addr.replace("http://", "")
    assert args[1] == ["Try again", "Connection check", "Sign in another way", "Close"]
    assert sess.load_own(util.PROFILE) is not None  # unreachable is not a reason to forget it


def test_unreachable_then_sign_in_another_way(fake_server, home, monkeypatch):
    write_jf4k(home, dead_address(), fake_server.token)
    port = fake_server.url.rsplit(":", 1)[1]
    script = DialogScript(monkeypatch)
    (script.expect("select", 2)                        # Sign in another way
           .expect("input", "127.0.0.1:" + port)
           .expect("select", 1)                        # User name and password
           .expect("select", 0)                        # tester
           .expect("input", "doomsday"))
    a = App.start()
    script.done()
    assert a is not None and a.session.source == "own" and a.session.server == fake_server.url
    assert sess.load_own(util.PROFILE).token == a.session.token


def test_first_run_intro(home, monkeypatch):
    script = DialogScript(monkeypatch)
    script.expect("yesno", False)
    assert App.start() is None
    script.done()
    (args, kw), = script.shown("yesno")
    assert "Jellyfin for Kodi" not in args[1] and kw.get("yeslabel") == "Sign in"
    xbmc.cond_visibility["System.HasAddon(plugin.video.jellyfin)"] = True
    script.expect("yesno", False)
    assert App.start() is None
    assert "Jellyfin for Kodi isn't signed in" in script.shown("yesno")[-1][0][1]


def test_backing_out_of_sign_in_returns_to_the_explanation(home, monkeypatch):
    script = DialogScript(monkeypatch)
    script.expect("yesno", True).expect("input", "").expect("yesno", False)
    assert App.start() is None
    script.done()


def test_refused_own_session_is_forgotten(fake_server, home, monkeypatch):
    save_own(fake_server, "expired-token")
    script = DialogScript(monkeypatch)
    script.expect("yesno", False)
    assert App.start() is None
    script.done()
    (args, _), = script.shown("yesno")
    assert args[0] == "Sign-in expired"
    assert sess.load_own(util.PROFILE) is None


def test_sign_out_own(fake_server, home):
    tok = own_token(fake_server)
    s = save_own(fake_server, tok)
    a, attempt = App.connect(s)
    assert a is not None and attempt.outcome == appmod.OK
    a.sign_out()
    assert a.signed_out and sess.load_own(util.PROFILE) is None
    logouts = fake_server.requests("/Sessions/Logout")
    assert len(logouts) == 1 and 'Token="{}"'.format(tok) in logouts[0][2]
    assert tok not in fake_server.handler.issued  # ended on the server


def test_sign_out_borrowed_never_logs_jf4k_out(fake_server, home, monkeypatch):
    path = write_jf4k(home, fake_server.url, fake_server.token)
    before = open(path, "rb").read()
    tok = own_token(fake_server)
    save_own(fake_server, tok)  # an older own sign-in, kept as a fallback
    a = App.start()
    assert a.session.borrowed
    script = DialogScript(monkeypatch)
    script.expect("ok", True)
    a.sign_out()
    script.done()
    (args, _), = script.shown("ok")
    assert "Jellyfin for Kodi" in args[1]
    assert not a.signed_out
    logouts = fake_server.requests("/Sessions/Logout")
    assert len(logouts) == 1 and fake_server.token not in logouts[0][2]  # only our own token
    assert open(path, "rb").read() == before
    assert sess.load_own(util.PROFILE) is None
    # The borrowed sign-in still works.
    assert a.api.me()["Name"] == "tester"


def test_connection_check_names_the_borrowed_user(fake_server, home):
    # Jellyfin for Kodi's data.json has only the user id; the check shows the name the server gives.
    from doomsday.ui import check
    write_jf4k(home, fake_server.url, fake_server.token)
    text = check.report()
    assert "Signed in to Fake Jellyfin at {} as tester".format(fake_server.url) in text
    assert USER not in text and fake_server.token not in text


def test_connection_check_goes_on_to_the_sign_in_that_works(fake_server, home):
    # Doomsday falls back to its own sign-in when Jellyfin for Kodi's is refused: the check says the same.
    from doomsday.ui import check
    write_jf4k(home, fake_server.url, "revoked-token")
    save_own(fake_server, own_token(fake_server))
    text = check.report()
    refused, works = text.index("Sign in again in Jellyfin for Kodi"), text.index("Doomsday's own sign-in")
    assert refused < works < text.index("signed in as tester") < text.index("Pack '")
    assert "revoked-token" not in text
