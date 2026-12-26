#!/usr/bin/env python3
"""A stand-in Jellyfin server with the Doomsday plugin's API, for desktop testing.

    python3 kodi/tools/fake_server.py [--port 8096] [--token devtoken]

Serves the endpoints the Kodi add-on uses, from packs/mcu.json, with a made-up
library: early titles watched, one in progress, most owned, a few missing.
Images are generated placeholders (title text on colour), never studio art.
--demo-art DIR serves temporary artwork fetched by kodi/dev/demo_art.py instead,
for example screenshots; whatever it doesn't have stays a placeholder.
Auth: requires `Authorization: MediaBrowser ... Token="<token>"`, like Jellyfin 12.

Sign-in, for testing Doomsday's own sign-in (anonymous calls need our client
fields Client, Device, DeviceId and Version in the header, as Jellyfin does):
  GET  /QuickConnect/Enabled              true
  POST /QuickConnect/Initiate             {Secret, Code}
  GET  /QuickConnect/Connect?secret=...   Authenticated becomes true after
                                          --qc-polls polls (default 2)
  POST /Users/AuthenticateWithQuickConnect {Secret}
  POST /Users/AuthenticateByName {Username, Pw}   user "tester", --password
  GET  /Users/Public                      [{Name, Id, HasPassword}]
  POST /Sessions/Logout                   revokes a token issued above
Tokens issued by sign-in are new per sign-in; --token stays valid always.
--no-plugin answers 404 for every /Doomsday/ path (plugin not installed).

Played state (Jellyfin 10.9+ API), so the map changes after "Mark watched":
  POST   /UserPlayedItems/{itemId}?userId=   mark a movie, an episode or a whole
  DELETE /UserPlayedItems/{itemId}?userId=   series (all its episodes) played /
                                             unplayed; /routes and /Shows/{id}/Episodes
                                             follow.
The plugin's 2.x additions:
  PUT|DELETE /Doomsday/api/me/packs/{pack}/titles/{key}/watched   mark a title seen
                                             elsewhere (MarkedWatched on /routes)
  GET|POST   /Doomsday/api/me/packs/{pack}/titles/{key}/request   Seerr: "None", then
                                             "Pending" once requested (--seerr; "Off" without)
  POST /Doomsday/api/packs/{pack}/routes/{route}/collection        like /playlist
  GET  /Doomsday/api/art/backdrop/{type}/{tmdb}                    a title's backdrop
"""

import argparse
import hashlib
import io
import json
import os
import random
import re
import threading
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
TITLE_RE = re.compile(r"^/Doomsday/api/me/packs/([\w-]+)/titles/([\w-]+)/(watched|request)$")
SERVER_ID = "f00dfeedf00dfeedf00dfeedf00dfeed"


def gid(*parts) -> str:
    return str(uuid.UUID(hashlib.md5("|".join(map(str, parts)).encode()).hexdigest()))


def actor_slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


class Library:
    def __init__(self, pack, watched=9, missing_every=7):
        self.pack = pack
        self.logos = True   # placeholder logos for a few titles (off with --demo-art)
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
        self.ep_played = {}     # episode id -> played, once a series was marked
        self.marked_tv = set()  # series node keys whose episodes were marked
        self.seen = set()       # node keys marked watched by hand (seen elsewhere)
        self.requests = {}      # node key -> Seerr state
        self.seerr = False      # --seerr: requests are set up

    def node_state(self, n):
        st = self.status.get(n["key"], "owned")
        marked = n["key"] in self.seen and st != "watched"   # StatusRules.WithMark
        d = {"Key": n["key"], "Title": n["title"], "Year": n["year"], "Type": n["type"], "Group": n.get("group"),
             "Seasons": n.get("seasons"), "Tmdb": n["tmdb"], "Status": "watched" if marked else st}
        if marked:
            d["MarkedWatched"] = True
        if st != "missing":
            d["ItemId"] = gid("item", n["key"])
            d["Art"] = {"Backdrop": True, "Logo": self.logos and n["key"] in ("iron-man", "loki", "avengers")}
            if n["type"] == "tv":
                owned = 6 if n["key"] != "what-if" else 9
                w = owned if st == "watched" else (2 if st == "inProgress" else 0)
                if n["key"] in self.marked_tv:
                    eps = self.episodes(n)
                    owned, w = len(eps), sum(1 for e in eps if e["UserData"]["Played"])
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
               "Progress": {"Total": len(nodes), "Owned": sum(1 for n in nodes if n.get("ItemId")),
                            "Watched": sum(n["Status"] == "watched" for n in nodes)},
               "NextUpKey": nxt}
        if fin:
            out["Finale"] = {"Title": fin["title"], "Tmdb": fin.get("tmdb"), "Type": fin["type"],
                             "ReleaseDate": fin["releaseDate"], "Backdrop": fin.get("backdrop"),
                             "Streaming": bool(fin.get("streaming"))}
            out["FinaleIntroduces"] = [{"Name": c["name"], "Actor": c["actor"], "ActorSlug": actor_slug(c["actor"]),
                                        "Image": c.get("image")} for c in fin.get("introduces") or []]
        return out

    def packs(self):
        fin = self.pack.get("finale")
        theme = self.pack.get("theme") or {}
        return [{"Id": self.pack["id"], "Name": self.pack["name"],
                 "Routes": [{"Id": k, "Name": r["name"], "Description": r.get("description"), "Count": len(r["keys"])}
                            for k, r in self.pack["routes"].items()],
                 "Finale": {"Title": fin["title"], "Type": fin["type"], "ReleaseDate": fin["releaseDate"],
                            "Tmdb": fin.get("tmdb"), "Backdrop": fin.get("backdrop"),
                            "Streaming": bool(fin.get("streaming"))} if fin else None,
                 "ShortName": self.pack.get("shortName") or self.pack["name"],
                 "Theme": {"Accent": theme.get("accent", "#e62429"), "Emblem": theme.get("emblem", "mask")},
                 "Titles": len({(n["type"], n["tmdb"]) for n in self.nodes}),
                 "Category": "Superheroes"}]

    def node(self, key):
        return next((n for n in self.nodes if n["key"] == key), None)

    def by_item(self, item_id):
        for n in self.nodes:
            if gid("item", n["key"]).replace("-", "") == item_id.replace("-", "").lower():
                return n
        return None

    # -- played state (POST / DELETE /UserPlayedItems/{itemId}) ----------------------

    def episodes(self, n):
        """A series node's episodes (6 per season), with played state."""
        st = self.status.get(n["key"])
        marks = self.ep_played
        items = []
        for s in n.get("seasons") or [1]:
            for e in range(1, 7):
                eid = gid("ep", n["key"], s, e).replace("-", "")
                played = marks.get(eid, st == "watched" or (st == "inProgress" and e <= 2))
                items.append({"Id": eid, "Name": "Episode %d" % e, "ParentIndexNumber": s, "IndexNumber": e,
                              "UserData": {"Played": played}})
        return items

    def mark(self, item_id, played):
        """Mark a movie, a series (all its episodes) or one episode played or
        unplayed; a series' status follows its episodes. False if unknown."""
        nid = item_id.replace("-", "").lower()
        n = self.by_item(nid)
        if n and n["type"] != "tv":
            self.status[n["key"]] = "watched" if played else "owned"
            return True
        targets = [n] if n else [x for x in self.nodes if x["type"] == "tv" and
                                 any(e["Id"] == nid for e in self.episodes(x))]
        if not targets:
            return False
        for show in targets:
            for e in self.episodes(show):  # pin every episode first: defaults follow the status
                self.ep_played.setdefault(e["Id"], e["UserData"]["Played"])
            for e in self.episodes(show):
                if n or e["Id"] == nid:
                    self.ep_played[e["Id"]] = played
            w = sum(1 for e in self.episodes(show) if e["UserData"]["Played"])
            total = len(self.episodes(show))
            self.status[show["key"]] = "watched" if w == total else ("inProgress" if w else "owned")
            self.marked_tv.add(show["key"])
        return True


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


def demo_image(folder: str, kind: str, name: str, w: int = 0, ratio: float = 0.0):
    """Artwork from a --demo-art folder, cropped to `ratio` (height / width) and
    scaled to width `w`; None when the folder has no such file."""
    path = os.path.join(folder, kind, name if "." in name else name + ".jpg")
    if not folder or not os.path.isfile(path):
        return None
    im = Image.open(path).convert("RGB")
    if ratio:
        h = int(im.width * ratio)
        if h <= im.height:
            top = (im.height - h) // 3
            im = im.crop((0, top, im.width, top + h))
        else:
            cw = int(im.height / ratio)
            im = im.crop(((im.width - cw) // 2, 0, (im.width - cw) // 2 + cw, im.height))
    if w and w != im.width:
        im = im.resize((w, max(1, int(im.height * w / im.width))), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=88)
    return buf.getvalue()


def logo_png(text: str) -> bytes:
    r = T.render([text.upper()], 150, 800, 0.02, fill=(240, 200, 80, 255))
    buf = io.BytesIO()
    r.image.save(buf, "PNG")
    return buf.getvalue()


USER_NAME = "tester"


class Handler(BaseHTTPRequestHandler):
    lib: Library = None
    token = "devtoken"
    cache = {}
    # Sign-in state (class level: one fake server per process).
    password = "doomsday"
    qc_polls = 2
    no_plugin = False
    demo_art = ""         # --demo-art folder ("" = placeholders only)
    issued = set()        # tokens handed out by sign-in, until logged out
    qc = {}               # secret -> {"code", "polls", "device"}
    state_lock = threading.Lock()

    def log_message(self, fmt, *args):
        sys.stderr.write("fake-jellyfin: " + (fmt % args) + "\n")

    def auth_fields(self):
        h = self.headers.get("Authorization", "")
        if not h.startswith("MediaBrowser "):
            return {}
        return dict(re.findall(r'(\w+)="([^"]*)"', h))

    def authed(self):
        tok = self.auth_fields().get("Token")
        return bool(tok) and (tok == self.token or tok in self.issued)

    def has_client(self):
        """Anonymous sign-in calls must say who the client is, as on Jellyfin 12."""
        f = self.auth_fields()
        return all(f.get(k) for k in ("Client", "Device", "DeviceId", "Version"))

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if not n:
            return {}
        try:
            d = json.loads(self.rfile.read(n).decode("utf-8"))
        except ValueError:
            return {}
        return d if isinstance(d, dict) else {}

    def auth_result(self):
        tok = uuid.uuid4().hex
        with self.state_lock:
            self.issued.add(tok)
        return {"AccessToken": tok, "ServerId": SERVER_ID,
                "User": {"Id": USER_ID, "Name": USER_NAME, "ServerId": SERVER_ID, "HasPassword": True},
                "SessionInfo": {"DeviceId": self.auth_fields().get("DeviceId", ""),
                                "Client": self.auth_fields().get("Client", "")}}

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
                return self.image(("p", n["key"], w), lambda: demo_image(self.demo_art, "poster", n["key"], w, 1.5)
                                  or placeholder(n["title"], w, int(w * 1.5), n["key"], "poster"))
            if kind == "Backdrop":
                return self.image(("b", n["key"], w), lambda: demo_image(self.demo_art, "backdrop", n["key"], w, 9 / 16)
                                  or placeholder(n["title"], w, int(w * 9 / 16), n["key"] + "b", "backdrop"))
            if kind == "Logo":
                return self.image(("l", n["key"]), lambda: logo_png(n["title"]))
            return self.send(404)
        m = re.match(r"^/Doomsday/api/art/poster/(movie|tv)/(\d+)$", p)
        if m:
            n = next((x for x in lib.nodes if str(x["tmdb"]) == m.group(2)), None)
            if not n:
                return self.send(404)
            return self.image(("lp", n["key"]), lambda: demo_image(self.demo_art, "poster", n["key"], 300, 1.5)
                              or placeholder(n["title"], 300, 450, n["key"], "poster"))
        m = re.match(r"^/Doomsday/api/art/backdrop/(movie|tv)/(\d+)$", p)
        if m:
            n = next((x for x in lib.nodes if str(x["tmdb"]) == m.group(2)), None)
            if not n:
                return self.send(404)
            return self.image(("lb", n["key"]), lambda: demo_image(self.demo_art, "backdrop", n["key"], 1280, 9 / 16)
                              or placeholder(n["title"], 1280, 720, n["key"] + "b", "backdrop"))
        m = re.match(r"^/Doomsday/api/art/person/([a-z0-9-]+)$", p)
        if m:
            s = m.group(1)
            return self.image(("person", s), lambda: demo_image(self.demo_art, "person", s, 240, 1.0)
                              or placeholder(s.replace("-", " "), 240, 240, s, "backdrop"))
        m = re.match(r"^/Doomsday/api/art/tmdb/([\w.-]+)$", p)
        if m:
            f = m.group(1)
            return self.image(("tmdb", f), lambda: demo_image(self.demo_art, "tmdb", f)
                              or placeholder("Doomsday", 1600, 900, f, "backdrop"))
        if p == "/QuickConnect/Enabled":
            return self.send(200, b"true")
        if p == "/QuickConnect/Connect":
            secret = q.get("secret") or q.get("Secret") or ""
            with self.state_lock:
                st = self.qc.get(secret)
                if st:
                    st["polls"] += 1
                    st["authed"] = st["polls"] > self.qc_polls
            if not st:
                return self.send(404, {"error": "unknown secret"})
            return self.send(200, {"Secret": secret, "Code": st["code"], "Authenticated": st["authed"],
                                   "DeviceId": st["device"], "DeviceName": "Kodi", "AppName": "Doomsday for Kodi"})
        if p == "/Users/Public":
            return self.send(200, [{"Name": USER_NAME, "Id": USER_ID, "HasPassword": True,
                                    "HasConfiguredPassword": True}])
        if self.no_plugin and p.startswith("/Doomsday/"):
            return self.send(404)
        # Everything below needs auth.
        if not self.authed():
            return self.send(401, {"error": "unauthorized"})
        m = re.match(r"^/Items/([0-9a-fA-F-]+)$", p)
        if m:
            n = lib.by_item(m.group(1))
            if not n:
                return self.send(404)
            st = lib.status.get(n["key"])
            ticks = 25 * 60 * 10_000_000 if st == "inProgress" and n["type"] == "movie" else 0
            return self.send(200, {"Id": m.group(1).replace("-", "").lower(), "Name": n["title"],
                                   "Type": "Movie" if n["type"] == "movie" else "Series",
                                   "UserData": {"Played": st == "watched", "PlaybackPositionTicks": ticks}})
        if p == "/Doomsday/api/me":
            return self.send(200, {"UserId": USER_ID, "Name": "tester", "CanManageCollections": True,
                                   "CanRequest": lib.seerr})
        m = TITLE_RE.match(p)
        if m and m.group(3) == "request":
            if not lib.node(m.group(2)):
                return self.send(404)
            return self.send(200, {"State": lib.requests.get(m.group(2), "None") if lib.seerr else "Off"})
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
            items = lib.episodes(n)
            return self.send(200, {"Items": items, "TotalRecordCount": len(items)})
        return self.send(404)

    def played_state(self, played):
        """POST (played) / DELETE (unplayed) /UserPlayedItems/{itemId}?userId=, as Jellyfin 10.9+."""
        u = urlparse(self.path)
        m = re.match(r"^/UserPlayedItems/([0-9a-fA-F-]+)$", u.path)
        if not m:
            return False
        if not self.authed():
            self.send(401)
            return True
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if q.get("userId", USER_ID).replace("-", "").lower() != USER_ID:
            self.send(400, {"error": "unknown user"})
            return True
        with self.state_lock:
            ok = self.lib.mark(m.group(1), played)
        if not ok:
            self.send(404)
            return True
        self.send(200, {"Played": played, "PlaybackPositionTicks": 0, "PlayCount": 1 if played else 0,
                        "Key": m.group(1).replace("-", "").lower(), "ItemId": m.group(1)})
        return True

    def seen_state(self, seen):
        """PUT (seen) / DELETE (not) /Doomsday/api/me/packs/{pack}/titles/{key}/watched."""
        m = TITLE_RE.match(urlparse(self.path).path)
        if not m or m.group(3) != "watched":
            return False
        if not self.authed():
            self.send(401)
            return True
        if not self.lib.node(m.group(2)):
            self.send(404)
            return True
        with self.state_lock:
            (self.lib.seen.add if seen else self.lib.seen.discard)(m.group(2))
        self.send(204)
        return True

    def do_PUT(self):
        if self.no_plugin or not self.seen_state(True):
            return self.send(404)

    def do_DELETE(self):
        if self.played_state(False):
            return
        if not self.no_plugin and self.seen_state(False):
            return
        return self.send(404)

    def do_POST(self):
        u = urlparse(self.path)
        p = u.path
        if p == "/QuickConnect/Initiate":
            if not self.has_client():
                return self.send(401, {"error": "client fields required"})
            secret = uuid.uuid4().hex + uuid.uuid4().hex
            code = "%06d" % random.randint(0, 999999)
            with self.state_lock:
                self.qc[secret] = {"code": code, "polls": 0, "authed": False,
                                   "device": self.auth_fields().get("DeviceId", "")}
            return self.send(200, {"Secret": secret, "Code": code, "Authenticated": False})
        if p == "/Users/AuthenticateWithQuickConnect":
            if not self.has_client():
                return self.send(400, {"error": "client fields required"})
            secret = str(self.body().get("Secret") or "")
            with self.state_lock:
                st = self.qc.get(secret)
                ok = bool(st and st["authed"])
                if ok:
                    del self.qc[secret]
            return self.send(200, self.auth_result()) if ok else self.send(401, {"error": "not authorized"})
        if p == "/Users/AuthenticateByName":
            if not self.has_client():
                return self.send(400, {"error": "client fields required"})
            d = self.body()
            if str(d.get("Username") or "").lower() == USER_NAME and str(d.get("Pw") or "") == self.password:
                return self.send(200, self.auth_result())
            return self.send(401, {"error": "invalid user name or password"})
        if self.no_plugin and p.startswith("/Doomsday/"):
            return self.send(404)
        if not self.authed():
            return self.send(401)
        if self.played_state(True):
            return
        if p == "/Sessions/Logout":
            tok = self.auth_fields().get("Token")
            with self.state_lock:
                self.issued.discard(tok)
            return self.send(204)
        m = re.match(r"^/Doomsday/api/packs/([\w-]+)/routes/([\w-]+)/(playlist|collection)$", u.path)
        if m:
            r = self.lib.route(m.group(2))
            if not r:
                return self.send(404)
            owned = sum(1 for n in r["Nodes"] if n.get("ItemId"))
            return self.send(200, {"PlaylistId": gid(m.group(3)[:2], m.group(2)), "Name": "{} · {}".format(
                self.lib.pack["name"], r["Route"]["Name"]), "ItemCount": owned, "Outcome": "created"})
        m = TITLE_RE.match(p)
        if m and m.group(3) == "request":
            if not self.lib.node(m.group(2)):
                return self.send(404)
            if not self.lib.seerr:
                return self.send(200, {"State": "Off"})
            with self.state_lock:
                self.lib.requests[m.group(2)] = "Pending"
            return self.send(200, {"State": "Pending"})
        return self.send(404)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8096)
    ap.add_argument("--token", default="devtoken")
    ap.add_argument("--pack", default=os.path.join(ROOT, "packs", "mcu.json"))
    ap.add_argument("--watched", type=int, default=9)
    ap.add_argument("--password", default="doomsday", help="password for user 'tester'")
    ap.add_argument("--qc-polls", type=int, default=2, help="Quick Connect polls before it is approved")
    ap.add_argument("--no-plugin", action="store_true", help="answer 404 for /Doomsday/ (plugin missing)")
    ap.add_argument("--demo-art", default="", help="folder from kodi/dev/demo_art.py: real artwork for screenshots")
    ap.add_argument("--seerr", action="store_true", help="Seerr requests are set up (CanRequest)")
    args = ap.parse_args()
    with open(args.pack, encoding="utf-8") as f:
        Handler.lib = Library(json.load(f), watched=args.watched)
    Handler.lib.seerr = args.seerr
    Handler.token = args.token
    Handler.password = args.password
    Handler.qc_polls = args.qc_polls
    Handler.no_plugin = args.no_plugin
    Handler.demo_art = os.path.expanduser(args.demo_art)
    if Handler.demo_art:
        Handler.lib.logos = False   # the placeholder logos are title text; real art looks better without them
    srv = ThreadingHTTPServer(("0.0.0.0", args.port), Handler)
    print("fake Jellyfin on :%d" % args.port, flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
