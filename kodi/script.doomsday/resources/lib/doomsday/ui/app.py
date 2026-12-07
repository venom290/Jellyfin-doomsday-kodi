"""Who Doomsday talks to the server as, decided once when it starts.

In order:
1. Jellyfin for Kodi's sign-in, borrowed read-only from its data.json, most
   recently used server first (api.session.load_jf4k);
2. our own saved sign-in from an earlier Quick Connect or password sign-in
   (api.session.load_own);
3. interactive sign-in (ui/signin.py).

Each candidate is checked with GET /Doomsday/api/me, which also proves the
Doomsday plugin is installed on that server. Nothing here writes to Jellyfin
for Kodi's files, and a borrowed token is never used to sign out (that would
sign Jellyfin for Kodi out too).
"""

from typing import List, NamedTuple, Optional, Tuple

import xbmcgui

from ..api import session as sess
from ..api.doomsday import DoomsdayApi
from ..api.http import HttpError, JellyfinClient
from ..kodi import util
from . import signin

PROBE_TIMEOUT_S = 8.0     # per check at start-up; a dead LAN address shouldn't hang us long
CLIENT_TIMEOUT_S = 15.0   # for everything after

OK = "ok"
UNREACHABLE = "unreachable"   # no answer at all
NO_PLUGIN = "no_plugin"       # Jellyfin answered, /Doomsday/api/me is 404
REFUSED = "refused"           # 401/403: the token is not accepted
FAILED = "failed"             # any other error answer

RETRY, CHECK, SIGN_IN, CLOSE = "retry", "check", "sign_in", "close"


class Attempt(NamedTuple):
    session: sess.Session
    outcome: str
    error: Optional[HttpError]


def make_client(s: sess.Session, timeout: float = CLIENT_TIMEOUT_S) -> JellyfinClient:
    return JellyfinClient(s.server, s.token, borrowed=s.borrowed, device_id=sess.device_id(util.PROFILE),
                          device_name=util.friendly_name(), version=util.VERSION, timeout=timeout)


def classify(e: HttpError) -> str:
    if e.unauthorized:
        return REFUSED
    if e.not_found:
        return NO_PLUGIN
    if e.status == 0:
        return UNREACHABLE
    return FAILED


def _where(s: sess.Session) -> str:
    return signin.display_address(s.server)


class App:
    session: sess.Session
    client: JellyfinClient
    api: DoomsdayApi

    def __init__(self, session: sess.Session, client: JellyfinClient, api: Optional[DoomsdayApi] = None):
        self.session = session
        self.client = client
        self.api = api or DoomsdayApi(client)
        self.signed_out = False  # True once sign_out() forgot the session this App uses

    @property
    def user_id(self) -> str:
        return self.session.user_id

    # -- start-up ----------------------------------------------------------------

    @classmethod
    def connect(cls, s: sess.Session) -> Tuple[Optional["App"], Attempt]:
        """Check one session against the server. No dialogs."""
        client = make_client(s, PROBE_TIMEOUT_S)
        api = DoomsdayApi(client)
        try:
            me = api.me()
        except HttpError as e:
            return None, Attempt(s, classify(e), e)
        if me.get("Name"):
            s.user_name = str(me["Name"])
        if not s.user_id and me.get("UserId"):
            s.user_id = str(me["UserId"])
        client.timeout = CLIENT_TIMEOUT_S
        return cls(s, client, api), Attempt(s, OK, None)

    @classmethod
    def try_saved(cls) -> Tuple[Optional["App"], List[Attempt]]:
        """Borrowed sign-ins first, then our own. No dialogs."""
        borrowed = sess.load_jf4k(util.translate("special://profile/addon_data/"))
        own = sess.load_own(util.PROFILE)
        attempts: List[Attempt] = []
        silent = set()  # servers that did not answer: don't wait on them twice
        for s in borrowed + ([own] if own else []):
            if s.server in silent:
                attempts.append(Attempt(s, UNREACHABLE, None))
                continue
            app, a = cls.connect(s)
            label = "Jellyfin for Kodi's" if s.borrowed else "our own"
            if app:
                util.log("signed in with {} sign-in to {} as {}".format(label, s.server, s.user_name or s.user_id))
                return app, attempts
            util.log("{} sign-in for {}: {} ({})".format(label, s.server, a.outcome, a.error))
            attempts.append(a)
            if a.outcome == UNREACHABLE:
                silent.add(s.server)
            if a.outcome == REFUSED and not s.borrowed:
                sess.clear_own(util.PROFILE)  # revoked or expired: it will never work again
        return None, attempts

    @classmethod
    def start(cls) -> Optional["App"]:
        """A working App, or None if the user closed Doomsday instead."""
        attempts: Optional[List[Attempt]] = None
        while True:
            if attempts is None:
                with signin.busy():
                    app, attempts = cls.try_saved()
                if app:
                    return app
            action = cls._explain(attempts)
            if action == CLOSE:
                return None
            if action == RETRY:
                attempts = None
                continue
            if action == CHECK:
                from . import check
                check.run()
                attempts = None
                continue
            s = signin.sign_in()
            if s is None:
                continue  # backed out: show the same explanation again
            with signin.busy():
                app, a = cls.connect(s)
            if app:
                return app
            attempts = [a]

    @staticmethod
    def _explain(attempts: List[Attempt]) -> str:
        """Tell the user why we can't go on yet, and what they want to do."""
        dlg = xbmcgui.Dialog()
        if not attempts:
            if util.has_addon(sess.JF4K_ID):
                intro = ("Jellyfin for Kodi isn't signed in to a server yet. Sign in there and Doomsday uses "
                         "the same account, or sign in to Doomsday on its own.")
            else:
                intro = ("Doomsday lays out the road to the finale from your own Jellyfin library. Sign in to "
                         "your Jellyfin server with Quick Connect or your user name and password.")
            ok = dlg.yesno(signin.HEADING, intro, nolabel="Close", yeslabel="Sign in")
            return SIGN_IN if ok else CLOSE

        first = {}
        for a in attempts:
            first.setdefault(a.outcome, a)

        if NO_PLUGIN in first:
            a = first[NO_PLUGIN]
            msg = ("Jellyfin at {} answered, but the Doomsday plugin isn't installed there.[CR]"
                   "On the server, open Dashboard > Plugins, install Doomsday from the Catalog (add the Doomsday "
                   "repository under Repositories first), then restart Jellyfin.").format(_where(a.session))
            r = dlg.yesnocustom("Doomsday plugin not found", msg, "Connection check", nolabel="Close",
                                yeslabel="Try again")
            return {1: RETRY, 2: CHECK}.get(r, CLOSE)

        if UNREACHABLE in first or FAILED in first:
            a = first.get(UNREACHABLE) or first[FAILED]
            if a.outcome == UNREACHABLE:
                heading = "Can't reach Jellyfin at {}".format(_where(a.session))
            else:
                heading = "Jellyfin at {} answered with an error ({})".format(
                    _where(a.session), a.error.status if a.error else "?")
            i = dlg.select(heading, ["Try again", "Connection check", "Sign in another way", "Close"])
            return [RETRY, CHECK, SIGN_IN, CLOSE][i] if 0 <= i < 4 else CLOSE

        a = first[REFUSED]
        borrowed = [x for x in attempts if x.outcome == REFUSED and x.session.borrowed]
        if borrowed:
            msg = ("Jellyfin at {} didn't accept Jellyfin for Kodi's sign-in. It may have been signed out on the "
                   "server.[CR]Sign in again in Jellyfin for Kodi, or sign in to Doomsday on its own."
                   ).format(_where(borrowed[0].session))
            r = dlg.yesnocustom("Sign-in not accepted", msg, "Try again", nolabel="Close", yeslabel="Sign in")
            return {1: SIGN_IN, 2: RETRY}.get(r, CLOSE)
        msg = ("Your Doomsday sign-in for {} has expired or was signed out on the server. Sign in again."
               ).format(_where(a.session))
        return SIGN_IN if dlg.yesno("Sign-in expired", msg, nolabel="Close", yeslabel="Sign in") else CLOSE

    # -- sign out ------------------------------------------------------------------

    def sign_out(self) -> None:
        """Forget our own sign-in (ending it on the server, best effort). A
        borrowed sign-in belongs to Jellyfin for Kodi: we only explain that."""
        own = self.session if not self.session.borrowed else sess.load_own(util.PROFILE)
        if own is not None and not own.borrowed:
            client = self.client if own is self.session else make_client(own)
            client_timeout = client.timeout
            try:
                client.timeout = 5.0
                client.post("/Sessions/Logout")
            except HttpError as e:
                util.log("sign-out: the server did not confirm ({})".format(e.status or "no answer"))
            finally:
                client.timeout = client_timeout
            sess.clear_own(util.PROFILE)
            util.log("signed out of our own sign-in to {}".format(own.server))
        if self.session.borrowed:
            who = " as {}".format(self.session.user_name) if self.session.user_name else ""
            xbmcgui.Dialog().ok("Sign out", "Doomsday is using Jellyfin for Kodi's sign-in{}.[CR]To sign out, "
                                            "sign out in Jellyfin for Kodi; Doomsday follows it.".format(who))
            return
        self.signed_out = True
        util.notify("Signed out of {}".format(self.session.server_name or _where(self.session)))
