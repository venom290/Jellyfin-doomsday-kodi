"""Test set-up for the Doomsday add-on.

* resources/lib goes on sys.path, so tests import `doomsday.*` like Kodi does.
* tests/stubs goes on sys.path: minimal stand-ins for Kodi's xbmc, xbmcgui,
  xbmcaddon, xbmcvfs and xbmcplugin modules, so Kodi-dependent modules import.
  They are generic on purpose: unknown names resolve to no-op classes (or 0 for
  UPPER_CASE constants). Their special:// paths live in a temporary Kodi home.
* `fake_server`: kodi/tools/fake_server.py running in this process on a free
  port, recording the requests it gets.

Run: python3 -m pytest kodi/tests -q
"""

import atexit
import os
import shutil
import sys
import tempfile
import threading
from http.server import ThreadingHTTPServer

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
KODI = os.path.dirname(HERE)
ADDON_DIR = os.path.join(KODI, "script.doomsday")
LIB = os.path.join(ADDON_DIR, "resources", "lib")
TOOLS = os.path.join(KODI, "tools")
REPO = os.path.dirname(KODI)

for _p in (os.path.join(HERE, "stubs"), LIB):
    if _p not in sys.path:
        sys.path.insert(0, _p)

# The stub Kodi home (special://...), removed when the run ends.
if not os.environ.get("KODI_STUB_HOME"):
    os.environ["KODI_STUB_HOME"] = tempfile.mkdtemp(prefix="kodi-stub-")
    atexit.register(shutil.rmtree, os.environ["KODI_STUB_HOME"], True)


@pytest.fixture(autouse=True)
def _reset_kodi_stubs():
    """Each test starts with empty call records in the xbmc stub."""
    import xbmc
    import xbmcgui

    xbmc.reset()
    del xbmcgui.notifications[:]
    yield


class FakeServer:
    def __init__(self, url, handler, httpd):
        self.url = url
        self.handler = handler
        self.httpd = httpd
        self.token = handler.token
        self.seen = handler.seen  # (method, path with query, Authorization header)

    def requests(self, path_prefix=""):
        return [r for r in self.seen if r[1].startswith(path_prefix)]


@pytest.fixture(scope="session")
def _fake_server_session():
    pytest.importorskip("PIL")  # fake_server draws placeholder art with Pillow
    if TOOLS not in sys.path:
        sys.path.insert(0, TOOLS)
    import json

    import fake_server

    with open(os.path.join(REPO, "packs", "mcu.json"), encoding="utf-8") as f:
        lib = fake_server.Library(json.load(f))

    seen = []

    class Recording(fake_server.Handler):
        def log_message(self, fmt, *args):
            pass

        def _record(self):
            seen.append((self.command, self.path, self.headers.get("Authorization", "")))

        def do_GET(self):
            self._record()
            super().do_GET()

        def do_POST(self):
            self._record()
            super().do_POST()

        def do_PUT(self):
            self._record()
            super().do_PUT()

        def do_DELETE(self):
            self._record()
            super().do_DELETE()

    Recording.lib = lib
    Recording.token = "test-token-7f3a9c"
    Recording.seen = seen
    Recording.issued = set()
    Recording.qc = {}
    Recording.cache = {}
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Recording)
    httpd.daemon_threads = True
    t = threading.Thread(target=httpd.serve_forever, name="fake-jellyfin", daemon=True)
    t.start()
    yield FakeServer("http://127.0.0.1:{}".format(httpd.server_port), Recording, httpd)
    httpd.shutdown()
    httpd.server_close()


@pytest.fixture
def fake_server(_fake_server_session):
    """The fake Jellyfin server, with its request log and sign-in state cleared."""
    h = _fake_server_session.handler
    del _fake_server_session.seen[:]
    h.issued.clear()
    h.qc.clear()
    h.no_plugin = False
    h.qc_polls = 2
    h.lib.seen.clear()
    h.lib.requests.clear()
    h.lib.seerr = False
    yield _fake_server_session
    h.no_plugin = False
    h.lib.seen.clear()
    h.lib.requests.clear()
    h.lib.seerr = False
