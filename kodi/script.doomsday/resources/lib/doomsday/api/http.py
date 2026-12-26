"""Minimal Jellyfin HTTP client (urllib only, no Kodi imports).

Jellyfin 12 accepts only the `Authorization: MediaBrowser ...` header; the
legacy X-Emby-Token header and api_key query parameter are gone.

Two header styles:
  * own session (we signed in ourselves): the full header with our Client,
    Device, DeviceId and Version, as any Jellyfin client sends;
  * borrowed session (Jellyfin for Kodi's token): Token only. Sending our own
    client fields with someone else's token would make the server rewrite that
    device's record, so we leave them out and the server keeps its own.

Tokens never appear in logs or exceptions.
"""

import http.client
import json
import socket
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, Optional

CLIENT = "Doomsday for Kodi"


class HttpError(Exception):
    def __init__(self, status: int, method: str, path: str, detail: str = ""):
        self.status = status
        self.method = method
        self.path = path
        msg = "{} {} failed ({})".format(method, path, status if status else "no response")
        if detail:
            msg += ": " + detail
        super().__init__(msg)

    @property
    def unauthorized(self) -> bool:
        return self.status in (401, 403)

    @property
    def not_found(self) -> bool:
        return self.status == 404


def normalize_base(url: str) -> str:
    url = (url or "").strip()
    if url and "://" not in url:
        url = "http://" + url
    return url.rstrip("/")


def quote(header_value: str) -> str:
    # Header values are quoted strings; drop characters that would break them.
    return header_value.replace('"', "").replace("\r", "").replace("\n", "")


def encoded(header_value: str) -> str:
    """A header value for free text such as a device name: Jellyfin URL-decodes
    header values, and headers can only carry Latin-1."""
    return urllib.parse.quote(quote(header_value), safe=" !#$&'()*,-./:;<=>?@[]^_`{|}~")


class JellyfinClient:
    def __init__(self, base_url: str, token: Optional[str] = None, borrowed: bool = False,
                 device_id: str = "", device_name: str = "Kodi", version: str = "0", timeout: float = 15.0):
        self.base_url = normalize_base(base_url)
        self.token = token
        self.borrowed = borrowed
        self.device_id = device_id
        self.device_name = device_name
        self.version = version
        self.timeout = timeout
        # Talk to the LAN server directly, never through an environment proxy.
        self._opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def auth_header(self) -> str:
        if self.borrowed and self.token:
            return 'MediaBrowser Token="{}"'.format(quote(self.token))
        parts = [
            'Client="{}"'.format(CLIENT),
            'Device="{}"'.format(encoded(self.device_name)),
            'DeviceId="{}"'.format(quote(self.device_id)),
            'Version="{}"'.format(quote(self.version)),
        ]
        if self.token:
            parts.append('Token="{}"'.format(quote(self.token)))
        return "MediaBrowser " + ", ".join(parts)

    def url(self, path: str, params: Optional[Dict[str, Any]] = None) -> str:
        u = self.base_url + path
        if params:
            clean = {k: v for k, v in params.items() if v is not None}
            if clean:
                u += ("&" if "?" in u else "?") + urllib.parse.urlencode(clean, doseq=True)
        return u

    def request(self, method: str, path: str, params: Optional[Dict[str, Any]] = None,
                body: Optional[Any] = None, timeout: Optional[float] = None) -> Any:
        data = None
        headers = {"Authorization": self.auth_header(), "Accept": "application/json"}
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        try:
            req = urllib.request.Request(self.url(path, params), data=data, headers=headers, method=method)
            with self._opener.open(req, timeout=timeout or self.timeout) as resp:
                raw = resp.read()
                final = resp.geturl()
        except urllib.error.HTTPError as e:
            raise HttpError(e.code, method, path) from None
        except (urllib.error.URLError, socket.timeout, ConnectionError, OSError) as e:
            reason = getattr(e, "reason", e)
            raise HttpError(0, method, path, str(reason)) from None
        except (http.client.HTTPException, ValueError) as e:
            # A malformed address or answer. Only the kind of error: the text
            # can quote the request.
            raise HttpError(0, method, path, type(e).__name__) from None
        if not raw:
            return None
        try:
            answer = json.loads(raw.decode("utf-8"))
        except ValueError:
            raise HttpError(200, method, path, "response was not JSON") from None
        if method == "GET":
            self._follow(final, path)
        return answer

    def _follow(self, final_url: str, path: str) -> None:
        """Stay where a redirect led (http to https, or a base path): the next
        POST would be turned into a GET by the same redirect."""
        base, found, _ = final_url.partition(path)
        if found and base and base != self.base_url and "?" not in base:
            self.base_url = base

    def get(self, path: str, params: Optional[Dict[str, Any]] = None, **kw) -> Any:
        return self.request("GET", path, params=params, **kw)

    def post(self, path: str, body: Optional[Any] = None, params: Optional[Dict[str, Any]] = None, **kw) -> Any:
        return self.request("POST", path, params=params, body=body, **kw)

    def put(self, path: str, body: Optional[Any] = None, params: Optional[Dict[str, Any]] = None, **kw) -> Any:
        return self.request("PUT", path, params=params, body=body, **kw)

    def delete(self, path: str, params: Optional[Dict[str, Any]] = None, **kw) -> Any:
        return self.request("DELETE", path, params=params, **kw)

    # Image URLs. Jellyfin's image endpoints and the plugin's art endpoints are
    # anonymous, so Kodi can load them as plain textures.

    def image(self, item_id: str, kind: str = "Primary", width: int = 300, quality: int = 85, index: Optional[int] = None) -> str:
        path = "/Items/{}/Images/{}".format(item_id, kind)
        if index is not None:
            path += "/{}".format(index)
        return self.url(path, {"fillWidth": width, "quality": quality})
