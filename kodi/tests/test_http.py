import re
import socket
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from doomsday.api.http import CLIENT, HttpError, JellyfinClient, normalize_base, quote


def fields(header):
    assert header.startswith("MediaBrowser ")
    return dict(re.findall(r'(\w+)="([^"]*)"', header))


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


# -- headers ------------------------------------------------------------------------

def test_borrowed_sends_token_only():
    c = JellyfinClient("h", "tok", borrowed=True, device_id="dev", device_name="SHIELD", version="1")
    assert c.auth_header() == 'MediaBrowser Token="tok"'


def test_own_sends_client_fields():
    c = JellyfinClient("h", None, device_id="dev1", device_name="SHIELD", version="0.1.2")
    assert fields(c.auth_header()) == {"Client": CLIENT, "Device": "SHIELD", "DeviceId": "dev1", "Version": "0.1.2"}
    c.token = "tok"
    assert fields(c.auth_header()) == {"Client": CLIENT, "Device": "SHIELD", "DeviceId": "dev1",
                                       "Version": "0.1.2", "Token": "tok"}


def test_header_values_cannot_break_out():
    c = JellyfinClient("h", None, device_id="d", device_name='Living "Room"\r\nX-Evil: 1', version="1")
    h = c.auth_header()
    assert "\r" not in h and "\n" not in h
    assert fields(h)["Device"] == "Living RoomX-Evil: 1"
    assert quote('a"b\nc') == "abc"


def test_a_device_name_in_any_script_fits_the_header():
    c = JellyfinClient("h", None, device_id="d", device_name="Wohnzimmer・リビング 100%", version="1")
    h = c.auth_header()
    h.encode("latin-1")   # what http.client does with it
    assert urllib.parse.unquote(fields(h)["Device"]) == "Wohnzimmer・リビング 100%"
    c.device_name = "Sam's SHIELD (living room)"
    assert fields(c.auth_header())["Device"] == "Sam's SHIELD (living room)"


def test_normalize_base_and_url():
    assert normalize_base(" 192.168.1.10:8096/ ") == "http://192.168.1.10:8096"
    assert normalize_base("https://jf.example/jellyfin/") == "https://jf.example/jellyfin"
    assert normalize_base("") == ""
    c = JellyfinClient("h:1")
    assert c.url("/a", {"x": 1, "skip": None, "y": "b c"}) == "http://h:1/a?x=1&y=b+c"
    assert c.url("/a?z=1", {"x": 1}) == "http://h:1/a?z=1&x=1"
    assert c.url("/a", {"skip": None}) == "http://h:1/a"


def test_image_urls_are_anonymous():
    c = JellyfinClient("h:1", "tok", borrowed=True)
    u = c.image("abc", "Backdrop", 1280, quality=80, index=0)
    assert u == "http://h:1/Items/abc/Images/Backdrop/0?fillWidth=1280&quality=80"
    assert "tok" not in u


# -- against kodi/tools/fake_server.py ---------------------------------------------

def test_borrowed_request_reaches_server_with_token_only(fake_server):
    c = JellyfinClient(fake_server.url, fake_server.token, borrowed=True, device_id="mine", device_name="SHIELD")
    assert c.get("/Doomsday/api/me")["Name"] == "tester"
    (method, path, header), = fake_server.requests("/Doomsday/api/me")
    assert (method, path) == ("GET", "/Doomsday/api/me")
    assert fields(header) == {"Token": fake_server.token}


def test_own_request_reaches_server_with_client_fields(fake_server):
    c = JellyfinClient(fake_server.url, fake_server.token, device_id="dev-42", device_name="SHIELD", version="9")
    c.get("/Doomsday/api/packs")
    (_, _, header), = fake_server.requests("/Doomsday/api/packs")
    assert fields(header) == {"Client": CLIENT, "Device": "SHIELD", "DeviceId": "dev-42", "Version": "9",
                              "Token": fake_server.token}


def test_post_sends_json(fake_server):
    c = JellyfinClient(fake_server.url, fake_server.token, borrowed=True)
    d = c.post("/Doomsday/api/packs/mcu/routes/release/playlist")
    assert d["Outcome"] == "created" and d["ItemCount"] > 0


SECRET = "s3cr3t-token-do-not-show"


def test_refused_token_is_not_in_the_error(fake_server):
    c = JellyfinClient(fake_server.url, SECRET, borrowed=True)
    with pytest.raises(HttpError) as ei:
        c.get("/Doomsday/api/me")
    e = ei.value
    assert e.status == 401 and e.unauthorized and not e.not_found
    assert (e.method, e.path) == ("GET", "/Doomsday/api/me")
    for text in (str(e), repr(e), repr(e.args)):
        assert SECRET not in text


def test_not_found(fake_server):
    c = JellyfinClient(fake_server.url, fake_server.token, borrowed=True)
    with pytest.raises(HttpError) as ei:
        c.get("/Nothing/here", {"q": 1})
    assert ei.value.not_found and ei.value.status == 404


def test_non_json_answer(fake_server):
    c = JellyfinClient(fake_server.url, SECRET, borrowed=True)
    with pytest.raises(HttpError) as ei:
        c.get("/Doomsday/api/art/person/someone")  # an image
    assert ei.value.status == 200 and "not JSON" in str(ei.value) and SECRET not in str(ei.value)


def test_unreachable_server_is_status_zero_without_token():
    c = JellyfinClient("http://127.0.0.1:{}".format(free_port()), SECRET, borrowed=False, device_id="d", timeout=3)
    with pytest.raises(HttpError) as ei:
        c.get("/Doomsday/api/me")
    e = ei.value
    assert e.status == 0 and not e.unauthorized and "no response" in str(e)
    assert SECRET not in str(e) and SECRET not in repr(e)


@pytest.mark.parametrize("base", ["http://bad host:1", "http://[::1", "http://h:port", "ftp//x"])
def test_a_malformed_address_is_an_http_error(base):
    c = JellyfinClient(base, SECRET, borrowed=True, timeout=1)
    with pytest.raises(HttpError) as ei:
        c.get("/Doomsday/api/me")
    assert ei.value.status == 0 and SECRET not in str(ei.value)


def test_a_garbled_answer_is_an_http_error():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        s.listen(1)

        def answer():
            conn, _ = s.accept()
            conn.recv(4096)
            conn.sendall(b"nonsense\r\n\r\n")
            conn.close()
        t = threading.Thread(target=answer, daemon=True)
        t.start()
        c = JellyfinClient("http://127.0.0.1:{}".format(s.getsockname()[1]), SECRET, borrowed=True, timeout=3)
        with pytest.raises(HttpError) as ei:
            c.get("/Doomsday/api/me")
        t.join(3)
    assert ei.value.status == 0 and SECRET not in str(ei.value)


def test_a_redirect_is_followed_for_good(fake_server):
    """A proxy that sends http to https: a POST through the redirect would arrive as a GET."""
    class Redirect(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(302)
            self.send_header("Location", fake_server.url + self.path)
            self.end_headers()

        def log_message(self, *a):
            pass

    proxy = HTTPServer(("127.0.0.1", 0), Redirect)
    threading.Thread(target=proxy.serve_forever, daemon=True).start()
    try:
        c = JellyfinClient("http://127.0.0.1:{}".format(proxy.server_port), fake_server.token, borrowed=True)
        c.get("/Doomsday/api/me")
        assert c.base_url == fake_server.url
        assert c.post("/Doomsday/api/packs/mcu/routes/release/playlist")["Outcome"] == "created"
    finally:
        proxy.shutdown()
        proxy.server_close()
