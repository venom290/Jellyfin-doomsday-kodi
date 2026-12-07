#!/usr/bin/env python3
"""Fetch temporary artwork for example screenshots. The artwork itself is never
committed or shipped; only the screenshots made with it are (docs/kodi/screenshots).

    python3 kodi/dev/demo_art.py                 # into ~/.cache/doomsday-demo-art
    python3 kodi/tools/fake_server.py --demo-art ~/.cache/doomsday-demo-art

The stand-in server then serves this artwork instead of its placeholders, so
screenshots look like a real library. Sources, none of which needs an API key:

  film posters     the lead image of the film's English Wikipedia article
                   (non-free posters, shown there under fair use)
  series posters   TVmaze (the season's own poster for a one-season title such as
                   'Loki (Season 1)'), and its background image as the series backdrop
  film backdrops   the poster, cropped to 16:9 (neither source has stills)
  character faces  the actor's photo on TVmaze
  the finale       the two TMDB image files the pack names (image.tmdb.org needs no key)

Wikipedia rate-limits busy shared addresses hard, so it is only asked for film
posters, at most once per title and patiently; TVmaze does the rest. A rerun
keeps what is already there and only fetches what is missing.

index.json records where each image came from. Write the screenshots' credits
from it with:

    python3 kodi/dev/demo_art.py --credits docs/kodi/screenshots/CREDITS.md

The folder is outside the repository by default; kodi/.gitignore also ignores
kodi/dev/demo-art/ in case it is put there. Add-on zips are built from the
add-on folders only, so none of this can reach a build.
"""

import argparse
import hashlib
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
PACK = os.path.join(REPO, "packs", "mcu.json")
DEFAULT_OUT = os.path.join(os.path.expanduser("~"), ".cache", "doomsday-demo-art")
UA = "DoomsdayKodiDev/0.1 (example screenshots for a Kodi add-on; dev tool)"
WIKI_REST = "https://en.wikipedia.org/api/rest_v1/page/summary/"
TVMAZE = "https://api.tvmaze.com"
TMDB_IMG = "https://image.tmdb.org/t/p/{}/{}"
POSTER_PX = 500                 # a Wikimedia standard thumbnail step
PAUSE_S = 0.6                   # TVmaze allows 20 calls in 10 s
FILM_WORDS = ("film",)

API_CACHE = ""                  # set in main(): API answers are kept for reruns


class RateLimited(Exception):
    pass


def actor_slug(name: str) -> str:   # as kodi/tools/fake_server.py names person art
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (text or "").lower())


def get(url: str, params=None, raw=False, tries=4):
    """GET, pausing after each request. 404 (and 400, and 403 for images) is None.
    429 waits for Retry-After and tries again, then raises RateLimited."""
    if params:
        url += "?" + urllib.parse.urlencode(params)
    cached = ""
    if not raw and API_CACHE:
        cached = os.path.join(API_CACHE, hashlib.sha1(url.encode()).hexdigest() + ".json")
        if os.path.exists(cached):
            with open(cached, encoding="utf-8") as f:
                return json.load(f)
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as r:
                body = r.read()
            time.sleep(PAUSE_S)
            if raw:
                return body
            data = json.loads(body)
            if cached:
                with open(cached, "w", encoding="utf-8") as f:
                    json.dump(data, f)
            return data
        except urllib.error.HTTPError as e:
            if e.code in (400, 404) or (raw and e.code == 403):
                return None
            if e.code == 429:
                wait = max(int(e.headers.get("Retry-After") or 0), 15) * (i + 1)
                if i + 1 < tries:
                    print("  429 from {}, waiting {} s".format(urllib.parse.urlsplit(url).netloc, wait), flush=True)
                    time.sleep(wait)
                    continue
                raise RateLimited(url)
            raise
        except urllib.error.URLError as e:   # the proxy can take a moment to allow a new host
            if i + 1 < tries:
                print("  {}: retrying in 10 s".format(e.reason), flush=True)
                time.sleep(10)
                continue
            raise
    return None


def save_jpeg(data: bytes, path: str, crop=None, size=None) -> None:
    im = Image.open(io.BytesIO(data)).convert("RGB")
    if crop == "square":
        s = min(im.size)
        top = int((im.height - s) * 0.15)   # faces sit near the top of a portrait
        im = im.crop(((im.width - s) // 2, top, (im.width - s) // 2 + s, top + s))
    elif crop == "wide":
        h = int(im.width * 9 / 16)
        top = int((im.height - h) * 0.3)
        im = im.crop((0, top, im.width, top + h))
    if size:
        im = im.resize(size, Image.LANCZOS)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    im.save(path, "JPEG", quality=88)


# -- sources ------------------------------------------------------------------------------

def base_title(title: str) -> str:
    """'Loki (Season 1)' -> 'Loki'."""
    return re.sub(r"\s*\(Season \d+\)$", "", title)


def tvmaze_show(title: str):
    show = get(TVMAZE + "/singlesearch/shows", {"q": base_title(title)})
    return show if show and norm(show.get("name")) == norm(base_title(title)) else None


def tvmaze_poster(show, season=None) -> str:
    """The season's poster for 'Loki (Season 1)', else the show's (TVmaze's show image is its latest season)."""
    if season is not None:
        for s in get("{}/shows/{}/seasons".format(TVMAZE, show["id"])) or []:
            if s.get("number") == season and (s.get("image") or {}).get("original"):
                return s["image"]["original"]
    return (show.get("image") or {}).get("original") or ""


def tvmaze_background(show):
    imgs = get("{}/shows/{}/images".format(TVMAZE, show["id"])) or []
    bg = [i for i in imgs if i.get("type") == "background" and (i.get("resolutions") or {}).get("original")]
    bg.sort(key=lambda i: (not i.get("main"), -i["resolutions"]["original"].get("width", 0)))
    return bg[0]["resolutions"]["original"]["url"] if bg else ""


def tvmaze_person(name: str):
    hits = get(TVMAZE + "/search/people", {"q": name}) or []
    people = [h["person"] for h in hits if (h["person"].get("image") or {}).get("original")]
    exact = [p for p in people if norm(p.get("name")) == norm(name)]
    return exact[0] if exact else None


def wiki_film(node):
    """The Wikipedia summary of a film's article, by its usual titles; None if none fits."""
    t, y = node["title"], node.get("year")
    for title in ("{} ({} film)".format(t, y), "{} (film)".format(t), "{} ({} special)".format(t, y), t):
        d = get(WIKI_REST + urllib.parse.quote(title.replace(" ", "_"), safe=""), tries=3)
        if not d or d.get("type") == "disambiguation" or not (d.get("thumbnail") or {}).get("source"):
            continue
        desc = (d.get("description") or "").lower()
        if any(w in desc for w in FILM_WORDS + ("special",)) and (str(y) in desc or not re.search(r"\b(19|20)\d\d\b", desc)):
            return d
    return None


def sized(url: str, px: int) -> str:
    return re.sub(r"/\d+px-", "/{}px-".format(px), url)


# -- credits --------------------------------------------------------------------------------

def md(text: str) -> str:
    return (text or "").replace("|", "\\|").replace("\n", " ").strip()


def write_credits(index, path: str) -> None:
    """Markdown credits for the screenshots, from index.json."""
    lines = ["# Artwork in these screenshots", "",
             "These screenshots and animations were made in desktop Kodi with a stand-in Jellyfin server "
             "(`kodi/tools/fake_server.py --demo-art`) serving artwork fetched for the occasion by "
             "`kodi/dev/demo_art.py`. None of that artwork is part of the add-on: this repository has it "
             "only as it appears in these pictures, and no build contains it. On your TV, Doomsday shows the "
             "artwork from your own Jellyfin server.", "",
             "The posters, characters and other artwork belong to their owners (Marvel Studios and Disney). "
             "Film posters are the lead images of the films' English Wikipedia articles, where they are used "
             "under fair use. Series posters, series backdrops and actor photos are from "
             "[TVmaze](https://www.tvmaze.com/). The finale artwork is from [TMDB](https://www.themoviedb.org/); "
             "this project is not endorsed or certified by TMDB.", "",
             "## Posters", "", "| Title | Source |", "|---|---|"]
    for v in sorted(index.get("poster", {}).values(), key=lambda v: v["title"]):
        lines.append("| {} | [{}]({}) |".format(md(v["title"]), v["source"], v["url"]))
    lines += ["", "## Series backdrops", "", "| Series | Source |", "|---|---|"]
    for v in sorted(index.get("backdrop", {}).values(), key=lambda v: v["title"]):
        if v.get("source") == "TVmaze":
            lines.append("| {} | [TVmaze]({}) |".format(md(v["title"]), v["url"]))
    lines += ["", "Film backdrops are crops of the film posters.", "",
              "## Actor photos (character faces)", "", "| Actor | Source |", "|---|---|"]
    for v in sorted(index.get("person", {}).values(), key=lambda v: v["actor"]):
        lines.append("| {} | [TVmaze]({}) |".format(md(v["actor"]), v["url"]))
    lines += ["", "## Finale", ""]
    for name, v in sorted(index.get("tmdb", {}).items()):
        lines.append("- {}: [{}]({}), TMDB".format(md(v.get("title")), name, v["url"]))
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


# -- main -------------------------------------------------------------------------------------

def main() -> int:
    global API_CACHE
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", default=DEFAULT_OUT, help="where to put the artwork (default %(default)s)")
    ap.add_argument("--pack", default=PACK)
    ap.add_argument("--credits", metavar="FILE", help="only write Markdown credits from the fetched index.json")
    args = ap.parse_args()
    out = os.path.abspath(os.path.expanduser(args.out))
    index_path = os.path.join(out, "index.json")
    if args.credits:
        with open(index_path, encoding="utf-8") as f:
            write_credits(json.load(f), args.credits)
        print("wrote " + args.credits)
        return 0
    for addon in ("script.doomsday", "plugin.video.doomsday"):
        if out.startswith(os.path.join(REPO, "kodi", addon)):
            sys.exit("refusing to write artwork inside an add-on folder: {}".format(out))
    API_CACHE = os.path.join(out, ".api")
    os.makedirs(API_CACHE, exist_ok=True)
    with open(args.pack, encoding="utf-8") as f:
        pack = json.load(f)
    try:
        with open(index_path, encoding="utf-8") as f:
            prev = json.load(f)
    except (OSError, ValueError):
        prev = {}
    index = {k: dict(prev.get(k) or {}) for k in ("poster", "backdrop", "person", "tmdb")}
    path = lambda kind, name: os.path.join(out, kind, name)   # noqa: E731
    wiki_ok = True

    for n in pack["nodes"]:
        key, title = n["key"], n["title"]
        poster = path("poster", key + ".jpg")
        if os.path.exists(poster) and key not in index["poster"]:   # fetched before index.json kept it
            index["poster"][key] = {"title": title, "source": "Wikipedia",
                                    "url": "https://en.wikipedia.org/wiki/Special:Search?" + urllib.parse.urlencode(
                                        {"search": "{} {}".format(base_title(title), n.get("year", ""))})}
        show = tvmaze_show(title) if n["type"] == "tv" else None
        seasons = n.get("seasons") or []
        season = seasons[0] if len(seasons) == 1 else None
        show_poster = tvmaze_poster(show, season) if show else ""
        if show_poster and os.path.exists(poster):
            with Image.open(poster) as im:
                wide = im.width > im.height
            had = index["poster"].get(key) or {}
            if wide or (had.get("source") == "TVmaze" and had.get("image") != show_poster):
                # Wikipedia's lead image for many series is a wide title card, and an earlier run
                # may have used the show's poster for a season that has its own
                os.remove(poster)
        if not os.path.exists(poster):
            if show_poster:
                save_jpeg(get(show_poster, raw=True), poster)
                index["poster"][key] = {"title": title, "source": "TVmaze", "url": show["url"], "image": show_poster}
            elif n["type"] == "movie" and wiki_ok:
                try:
                    d = wiki_film(n)
                except RateLimited:
                    print("  Wikipedia keeps refusing: no more film posters this run", flush=True)
                    wiki_ok, d = False, None
                if d:
                    src = d["thumbnail"]["source"]
                    save_jpeg(get(sized(src, POSTER_PX), raw=True) or get(src, raw=True), poster)
                    index["poster"][key] = {"title": title, "source": "Wikipedia",
                                            "url": (d.get("content_urls") or {}).get("desktop", {}).get("page", "")}
            print("poster: {} <- {}".format(title, (index["poster"].get(key) or {}).get("source", "none")), flush=True)
        backdrop = path("backdrop", key + ".jpg")
        if os.path.exists(backdrop):
            continue
        url = tvmaze_background(show) if show else ""
        if url:
            save_jpeg(get(url, raw=True), backdrop, size=(1280, 720))
            index["backdrop"][key] = {"title": title, "source": "TVmaze", "url": show["url"]}
        elif os.path.exists(poster):
            with open(poster, "rb") as f:
                save_jpeg(f.read(), backdrop, crop="wide", size=(1280, 720))
            index["backdrop"][key] = {"title": title, "source": "poster, cropped"}

    actors = sorted({c["actor"] for n in pack["nodes"] + [pack.get("finale") or {}] for c in n.get("introduces") or []})
    for a in actors:
        face = path("person", actor_slug(a) + ".jpg")
        if os.path.exists(face):
            continue
        p = tvmaze_person(a)
        if not p:
            print("no photo: " + a, flush=True)
            continue
        save_jpeg(get(p["image"]["original"], raw=True), face, crop="square", size=(300, 300))
        index["person"][actor_slug(a)] = {"actor": a, "source": "TVmaze", "url": p["url"]}

    fin = pack.get("finale") or {}
    for name, size in [(fin.get("backdrop"), "w1280")] + [(c.get("image"), "w300") for c in fin.get("introduces") or []]:
        if name and not os.path.exists(path("tmdb", name)):
            data = get(TMDB_IMG.format(size, name), raw=True)
            if data:
                os.makedirs(path("tmdb", ""), exist_ok=True)
                with open(path("tmdb", name), "wb") as fh:
                    fh.write(data)
                index["tmdb"][name] = {"title": fin.get("title"), "source": "TMDB", "url": TMDB_IMG.format(size, name)}

    with open(index_path, "w", encoding="utf-8") as fh:
        json.dump(index, fh, indent=1, ensure_ascii=False)
    print("{} posters, {} backdrops, {} faces, {} TMDB files in {}".format(
        *(len(os.listdir(path(k, ""))) if os.path.isdir(path(k, "")) else 0
          for k in ("poster", "backdrop", "person", "tmdb")), out), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
