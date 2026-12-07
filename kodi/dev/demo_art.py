#!/usr/bin/env python3
"""Fetch temporary artwork for example screenshots. Never committed, never shipped.

    python3 kodi/dev/demo_art.py                 # into ~/.cache/doomsday-demo-art
    python3 kodi/tools/fake_server.py --demo-art ~/.cache/doomsday-demo-art

The stand-in server then serves this artwork instead of its placeholders, so
screenshots look like a real library. Sources, none of which needs an API key:

  posters          the lead image of the title's English Wikipedia article
                   (non-free posters, shown there under fair use)
  character faces  the actor's photo on Wikipedia (mostly freely licensed, Wikimedia Commons)
  series backdrops TVmaze's background image for the show
  film backdrops   the poster, cropped to 16:9 (Wikipedia has no stills)
  the finale       the two TMDB image files the pack names (image.tmdb.org needs no key)

index.json records each image's source page, author and licence. Write the
screenshots' credits from it with:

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
WIKI_API = "https://en.wikipedia.org/w/api.php"
TVMAZE = "https://api.tvmaze.com"
TMDB_IMG = "https://image.tmdb.org/t/p/{}/{}"
POSTER_PX, FACE_PX = 500, 330   # Wikimedia's standard thumbnail steps
PAUSE_S = 0.6                   # between requests: Wikimedia and TVmaze both rate-limit

FILM_WORDS = ("film",)
TV_WORDS = ("series", "miniseries", "television", "tv ", "special", "show")
PERSON_WORDS = ("actor", "actress", "performer", "comedian", "singer", "rapper", "musician", "model", "wrestler")


def actor_slug(name: str) -> str:   # as kodi/tools/fake_server.py names person art
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


API_CACHE = None   # set in main(): API answers are kept, so a rerun asks again only for what's missing


def get(url: str, params=None, raw=False, tries=7):
    """GET with a pause after each request and patient retries: Wikimedia rate-limits
    shared addresses ("You are making too many requests"), answered with 429 or a text body."""
    if params:
        url += "?" + urllib.parse.urlencode(params)
    cached = None
    if not raw and API_CACHE:
        cached = os.path.join(API_CACHE, hashlib.sha1(url.encode()).hexdigest() + ".json")
        if os.path.exists(cached):
            with open(cached, encoding="utf-8") as f:
                return json.load(f)
    for i in range(tries):
        wait = 20 * (i + 1)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as r:
                body = r.read()
            time.sleep(PAUSE_S)
            if raw:
                return body
            if body.lstrip().startswith(b"You are making too many requests"):
                print("  rate-limited, waiting {} s".format(wait), flush=True)
                time.sleep(wait)
                continue
            data = json.loads(body)
            if cached:
                with open(cached, "w", encoding="utf-8") as f:
                    json.dump(data, f)
            return data
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if e.code in (429, 503) and i + 1 < tries:
                print("  {} from {}, waiting {} s".format(e.code, urllib.parse.urlsplit(url).netloc, wait), flush=True)
                time.sleep(wait)
                continue
            raise
        except urllib.error.URLError as e:   # the proxy can take a moment to allow a new host
            if i + 1 < tries:
                print("  {}: retrying in 10 s".format(e.reason), flush=True)
                time.sleep(10)
                continue
            raise
    return None


def wiki_pages(titles):
    """{asked title: page} for up to 50 titles: lead image name, thumbnail, short description."""
    out = {}
    for i in range(0, len(titles), 50):
        chunk = titles[i:i + 50]
        d = get(WIKI_API, {"action": "query", "format": "json", "redirects": 1, "titles": "|".join(chunk),
                           "prop": "pageimages|description", "piprop": "thumbnail|name",
                           "pithumbsize": POSTER_PX, "pilicense": "any", "pilimit": 50})
        q = (d or {}).get("query") or {}
        alias = {}
        for kind in ("normalized", "redirects"):
            for x in q.get(kind) or []:
                alias[x["from"]] = x["to"]
        pages = {p.get("title"): p for p in (q.get("pages") or {}).values() if "missing" not in p}
        for t in chunk:
            name = t
            while name in alias:
                name = alias[name]
            if name in pages:
                out[t] = pages[name]
    return out


def file_info(files):
    """{file name: {author, licence, page}} from Wikipedia (local and Commons files)."""
    out = {}
    names = sorted(set(files))
    for i in range(0, len(names), 50):
        chunk = ["File:" + n for n in names[i:i + 50]]
        d = get(WIKI_API, {"action": "query", "format": "json", "titles": "|".join(chunk), "prop": "imageinfo",
                           "iiprop": "extmetadata|url", "iiextmetadatafilter": "Artist|LicenseShortName"})
        for p in ((d or {}).get("query") or {}).get("pages", {}).values():
            ii = (p.get("imageinfo") or [{}])[0]
            meta = ii.get("extmetadata") or {}
            artist = re.sub(r"<[^>]+>", "", (meta.get("Artist") or {}).get("value", "")).strip()
            out[p["title"][5:].replace(" ", "_")] = {
                "author": artist, "licence": (meta.get("LicenseShortName") or {}).get("value", ""),
                "page": ii.get("descriptionurl", "")}
    return out


def described_as(page, words, year=None) -> bool:
    desc = (page.get("description") or "").lower()
    if "disambiguation" in desc or "same term" in desc:
        return False
    return any(w in desc for w in words) and (year is None or str(year) in desc or not re.search(r"\b(19|20)\d\d\b", desc))


def title_candidates(node):
    t, y = node["title"], node.get("year")
    if node["type"] == "movie":
        return ["{} ({} film)".format(t, y), "{} (film)".format(t), t]
    return ["{} (TV series)".format(t), "{} (miniseries)".format(t), "{} ({} TV series)".format(t, y),
            "{} (TV special)".format(t), "{} (film)".format(t), t]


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


def md(text: str) -> str:
    return (text or "").replace("|", "\\|").replace("\n", " ").strip()


def write_credits(index, path: str) -> None:
    """Markdown credits for the screenshots, from index.json."""
    lines = ["# Artwork in these screenshots", "",
             "The screenshots and animations here were made with a stand-in Jellyfin server "
             "(`kodi/tools/fake_server.py --demo-art`) serving artwork fetched for the occasion by "
             "`kodi/dev/demo_art.py`. None of this artwork is part of the add-on: it is not in this "
             "repository except as it appears in these pictures, and no build contains it. On your "
             "SHIELD, Doomsday shows the artwork from your own Jellyfin server.", "",
             "Posters, logos and characters are the property of their owners (Marvel Studios and Disney). "
             "Film posters are the lead images of the English Wikipedia articles, where they are used "
             "under fair use. Actor photos are from Wikipedia and Wikimedia Commons, under the licences "
             "below. Series backdrops are from [TVmaze](https://www.tvmaze.com/). The finale artwork is from "
             "[TMDB](https://www.themoviedb.org/); this project is not endorsed or certified by TMDB.", "",
             "## Posters", "", "| Title | Source | Licence |", "|---|---|---|"]
    for v in sorted(index.get("poster", {}).values(), key=lambda v: v["title"]):
        lines.append("| {} | [{}]({}) | {} |".format(md(v["title"]), md(v.get("file") or v["article"]),
                                                    v.get("page") or v["article_url"], md(v.get("licence")) or "non-free"))
    lines += ["", "## Actor photos (character faces)", "", "| Actor | Photo | Author | Licence |", "|---|---|---|---|"]
    for v in sorted(index.get("person", {}).values(), key=lambda v: v["actor"]):
        lines.append("| {} | [{}]({}) | {} | {} |".format(md(v["actor"]), md(v.get("file") or v["article"]),
                                                         v.get("page") or v["article_url"], md(v.get("author")),
                                                         md(v.get("licence"))))
    lines += ["", "## Series backdrops", "", "| Series | Source |", "|---|---|"]
    for v in sorted(index.get("backdrop", {}).values(), key=lambda v: v["title"]):
        if v.get("source") == "TVmaze":
            lines.append("| {} | [TVmaze]({}) |".format(md(v["title"]), v.get("show_url") or v.get("image")))
    lines += ["", "Film backdrops are crops of the posters above.", "", "## Finale", ""]
    for name, v in sorted(index.get("tmdb", {}).items()):
        lines.append("- {}: [{}]({}), TMDB".format(md(v.get("title")), name, v["image"]))
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", default=DEFAULT_OUT, help="where to put the artwork (default %(default)s)")
    ap.add_argument("--pack", default=PACK)
    ap.add_argument("--credits", metavar="FILE", help="only write Markdown credits from the fetched index.json")
    args = ap.parse_args()
    out = os.path.abspath(args.out)
    if args.credits:
        with open(os.path.join(out, "index.json"), encoding="utf-8") as f:
            write_credits(json.load(f), args.credits)
        print("wrote " + args.credits)
        return 0
    if out.startswith(os.path.join(REPO, "kodi", "script.doomsday")) or \
            out.startswith(os.path.join(REPO, "kodi", "plugin.video.doomsday")):
        sys.exit("refusing to write artwork inside an add-on folder: {}".format(out))
    global API_CACHE
    API_CACHE = os.path.join(out, ".api")
    os.makedirs(API_CACHE, exist_ok=True)
    with open(args.pack, encoding="utf-8") as f:
        pack = json.load(f)
    nodes = pack["nodes"]
    index = {"poster": {}, "backdrop": {}, "person": {}, "tmdb": {}}
    files = {}   # wiki file name -> [(kind, key)]

    # Posters: the first candidate article that is described as a film / series.
    cands = {n["key"]: title_candidates(n) for n in nodes}
    pages = wiki_pages(sorted({t for c in cands.values() for t in c}))
    for n in nodes:
        words = FILM_WORDS if n["type"] == "movie" else TV_WORDS + FILM_WORDS
        page = next((pages[t] for t in cands[n["key"]] if t in pages and pages[t].get("thumbnail")
                     and described_as(pages[t], words, n.get("year") if n["type"] == "movie" else None)), None)
        if page is None:
            print("no poster: {} ({})".format(n["title"], n.get("year")))
            continue
        path = os.path.join(out, "poster", n["key"] + ".jpg")
        if not os.path.exists(path):
            save_jpeg(get(page["thumbnail"]["source"], raw=True), path)
        index["poster"][n["key"]] = {"title": n["title"], "article": page["title"],
                                     "article_url": "https://en.wikipedia.org/wiki/" + urllib.parse.quote(page["title"].replace(" ", "_")),
                                     "file": page.get("pageimage", "")}
        files.setdefault(page.get("pageimage", ""), []).append(("poster", n["key"]))
        print("poster: {} <- {}".format(n["title"], page["title"]))

    # Backdrops: TVmaze for series, the poster cropped for films.
    for n in nodes:
        dst = os.path.join(out, "backdrop", n["key"] + ".jpg")
        if n["type"] == "tv":
            show = get(TVMAZE + "/singlesearch/shows", {"q": n["title"]})
            imgs = get("{}/shows/{}/images".format(TVMAZE, show["id"])) if show else None
            bg = [i for i in imgs or [] if i.get("type") == "background"]
            bg.sort(key=lambda i: (not i.get("main"), -((i.get("resolutions") or {}).get("original") or {}).get("width", 0)))
            if bg:
                url = bg[0]["resolutions"]["original"]["url"]
                save_jpeg(get(url, raw=True), dst, size=(1280, 720))
                index["backdrop"][n["key"]] = {"title": n["title"], "source": "TVmaze", "show_url": show.get("url"),
                                               "image": url}
                print("backdrop: {} <- TVmaze {}".format(n["title"], show.get("name")))
                continue
        poster = os.path.join(out, "poster", n["key"] + ".jpg")
        if os.path.exists(poster):
            with open(poster, "rb") as f:
                save_jpeg(f.read(), dst, crop="wide", size=(1280, 720))
            index["backdrop"][n["key"]] = {"title": n["title"], "source": "poster, cropped"}

    # Character faces: the actor's Wikipedia photo.
    actors = sorted({c["actor"] for n in nodes + [pack.get("finale") or {}] for c in n.get("introduces") or []})
    people = wiki_pages(actors)
    for a in actors:
        page = people.get(a)
        if not page or not page.get("thumbnail") or not described_as(page, PERSON_WORDS):
            print("no photo: {}".format(a))
            continue
        url = page["thumbnail"]["source"].replace("/{}px-".format(POSTER_PX), "/{}px-".format(FACE_PX))
        face = os.path.join(out, "person", actor_slug(a) + ".jpg")
        if not os.path.exists(face):
            save_jpeg(get(url, raw=True) or get(page["thumbnail"]["source"], raw=True), face, crop="square", size=(300, 300))
        index["person"][actor_slug(a)] = {"actor": a, "article": page["title"], "file": page.get("pageimage", ""),
                                          "article_url": "https://en.wikipedia.org/wiki/" + urllib.parse.quote(page["title"].replace(" ", "_"))}
        files.setdefault(page.get("pageimage", ""), []).append(("person", actor_slug(a)))

    # The finale: the TMDB files the pack names.
    fin = pack.get("finale") or {}
    for name, size in [(fin.get("backdrop"), "w1280")] + [(c.get("image"), "w300") for c in fin.get("introduces") or []]:
        if name:
            data = get(TMDB_IMG.format(size, name), raw=True)
            if data:
                os.makedirs(os.path.join(out, "tmdb"), exist_ok=True)
                with open(os.path.join(out, "tmdb", name), "wb") as fh:
                    fh.write(data)
                index["tmdb"][name] = {"title": fin.get("title"), "source": "TMDB", "image": TMDB_IMG.format(size, name)}

    # Who made each Wikipedia image, and under which licence.
    info = file_info([f for f in files if f])
    for f, uses in files.items():
        for kind, key in uses:
            index[kind][key].update(info.get(f, {}))
    with open(os.path.join(out, "index.json"), "w", encoding="utf-8") as fh:
        json.dump(index, fh, indent=1, ensure_ascii=False)
    print("{} posters, {} backdrops, {} faces, {} TMDB files in {}".format(
        len(index["poster"]), len(index["backdrop"]), len(index["person"]), len(index["tmdb"]), out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
