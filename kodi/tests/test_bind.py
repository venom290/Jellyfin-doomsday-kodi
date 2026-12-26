"""ui/bind.py against packs/mcu.json-shaped state and the real generated layout/manifest.

    python3 -m pytest kodi/tests/test_bind.py -q

The layout and manifest come from kodi/tools/build_assets.py; they are built
here if missing (needs Pillow, ~25 s).
"""

import copy
import json
import os
import re
import subprocess
import sys
import time

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
ADDON = os.path.join(ROOT, "kodi", "script.doomsday")
MANIFEST = os.path.join(ADDON, "resources", "skins", "Default", "media", "manifest.json")
LAYOUTS = os.path.join(ADDON, "resources", "layout")
sys.path.insert(0, os.path.join(ADDON, "resources", "lib"))
sys.path.insert(0, os.path.join(ROOT, "kodi", "tools"))

from doomsday.api.doomsday import DoomsdayApi  # noqa: E402
from doomsday.api.http import JellyfinClient  # noqa: E402
from doomsday.core.models import Episodes, NodeState, PathState, PlaylistSyncResult  # noqa: E402
from doomsday.ui import bind, ids  # noqa: E402


def _built() -> bool:
    return os.path.exists(MANIFEST) and all(
        os.path.exists(os.path.join(LAYOUTS, r + ".json")) for r in ("release", "chronological", "essentials"))


@pytest.fixture(scope="session")
def pack():
    with open(os.path.join(ROOT, "packs", "mcu.json"), encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="session")
def assets():
    if not _built():
        pytest.importorskip("PIL")
        subprocess.check_call([sys.executable, os.path.join(ROOT, "kodi", "tools", "build_assets.py")])
    with open(MANIFEST, encoding="utf-8") as f:
        manifest = json.load(f)
    layouts = {}
    for r in ("release", "chronological", "essentials"):
        with open(os.path.join(LAYOUTS, r + ".json"), encoding="utf-8") as f:
            layouts[r] = json.load(f)
    return manifest, layouts


@pytest.fixture(scope="session")
def manifest(assets):
    return assets[0]


@pytest.fixture(scope="session")
def layout(assets):
    return assets[1]["release"]


@pytest.fixture(scope="session")
def art():
    # URL builders only: nothing is fetched.
    return DoomsdayApi(JellyfinClient("http://jf.test:8096"))


def route_json(pack, route="release", watched=9):
    """The fake server's library: early titles watched, one in progress, most owned, a few missing."""
    pytest.importorskip("PIL")  # fake_server draws placeholder art with Pillow
    from fake_server import Library
    return Library(pack, watched=watched).route(route)


def state_of(d) -> PathState:
    return PathState.from_json(d)


def set_status(d, status, keys=None):
    """Every node (or `keys`) to `status`, with item ids/episodes as the server would send."""
    for n in d["Nodes"]:
        if keys is not None and n["Key"] not in keys:
            continue
        n["Status"] = status
        if status == "missing":
            for k in ("ItemId", "Art", "Episodes"):
                n.pop(k, None)
        else:
            n.setdefault("ItemId", "0000" + n["Key"])
            if "Episodes" in n:
                o = n["Episodes"]["Owned"]
                n["Episodes"]["Watched"] = o if status == "watched" else 0
    return d


def next_up_of(d):
    nxt = next((n["Key"] for n in d["Nodes"] if n["Status"] == "inProgress"), None) or \
        next((n["Key"] for n in d["Nodes"] if n["Status"] == "owned"), None)
    if nxt:
        d["NextUpKey"] = nxt
    else:
        d.pop("NextUpKey", None)
    return d


NOW = time.mktime((2026, 12, 7, 12, 0, 30, 0, 0, -1))  # 10 days 12:00:30 before local midnight Dec 18


def model(pack, layout, manifest, art, d=None, now=NOW, **kw):
    st = state_of(d if d is not None else route_json(pack))
    return bind.home(st, layout, manifest, art, user="tester", now=now, **kw), st


def glyph(manifest, set_name, ch):
    return manifest["digits"][set_name]["glyphs"][ch]["tex"]


# -- digits ---------------------------------------------------------------------------------


def test_digits_unpadded_left_aligned(manifest):
    p = bind.digits(manifest, "cd", "cd.days", 7, 3)
    assert p == {"cd.days": "7", "cd.days.d0": glyph(manifest, "cd", "7"), "cd.days.d1": "", "cd.days.d2": ""}
    p = bind.digits(manifest, "cd", "cd.days", 11, 3)
    assert [p["cd.days.d%d" % i] for i in range(3)] == [glyph(manifest, "cd", "1")] * 2 + [""]


def test_digits_padded_and_clamped(manifest):
    p = bind.digits(manifest, "cd", "cd.hours", 5, 2, pad=2)
    assert [p["cd.hours.d0"], p["cd.hours.d1"]] == [glyph(manifest, "cd", "0"), glyph(manifest, "cd", "5")]
    p = bind.digits(manifest, "facts", "c0.owned", 123, 2)
    assert p["c0.owned"] == "99"
    p = bind.digits(manifest, "pct", "saga.pct", None, 3)
    assert set(p.values()) == {""}


def test_percent_100_uses_three_digits(pack, layout, manifest, art):
    d = next_up_of(set_status(route_json(pack), "watched"))
    m, _ = model(pack, layout, manifest, art, d)
    p = m.props
    assert p[ids.SAGA_PCT] == "100"
    assert [p["saga.pct.d%d" % i] for i in range(3)] == [glyph(manifest, "pct", c) for c in "100"]


def test_countdown_digits(manifest):
    fin = state_of({"Finale": {"Title": "Avengers: Doomsday", "ReleaseDate": "2026-12-18"}}).finale
    p = bind.countdown(fin, manifest, NOW)
    assert (p[ids.CD_DAYS], p[ids.CD_HOURS], p[ids.CD_MINUTES], p[ids.CD_SECONDS]) == ("10", "11", "59", "30")
    assert p["cd.days.d2"] == ""                       # days are not padded
    assert p["cd.hours.d0"] == glyph(manifest, "cd", "1")
    # One second later only the seconds change.
    q = bind.countdown(fin, manifest, NOW + 1)
    assert set(bind.diff(p, q)) <= {ids.CD_SECONDS, "cd.seconds.d0", "cd.seconds.d1"}
    # Under ten hours: hours are padded.
    r = bind.countdown(fin, manifest, time.mktime((2026, 12, 17, 15, 0, 0, 0, 0, -1)))
    assert r[ids.CD_HOURS] == "09" and r["cd.hours.d0"] == glyph(manifest, "cd", "0")
    assert r[ids.CD_DAYS] == "0" and r[ids.FIN_DAYS] == "" and r[ids.CD_OUT] == ""


# -- hero -----------------------------------------------------------------------------------


def test_hero_continue_resume(pack, layout, manifest, art):
    m, st = model(pack, layout, manifest, art)
    p = m.props
    nu = st.node(st.next_up_key)
    assert nu.status == "inProgress"
    assert p[ids.HERO_TAG] == "continue" and p[ids.HERO_PLAY] == "resume"
    assert p[ids.HERO_TITLE] == manifest["hero_title"][nu.key]
    assert p[ids.HERO_META] == manifest["hero_meta"][nu.key]
    assert p[ids.HERO_TITLETEXT] == nu.title
    assert p[ids.HERO_BACKDROP].startswith("http://jf.test:8096/Items/")
    assert p[ids.HERO_EMPTY] == "" and p[ids.READY] == "1" and p[ids.USER] == "tester"


def test_hero_upnext_watch_and_episode_bar(pack, layout, manifest, art):
    d = route_json(pack)
    # The in-progress title becomes plain owned: up next, "watch".
    set_status(d, "owned", keys={d["NextUpKey"]})
    m, st = model(pack, layout, manifest, art, next_up_of(d))
    assert m.props[ids.HERO_TAG] == "upnext" and m.props[ids.HERO_PLAY] == "watch"
    # A series up next with episodes shows the bar.
    d = route_json(pack)
    key = next(n["Key"] for n in d["Nodes"] if n.get("Episodes") and n["Status"] == "owned")
    for n in d["Nodes"]:
        if n["Key"] == key:
            n["Status"] = "inProgress"
            n["Episodes"] = {"Watched": 2, "Owned": 6}
    d["NextUpKey"] = key
    m, st = model(pack, layout, manifest, art, d)
    assert m.props[ids.HERO_EPSTEXT] == "2 of 6 episodes"
    assert m.progress[ids.HERO_EPS] == 33 and m.props[ids.HERO_EPSFILL] == "1"
    n = bind.stop_of_key(layout, key)
    assert m.props[ids.stop(n, "eps")] == "1" and m.progress[ids.stop_progress(n)] == 33
    assert m.props[ids.stop(n, "fill")] == "1"
    # At 0% the bars show their track only (a progress control would draw a dot).
    for x in d["Nodes"]:
        if x["Key"] == key:
            x["Episodes"] = {"Watched": 0, "Owned": 6}
    m, st = model(pack, layout, manifest, art, d)
    assert m.props[ids.HERO_EPSTEXT] == "0 of 6 episodes" and m.props[ids.HERO_EPSFILL] == ""
    assert m.props[ids.stop(n, "fill")] == ""


def test_hero_caught_up(pack, layout, manifest, art):
    d = next_up_of(set_status(route_json(pack), "watched"))
    m, st = model(pack, layout, manifest, art, d)
    p = m.props
    assert p[ids.HERO_TAG] == "caughtup" and p[ids.HERO_PLAY] == ""
    assert p[ids.HERO_TITLE] == manifest["hero_title"][st.nodes[-1].key]  # most recent owned title
    assert p[ids.HERO_EPSTEXT] == ""


def test_hero_empty_route(pack, layout, manifest, art):
    d = next_up_of(set_status(route_json(pack), "missing"))
    m, st = model(pack, layout, manifest, art, d)
    p = m.props
    assert p[ids.HERO_EMPTY] == "1" and p[ids.HERO_TAG] == "" and p[ids.HERO_PLAY] == ""
    assert p[ids.HERO_ROUTENAME] == "Release order"
    assert p[ids.HERO_TITLE] == "" and p[ids.HERO_BACKDROP] == ""
    assert p[ids.PL_NOTE] == bind.PL_NOTHING_OWNED


# -- saga, met, chapters ----------------------------------------------------------------------


def test_saga_segments(pack, layout, manifest, art):
    m, st = model(pack, layout, manifest, art)
    p = m.props
    nxt = bind.stop_of_key(layout, st.next_up_key)
    assert p[ids.saga_seg(nxt)] == "ui/seg_next_inProgress.png"
    assert p[ids.saga_seg(0)] == "ui/seg_watched.png"
    for s in layout["stops"]:
        n, node = s["i"], st.node(s["key"])
        want = {"missing": "ui/seg_missing.png", "owned": "ui/seg_owned.png", "watched": "ui/seg_watched.png"}
        if n != nxt:
            assert p[ids.saga_seg(n)] == want[node.status]
            assert p[ids.stop(n, "next")] == ""
        assert p[ids.stop(n)] == ids.STATUS_PROP[node.status]
    assert p[ids.stop(nxt, "next")] == "1"
    # An owned (not started) next-up title gets the owned next variant.
    d = route_json(pack)
    set_status(d, "owned", keys={d["NextUpKey"]})
    m, st = model(pack, layout, manifest, art, next_up_of(d))
    assert m.props[ids.saga_seg(bind.stop_of_key(layout, st.next_up_key))] == "ui/seg_next_owned.png"
    # Text.
    assert p[ids.SAGA_TEXT] == "[B]9[/B] of 62 watched · {} in your library".format(st.progress.owned)
    assert p[ids.SAGA_PCT] == "15"  # 9 / 62 = 14.5 -> 15 (JS Math.round)


def test_met_counts(pack, layout, manifest, art):
    m, st = model(pack, layout, manifest, art)
    met = sum(len(n.introduces) for n in st.nodes if n.status == "watched")
    total = sum(len(n.introduces) for n in st.nodes)
    assert met > 0 and total == layout["debuts"]
    assert m.props[ids.MET_N] == str(met) and m.props[ids.MET_SHOW] == "1"
    assert m.props["met.n.d0"] == glyph(manifest, "met", str(met)[0])
    d = route_json(pack)
    for n in d["Nodes"]:
        n.pop("Introduces", None)
    m, _ = model(pack, layout, manifest, art, d)
    assert m.props[ids.MET_SHOW] == ""


def test_chapter_facts_and_faces(pack, layout, manifest, art):
    m, st = model(pack, layout, manifest, art)
    p = m.props
    ch0, ch1 = layout["chapters"][0], layout["chapters"][1]
    assert ch0["count"] <= 9  # Phase One sits inside the 9 watched titles
    assert p[ids.ch(0, "done")] == "1" and p[ids.ch(0, "watched")] == str(ch0["count"])
    assert p[ids.ch(0, "owned")] == str(ch0["count"])
    assert p[ids.ch(1, "done")] == ""
    nodes1 = [st.node(k) for k in layout["keys"][ch1["offset"]:ch1["offset"] + ch1["count"]]]
    assert p[ids.ch(1, "watched")] == str(sum(n.status == "watched" for n in nodes1))
    assert p[ids.ch(1, "owned")] == str(sum(n.status != "missing" for n in nodes1))
    assert p[ids.ch(0, "scene")].startswith("http://jf.test:8096/Items/")
    # Faces: every debut, in route then billing order, with states from the debut title.
    faces0 = m.faces[0]
    assert [f.name for f in faces0][:2] == ["Iron Man", "Pepper Potts"]
    assert all(f.state == "met" for f in faces0)
    f = faces0[0]
    assert f.key == "iron-man" and f.title == "Iron Man" and f.initials == "IM"
    assert f.name_tex == manifest["name"]["Iron Man"] and f.photo.startswith("http://jf.test:8096/Doomsday/api/art/")
    states = {f.state for fs in m.faces.values() for f in fs}
    assert states == {"met", "unmet", "locked"}
    for c, fs in m.faces.items():
        for f in fs:
            assert f.state == {"watched": "met", "missing": "locked"}.get(st.node(f.key).status, "unmet")


def test_roads_follow_last_watched(pack, layout, manifest, art):
    m, st = model(pack, layout, manifest, art)
    p = m.props
    stops = layout["stops"]
    ch1 = layout["chapters"][1]
    for k in range(ch1["count"]):
        n = ch1["offset"] + k
        statuses = [st.node(stops[ch1["offset"] + j]["key"]).status for j in range(ch1["count"])]
        last = max(j for j, s in enumerate(statuses) if s == "watched")
        want = "full" if k < last else ("in" if k == last else "unlit")
        assert p[ids.stop(n, "road")] == stops[n]["road"][want]


# -- the rows near the focus, and diff -----------------------------------------------------------


def test_the_skin_shows_what_can_be_on_the_screen(assets):
    """Every row's content shows while any control that could put it on the screen has the focus."""
    import gen_skin
    for rid, lay in assets[1].items():
        root = gen_skin.Home(gen_skin.Skin(), rid).build()
        page = next(c for c in root.iter("control") if c.get("id") == str(ids.PAGE))
        gap = int(page.findtext("itemgap") or 0)
        rows, top, shown = bind.page_rows(lay), 0, []
        children = page.findall("control")
        assert len(children) == len(rows)
        for i, (child, row) in enumerate(zip(children, rows)):
            assert child.find("visible") is None      # the outer group keeps the page's layout
            # Something on the first and last row can take the focus whatever shows.
            assert len(child.findall("control")) == (2 if i in (0, len(rows) - 1) else 1)
            content = child.findall("control")[-1]
            assert top + int(content.findtext("top") or 0) == row.top, (rid, row)
            assert int(content.findtext("height")) == row.height
            top += int(child.findtext("height")) + gap
            cond = content.findtext("visible")
            assert "String.IsEqual(Window.Property({}),{})".format(ids.LOAD, i) in cond
            shown.append({int(x) for x in re.findall(r"Control\.HasFocus\((\d+)\)", cond)})
            # It outlasts the scroll away from it, or the page goes blank while a key is held.
            keep = next(x for x in content.findall("animation") if x.text == "Hidden")
            assert keep.get("start") == keep.get("end") == "100"
            assert int(keep.get("time")) >= int(page.findtext("scrolltime")) + 200
            # The controls that take the focus are the ones page_rows says.
            focusable = {int(c.get("id")) for c in content.iter("control")
                         if c.get("id") and c.get("type") in ("button", "list", "togglebutton")}
            assert focusable <= set(row.buttons), (rid, i)
        for f in rows:
            for button in f.buttons:
                for r, seen_from in zip(rows, shown):
                    if r.top < f.top + bind.SCREEN_H and r.top + r.height > f.top + f.height - bind.SCREEN_H:
                        assert button in seen_from, (rid, f, r)
        # ... and not much more: that is what makes scrolling cheap.
        for f in rows:
            for button in f.buttons:
                assert sum(button in seen_from for seen_from in shown) <= 14


def test_row_of(layout):
    rows = bind.page_rows(layout)

    def kind(cid):
        return rows[bind.row_of(cid, rows)].kind
    assert kind(ids.BTN_PLAY) == kind(ids.BTN_ONMAP) == kind(0) == "hero"
    assert kind(ids.TAB_BASE + 1) == kind(ids.BTN_OPTIONS) == kind(ids.BTN_PLAYLIST) == "controls"
    assert bind.row_of(ids.chapter_faces(2), rows) == bind.row_of(ids.stop_button(layout["chapters"][2]["offset"]), rows) - 1
    assert kind(ids.chapter_button(2)) == "chapter" and kind(ids.stop_button(17)) == "stop"
    assert kind(ids.FINALE_BTN) == "finale"
    assert len({b for r in rows for b in r.buttons}) == sum(len(r.buttons) for r in rows)


def test_diff():
    old = {"a": "1", "b": "2", "c": "3", "gone": "x", "gone-empty": ""}
    new = {"a": "1", "b": "20", "c": "3", "d": ""}
    assert bind.diff(old, new) == {"b": "20", "d": "", "gone": ""}
    assert bind.diff(new, new) == {}


def test_refresh_diff_is_small(pack, layout, manifest, art):
    """Watching the in-progress title changes a handful of properties, not the page."""
    d1 = route_json(pack)
    m1, st1 = model(pack, layout, manifest, art, d1)
    d2 = copy.deepcopy(d1)
    set_status(d2, "watched", keys={d2["NextUpKey"]})
    d2["NextUpKey"] = None
    m2, st2 = model(pack, layout, manifest, art, next_up_of(d2))
    ch = bind.diff(m1.props, m2.props)
    assert ids.stop(9) in ch and ch[ids.stop(9)] == "watched"
    assert ch[ids.stop(9, "next")] == "" and ids.HERO_TITLE in ch
    assert len(ch) < 40


# -- fallbacks ---------------------------------------------------------------------------------


def test_unknown_keys_fall_back_to_text(pack, layout, manifest, art):
    d = route_json(pack)
    new = {"Key": "new-show", "Title": "A Brand New Show", "Year": 2027, "Type": "tv", "Group": "Phase Seven",
           "Seasons": [1], "Tmdb": 999999, "Status": "inProgress", "ItemId": "abcd", "Art": {"Backdrop": True},
           "Episodes": {"Watched": 1, "Owned": 4},
           "Introduces": [{"Name": "Someone New", "Actor": "A. Actor", "ActorSlug": "a-actor"}]}
    for n in d["Nodes"]:
        if n["Status"] == "inProgress":
            n["Status"] = "owned"
    d["Nodes"].append(new)
    d["NextUpKey"] = "new-show"
    m, st = model(pack, layout, manifest, art, d)
    p = m.props
    assert p[ids.HERO_TITLE] == "" and p[ids.HERO_TITLETEXT] == "A Brand New Show"
    assert p[ids.HERO_META] == "" and p[ids.HERO_METATEXT] == "2027 · PHASE SEVEN · SEASON 1"
    assert p[ids.HERO_EPSTEXT] == "1 of 4 episodes"
    assert not any(v == "1" for k, v in p.items() if k.endswith(".next"))  # not on this map
    assert bind.stop_of_key(layout, "new-show") == -1
    dm = bind.detail(st.node("new-show"), st, manifest, art)
    assert dm.props[ids.D_TITLE] == "" and dm.props[ids.D_TITLETEXT] == "A Brand New Show"
    assert dm.faces[0].name_tex == "" and dm.faces[0].name == "Someone New" and dm.faces[0].initials == "SN"
    # A layout key the server no longer sends: missing, no poster, unlit road.
    d = route_json(pack)
    d["Nodes"] = [n for n in d["Nodes"] if n["Key"] != "thor"]
    m, st = model(pack, layout, manifest, art, d)
    n = bind.stop_of_key(layout, "thor")
    assert m.props[ids.stop(n)] == "missing" and m.props[ids.stop(n, "poster")] == ""
    # A character the build didn't know about.
    d = route_json(pack)
    d["Nodes"][0]["Introduces"].append({"Name": "Mystery Guest", "Actor": "X", "ActorSlug": "x"})
    m, _ = model(pack, layout, manifest, art, d)
    guest = [f for f in m.faces[0] if f.name == "Mystery Guest"][0]
    assert guest.name_tex == "" and guest.state == "met"
    # Unknown finale character, empty manifest.
    d = route_json(pack)
    d["FinaleIntroduces"] = [{"Name": "Someone Else", "Actor": "Y", "ActorSlug": "y"}]
    m, _ = model(pack, layout, manifest, art, d)
    assert m.props[ids.FIN_NAME] == "" and m.props[ids.FIN_NAMETEXT] == "Someone Else"
    m, _ = model(pack, layout, {}, art)
    assert m.props[ids.HERO_TITLE] == "" and m.props["saga.pct.d0"] == "" and m.props[ids.SAGA_PCT] == "15"


# -- finale ------------------------------------------------------------------------------------


def test_finale_counting_down(pack, layout, manifest, art):
    m, st = model(pack, layout, manifest, art)
    p = m.props
    assert p[ids.TICKER_DATE] == "In theaters Dec 18, 2026"
    assert p[ids.FIN_DAYS] == "10" and p[ids.FIN_DAYWORD] == "days" and p[ids.CD_OUT] == ""
    assert p["fin.days.d0"] == glyph(manifest, "when", "1") and p["fin.days.d2"] == ""
    assert p[ids.FIN_BG].endswith("/Doomsday/api/art/tmdb/YFQKidKvY63lgYI2GQNGC3QTvz.jpg")
    assert p[ids.FIN_NAME] == manifest["name"]["Doctor Doom"] and p[ids.FIN_NAMETEXT] == "Doctor Doom"
    assert p[ids.FIN_ACTOR] == "Robert Downey Jr." and p[ids.FIN_FACE]
    assert [f.state for f in m.finale_faces] == ["locked"]


def test_finale_one_day(pack, layout, manifest, art):
    now = time.mktime((2026, 12, 16, 12, 0, 0, 0, 0, -1))
    m, _ = model(pack, layout, manifest, art, now=now)
    assert m.props[ids.FIN_DAYS] == "1" and m.props[ids.FIN_DAYWORD] == "day"


def test_finale_released(pack, layout, manifest, art):
    now = time.mktime((2026, 12, 18, 0, 0, 5, 0, 0, -1))
    m, _ = model(pack, layout, manifest, art, now=now)
    p = m.props
    assert p[ids.CD_OUT] == "1" and p[ids.FIN_DAYS] == "" and p[ids.FIN_DAYWORD] == ""
    assert all(p["fin.days.d%d" % i] == "" for i in range(3))
    assert (p[ids.CD_DAYS], p[ids.CD_SECONDS]) == ("0", "00")
    assert [f.state for f in m.finale_faces] == ["met"]
    # The finale card flips a day before the ticker (Finale.svelte treats 0 days as released).
    now = time.mktime((2026, 12, 17, 20, 0, 0, 0, 0, -1))
    m, _ = model(pack, layout, manifest, art, now=now)
    assert m.props[ids.FIN_DAYS] == "" and m.props[ids.CD_OUT] == "" and m.props[ids.CD_HOURS] == "04"


def test_no_finale(pack, layout, manifest, art):
    d = route_json(pack)
    d.pop("Finale")
    d.pop("FinaleIntroduces")
    m, _ = model(pack, layout, manifest, art, d)
    assert m.props[ids.TICKER_DATE] == "" and ids.CD_DAYS not in m.props and m.finale_faces == []
    assert bind.countdown(None, manifest, NOW) == {}


# -- playlist and detail --------------------------------------------------------------------------


def test_playlist_states():
    p = bind.playlist_props(10)
    assert p == {ids.PL_STATE: "save", ids.PL_NOTE: bind.PL_DEFAULT_NOTE}
    assert bind.playlist_props(10, busy=True)[ids.PL_STATE] == "saving"
    res = PlaylistSyncResult(name="Marvel · Release order", item_count=54, outcome="created", playlist_id="x")
    p = bind.playlist_props(10, result=res)
    assert p[ids.PL_STATE] == "update" and p[ids.PL_NOTE].startswith("Saved [B]Marvel")
    assert "54 items" in p[ids.PL_NOTE]
    res2 = PlaylistSyncResult(name="n", item_count=3, outcome="updated", playlist_id="x")
    assert bind.playlist_props(10, result=res2)[ids.PL_NOTE].startswith("Updated")
    p = bind.playlist_props(10, result=res, error=True)
    assert p[ids.PL_STATE] == "update" and "[COLOR FFFF6B5E]" in p[ids.PL_NOTE]
    none = PlaylistSyncResult(name="", item_count=0, outcome="nothingOwned")
    assert bind.playlist_props(0, result=none) == {ids.PL_STATE: "save", ids.PL_NOTE: bind.PL_NOTHING_OWNED}
    # The note under the row is about the Save as playlist button, not PLAY ROUTE.
    assert bind.PL_DEFAULT_NOTE.startswith("Save as playlist")


def test_playlist_done_notification():
    res = PlaylistSyncResult(name="Marvel · Release order", item_count=54, outcome="created", playlist_id="x")
    assert bind.playlist_done_text(res) == "Playlist saved: Marvel · Release order (54 items)"
    res = PlaylistSyncResult(name="n", item_count=1, outcome="updated", playlist_id="x")
    assert bind.playlist_done_text(res) == "Playlist updated: n (1 item)"
    assert bind.playlist_done_text(PlaylistSyncResult(name="", item_count=0, outcome="nothingOwned")) == ""
    assert bind.playlist_done_text(None) == ""


def test_detail(pack, layout, manifest, art):
    st = state_of(route_json(pack))
    nu = st.node(st.next_up_key)
    dm = bind.detail(nu, st, manifest, art)
    assert dm.props[ids.D_PLAY_LABEL] == "resume" and dm.props[ids.D_NEXT] == "1"
    assert dm.props[ids.D_STATUS] == "inprogress"
    watched = st.nodes[0]
    dm = bind.detail(watched, st, manifest, art)
    assert dm.props[ids.D_PLAY_LABEL] == "again" and dm.props[ids.D_NEXT] == ""
    assert dm.props[ids.D_INTRO] == "1" and [f.name for f in dm.faces][0] == "Iron Man"
    assert dm.props[ids.D_TITLE] == manifest["hero_title"]["iron-man"]
    missing = next(n for n in st.nodes if n.status == "missing")
    dm = bind.detail(missing, st, manifest, art)
    assert dm.props[ids.D_PLAY_LABEL] == "" and dm.props[ids.D_TV] == ""
    assert dm.props[ids.D_STATUSLINE] == "Not in your library yet"
    assert "/Doomsday/api/art/poster/" in dm.props[ids.D_POSTER]
    # Not in the library: the plugin's TMDB backdrop (server 2.x; a 1.x server answers 404).
    assert "/Doomsday/api/art/backdrop/movie/" in dm.props[ids.D_BACKDROP]
    series = next(n for n in st.nodes if n.type == "tv" and n.status == "owned")
    dm = bind.detail(series, st, manifest, art)
    assert dm.props[ids.D_TV] == "1" and dm.props[ids.D_PLAY_LABEL] == "watch"
    assert dm.props[ids.D_EPSTEXT] == "0 of {} episodes watched".format(series.episodes.owned) and dm.eps_percent == 0
    # The bar carries the episode text, so the status line doesn't repeat it, and a 0% bar has no fill.
    assert dm.props[ids.D_STATUSLINE] == "" and dm.props[ids.D_EPSFILL] == ""
    movie = next(n for n in st.nodes if n.type == "movie" and n.status == "owned")
    dm = bind.detail(movie, st, manifest, art)
    assert dm.props[ids.D_STATUSLINE] == "Ready to watch" and dm.props[ids.D_EPSTEXT] == ""


def test_detail_episode_line_names_the_next_episode():
    loki = NodeState(key="loki-1", title="Loki (Season 1)", year=2021, type="tv", tmdb=1, status="inProgress",
                     seasons=[1], item_id="s", episodes=Episodes(2, 6))
    ep = {"Id": "e3", "ParentIndexNumber": 1, "IndexNumber": 3}
    assert bind.detail_eps_text(loki) == "2 of 6 episodes watched"
    assert bind.detail_eps_text(loki, ep) == "2 of 6 episodes watched · next: S1 E3"
    loki.episodes = Episodes(6, 6)   # all watched: WATCH AGAIN, nothing "next"
    assert bind.detail_eps_text(loki, ep) == "6 of 6 episodes watched"
    loki.episodes = None
    assert bind.detail_eps_text(loki, ep) == ""


def test_every_route_binds(pack, assets, manifest, art):
    """Each generated layout gets a complete set of stop/chapter properties."""
    for rid, lay in assets[1].items():
        st = state_of(route_json(pack, rid))
        m = bind.home(st, lay, manifest, art, now=NOW)
        for s in lay["stops"]:
            for name in ("", "next", "poster", "road", "eps", "fill"):
                assert ids.stop(s["i"], name) in m.props
            assert ids.saga_seg(s["i"]) in m.props
            assert m.props[ids.stop(s["i"], "road")], (rid, s["key"])
        for c in lay["chapters"]:
            for name in ("scene", "owned", "watched", "done"):
                assert ids.ch(c["c"], name) in m.props
            assert len(m.faces[c["c"]]) == c["debuts"]
        assert all(isinstance(v, str) for v in m.props.values())
        assert rid in bind.tab_routes(manifest)


def test_bind_imports_without_kodi():
    """bind.py (and what it imports) must load in a plain interpreter: no xbmc modules."""
    code = ("import sys; sys.path.insert(0, {!r}); import doomsday.ui.bind; "
            "bad = [m for m in sys.modules if m.startswith('xbmc')]; assert not bad, bad").format(
        os.path.join(ADDON, "resources", "lib"))
    subprocess.check_call([sys.executable, "-c", code])


# -- navigation ------------------------------------------------------------------------------


def test_next_stop_is_the_up_next_button(pack, layout, manifest, art):
    m, st = model(pack, layout, manifest, art)
    n = bind.stop_of_key(layout, st.next_up_key)
    assert m.props[ids.NEXT_STOP] == ""   # the setting is off: Down goes to the next row
    assert bind.home(st, layout, manifest, art, now=NOW, jump=True).props[ids.NEXT_STOP] == str(ids.stop_button(n))
    assert bind.jump_target(st, layout, True) == str(ids.stop_button(n))
    d = next_up_of(set_status(route_json(pack), "watched"))
    m, st = model(pack, layout, manifest, art, d)
    assert bind.jump_target(st, layout, True) == ""


def test_chapter_jumps(layout):
    chapters = layout["chapters"]
    last = len(chapters) - 1
    target = [bind.chapter_target(c["c"], layout) for c in chapters]
    assert target[0] == (ids.chapter_faces(0) if chapters[0]["debuts"] else ids.chapter_button(0))
    # From a stop: up to its own chapter's header, down to the next one.
    c1 = chapters[1]
    stop = ids.stop_button(c1["offset"] + c1["count"] - 1)
    assert bind.chapter_jump(stop, layout, -1) == target[1]
    assert bind.chapter_jump(stop, layout, +1) == target[2]
    assert bind.chapter_of_stop(c1["offset"], layout) == 1 and bind.chapter_of_stop(10_000, layout) == -1
    # From a header (its faces or its button): to the previous / next header.
    assert bind.chapter_jump(ids.chapter_faces(1), layout, -1) == target[0]
    assert bind.chapter_jump(ids.chapter_button(1), layout, +1) == target[2]
    assert bind.chapter_jump(target[0], layout, -1) == ids.CONTROLS_ROW
    # Past the last chapter: the finale when there is one.
    last_stop = ids.stop_button(chapters[last]["offset"])
    assert bind.chapter_jump(last_stop, layout, +1, has_finale=True) == ids.FINALE_BTN
    assert bind.chapter_jump(last_stop, layout, +1, has_finale=False) == 0
    assert bind.chapter_jump(ids.FINALE_BTN, layout, -1) == target[last]
    assert bind.chapter_jump(ids.FINALE_BTN, layout, +1) == 0
    # Hero and controls row: down to the first chapter only.
    for cid in (ids.BTN_PLAY, ids.CONTROLS_ROW):
        assert bind.chapter_jump(cid, layout, +1) == target[0]
        assert bind.chapter_jump(cid, layout, -1) == 0
    assert bind.chapter_jump(stop, {"chapters": []}, +1) == 0


def test_on_map():
    assert bind.on_map(ids.stop_button(0)) and bind.on_map(ids.chapter_faces(2))
    assert bind.on_map(ids.chapter_button(0)) and bind.on_map(ids.FINALE_BTN)
    for cid in (ids.BTN_PLAY, ids.CONTROLS_ROW, ids.BTN_PLAYROUTE, ids.BTN_OPTIONS):
        assert not bind.on_map(cid)
