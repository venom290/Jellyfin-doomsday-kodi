#!/usr/bin/env python3
"""Write sample window properties for the skin preview (test harness only).

    python3 kodi/dev/script.ddpreview/make_sample.py [--server http://127.0.0.1:8102] [--route release]

Follows kodi/CONTRACT.md with the fake library of kodi/tools/fake_server.py
(early titles watched, one in progress, most owned, a few missing), so poster,
backdrop and photo URLs point at a running fake server. Writes
kodi/dev/script.ddpreview/samples/<route>.json. Edit a sample while the preview
window is open and the window picks the change up.
"""

import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
ADDON = os.path.join(ROOT, "kodi", "script.doomsday")
MEDIA = os.path.join(ADDON, "resources", "skins", "Default", "media")
LAYOUT = os.path.join(ADDON, "resources", "layout")
sys.path.insert(0, os.path.join(ADDON, "resources", "lib"))
sys.path.insert(0, os.path.join(ROOT, "kodi", "tools"))

from doomsday.core import countdown, logic  # noqa: E402
from doomsday.ui import ids  # noqa: E402
import fake_server  # noqa: E402

STATUS = ids.STATUS_PROP


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--server", default="http://127.0.0.1:8102")
    ap.add_argument("--route", action="append")
    ap.add_argument("--watched", type=int, default=9, help="same as fake_server.py --watched")
    args = ap.parse_args()
    with open(os.path.join(ROOT, "packs", "mcu.json"), encoding="utf-8") as f:
        pack = json.load(f)
    with open(os.path.join(MEDIA, "manifest.json"), encoding="utf-8") as f:
        man = json.load(f)
    lib = fake_server.Library(pack, watched=args.watched)
    os.makedirs(os.path.join(HERE, "samples"), exist_ok=True)
    for rid in args.route or list(man["routes"]):
        with open(os.path.join(LAYOUT, rid + ".json"), encoding="utf-8") as f:
            layout = json.load(f)
        sample = build(pack, man, layout, lib, args.server.rstrip("/"))
        path = os.path.join(HERE, "samples", rid + ".json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(sample, f, indent=1, ensure_ascii=False)
        print("wrote", path, len(sample["props"]), "props")


def digit_props(props, man, prefix, dset, k, value, pad=0):
    s = str(value).rjust(pad, "0") if value is not None else ""
    glyphs = man["digits"][dset]["glyphs"]
    for i in range(k):
        props["{}.d{}".format(prefix, i)] = glyphs[s[i]]["tex"] if i < len(s) else ""


def build(pack, man, layout, lib, server):
    nodes = {n["key"]: n for n in pack["nodes"]}
    keys = layout["keys"]
    item = lambda key: fake_server.gid("item", key)  # noqa: E731
    poster = lambda key: "{}/Items/{}/Images/Primary?fillWidth=300".format(server, item(key))  # noqa: E731
    backdrop = lambda key, w=1920: "{}/Items/{}/Images/Backdrop?fillWidth={}".format(server, item(key), w)  # noqa
    status = {k: lib.status[k] for k in keys}
    # Up next: first title after the last watched one that is owned or in progress.
    last_watched = max([i for i, k in enumerate(keys) if status[k] == "watched"] or [-1])
    next_i = next((i for i in range(last_watched + 1, len(keys)) if status[keys[i]] in ("owned", "inProgress")), None)
    props = {}
    lists = {}
    progress = {}
    props[ids.READY] = "1"
    props[ids.USER] = "tester"
    # Hero: the up-next title.
    feat = keys[next_i] if next_i is not None else keys[0]
    fn = nodes[feat]
    props[ids.HERO_BACKDROP] = backdrop(feat)
    props[ids.HERO_LOGO] = "{}/Items/{}/Images/Logo".format(server, item(feat)) if feat in ("iron-man", "loki",
                                                                                          "avengers") else ""
    props[ids.HERO_TITLE] = man["hero_title"][feat]
    props[ids.HERO_TITLETEXT] = fn["title"]
    props[ids.HERO_META] = man["hero_meta"][feat]
    props[ids.HERO_METATEXT] = str(fn["year"])
    props[ids.HERO_TAG] = "continue" if status[feat] == "inProgress" else "upnext"
    props[ids.HERO_PLAY] = "resume" if status[feat] == "inProgress" else "watch"
    props[ids.HERO_EPSTEXT] = "2 of 6 episodes" if fn["type"] == "tv" and status[feat] == "inProgress" else ""
    if props[ids.HERO_EPSTEXT]:
        progress[str(ids.HERO_EPS)] = 33
    props[ids.HERO_EMPTY] = ""
    props[ids.HERO_ROUTENAME] = layout["name"]
    watched = sum(1 for k in keys if status[k] == "watched")
    owned = sum(1 for k in keys if status[k] != "missing")
    digit_props(props, man, ids.SAGA_PCT, "pct", 3, int(watched * 100.0 / len(keys) + 0.5))
    props[ids.SAGA_TEXT] = "[COLOR FFF5F5F4][B]{}[/B][/COLOR] of {} watched · {} in your library".format(
        watched, len(keys), owned)
    met = sum(len(nodes[k].get("introduces") or []) for k in keys if status[k] == "watched")
    digit_props(props, man, ids.MET_N, "met", 3, met)
    props[ids.MET_SHOW] = "1" if layout["debuts"] else ""
    for i, k in enumerate(keys):
        st = status[k]
        seg = "ui/seg_{}.png".format(st)
        if i == next_i:
            seg = "ui/seg_next_{}.png".format(st)
        props[ids.saga_seg(i)] = seg
    # Countdown.
    fin = pack.get("finale")
    if fin:
        p = countdown.parts(fin["releaseDate"])
        digit_props(props, man, ids.CD_DAYS, "cd", 3, p.days)
        digit_props(props, man, ids.CD_HOURS, "cd", 2, p.hours, 2)
        digit_props(props, man, ids.CD_MINUTES, "cd", 2, p.minutes, 2)
        digit_props(props, man, ids.CD_SECONDS, "cd", 2, p.seconds, 2)
        props[ids.CD_OUT] = "1" if p.released else ""
        props[ids.TICKER_DATE] = "In theaters " + countdown.format_date(fin["releaseDate"])
        days = countdown.days_until(fin["releaseDate"])
        digit_props(props, man, ids.FIN_DAYS, "when", 3, days if days > 0 else None)
        props[ids.FIN_DAYWORD] = "" if days <= 0 else ("day" if days == 1 else "days")
        props[ids.FIN_BG] = "{}/Doomsday/api/art/tmdb/{}".format(server, fin["backdrop"]) if fin.get("backdrop") else ""
        c = (fin.get("introduces") or [None])[0]
        if c:
            props[ids.FIN_FACE] = "{}/Doomsday/api/art/tmdb/{}".format(server, c["image"]) if c.get("image") else \
                "{}/Doomsday/api/art/person/{}".format(server, fake_server.actor_slug(c["actor"]))
            props[ids.FIN_NAME] = man["name"].get(c["name"], "")
            props[ids.FIN_NAMETEXT] = c["name"]
            props[ids.FIN_ACTOR] = c["actor"]
    props[ids.PL_STATE] = "save"
    props[ids.PL_NOTE] = "Plays this route in order on your TV, phone, or any Jellyfin app."
    # Chapters.
    for ch in layout["chapters"]:
        c = ch["c"]
        ck = keys[ch["offset"]:ch["offset"] + ch["count"]]
        sts = [status[k] for k in ck]
        scene = next((k for k in reversed(ck) if status[k] != "missing"), None)
        props[ids.ch(c, "scene")] = backdrop(scene, 1600) if scene else ""
        digit_props(props, man, ids.ch(c, "owned"), "facts", 2, sum(1 for s in sts if s != "missing"))
        w = sum(1 for s in sts if s == "watched")
        digit_props(props, man, ids.ch(c, "watched"), "facts", 2, w)
        props[ids.ch(c, "done")] = "1" if w == len(sts) else ""
        items = []
        for k in ck:
            for ch_ in nodes[k].get("introduces") or []:
                items.append({"label": ch_["name"], "label2": nodes[k]["title"],
                              "art": {"thumb": "{}/Doomsday/api/art/person/{}".format(
                                  server, fake_server.actor_slug(ch_["actor"])), "name": man["name"].get(ch_["name"], "")},
                              "props": {ids.FACE_STATE: logic_state(status[k]), ids.FACE_INITIALS: logic.initials(
                                  ch_["name"]), ids.FACE_KEY: k}})
        if items:
            lists[str(ids.chapter_faces(c))] = items
        variants = logic.road_variants(sts)
        for j, k in enumerate(ck):
            n = ch["offset"] + j
            st = layout["stops"][n]
            props[ids.stop(n)] = STATUS[status[k]]
            props[ids.stop(n, "next")] = "1" if n == next_i else ""
            props[ids.stop(n, "poster")] = poster(k) if status[k] != "missing" else \
                "{}/Doomsday/api/art/poster/{}/{}".format(server, nodes[k]["type"], nodes[k]["tmdb"])
            props[ids.stop(n, "road")] = st["road"][variants[j]]
            eps = nodes[k]["type"] == "tv" and status[k] == "inProgress"
            props[ids.stop(n, "eps")] = "1" if eps else ""
            if eps:
                progress[str(ids.stop_progress(n))] = 33
    detail = {}
    for n, k in enumerate(keys):
        detail[str(n)] = detail_sample(man, nodes, k, status[k], n == next_i, poster, backdrop, server)
    focus = ids.BTN_PLAY
    return {"props": props, "lists": lists, "progress": progress, "focus": focus, "detail": detail,
            "generated": time.strftime("%Y-%m-%d %H:%M:%S")}


def logic_state(st):
    return "met" if st == "watched" else "locked" if st == "missing" else "unmet"


def detail_sample(man, nodes, key, st, is_next, poster, backdrop, server):
    n = nodes[key]
    props = {
        ids.D_BACKDROP: backdrop(key) if st != "missing" else "",
        ids.D_POSTER: poster(key) if st != "missing" else "{}/Doomsday/api/art/poster/{}/{}".format(
            server, n["type"], n["tmdb"]),
        ids.D_STATUS: STATUS[st],
        ids.D_NEXT: "1" if is_next else "",
        ids.D_TITLE: man["hero_title"][key],
        ids.D_TITLETEXT: n["title"],
        ids.D_META: man["hero_meta"][key],
        ids.D_METATEXT: str(n["year"]),
        ids.D_PLAY_LABEL: {"watched": "again", "inProgress": "resume", "owned": "watch"}.get(st, ""),
        ids.D_TV: "1" if n["type"] == "tv" and st != "missing" else "",
        ids.D_INTRO: "1" if n.get("introduces") else "",
    }
    eps = n["type"] == "tv" and st != "missing"
    w = 6 if st == "watched" else 2 if st == "inProgress" else 0
    props[ids.D_STATUSLINE] = {"watched": "Watched", "inProgress": "{} of 6 episodes watched".format(w) if eps else
                               "In progress", "owned": "6 episodes ready" if eps else "Ready to watch"}.get(
        st, "Not in your library yet")
    props[ids.D_EPSTEXT] = "{} of 6 episodes".format(w) if eps else ""
    items = []
    for c in n.get("introduces") or []:
        items.append({"label": c["name"], "label2": n["title"],
                      "art": {"thumb": "{}/Doomsday/api/art/person/{}".format(server, fake_server.actor_slug(c["actor"])),
                              "name": man["name"].get(c["name"], "")},
                      "props": {ids.FACE_STATE: logic_state(st), ids.FACE_INITIALS: logic.initials(c["name"]),
                                ids.FACE_KEY: key}})
    return {"props": props, "lists": {str(ids.D_FACES): items} if items else {},
            "progress": {str(ids.D_EPS): int(100 * w / 6)} if eps else {}}


if __name__ == "__main__":
    main()
