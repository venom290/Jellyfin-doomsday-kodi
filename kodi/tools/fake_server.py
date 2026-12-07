#!/usr/bin/env python3
"""A stand-in Jellyfin server with the Doomsday plugin's API, for desktop testing.

    python3 kodi/tools/fake_server.py [--port 8096] [--token devtoken]

Serves the endpoints the Kodi add-on uses, from packs/mcu.json, with a made-up
library: early titles watched, one in progress, most owned, a few missing.
Images are generated placeholders (title text on colour), never studio art.
Auth: requires `Authorization: MediaBrowser ... Token="<token>"`, like Jellyfin 12.
"""

import argparse
import hashlib
import io
import json
import os
import re
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
import sys  # noqa: E402

sys.path.insert(0, HERE)
import textimg as T  # noqa: E402

USER_ID = "4a6f686e2d446f652d55736572000001"
SERVER_ID = "f00dfeedf00dfeedf00dfeedf00dfeed"


def gid(*parts) -> str:
    return str(uuid.UUID(hashlib.md5("|".join(map(str, parts)).encode()).hexdigest()))


def actor_slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


class Library:
    def __init__(self, pack, watched=9, missing_every=7):
        self.pack = pack
        self.nodes = pack["nodes"]
        order = pack["routes"]["release"]["keys"]
        self.status = {}
        for i, k in enumerate(order):
            if i < watched:
                st = "watched"
            elif i == watched:
                st = "inProgress"
            elif i % missing_every == 3:
                st = "missing"
            else:
                st = "owned"
            self.status[k] = st

    def node_state(self, n):
        st = self.status.get(n["key"], "owned")
        d = {"Key": n["key"], "Title": n["title"], "Year": n["year"], "Type": n["type"], "Group": n.get("group"),
             "Seasons": n.get("seasons"), "Tmdb": n["tmdb"], "Status": st}
        if st != "missing":
            d["ItemId"] = gid("item", n["key"])
            d["Art"] = {"Backdrop": True, "Logo": n["key"] in ("iron-man", "loki", "avengers")}
            if n["type"] == "tv":
                owned = 6 if n["key"] != "what-if" else 9
                w = owned if st == "watched" else (2 if st == "inProgress" else 0)
                d["Episodes"] = {"Watched": w, "Owned": owned}
        intro = []
        for c in n.get("introduces") or []:
            intro.append({"Name": c["name"], "Actor": c["actor"], "ActorSlug": actor_slug(c["actor"]),
                          **({"Image": c["image"]} if c.get("image") else {})})
        if intro:
            d["Introduces"] = intro
        return {k: v for k, v in d.items() if v is not None}

    def route(self, rid):
        r = self.pack["routes"].get(rid)
        if not r:
            return None
        by_key = {n["key"]: n for n in self.nodes}
        nodes = [self.node_state(by_key[k]) for k in r["keys"]]
        nxt = next((n["Key"] for n in nodes if n["Status"] == "inProgress"), None) or \
            next((n["Key"] for n in nodes if n["Status"] == "owned"), None)
        fin = self.pack.get("finale")
        out = {"PackId": self.pack["id"],
               "Route": {"Id": rid, "Name": r["name"], "Description": r.get("description"), "Count": len(nodes)},
               "Nodes": nodes,
               "Progress": {"Total": len(nodes), "Owned": sum(n["Status"] != "missing" for n in nodes),
                            "Watched": sum(n["Status"] == "watched" for n in nodes)},
               "NextUpKey": nxt}
        if fin:
            out["Finale"] = {"Title": fin["title"], "Tmdb": fin.get("tmdb"), "Type": fin["type"],
                             "ReleaseDate": fin["releaseDate"], "Backdrop": fin.get("backdrop")}
            out["FinaleIntroduces"] = [{"Name": c["name"], "Actor": c["actor"], "ActorSlug": actor_slug(c["actor"]),
                                        "Image": c.get("image")} for c in fin.get("introduces") or []]
        return out

    def packs(self):
        fin = self.pack.get("finale")
        return [{"Id": self.pack["id"], "Name": self.pack["name"],
                 "Routes": [{"Id": k, "Name": r["name"], "Description": r.get("description"), "Count": len(r["keys"])}
                            for k, r in self.pack["routes"].items()],
                 "Finale": {"Title": fin["title"], "Type": fin["type"], "ReleaseDate": fin["releaseDate"],
                            "Tmdb": fin.get("tmdb"), "Backdrop": fin.get("backdrop")} if fin else None}]

    def by_item(self, item_id):
        for n in self.nodes:
            if gid("item", n["key"]).replace("-", "") == item_id.replace("-", "").lower():
                return n
        return None


def placeholder(text: str, w: int, h: int, seed: str, kind: str) -> bytes:
    hue = int(hashlib.md5(seed.encode()).hexdigest()[:6], 16)
    base = ((hue >> 16) % 160 + 40, (hue >> 8) % 120 + 30, hue % 140 + 40)
    im = Image.new("RGB", (w, h), base)
    d = ImageDraw.Draw(im)
    for i in range(0, h, 6):
        shade = tuple(max(0, c - int(60 * i / h)) for c in base)
        d.rectangle([0, i, w, i + 6], fill=shade)
    size = max(18, w // 9) if kind == "poster" else max(30, w // 20)
    lines = T.fit_lines(text.upper(), 800, size, 0.0, int(w * 0.85), 4) or [text.upper()]
    r = T.render(lines, size, 800, 0.0, align="center", width=w)
    y = int(h * (0.62 if kind == "poster" else 0.45))
    im.paste(r.image, (0, y), r.image)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=85)
    return buf.getvalue()


def logo_png(text: str) -> bytes:
    r = T.render([text.upper()], 150, 800, 0.02, fill=(240, 200, 80, 255))
    buf = io.BytesIO()
    r.image.save(buf, "PNG")
    return buf.getvalue()


class Handler(BaseHTTPRequestHandler):
    lib: Library = None
    token = "devtoken"
    cache = {}

    def log_message(self, fmt, *args):
        sys.stderr.write("fake-jellyfin: " + (fmt % args) + "\n")

    def authed(self):
        h = self.headers.get("Authorization", "")
        m = re.search(r'Token="([^"]*)"', h)
        return h.startswith("MediaBrowser ") and m and m.group(1) == self.token

    def send(self, code, body=b"", ctype="application/json"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def image(self, key, fn):
        if key not in self.cache:
            self.cache[key] = fn()
        data = self.cache[key]
        self.send(200, data, "image/png" if data[:4] == b"\x89PNG" else "image/jpeg")

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        u = urlparse(self.path)
        p = u.path
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        lib = self.lib
        if p == "/System/Info/Public":
            return self.send(200, {"ServerName": "Fake Jellyfin", "Version": "12.4.0", "Id": SERVER_ID,
                                   "LocalAddress": "http://127.0.0.1:%d" % self.server.server_port})
        m = re.match(r"^/Items/([0-9a-fA-F-]+)/Images/(\w+)(?:/\d+)?$", p)
        if m:
            n = lib.by_item(m.group(1))
            kind = m.group(2)
            w = int(q.get("fillWidth", 300))
            if not n:
                return self.send(404)
            if kind == "Primary":
                return self.image(("p", n["key"], w), lambda: placeholder(n["title"], w, int(w * 1.5), n["key"], "poster"))
            if kind == "Backdrop":
                return self.image(("b", n["key"], w), lambda: placeholder(n["title"], w, int(w * 9 / 16), n["key"] + "b", "backdrop"))
            if kind == "Logo":
                return self.image(("l", n["key"]), lambda: logo_png(n["title"]))
            return self.send(404)
        m = re.match(r"^/Doomsday/api/art/poster/(movie|tv)/(\d+)$", p)
        if m:
            n = next((x for x in lib.nodes if str(x["tmdb"]) == m.group(2)), None)
            if not n:
                return self.send(404)
            return self.image(("lp", n["key"]), lambda: placeholder(n["title"], 300, 450, n["key"], "poster"))
        m = re.match(r"^/Doomsday/api/art/person/([a-z0-9-]+)$", p)
        if m:
            s = m.group(1)
            return self.image(("person", s), lambda: placeholder(s.replace("-", " "), 240, 240, s, "backdrop"))
        m = re.match(r"^/Doomsday/api/art/tmdb/([\w.-]+)$", p)
        if m:
            f = m.group(1)
            return self.image(("tmdb", f), lambda: placeholder("Doomsday", 1600, 900, f, "backdrop"))
        # Everything below needs auth.
        if not self.authed():
            return self.send(401, {"error": "unauthorized"})
        if p == "/Doomsday/api/me":
            return self.send(200, {"UserId": USER_ID, "Name": "tester"})
        if p == "/Doomsday/api/packs":
            return self.send(200, lib.packs())
        m = re.match(r"^/Doomsday/api/packs/([\w-]+)/routes/([\w-]+)$", p)
        if m:
            r = lib.route(m.group(2))
            return self.send(200, r) if r else self.send(404)
        m = re.match(r"^/Shows/([0-9a-fA-F-]+)/Episodes$", p)
        if m:
            n = lib.by_item(m.group(1))
            if not n:
                return self.send(404)
            st = lib.status.get(n["key"])
            items = []
            for s in n.get("seasons") or [1]:
                for e in range(1, 7):
                    played = st == "watched" or (st == "inProgress" and e <= 2)
                    items.append({"Id": gid("ep", n["key"], s, e).replace("-", ""), "Name": "Episode %d" % e,
                                  "ParentIndexNumber": s, "IndexNumber": e, "UserData": {"Played": played}})
            return self.send(200, {"Items": items, "TotalRecordCount": len(items)})
        return self.send(404)

    def do_POST(self):
        u = urlparse(self.path)
        if not self.authed():
            return self.send(401)
        m = re.match(r"^/Doomsday/api/packs/([\w-]+)/routes/([\w-]+)/playlist$", u.path)
        if m:
            r = self.lib.route(m.group(2))
            if not r:
                return self.send(404)
            owned = sum(1 for n in r["Nodes"] if n["Status"] != "missing")
            return self.send(200, {"PlaylistId": gid("pl", m.group(2)), "Name": "{} · {}".format(
                self.lib.pack["name"], r["Route"]["Name"]), "ItemCount": owned, "Outcome": "created"})
        return self.send(404)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8096)
    ap.add_argument("--token", default="devtoken")
    ap.add_argument("--pack", default=os.path.join(ROOT, "packs", "mcu.json"))
    ap.add_argument("--watched", type=int, default=9)
    args = ap.parse_args()
    with open(args.pack, encoding="utf-8") as f:
        Handler.lib = Library(json.load(f), watched=args.watched)
    Handler.token = args.token
    srv = ThreadingHTTPServer(("0.0.0.0", args.port), Handler)
    print("fake Jellyfin on :%d" % args.port, flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
