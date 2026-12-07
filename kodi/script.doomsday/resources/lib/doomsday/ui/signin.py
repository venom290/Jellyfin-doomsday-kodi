"""Doomsday's own sign-in: server address, then Quick Connect or password.

Used when there is no usable Jellyfin for Kodi sign-in. These calls go out
with our own client identity (Client, Device, DeviceId, Version): Jellyfin
requires it for Quick Connect and password sign-in, and the token it returns
belongs to that device entry ("Doomsday for Kodi" in the server's device list).

The password is only sent to the server, never stored, logged or shown. The
token goes to session.json in this add-on's profile (api.session.save_own).
"""

import contextlib
import json
import os
import time
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple

import xbmc
import xbmcgui

from ..api import session as sess
from ..api.http import HttpError, JellyfinClient, normalize_base
from ..kodi import util

HEADING = "Sign in to Jellyfin"
DEFAULT_PORT = 8096
MIN_VERSION = (12, 4)
QC_POLL_S = 3.0
QC_TIMEOUT_S = 600.0       # Jellyfin forgets a Quick Connect request after 10 minutes
QC_MAX_FAILURES = 5        # consecutive failed polls before we give up

QC_HOWTO = ("On your phone or computer, open Jellyfin, go to your profile > Quick Connect, "
            "and enter this code:")


# -- addresses -------------------------------------------------------------------

def address_candidates(text: str) -> List[str]:
    """Base URLs to try for what the user typed.

    Accepts "192.168.1.10:8096", "jellyfin.lan", "http://host:8096/jellyfin" or
    a URL copied from a browser ("http://host:8096/web/#/home"). Without a
    scheme it is http (a LAN server); without a port, Jellyfin's 8096 is tried
    before the bare host. A base path (reverse proxy) is kept.
    """
    t = (text or "").strip()
    for sep in ("#", "?"):
        t = t.split(sep, 1)[0]
    t = t.strip()
    if not t:
        return []
    scheme = ""
    if "://" in t:
        scheme, t = t.split("://", 1)
        scheme = scheme.lower()
    hostport, _, path = t.partition("/")
    if not hostport:
        return []
    segs = [s for s in path.split("/") if s]
    lowered = [s.lower() for s in segs]
    if "web" in lowered:  # the web client's own path is not part of the server address
        segs = segs[:lowered.index("web")]
    tail = "/" + "/".join(segs) if segs else ""
    if scheme:
        return [normalize_base("{}://{}{}".format(scheme, hostport, tail))]
    if hostport.startswith("["):  # IPv6 literal
        has_port = "]:" in hostport
    else:
        has_port = ":" in hostport
    if has_port:
        return [normalize_base("http://" + hostport + tail)]
    return [normalize_base("http://{}:{}{}".format(hostport, DEFAULT_PORT, tail)),
            normalize_base("http://" + hostport + tail)]


def display_address(url: str) -> str:
    """What we show: plain http addresses without the scheme."""
    url = (url or "").rstrip("/")
    return url[len("http://"):] if url.lower().startswith("http://") else url


def version_tuple(v: Any) -> Tuple[int, ...]:
    out = []
    for part in str(v or "").split("."):
        digits = ""
        for ch in part:  # leading digits only: "2-rc1" is 2
            if not ch.isdigit():
                break
            digits += ch
        if not digits:
            break
        out.append(int(digits))
    return tuple(out)


def jf4k_addresses(addon_data_root: str) -> List[str]:
    """Server addresses Jellyfin for Kodi knows, most recently used first.
    Read-only, and usable even when it has no token any more."""
    try:
        with open(os.path.join(addon_data_root, sess.JF4K_ID, "data.json"), "rb") as f:
            data = json.load(f)
        servers = list(data.get("Servers") or [])
    except (OSError, ValueError, AttributeError, TypeError):
        return []
    out: List[str] = []
    for s in sorted((s for s in servers if isinstance(s, dict)),
                    key=lambda s: str(s.get("DateLastAccessed") or ""), reverse=True):
        a = sess.server_address(s)
        if a and a not in out:
            out.append(a)
    return out


def prefill_address() -> str:
    """The address setting, else our last sign-in, else Jellyfin for Kodi's server."""
    v = (util.setting("server_url") or "").strip()
    if v:
        return v
    own = sess.load_own(util.PROFILE)
    if own and own.server:
        return own.server
    found = jf4k_addresses(util.translate("special://profile/addon_data/"))
    return found[0] if found else ""


# -- protocol (no dialogs; tested against kodi/tools/fake_server.py) -------------

def own_client(base: str, timeout: float = 10.0) -> JellyfinClient:
    return JellyfinClient(base, None, borrowed=False, device_id=sess.device_id(util.PROFILE),
                          device_name=util.friendly_name(), version=util.VERSION, timeout=timeout)


def public_info(client: JellyfinClient) -> Dict[str, Any]:
    d = client.get("/System/Info/Public", timeout=8)
    if not isinstance(d, dict) or not (d.get("Id") or d.get("ServerName") or d.get("Version")):
        raise HttpError(200, "GET", "/System/Info/Public", "this is not a Jellyfin server")
    return d


def find_server(text: str, make_client: Callable[[str], JellyfinClient] = own_client
                ) -> Tuple[JellyfinClient, Dict[str, Any]]:
    """First candidate address that answers like Jellyfin. Raises the most
    telling HttpError (one that got an answer beats one that did not)."""
    best: Optional[HttpError] = None
    for base in address_candidates(text):
        client = make_client(base)
        try:
            return client, public_info(client)
        except HttpError as e:
            if best is None or (best.status == 0 and e.status != 0):
                best = e
    raise best or HttpError(0, "GET", "/System/Info/Public", "no address")


def quick_connect_enabled(client: JellyfinClient) -> bool:
    try:
        return client.get("/QuickConnect/Enabled", timeout=8) is True
    except HttpError:
        return False


class QuickConnect:
    """Initiate, poll, authenticate. The secret stays in this object only."""

    def __init__(self, client: JellyfinClient):
        self.client = client
        self._secret = ""
        self.code = ""

    def initiate(self) -> str:
        d = self.client.post("/QuickConnect/Initiate") or {}
        self._secret, self.code = str(d.get("Secret") or ""), str(d.get("Code") or "")
        if not (self._secret and self.code):
            raise HttpError(200, "POST", "/QuickConnect/Initiate", "no code in the answer")
        return self.code

    def approved(self) -> bool:
        d = self.client.get("/QuickConnect/Connect", {"secret": self._secret}) or {}
        return bool(d.get("Authenticated"))

    def authenticate(self) -> Dict[str, Any]:
        return self.client.post("/Users/AuthenticateWithQuickConnect", {"Secret": self._secret}) or {}


def public_users(client: JellyfinClient) -> List[Dict[str, Any]]:
    try:
        d = client.get("/Users/Public", timeout=8)
    except HttpError:
        return []
    return [u for u in d if isinstance(u, dict) and u.get("Name")] if isinstance(d, list) else []


def authenticate_by_name(client: JellyfinClient, username: str, password: str) -> Dict[str, Any]:
    return client.post("/Users/AuthenticateByName", {"Username": username, "Pw": password}) or {}


def session_from_auth(base: str, auth: Dict[str, Any], info: Dict[str, Any]) -> sess.Session:
    token = auth.get("AccessToken")
    user = auth.get("User") or {}
    if not token or not user.get("Id"):
        raise HttpError(200, "POST", "/Users/Authenticate", "the server sent no sign-in")
    return sess.Session(server=base, user_id=str(user["Id"]), token=str(token), source="own",
                        user_name=str(user.get("Name") or ""), server_name=str(info.get("ServerName") or ""),
                        server_id=str(info.get("Id") or auth.get("ServerId") or ""))


def save(session: sess.Session) -> None:
    sess.save_own(util.PROFILE, session)
    util.set_setting("server_url", session.server)
    util.log("signed in on our own to {} as {}".format(session.server, session.user_name or session.user_id))


# -- dialogs -----------------------------------------------------------------------

@contextlib.contextmanager
def busy() -> Iterator[None]:
    """Kodi's spinner while we wait on the network."""
    xbmc.executebuiltin("ActivateWindow(busydialognocancel)")
    try:
        yield
    finally:
        xbmc.executebuiltin("Dialog.Close(busydialognocancel)")


def ask(heading: str, message: str, nolabel: str, yeslabel: str, focus_yes: bool = True) -> bool:
    """Yes/no with the primary (yes) button focused, so OK on the remote goes on."""
    dlg = xbmcgui.Dialog()
    if focus_yes:
        try:
            return dlg.yesno(heading, message, nolabel=nolabel, yeslabel=yeslabel,
                             defaultbutton=xbmcgui.DLG_YESNO_YES_BTN)
        except TypeError:  # Kodi 19 has no defaultbutton
            pass
    return dlg.yesno(heading, message, nolabel=nolabel, yeslabel=yeslabel)


def ask3(heading: str, message: str, customlabel: str, nolabel: str, yeslabel: str) -> int:
    """yesnocustom (-1 back, 0 no, 1 yes, 2 custom) with yes focused."""
    dlg = xbmcgui.Dialog()
    try:
        return dlg.yesnocustom(heading, message, customlabel, nolabel=nolabel, yeslabel=yeslabel,
                               defaultbutton=xbmcgui.DLG_YESNO_YES_BTN)
    except TypeError:
        return dlg.yesnocustom(heading, message, customlabel, nolabel=nolabel, yeslabel=yeslabel)


def problem(e: HttpError, where: str) -> str:
    """A sentence for a failed call. Never contains a token (HttpError doesn't)."""
    if e.status == 0:
        return "Jellyfin at {} isn't answering. Check that the server is running and that this " \
               "device is on the same network.".format(display_address(where))
    if e.status == 200:
        return "{} answered, but not like a Jellyfin server.".format(display_address(where))
    return "Jellyfin at {} answered with an error ({}).".format(display_address(where), e.status)


def sign_in(intro: str = "") -> Optional[sess.Session]:
    """Interactive sign-in. Returns the new own session (already saved), or
    None if the user backed out. `intro` is shown first, with Sign in / Close."""
    dlg = xbmcgui.Dialog()
    if intro and not ask(HEADING, intro, nolabel="Close", yeslabel="Sign in"):
        return None
    address = prefill_address()
    while True:
        text = dlg.input("Jellyfin server address (for example 192.168.1.10:8096)",
                         defaultt=display_address(address), type=xbmcgui.INPUT_ALPHANUM)
        if not text:
            return None
        address = text.strip()
        try:
            with busy():
                client, info = find_server(address)
        except HttpError as e:
            where = (address_candidates(address) or [address])[0]
            if ask(HEADING, problem(e, where), nolabel="Close", yeslabel="Change address"):
                continue
            return None
        v = version_tuple(info.get("Version"))
        if v and v[:2] < MIN_VERSION:
            msg = ("{} runs Jellyfin {}. Doomsday's server plugin needs Jellyfin {}.{} or newer, so the map "
                   "may not work there.").format(info.get("ServerName") or display_address(client.base_url),
                                                 info.get("Version"), *MIN_VERSION)
            if not ask(HEADING, msg, nolabel="Change address", yeslabel="Continue", focus_yes=False):
                continue
        session = _choose_method(client, info)
        if session is None:
            continue  # Back from the method list: change the address
        save(session)
        return session


def _choose_method(client: JellyfinClient, info: Dict[str, Any]) -> Optional[sess.Session]:
    dlg = xbmcgui.Dialog()
    name = info.get("ServerName") or display_address(client.base_url)
    with busy():
        qc_on = quick_connect_enabled(client)
    items = ["Quick Connect: approve a code from your phone" if qc_on else "Quick Connect (turned off on this server)",
             "User name and password"]
    while True:
        choice = dlg.select("Sign in to {}".format(name), items)
        if choice < 0:
            return None
        if choice == 0:
            if not qc_on:
                dlg.ok(HEADING, "Quick Connect is turned off on {}. An administrator can turn it on in the "
                                "Dashboard under General > Quick Connect. Or sign in with your user name and "
                                "password.".format(name))
                continue
            s = _quick_connect(client, info)
        else:
            s = _password(client, info)
        if s:
            return s


def _qc_text(code: str, left_s: float) -> str:
    mins = max(1, int(left_s // 60 + (1 if left_s % 60 else 0)))
    return ("{}[CR][B][COLOR FF5CE39A]{}[/COLOR][/B][CR]"
            "Waiting for approval… (the code works for {} more minute{})").format(
        QC_HOWTO, code, mins, "" if mins == 1 else "s")


def _quick_connect(client: JellyfinClient, info: Dict[str, Any]) -> Optional[sess.Session]:
    dlg = xbmcgui.Dialog()
    qc = QuickConnect(client)
    try:
        with busy():
            code = qc.initiate()
    except HttpError as e:
        if e.unauthorized:
            dlg.ok(HEADING, "Quick Connect is turned off on this server. Sign in with your user name and password.")
        else:
            dlg.ok(HEADING, "Quick Connect didn't start. " + problem(e, client.base_url))
        return None
    util.log("Quick Connect started; waiting for approval")
    error = ""
    approved = False
    prog = xbmcgui.DialogProgress()
    prog.create("Quick Connect", _qc_text(code, QC_TIMEOUT_S))
    monitor = xbmc.Monitor()
    start = time.time()
    next_poll = start + QC_POLL_S
    failures = 0
    try:
        while not approved:
            if prog.iscanceled() or monitor.waitForAbort(0.25):
                return None
            now = time.time()
            left = QC_TIMEOUT_S - (now - start)
            if left <= 0:
                error = "The code expired. Choose Quick Connect again for a new one."
                break
            prog.update(int(100 * left / QC_TIMEOUT_S), _qc_text(code, left))
            if now < next_poll:
                continue
            next_poll = now + QC_POLL_S
            try:
                approved = qc.approved()
                failures = 0
            except HttpError as e:
                if e.not_found or e.unauthorized:
                    error = "The code expired. Choose Quick Connect again for a new one."
                    break
                failures += 1
                if failures >= QC_MAX_FAILURES:
                    error = problem(e, client.base_url)
                    break
        if approved:
            prog.update(100, "Approved. Signing in…")
            try:
                return session_from_auth(client.base_url, qc.authenticate(), info)
            except HttpError as e:
                error = "The code was approved, but signing in failed. " + problem(e, client.base_url)
    finally:
        prog.close()
        if error:
            dlg.ok(HEADING, error)
    return None


def _pick_user(client: JellyfinClient) -> Tuple[str, bool]:
    """(user name, has a password). ("", True) when the user backs out."""
    dlg = xbmcgui.Dialog()
    with busy():
        users = public_users(client)
    if users:
        names = [str(u["Name"]) for u in users]
        i = dlg.select("Who's watching?", names + ["Someone else…"])
        if i < 0:
            return "", True
        if i < len(users):
            return names[i], users[i].get("HasPassword") is not False
    name = dlg.input("Jellyfin user name", type=xbmcgui.INPUT_ALPHANUM)
    return (name or "").strip(), True


def _password(client: JellyfinClient, info: Dict[str, Any]) -> Optional[sess.Session]:
    dlg = xbmcgui.Dialog()
    username, has_password = _pick_user(client)
    if not username:
        return None
    while True:
        password = ""
        if has_password:
            password = dlg.input("Password for {}".format(username), type=xbmcgui.INPUT_ALPHANUM,
                                 option=xbmcgui.ALPHANUM_HIDE_INPUT)
            if not password and not ask(HEADING, "Sign in as {} without a password?".format(username),
                                        nolabel="Back", yeslabel="Sign in", focus_yes=False):
                return None
        try:
            with busy():
                auth = authenticate_by_name(client, username, password)
            return session_from_auth(client.base_url, auth, info)
        except HttpError as e:
            if e.unauthorized:
                if ask(HEADING, "Jellyfin didn't accept that user name and password.",
                       nolabel="Back", yeslabel="Try again"):
                    has_password = True
                    continue
                return None
            dlg.ok(HEADING, "Signing in didn't work. " + problem(e, client.base_url))
            return None
