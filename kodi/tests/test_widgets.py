"""Home-screen widgets (plugin://plugin.video.doomsday/): what each list shows, the
profile cache, non-interactive sign-in, and what selecting an item does."""

import datetime as dt
import json
import os
import shutil
import sqlite3

import pytest
import xbmc
import xbmcplugin
from dialog_script import DialogScript

from doomsday import widgets as w
from doomsday.api import session as sess
from doomsday.api.doomsday import DoomsdayApi
from doomsday.api.http import HttpError, JellyfinClient
from doomsday.core import countdown as cdown
from doomsday.core.models import Episodes, Finale, NodeState, PackSummary, PathState, Progress, RouteSummary
from doomsday.kodi import util
from doomsday.playback import jf4k
from doomsday.ui import app as appmod

USER = "4a6f686e2d446f652d55736572000001"


def node(key, status="owned", group="Phase One", type="movie", item=True, eps=None, backdrop=False):
    return NodeState(key=key, title=key.title(), year=2010, type=type, tmdb=7, status=status, group=group,
                     item_id=("id-" + key) if item else None, episodes=eps, has_backdrop=backdrop)


def state(nodes, next_up=None, finale=None):
    return PathState(pack_id="mcu", route=RouteSummary("release", "Release order", len(nodes)), nodes=nodes,
                     progress=Progress(len(nodes), 0, 0), next_up_key=next_up, finale=finale)


ROAD = [node("a", "watched"), node("b", "owned"), node("c", "missing", item=False), node("d", "inProgress"),
        node("e", "owned"), node("f", "watched"), node("g", "owned", type="tv", eps=Episodes(0, 6)),
        node("h", "missing", item=False), node("i", "inProgress")]


# -- what each list shows --------------------------------------------------------------

def keys(nodes):
    return [n.key for n in nodes]


def test_lists_pick_and_order():
    st = state(ROAD, next_up="b")
    assert keys(w.select(st, w.UPNEXT)) == ["b"]
    assert keys(w.select(st, w.CONTINUE)) == ["d", "i"]
    # After up next, owned and not watched, in route order; up next itself is not repeated.
    assert keys(w.select(st, w.NEXT)) == ["d", "e", "g", "i"]
    assert keys(w.select(st, w.NEXT, count=2)) == ["d", "e"]
    assert keys(w.select(st, w.MISSING)) == ["c", "h"]
    assert keys(w.select(st, w.ROUTE)) == keys(ROAD)
    assert w.select(st, "nonsense") == []


def test_next_starts_after_up_next_only():
    st = state(ROAD, next_up="e")  # b and d come before up next: not "next on the route"
    assert keys(w.select(st, w.NEXT)) == ["g", "i"]
    done = state([node("a", "watched"), node("b", "missing", item=False)])
    assert w.select(done, w.UPNEXT) == [] and w.select(done, w.NEXT) == []


def test_count_setting_is_clamped():
    assert w.clamp_count("10") == 10 and w.clamp_count("0") == 1 and w.clamp_count("99") == w.MAX_NEXT_COUNT
    assert w.clamp_count("") == w.DEFAULT_NEXT_COUNT and w.clamp_count(None) == w.DEFAULT_NEXT_COUNT


def test_plot_lines():
    st = state(ROAD, next_up="b")
    assert w.plot_line(st, ROAD[1]) == "Phase One · Up next"
    assert w.plot_line(st, ROAD[0]) == "Phase One · Watched"
    assert w.plot_line(st, ROAD[2]) == "Phase One · Not in your library yet"
    assert w.plot_line(st, ROAD[6]) == "Phase One · 6 episodes ready"
    resumed = state(ROAD, next_up="d")
    assert w.plot_line(resumed, ROAD[3]) == "Phase One · Continue watching"
    assert w.plot_line(st, node("x", group=None)) == "Ready to watch"


def test_route_choice():
    ids = ["release", "chronological", "essentials"]
    assert w.pick_route(ids) == "release"
    assert w.pick_route(ids, last="essentials") == "essentials"
    assert w.pick_route(ids, pinned=w.LAST_USED, last="essentials") == "essentials"
    assert w.pick_route(ids, pinned="chronological", last="essentials") == "chronological"
    assert w.pick_route(ids, requested="essentials", pinned="chronological") == "essentials"
    assert w.pick_route(ids, requested="gone", pinned="gone", last="gone") == "release"
    assert w.pick_route([], last="release") == ""


def test_pack_choice():
    a, b = PackSummary("other", "Other", []), PackSummary("mcu", "MCU", [])
    assert w.pick_pack([a, b]).id == "mcu" and w.pick_pack([a]).id == "other" and w.pick_pack([]) is None


# -- countdown wording -------------------------------------------------------------------

def test_countdown_counts_whole_days_as_the_map_does():
    # UX-10: at 20:50 on Dec 7 the map's ticker says 10 DAYS (whole days, floored).
    title, rel = "Avengers: Doomsday", "2026-12-18"
    at = dt.datetime(2026, 12, 7, 20, 50)
    assert w.days_left(rel, at) == cdown.days_until(rel, at.timestamp()) == 10
    assert w.countdown_text(title, rel, at) == "10 days until Avengers: Doomsday"
    assert w.countdown_text(title, rel, dt.datetime(2026, 12, 7, 0, 30)) == "10 days until Avengers: Doomsday"
    assert w.countdown_text(title, rel, dt.datetime(2026, 12, 16, 9)) == "1 day until Avengers: Doomsday"
    # The last day: no whole day left, but not out yet.
    assert w.days_left(rel, dt.datetime(2026, 12, 17, 23, 59)) == 0
    assert w.countdown_text(title, rel, dt.datetime(2026, 12, 17, 0, 1)) == "Avengers: Doomsday is out tomorrow"
    assert w.countdown_text(title, rel, dt.datetime(2026, 12, 18, 0, 0)) == "Avengers: Doomsday is out now"
    assert w.days_left(rel, dt.datetime(2026, 12, 18, 0, 0)) == -1
    assert w.countdown_text(title, rel, dt.date(2027, 3, 1)) == "Avengers: Doomsday is out now"
    assert w.countdown_text(title, "soon", at) == ""


def test_countdown_props_keep_the_last_day_apart_from_release_day():
    rel = "2026-12-18"
    assert w.countdown_props(rel, dt.datetime(2026, 12, 7, 20, 50)) == {
        "Doomsday.Countdown": "10", "Doomsday.Released": "false"}
    assert w.countdown_props(rel, dt.datetime(2026, 12, 17, 9)) == {
        "Doomsday.Countdown": "0", "Doomsday.Released": "false"}
    assert w.countdown_props(rel, dt.datetime(2026, 12, 18, 0, 0)) == {
        "Doomsday.Countdown": "0", "Doomsday.Released": "true"}


def test_a_date_counts_as_that_day():
    rel = "2026-12-18"
    assert w.days_left(rel, dt.date(2026, 12, 6)) == 11
    assert w.days_left(rel, dt.date(2026, 12, 17)) == 0
    assert w.days_left(rel, dt.date(2026, 12, 18)) == -1
    # Today's date is now, so a widget agrees with the map to the second.
    today = dt.date.today()
    rel_today = (today + dt.timedelta(days=30)).isoformat()
    assert w.days_left(rel_today, today) == cdown.days_until(rel_today)


def test_countdown_label_puts_the_title_first():
    title, rel = "Avengers: Doomsday", "2026-12-18"
    assert w.countdown_label(title, rel, dt.datetime(2026, 12, 7, 20, 50)) == "Avengers: Doomsday in 10 days"
    assert w.countdown_label(title, rel, dt.datetime(2026, 12, 16, 9)) == "Avengers: Doomsday in 1 day"
    assert w.countdown_label(title, rel, dt.datetime(2026, 12, 17, 9)) == "Avengers: Doomsday tomorrow"
    assert w.countdown_label(title, rel, dt.date(2026, 12, 18)) == "Avengers: Doomsday: out now"
    assert w.countdown_label(title, "soon", dt.date(2026, 12, 7)) == ""


def test_notification_text():
    rel, day = "2026-12-18", dt.datetime(2026, 12, 7, 20, 50)
    assert w.notification_text("Avengers: Doomsday", rel, day, "Guardians of the Galaxy") == \
        "10 days until Avengers: Doomsday · Up next: Guardians of the Galaxy"
    assert w.notification_text("Avengers: Doomsday", rel, dt.date(2026, 12, 18), "Loki") == \
        "Avengers: Doomsday is out now · Up next: Loki"
    assert w.notification_text("Avengers: Doomsday", rel, day) == "10 days until Avengers: Doomsday"
    assert w.notification_text("", "", day, "Loki") == "Up next: Loki"


# -- the cache -----------------------------------------------------------------------------

class Clock:
    def __init__(self, t=1_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


@pytest.fixture
def folder(tmp_path):
    return str(tmp_path / "widgets")


def test_cache_ttl(folder):
    clock = Clock()
    c = w.Cache(folder, ttl=60, clock=clock)
    assert c.read("packs", "s") is None
    c.write("packs", "s", [1, 2])
    assert c.read("packs", "s") == [1, 2]
    assert c.read("packs", "other user") is None
    clock.t += 59
    assert c.read("packs", "s") == [1, 2]
    clock.t += 2
    assert c.read("packs", "s") is None
    assert c.read("packs", "s", fresh_only=False) == [1, 2]  # kept for when the server is down
    clock.t -= 3600  # clock went back: don't trust it
    assert c.read("packs", "s") is None


def test_cache_age_counts_from_when_the_fetch_started(folder):
    clock = Clock()
    c = w.Cache(folder, ttl=60, clock=clock)
    c.write("packs", "s", "x", saved=clock.t - 50)
    assert c.read("packs", "s") == "x"
    clock.t += 11
    assert c.read("packs", "s") is None


def test_invalidate_and_hold(folder):
    clock = Clock()
    c = w.Cache(folder, ttl=60, clock=clock)
    c.write("packs", "s", "x")
    clock.t += 1
    c.invalidate()
    assert c.read("packs", "s") is None
    clock.t += 1
    c.write("packs", "s", "y")
    assert c.read("packs", "s") == "y"
    # After a stop: what is fetched in the next 3 s is not reused...
    c.invalidate(hold=3)
    clock.t += 1
    c.write("packs", "s", "z", saved=clock.t)
    assert c.read("packs", "s") is None
    # ...except by a widget that asked before that fetch finished.
    assert c.read("packs", "s", since=clock.t - 0.5) == "z"
    assert c.read("packs", "s", since=clock.t + 0.5) is None
    # ...but not a fetch that started before the stop, even if it finished later.
    asked = clock.t
    c.write("packs", "s", "before the stop", saved=clock.t - 2)
    assert c.read("packs", "s", since=asked) is None
    clock.t += 3
    c.write("packs", "s", "later")
    assert c.read("packs", "s") == "later"


def test_failure_memory(folder):
    clock = Clock()
    c = w.Cache(folder, clock=clock)
    assert c.failure() == ""
    c.note_failure(w.OFFLINE)
    assert c.failure() == w.OFFLINE
    assert c.failure(since=clock.t - 1) == w.OFFLINE and c.failure(since=clock.t + 1) == ""
    clock.t += w.FAIL_TTL_S + 1
    assert c.failure() == ""
    c.note_failure(w.FAILED)
    clock.t += 1
    c.invalidate()  # playback stopped: try the server again
    assert c.failure() == ""


def test_fetch_lock(folder):
    clock = Clock()
    path = os.path.join(folder, "fetch.lock")
    a, b = w.FetchLock(path, clock=clock), w.FetchLock(path, clock=clock)
    assert a.acquire() and not b.acquire()
    a.release()
    assert b.acquire()
    clock.t += w.LOCK_STALE_S + 1  # b's process died holding it
    assert a.acquire()
    b.release()  # b no longer holds it: a's lock stays
    assert os.path.exists(path)
    a.release()
    assert not os.path.exists(path)


# -- loading data (fakes) ------------------------------------------------------------------

ROUTE_JSON = {"PackId": "mcu", "Route": {"Id": "release", "Name": "Release order", "Count": 2},
              "Nodes": [{"Key": "a", "Title": "A", "Year": 2008, "Type": "movie", "Tmdb": 1, "Status": "watched",
                         "ItemId": "id-a"},
                        {"Key": "b", "Title": "B", "Year": 2010, "Type": "movie", "Tmdb": 2, "Status": "owned",
                         "ItemId": "id-b", "Group": "Phase One"}],
              "Progress": {"Total": 2, "Owned": 2, "Watched": 1}, "NextUpKey": "b",
              "Finale": {"Title": "Avengers: Doomsday", "Type": "movie", "ReleaseDate": "2026-12-18", "Tmdb": 9}}
PACKS_JSON = [{"Id": "mcu", "Name": "MCU", "Routes": [{"Id": "release", "Name": "Release order", "Count": 2},
                                                     {"Id": "essentials", "Name": "Road", "Count": 1}]}]


class FakeClient:
    def __init__(self, fail=None):
        self.timeout = 15.0
        self.fail = fail
        self.calls = []

    def get(self, path, params=None, **kw):
        self.calls.append(path)
        if self.fail:
            raise self.fail
        if path == w.PACKS_PATH:
            return PACKS_JSON
        return dict(ROUTE_JSON, Route=dict(ROUTE_JSON["Route"], Id=path.rsplit("/", 1)[1]))

    def url(self, path, params=None):
        return "http://srv" + path

    def image(self, item_id, kind="Primary", width=300, quality=85, index=None):
        return "http://srv/Items/{}/Images/{}".format(item_id, kind)


class FakeApp:
    def __init__(self, session, client):
        self.session, self.client, self.api = session, client, DoomsdayApi(client)


class Connector:
    """Stands in for App.try_saved: counts sign-in attempts."""

    def __init__(self, session, outcome="ok", client=None):
        self.session, self.outcome, self.calls = session, outcome, 0
        self.client = client or FakeClient()

    def __call__(self):
        self.calls += 1
        if self.outcome == "ok":
            return FakeApp(self.session, self.client), []
        return None, [appmod.Attempt(self.session, self.outcome, None)]


S1 = sess.Session("http://srv", USER, "tok", "jf4k", user_name="tester")


def source(folder, connector, cands=(S1,), clock=None, lock=None):
    clock = clock or Clock()
    return w.Source(w.Cache(folder, clock=clock), lock or w.FetchLock(os.path.join(folder, "fetch.lock"), clock=clock),
                    lambda: list(cands), connector, lambda s: FakeClient(), sleep=lambda s: None, clock=clock)


def test_no_saved_sign_in_means_sign_in(folder):
    conn = Connector(S1)
    with pytest.raises(w.Problem) as e:
        source(folder, conn, cands=()).load(w.Request())
    assert e.value.kind == w.SIGN_IN and conn.calls == 0


def test_one_fetch_then_cache_hits(folder):
    clock = Clock()
    conn = Connector(S1)
    src = source(folder, conn, clock=clock)
    d = src.load(w.Request(last="essentials"))
    assert conn.calls == 1 and d.route == "essentials" and d.state.route.id == "essentials" and not d.stale
    assert conn.client.calls == [w.PACKS_PATH, "/Doomsday/api/packs/mcu/routes/essentials"]
    assert conn.client.timeout == w.TIMEOUT_S
    for _ in range(4):  # the other widgets on the screen
        assert src.load(w.Request(last="essentials")).state.next_up_key == "b"
    assert conn.calls == 1
    clock.t += w.CACHE_TTL_S + 1
    src.load(w.Request(last="essentials"))
    assert conn.calls == 2


def test_another_route_needs_its_own_fetch(folder):
    conn = Connector(S1)
    src = source(folder, conn)
    src.load(w.Request())
    src.load(w.Request(route="essentials"))
    assert conn.calls == 2
    src.load(w.Request(route="essentials"))
    src.load(w.Request(want_state=False))
    assert conn.calls == 2


def test_server_down_uses_the_last_data(folder):
    clock = Clock()
    src = source(folder, Connector(S1), clock=clock)
    src.load(w.Request())
    clock.t += w.CACHE_TTL_S + 1
    down = Connector(S1, outcome=appmod.UNREACHABLE)
    d = source(folder, down, clock=clock).load(w.Request())
    assert d.stale and d.state.next_up_key == "b" and down.calls == 1
    # The next widget doesn't wait on the dead server again.
    d = source(folder, down, clock=clock).load(w.Request())
    assert d.stale and down.calls == 1


def test_server_down_without_data(folder):
    with pytest.raises(w.Problem) as e:
        source(folder, Connector(S1, outcome=appmod.UNREACHABLE)).load(w.Request())
    assert e.value.kind == w.OFFLINE


@pytest.mark.parametrize("outcome,kind", [(appmod.REFUSED, w.SIGN_IN), (appmod.NO_PLUGIN, w.NO_PLUGIN),
                                          (appmod.FAILED, w.FAILED)])
def test_sign_in_problems(folder, outcome, kind):
    with pytest.raises(w.Problem) as e:
        source(folder, Connector(S1, outcome=outcome)).load(w.Request())
    assert e.value.kind == kind


def test_error_after_sign_in(folder):
    conn = Connector(S1, client=FakeClient(fail=HttpError(500, "GET", "/Doomsday/api/packs")))
    with pytest.raises(w.Problem) as e:
        source(folder, conn).load(w.Request())
    assert e.value.kind == w.FAILED


def test_waits_for_the_widget_that_is_fetching(folder):
    clock = Clock()
    lock_path = os.path.join(folder, "fetch.lock")
    other = w.FetchLock(lock_path, clock=clock)
    assert other.acquire()  # another widget is fetching
    conn = Connector(S1)
    cache = w.Cache(folder, clock=clock)

    def sleep(s):  # while we wait, the other widget's result lands
        clock.t += s
        cache.write("packs", w.scope_of(S1), PACKS_JSON)
        cache.write(w.route_key("mcu", "release"), w.scope_of(S1), ROUTE_JSON)

    src = w.Source(cache, w.FetchLock(lock_path, clock=clock), lambda: [S1], conn, lambda s: FakeClient(),
                   sleep=sleep, clock=clock)
    cache.invalidate(hold=5)  # even inside the hold after a stop
    d = src.load(w.Request())
    assert d.state.next_up_key == "b" and conn.calls == 0
    other.release()


def test_gives_up_waiting_and_fetches(folder):
    clock = Clock()
    lock_path = os.path.join(folder, "fetch.lock")
    other = w.FetchLock(lock_path, clock=clock)
    assert other.acquire()
    conn = Connector(S1)

    def sleep(s):
        clock.t += s

    src = w.Source(w.Cache(folder, clock=clock), w.FetchLock(lock_path, clock=clock), lambda: [S1], conn,
                   lambda s: FakeClient(), sleep=sleep, clock=clock)
    src.load(w.Request())
    assert conn.calls == 1 and clock.t >= 1_000_000.0 + w.TIMEOUT_S


def test_cache_is_per_user(folder):
    conn = Connector(S1)
    source(folder, conn).load(w.Request())
    s2 = sess.Session("http://srv", "someone-else", "tok2", "own")
    conn2 = Connector(s2)
    d = source(folder, conn2, cands=(s2,)).load(w.Request())
    assert conn2.calls == 1 and d.session is s2


# -- with the fake Jellyfin server: non-interactive sign-in -----------------------------------

@pytest.fixture
def dialogs(monkeypatch):
    """Plugin mode never shows a modal dialog (notifications are fine)."""
    script = DialogScript(monkeypatch)
    yield script
    script.done()
    assert all(m == "notification" for m, _, _ in script.calls), script.calls


@pytest.fixture
def profile(monkeypatch, dialogs):
    """Clean add-on profile and Jellyfin for Kodi data; no dialogs allowed."""
    jf4k_dir = os.path.join(util.translate("special://profile/addon_data/"), sess.JF4K_ID)
    cache_dir = w.cache_folder()

    def clean():
        for p in (os.path.join(util.PROFILE, "session.json"), os.path.join(jf4k_dir, "data.json")):
            if os.path.exists(p):
                os.remove(p)
        shutil.rmtree(cache_dir, ignore_errors=True)
    clean()
    monkeypatch.setattr(appmod, "PROBE_TIMEOUT_S", 3.0)
    yield jf4k_dir
    clean()


def write_jf4k(folder, address, token):
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "data.json"), "w") as f:
        json.dump({"Servers": [{"AccessToken": token, "UserId": USER, "Id": "srv", "Name": "Fake Jellyfin",
                                "DateLastAccessed": "2026-12-06T20:00:00Z", "address": address,
                                "Users": [{"Id": USER}]}]}, f)


def test_borrowed_sign_in_and_shared_cache(fake_server, profile):
    write_jf4k(profile, fake_server.url, fake_server.token)
    d = w.make_source().load(w.Request())
    assert d.session.borrowed and d.state and d.state.nodes
    first = len(fake_server.seen)
    assert first == 3  # /me, packs, route
    for _ in range(3):
        w.make_source().load(w.Request())
    assert len(fake_server.seen) == first
    for _, msg in xbmc.logged:
        assert fake_server.token not in msg


def test_refused_borrowed_falls_back_to_our_own(fake_server, profile):
    write_jf4k(profile, fake_server.url, "revoked-token")
    sess.save_own(util.PROFILE, sess.Session(fake_server.url, USER, fake_server.token, "own"))
    d = w.make_source().load(w.Request())
    assert not d.session.borrowed and d.state.nodes


def test_no_sign_in_shows_one_item_that_opens_doomsday(profile, monkeypatch):
    listed = capture(monkeypatch)
    w.run(["plugin://plugin.video.doomsday/", "3", "?list=upnext", "resume:false"])
    got = items(listed)
    assert [(li.getLabel(), url, folder) for url, li, folder in got] == [("Sign in to Doomsday", w.open_url(), False)]
    assert got[0][1].getProperty("IsPlayable") == "false"


# -- listings through run() ------------------------------------------------------------------

def capture(monkeypatch):
    listed = []
    monkeypatch.setattr(xbmcplugin, "addDirectoryItems", lambda h, items, n=0: listed.extend(items), raising=False)
    monkeypatch.setattr(xbmcplugin, "endOfDirectory", lambda h, **kw: listed.append(("end", kw, None)),
                        raising=False)
    return listed


def items(listed):
    assert listed[-1][0] == "end" and listed[-1][1]["succeeded"] is True and listed[-1][1]["cacheToDisc"] is False
    return listed[:-1]


def test_root_listing(fake_server, profile, monkeypatch):
    write_jf4k(profile, fake_server.url, fake_server.token)
    listed = capture(monkeypatch)
    w.run(["plugin://plugin.video.doomsday/", "1", "", "resume:false"])
    got = items(listed)
    labels = [li.getLabel() for _, li, _ in got]
    assert labels[:4] == ["Up next", "Continue watching", "Next on the route", "Not in your library"]
    assert labels[4:7] == ["Release order", "Chronological", "Road to Doomsday"]
    assert labels[7].startswith("Avengers: Doomsday") and len(labels) == 8
    urls = [u for u, _, _ in got]
    assert urls[0] == "plugin://plugin.video.doomsday/?list=upnext"
    # A route opens the map on it; it isn't a Kodi list.
    assert urls[4] == "plugin://plugin.video.doomsday/?action=open&route=release"
    assert [f for _, _, f in got] == [True, True, True, True, False, False, False, False]
    assert all(li.getProperty("IsPlayable") == "false" for _, li, _ in got[4:])
    assert not xbmc.builtins



def test_open_on_a_route():
    assert w.open_url(route="essentials") == "plugin://plugin.video.doomsday/?action=open&route=essentials"
    assert w.open_builtin("essentials") == "RunScript(script.doomsday,route=essentials)"
    assert w.open_builtin("") == w.open_builtin("a,b") == w.open_builtin("x)") == "RunScript(script.doomsday)"
    w.run(["plugin://plugin.video.doomsday/", "-1", "?action=open&route=chronological", ""])
    assert xbmc.builtins == ["RunScript(script.doomsday,route=chronological)"]


def test_title_lists(fake_server, profile, monkeypatch):
    write_jf4k(profile, fake_server.url, fake_server.token)
    util.set_setting(w.S_COUNT, "4")
    try:
        listed = capture(monkeypatch)
        w.run(["plugin://plugin.video.doomsday/", "1", "?list=next&refresh=123", "resume:false"])
        got = items(listed)
    finally:
        util.set_setting(w.S_COUNT, "10")
    assert len(got) == 4
    for url, li, folder in got:
        assert url.startswith("plugin://plugin.video.doomsday/?action=play&key=") and url.endswith("&route=release")
        assert not folder and li.getProperty("IsPlayable") == "true"
        assert li.getArt("poster").startswith(fake_server.url) and li.getArt("fanart")
    listed = capture(monkeypatch)
    w.run(["plugin://plugin.video.doomsday/", "1", "?list=missing", "resume:false"])
    for url, li, _ in items(listed):
        assert url.startswith("plugin://plugin.video.doomsday/?action=open&key=") and url.endswith("&route=release")
        assert li.getProperty("IsPlayable") == "false" and li.getProperty("Doomsday.Status") == "missing"


def test_pinned_route_setting_and_widget_route(fake_server, profile, monkeypatch):
    write_jf4k(profile, fake_server.url, fake_server.token)
    util.set_setting(w.S_ROUTE, "essentials")
    util.set_setting(w.S_LAST_ROUTE, "chronological")
    try:
        assert w.request_from_settings().pinned == "essentials"
        listed = capture(monkeypatch)
        w.run(["plugin://plugin.video.doomsday/", "1", "?list=upnext", "resume:false"])
        assert items(listed)[0][0].endswith("&route=essentials")
        listed = capture(monkeypatch)
        w.run(["plugin://plugin.video.doomsday/", "1", "?list=upnext&route=chronological", "resume:false"])
        assert items(listed)[0][0].endswith("&route=chronological")
        util.set_setting(w.S_ROUTE, w.LAST_USED)
        listed = capture(monkeypatch)
        w.run(["plugin://plugin.video.doomsday/widget/route", "1", "", "resume:false"])
        got = items(listed)
        assert got[0][0].endswith("&route=chronological") and len(got) > 20
    finally:
        util.set_setting(w.S_ROUTE, w.LAST_USED)
        util.set_setting(w.S_LAST_ROUTE, "")


def test_parse_args():
    assert w.parse_args(["plugin://plugin.video.doomsday/", "7", "?list=next&route=x&refresh=1", "resume:false"]) == \
        (7, {"list": "next", "route": "x", "refresh": "1"})
    assert w.parse_args(["plugin://plugin.video.doomsday/widget/upnext", "2", ""]) == (2, {"list": "upnext"})
    assert w.parse_args(["plugin://plugin.video.doomsday/"]) == (-1, {})


# -- selecting an item -------------------------------------------------------------------------

@pytest.fixture
def jdb():
    path = util.translate("special://database/jellyfin.db")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        os.remove(path)
    c = sqlite3.connect(path)
    c.execute("CREATE TABLE jellyfin(jellyfin_id TEXT UNIQUE, media_type TEXT, kodi_id INTEGER)")
    c.commit()

    def add(item_id, media_type, kodi_id):
        c.execute("INSERT INTO jellyfin VALUES (?, ?, ?)", (jf4k.normalize_id(item_id), media_type, kodi_id))
        c.commit()

    yield add
    c.close()
    os.remove(path)


@pytest.fixture
def order(monkeypatch):
    """What the plugin asked Kodi, in order: resolves and JSON-RPC calls."""
    seen = []
    monkeypatch.setattr(xbmcplugin, "setResolvedUrl", lambda h, ok, li: seen.append(("resolved", h, ok)))
    real = xbmc.rpc_handler

    def rpc(req):
        seen.append(("rpc", req["method"], req.get("params")))
        return real(req)
    monkeypatch.setattr(xbmc, "rpc_handler", rpc)
    return seen


def test_play_opens_the_library_item_after_releasing_kodi(fake_server, profile, jdb, order):
    write_jf4k(profile, fake_server.url, fake_server.token)
    st = w.make_source().load(w.Request()).state
    nu = st.node(st.next_up_key)
    jdb(nu.item_id, "movie", 109)
    w.run(["plugin://plugin.video.doomsday/", "12", "?action=play&key={}&route=release".format(nu.key), "resume:false"])
    assert order == [("resolved", 12, False),
                     ("rpc", "Player.Open", {"item": {"movieid": 109}, "options": {"resume": True}})]


def test_play_series_goes_to_the_next_episode_through_jellyfin_for_kodi(fake_server, profile, jdb, order):
    write_jf4k(profile, fake_server.url, fake_server.token)
    xbmc.cond_visibility["System.HasAddon(plugin.video.jellyfin)"] = True
    st = w.make_source().load(w.Request()).state
    series = next(n for n in st.nodes if n.type == "tv" and n.owned)
    w.run(["plugin://plugin.video.doomsday/", "4", "?action=play&key={}&route=release".format(series.key), ""])
    assert order[0] == ("resolved", 4, False)
    assert len(xbmc.played) == 1 and xbmc.played[0].startswith("plugin://plugin.video.jellyfin/?mode=play&id=")


def test_play_without_any_player_only_notifies(fake_server, profile, jdb, order, dialogs):
    write_jf4k(profile, fake_server.url, fake_server.token)
    st = w.make_source().load(w.Request()).state
    nu = st.node(st.next_up_key)
    w.run(["plugin://plugin.video.doomsday/", "4", "?action=play&key={}&route=release".format(nu.key), ""])
    assert order == [("resolved", 4, False)] and xbmc.played == []
    shown = dialogs.shown("notification")
    assert len(shown) == 1 and "Jellyfin for Kodi isn't installed" in shown[0][0][1]


def test_missing_titles_and_info_items_open_doomsday(fake_server, profile, order):
    write_jf4k(profile, fake_server.url, fake_server.token)
    st = w.make_source().load(w.Request()).state
    gone = next(n for n in st.nodes if not n.owned)
    for query in ("?action=open&key={}&route=release".format(gone.key),
                  "?action=play&key={}&route=release".format(gone.key)):
        del xbmc.builtins[:]
        w.run(["plugin://plugin.video.doomsday/", "8", query, ""])
        assert xbmc.builtins == ["RunScript(script.doomsday,route=release)"]  # on the title's route
    del xbmc.builtins[:]
    w.run(["plugin://plugin.video.doomsday/", "-1", "?action=open", ""])  # from the Videos window: nothing to release
    assert xbmc.builtins == ["RunScript(script.doomsday)"]
    assert order == [("resolved", 8, False), ("resolved", 8, False)]


def test_find_target():
    class Api:
        def episodes(self, series_id, user_id):
            return [{"Id": "e2", "ParentIndexNumber": 1, "IndexNumber": 2, "Name": "Two", "UserData": {}},
                    {"Id": "e1", "ParentIndexNumber": 1, "IndexNumber": 1, "Name": "One",
                     "UserData": {"Played": True}}]

    t = w.find_target(Api(), USER, node("m"), "/nonexistent/jellyfin.db")
    assert t == w.Target("id-m", "M", None, None)
    t = w.find_target(Api(), USER, node("s", type="tv"), "/nonexistent/jellyfin.db")
    assert t.item_id == "e2" and t.label == "S S1E2 · Two" and t.library is None
    assert w.position_s({"UserData": {"PlaybackPositionTicks": 25 * w.TICKS_PER_S}}) == 25.0
    assert w.position_s(None) is None


def test_entries_carry_art_and_info():
    c = JellyfinClient("http://srv", "tok", borrowed=True)
    finale = Finale("Avengers: Doomsday", "movie", "2026-12-18", tmdb=9, backdrop="f.jpg")
    st = state([node("a", "watched", backdrop=True), node("b"), node("c", "missing", item=False),
                node("d", type="tv", eps=Episodes(2, 6))], next_up="b", finale=finale)
    data = w.Data(S1, DoomsdayApi(c), PackSummary("mcu", "MCU", [RouteSummary("release", "Release order", 4)]),
                  "release", st)
    a, b, c_, d = (w.node_entry(data, n) for n in st.nodes)
    assert a.art["fanart"].startswith("http://srv/Items/id-a/Images/Backdrop") and a.info["playcount"] == 1
    assert b.plot == "Phase One · Up next" and b.playable and b.info["mediatype"] == "movie"
    assert not c_.playable and "/Doomsday/api/art/poster/movie/7" in c_.art["poster"]
    assert d.info["mediatype"] == "tvshow" and d.props["WatchedEpisodes"] == "2" and d.props["TotalEpisodes"] == "6"
    cd = w.list_entries(data, w.COUNTDOWN, dt.datetime(2026, 12, 7, 20, 50), 10)
    assert [e.label for e in cd] == ["Avengers: Doomsday in 10 days"] and cd[0].info["title"] == cd[0].label
    assert cd[0].art["fanart"] == "http://srv/Doomsday/api/art/tmdb/f.jpg" and cd[0].plot.startswith("Dec 18, 2026")
    assert cd[0].url == w.open_url() and not cd[0].playable


def test_the_map_takes_a_route_argument():
    from doomsday.ui.main import requested_route
    assert requested_route(["route=essentials"]) == "essentials"
    assert requested_route(["foo", " route = chronological "]) == "chronological"
    assert requested_route([]) == requested_route(["route="]) == requested_route(["router=x"]) == ""
