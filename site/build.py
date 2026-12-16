#!/usr/bin/env python3
"""Builds the Doomsday website: a home page and one watch-order page per franchise pack.

usage: site/build.py OUT_DIR

Everything comes from packs/*.json, so a new pack gets its own page on the next deploy.
site/build.sh runs this, then renders each franchise's social image from the og/*.html it writes.
"""
import datetime
import html
import json
import pathlib
import shutil
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SITE = "https://tjklint.com/jellyfin-doomsday"
REPO = "https://github.com/tjklint/jellyfin-doomsday"
MANIFEST = "https://raw.githubusercontent.com/tjklint/jellyfin-doomsday/gh-pages/manifest.json"
TAGLINE = "Franchise watch orders for Jellyfin"
MEDIA = ["chapter.jpg", "collection.jpg", "inapp.jpg", "social-preview.png"]

esc = html.escape


def load_packs():
    packs = []
    for path in sorted((ROOT / "packs").glob("*.json")):
        if path.name == "schema.json":
            continue
        pack = json.loads(path.read_text())
        pack["_updated"] = last_changed(path)
        packs.append(pack)
    # Most popular first, as in the app's picker.
    packs.sort(key=lambda p: (-p.get("popularity", 0), p["name"]))
    return packs


def last_changed(path):
    try:
        out = subprocess.run(["git", "log", "-1", "--format=%cs", "--", str(path)], cwd=ROOT,
                             capture_output=True, text=True, check=True).stdout.strip()
        if out:
            return out
    except (OSError, subprocess.CalledProcessError):
        pass
    return datetime.date.today().isoformat()


def emblem(pack):
    return pack.get("theme", {}).get("emblem") or "mask"


def accent(pack):
    return pack.get("theme", {}).get("accent") or "#e62429"


def counts(pack):
    films = sum(1 for n in pack["nodes"] if n["type"] == "movie")
    shows = len({n["tmdb"] for n in pack["nodes"] if n["type"] == "tv"})
    return films, shows


def long_date(iso):
    """2026-12-18 -> December 18, 2026."""
    d = datetime.date.fromisoformat(iso)
    return f"{d:%B} {d.day}, {d.year}"


def newest(pack):
    """The last title in release order: what the pack is up to date with."""
    last = pack["routes"]["release"]["keys"][-1]
    return next(n for n in pack["nodes"] if n["key"] == last)


def plural(n, word):
    return f"{n} {word}" + ("" if n == 1 else "s")


def count_phrase(pack):
    films, shows = counts(pack)
    parts = [plural(films, "film")] if films else []
    if shows:
        parts.append(f"{shows} series")
    return " and ".join(parts)


def route_names(pack):
    return [r["name"] for r in pack["routes"].values()]


def joined(words):
    words = list(words)
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def node_label(node):
    return f'{node["title"]} ({node["year"]})'


def imdb_url(node):
    return f'https://www.imdb.com/title/{node["imdb"]}/' if node.get("imdb") else None


def tmdb_url(node):
    return f'https://www.themoviedb.org/{"movie" if node["type"] == "movie" else "tv"}/{node["tmdb"]}'


def answer(pack, nodes):
    """The first paragraph: a direct answer to 'what order do I watch X in?'."""
    routes = pack["routes"]
    release = [nodes[k] for k in routes["release"]["keys"]]
    s = (f'{pack["name"]} has {count_phrase(pack)}. In release order, start with '
         f'<em>{esc(node_label(release[0]))}</em> and finish with <em>{esc(node_label(release[-1]))}</em>.')
    chrono = routes.get("chronological")
    if chrono and chrono["keys"][0] != routes["release"]["keys"][0]:
        s += f' In story order, start with <em>{esc(node_label(nodes[chrono["keys"][0]]))}</em>.'
    extra = [r for k, r in routes.items() if k not in ("release", "chronological")]
    for r in extra:
        the = "" if r["name"].lower().startswith("the ") else "The "
        s += f' Short on time? {the}<strong>{esc(r["name"])}</strong> is {plural(len(r["keys"]), "title")}.'
    return s


def page(title, description, path, body, og_image, jsonld, accent_color="#e62429"):
    url = f"{SITE}/{path}"
    depth = path.count("/")
    up = "../" * depth
    ld = "".join(f'<script type="application/ld+json">{json.dumps(x, ensure_ascii=False).replace("<", "\\u003c")}</script>'
                 for x in jsonld)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
<link rel="canonical" href="{url}">
<link rel="icon" href="{up}icon.svg" type="image/svg+xml">
<meta name="theme-color" content="#07090a">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Doomsday">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(description)}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{SITE}/{og_image}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image">
<link rel="preload" href="{up}font.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="{up}style.css">
{ld}
</head>
<body style="--accent:{accent_color}">
<header class="top"><a class="brand" href="{up}"><span class="emblem" style="-webkit-mask-image:url({up}emblems/mask.svg);mask-image:url({up}emblems/mask.svg)"></span>Doomsday</a>
<nav><a href="{up}#franchises">Franchises</a><a href="{up}#install">Install</a><a href="{REPO}">GitHub</a></nav></header>
{body}
<footer><p>Doomsday is a free, open-source <a href="https://jellyfin.org">Jellyfin</a> plugin. Not affiliated with any studio.
Emblems from <a href="https://game-icons.net">game-icons.net</a> (CC BY 3.0). <a href="{REPO}">Source on GitHub</a>.</p></footer>
<script>document.addEventListener('click',e=>{{const b=e.target.closest('[data-copy]');if(!b)return;navigator.clipboard.writeText(b.dataset.copy).then(()=>{{b.textContent='Copied';setTimeout(()=>b.textContent='Copy',1500)}})}})</script>
</body>
</html>
"""


def install_block(pack=None):
    what = f'{esc(pack["name"])} as a road map' if pack else "your franchises as road maps"
    return f"""<section class="install" id="install">
<h2>Watch {what} in Jellyfin</h2>
<p>Doomsday is a free, open-source plugin for Jellyfin 10.x (10.10 and 10.11) and Jellyfin 12.x (12.4 and up).</p>
<ol class="steps">
<li><b>Add the repository</b><span>In <em>Dashboard → Plugins → Repositories</em>, add:</span>
<span class="copy"><code>{MANIFEST}</code><button type="button" data-copy="{MANIFEST}">Copy</button></span></li>
<li><b>Install Doomsday</b><span>Find it in the catalog, install it and restart Jellyfin.</span></li>
<li><b>Open the map</b><span>Go to <code>/Doomsday/</code> on your server, or add a header button.</span></li>
</ol>
<p><a class="button" href="{REPO}">Get Doomsday on GitHub</a></p>
</section>"""


def franchise_page(pack):
    pid = pack["id"]
    nodes = {n["key"]: n for n in pack["nodes"]}
    names = route_names(pack)
    films, shows = counts(pack)
    year = pack["_updated"][:4]  # the year this guide was last updated
    title = f'{pack["name"]} watch order ({year}): {joined(n.lower() if n in ("Release order", "Chronological") else n for n in names)}'
    if len(title) > 70:
        title = f'{pack["name"]} watch order ({year}): every film and series'
    description = (f'Every {pack["name"]} film and series in order: {joined(n.lower() for n in names)}. '
                   f'{count_phrase(pack).capitalize()}, with where each character first appears.')

    sections, lists = [], []
    for rid, route in pack["routes"].items():
        items = []
        for i, key in enumerate(route["keys"], 1):
            n = nodes[key]
            kind = "Film" if n["type"] == "movie" else "Series"
            items.append(f'<li><span class="t">{esc(n["title"])}</span> <span class="m">{n["year"]} · {kind}</span></li>')
        tag = route.get("tagline") or {"release": "As it came out", "chronological": "In story order"}.get(rid, "")
        sections.append(f"""<section class="route" id="{esc(rid)}">
<h2>{esc(route["name"])}{f' <small>{esc(tag)}</small>' if tag else ''}</h2>
<p>{esc(route.get("description", ""))}</p>
<ol>{"".join(items)}</ol>
</section>""")
        lists.append({
            "@context": "https://schema.org", "@type": "ItemList",
            "name": f'{pack["name"]}: {route["name"]}', "description": route.get("description", ""),
            "url": f"{SITE}/{pid}/#{rid}", "numberOfItems": len(route["keys"]),
            "itemListOrder": "https://schema.org/ItemListOrderAscending",
            "itemListElement": [{
                "@type": "ListItem", "position": i,
                "item": {k: v for k, v in {
                    "@type": "Movie" if nodes[k]["type"] == "movie" else "TVSeries",
                    "name": nodes[k]["title"], "datePublished": str(nodes[k]["year"]),
                    "sameAs": [u for u in (imdb_url(nodes[k]), tmdb_url(nodes[k])) if u],
                }.items()},
            } for i, k in enumerate(route["keys"], 1)],
        })

    debuts = []
    for key in pack["routes"]["release"]["keys"]:
        n = nodes[key]
        if n.get("introduces"):
            people = ", ".join(f'{esc(c["name"])}' + (f' <span class="m">({esc(c["actor"])})</span>' if c.get("actor") else "")
                               for c in n["introduces"])
            debuts.append(f'<dt>{esc(node_label(n))}</dt><dd>{people}</dd>')

    finale, upcoming = "", None
    if pack.get("finale"):
        f = pack["finale"]
        when = f.get("releaseDate")
        where = "streaming from" if f.get("streaming") else "in theaters"
        if not when:
            finale = f'<p class="next">Coming next: <strong>{esc(f["title"])}</strong>.</p>'
        elif datetime.date.fromisoformat(when) > datetime.date.today():
            finale = (f'<p class="next">Coming next: <strong>{esc(f["title"])}</strong>, {where} '
                      f'<time datetime="{esc(when)}">{long_date(when)}</time>.</p>')
            upcoming = (f'What is the next {pack["name"]} release?',
                        f'{f["title"]}, {where} {long_date(when)}. Doomsday already has it at the end of the road.')
        else:
            finale = (f'<p class="next">Out now: <strong>{esc(f["title"])}</strong>, released '
                      f'<time datetime="{esc(when)}">{long_date(when)}</time>.</p>')

    chrono = pack["routes"].get("chronological")
    faq = [
        (f'What order should I watch {pack["name"]} in?',
         f'For a first watch, release order: start with {node_label(nodes[pack["routes"]["release"]["keys"][0]])}. '
         + (f'For a rewatch, try story order, which starts with {node_label(nodes[chrono["keys"][0]])}.' if chrono else "")),
        (f'How many {pack["name"]} films and series are there?',
         f'{count_phrase(pack).capitalize()}, {plural(len(pack["nodes"]), "title")} on the road in all.'),
        (f'How do I watch {pack["name"]} in order in Jellyfin?',
         'Install the free Doomsday plugin from its plugin repository. It shows each watch order as a road map '
         'and turns any route into a Jellyfin playlist.'),
    ]
    if upcoming:
        faq.insert(1, upcoming)
    faq_html = "".join(f"<dt>{esc(q)}</dt><dd>{esc(a)}</dd>" for q, a in faq)

    body = f"""<main class="franchise">
<div class="hero">
<span class="emblem" style="-webkit-mask-image:url(../emblems/{esc(emblem(pack))}.svg);mask-image:url(../emblems/{esc(emblem(pack))}.svg)"></span>
<div><p class="kicker"><a href="../#franchises">Watch orders</a></p>
<h1>{esc(pack["name"])} watch order</h1></div>
</div>
<p class="fresh">Up to date with <em>{esc(node_label(newest(pack)))}</em>. Updated <time datetime="{pack["_updated"]}">{long_date(pack["_updated"])}</time>.</p>
<p class="lede">{answer(pack, nodes)}</p>
{finale}
<nav class="routes">{"".join(f'<a href="#{esc(rid)}">{esc(r["name"])}</a>' for rid, r in pack["routes"].items())}<a href="#debuts">Character debuts</a></nav>
{"".join(sections)}
<section id="debuts"><details><summary><h2>Where characters first appear</h2></summary><dl class="debuts">{"".join(debuts)}</dl></details></section>
<section class="faq"><h2>Questions</h2><dl>{faq_html}</dl></section>
{install_block(pack)}
<p class="updated">Updated {pack["_updated"]}. Spotted a mistake? <a href="{REPO}/blob/main/packs/{pid}.json">Edit the {esc(pack["name"])} pack</a>.</p>
</main>"""

    jsonld = lists + [
        {"@context": "https://schema.org", "@type": "WebPage", "name": title, "url": f"{SITE}/{pid}/",
         "dateModified": pack["_updated"], "about": {"@type": "CreativeWorkSeries", "name": pack["name"]}},
        {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Doomsday", "item": f"{SITE}/"},
            {"@type": "ListItem", "position": 2, "name": f'{pack["name"]} watch order', "item": f"{SITE}/{pid}/"}]},
        {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq]},
    ]
    return page(title, description, f"{pid}/", body, f"og/{pid}.png", jsonld, accent(pack))


SHELVES = [("superheroes", "Superheroes"), ("sci-fi", "Sci-fi & space"), ("fantasy", "Fantasy & adventure"),
           ("horror", "Horror"), ("other", "More franchises")]
# Where the hero's road stops sit on its curve (viewBox 0 0 1280 200), as in docs/brand/social-preview.html.
ROAD = "M-20 120 C 200 50 300 160 520 100 S 840 30 960 100 S 1150 160 1320 90"
STOPS = [(150, 93), (390, 116), (630, 86), (870, 66), (1110, 119)]


def emblem_span(pack, prefix=""):
    url = f"{prefix}emblems/{esc(emblem(pack))}.svg"
    return f'<span class="emblem" style="-webkit-mask-image:url({url});mask-image:url({url})"></span>'


def totals(packs):
    """Distinct films and series, and character debuts, across every pack."""
    titles = sum(len({(n["type"], n["tmdb"]) for n in p["nodes"]}) for p in packs)
    debuts = sum(len(n.get("introduces", [])) for p in packs for n in p["nodes"])
    return titles, debuts


def home_page(packs):
    shelves = []
    for cid, label in SHELVES:
        shelf = [p for p in packs if (p.get("category") or "other") == cid]
        if not shelf:
            continue
        tiles = "".join(f"""<li style="--accent:{accent(p)}"><a href="{p["id"]}/">{emblem_span(p)}
<span class="n">{esc(p["name"])}</span><span class="m">{esc(count_phrase(p))}</span>
<span class="r">{esc(joined(route_names(p)))}</span></a></li>""" for p in shelf)
        shelves.append(f'<h3>{esc(label)}</h3><ul class="tiles">{tiles}</ul>')

    stops = "".join(f"""<a class="stop" href="{p["id"]}/" style="--accent:{accent(p)};left:{x / 12.8:.2f}%;top:{y / 2:.1f}%">
{emblem_span(p)}<b>{esc(p.get("shortName") or p["name"])}</b></a>""" for p, (x, y) in zip(packs, STOPS))

    titles, debuts = totals(packs)
    recent = "".join(
        f'<a href="{p["id"]}/" style="--accent:{accent(p)}">{esc(p["name"])} '
        f'<time datetime="{p["_updated"]}">{datetime.date.fromisoformat(p["_updated"]):%b} '
        f'{datetime.date.fromisoformat(p["_updated"]).day}</time></a>'
        for p in sorted(packs, key=lambda p: p["_updated"], reverse=True)[:4])
    names = [p.get("shortName") or p["name"] for p in packs]
    description = (f'Doomsday is a free Jellyfin plugin that turns franchise watch orders into a road map with playlists: '
                   f'{", ".join(names[:6])} and {len(names) - 6} more.')

    features = [
        ("chapter.jpg", "Every order, one road",
         "Each franchise is a road, chapter by chapter, in its own colours. Switch between release order, story order "
         "and fan favourites, and see who debuts where."),
        ("collection.jpg", "Playlists in one click",
         "Turn any route into a Jellyfin playlist or collection, in order, with its own cover. Drag, skip and add titles "
         "to make your own order."),
        ("inapp.jpg", "Right inside Jellyfin",
         "Reads your watch history, so watched titles light up and owned ones unlock. Mark what you saw elsewhere, and "
         "request what's missing through Seerr."),
    ]
    feature_html = "".join(f"""<div class="feature">
<img src="media/{img}" alt="" width="1440" height="900" loading="lazy">
<div><h3>{esc(h)}</h3><p>{esc(t)}</p></div></div>""" for img, h, t in features)

    body = f"""<main class="home">
<section class="hero-home">
<div class="hero-copy">
<p class="kicker">A free Jellyfin plugin</p>
<h1><span class="wordmark">Doomsday</span><span class="sub">{TAGLINE}</span></h1>
<p class="lede">Your franchises as road maps: release order, story order, or a fan favourite like the Machete order.
Titles you own unlock, watched ones light up, and any route becomes a playlist.</p>
<p class="ctas"><a class="button" href="#install">Install</a> <a class="button ghost" href="#franchises">Browse watch orders</a></p>
<ul class="stats"><li><b>{len(packs)}</b> franchises</li><li><b>{titles}</b> films and series</li><li><b>{debuts:,}</b> character debuts</li></ul>
</div>
<div class="screen"><video autoplay muted loop playsinline poster="media/demo.jpg" width="720" height="405"
aria-label="Scrolling the Doomsday map: the hero, a countdown, a chapter, and posters along the road">
<source src="media/demo.mp4" type="video/mp4"></video></div>
<div class="road">
<svg viewBox="0 0 1280 200" preserveAspectRatio="none" aria-hidden="true"><path d="{ROAD}" class="asphalt"/><path d="{ROAD}" class="lane"/></svg>
{stops}
</div>
</section>
<section id="franchises" class="shelves"><h2>Watch orders</h2>
<p class="intro">Every franchise Doomsday knows, with each watch order spelled out. Missing one?
<a href="{REPO}/blob/main/CONTRIBUTING.md">Add a pack</a>.</p>
<p class="recent"><span>Recently updated</span>{recent}</p>
{"".join(shelves)}
</section>
<section class="features">{feature_html}</section>
{install_block()}
</main>"""
    jsonld = [
        {"@context": "https://schema.org", "@type": "SoftwareApplication", "name": "Doomsday",
         "description": description, "applicationCategory": "MultimediaApplication",
         "applicationSubCategory": "Jellyfin plugin", "operatingSystem": "Jellyfin 10.10, 10.11, 12.4+",
         "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
         "url": f"{SITE}/", "downloadUrl": f"{REPO}/releases/latest", "codeRepository": REPO,
         "license": f"{REPO}/blob/main/LICENSE", "image": f"{SITE}/media/social-preview.png",
         "screenshot": f"{SITE}/media/chapter.jpg"},
        {"@context": "https://schema.org", "@type": "WebSite", "name": "Doomsday", "url": f"{SITE}/"},
        {"@context": "https://schema.org", "@type": "ItemList", "name": "Franchise watch orders",
         "itemListElement": [{"@type": "ListItem", "position": i, "url": f'{SITE}/{p["id"]}/', "name": f'{p["name"]} watch order'}
                             for i, p in enumerate(packs, 1)]},
    ]
    return page(f"Doomsday: {TAGLINE}", description, "", body, "media/social-preview.png", jsonld)


def og_html(pack):
    """The social image source for one franchise; build.sh screenshots it at 1200x630."""
    films, shows = counts(pack)
    return f"""<!doctype html><meta charset="utf-8"><style>
@font-face {{ font-family: BSD; src: url(../font.woff2); font-weight: 800; }}
html,body {{ margin:0; width:1200px; height:630px; overflow:hidden; background:#07090a; }}
.c {{ position:relative; width:1200px; height:630px; overflow:hidden; --a:{accent(pack)};
  background: radial-gradient(50% 70% at 80% 40%, color-mix(in srgb, var(--a) 30%, transparent), transparent 70%),
    radial-gradient(circle at 1px 1px, color-mix(in srgb, var(--a) 22%, transparent) 1.2px, transparent 1.6px) 0 0/9px 9px, #07090a; }}
.e {{ position:absolute; right:90px; top:115px; width:340px; height:340px; background:var(--a);
  -webkit-mask:url(../emblems/{emblem(pack)}.svg) center/contain no-repeat; filter:drop-shadow(0 0 50px var(--a)); }}
.k {{ position:absolute; left:80px; top:110px; font:800 30px BSD; letter-spacing:.32em; color:var(--a); text-transform:uppercase; }}
.n {{ position:absolute; left:74px; top:160px; width:690px; font:800 {120 if len(pack["name"]) < 14 else 92}px/0.88 BSD; color:#f4f4f1; text-transform:uppercase; }}
.s {{ position:absolute; left:80px; bottom:150px; font:800 30px BSD; letter-spacing:.1em; color:#9aa7a0; text-transform:uppercase; }}
.b {{ position:absolute; left:80px; bottom:80px; font:800 30px BSD; letter-spacing:.2em; color:#f4f4f1; text-transform:uppercase; }}
.b i {{ display:inline-block; width:56px; height:8px; background:var(--a); vertical-align:middle; margin-right:18px; }}
</style><div class="c"><div class="e"></div><div class="k">Watch order</div><div class="n">{esc(pack["name"])}</div>
<div class="s">{esc(count_phrase(pack))} · {len(pack["routes"])} routes</div>
<div class="b"><i></i>Doomsday for Jellyfin</div></div>"""


def stats_json(packs):
    """Headline numbers for other sites to show, such as the portfolio at tjklint.com."""
    titles, debuts = totals(packs)
    return json.dumps({
        "franchises": len(packs),
        "titles": titles,
        "debuts": debuts,
        "names": [p["name"] for p in packs],
    }, indent=2, ensure_ascii=False) + "\n"


def llms_txt(packs):
    lines = [f"# Doomsday", "",
             f"> {TAGLINE}. Doomsday is a free, open-source Jellyfin plugin (Jellyfin 10.10, 10.11 and 12.4+) that shows franchise "
             "watch orders as road maps, tracks what you've watched, and turns any watch order into a Jellyfin playlist.", "",
             f"Install: in Jellyfin, Dashboard → Plugins → Repositories, add {MANIFEST}, then install Doomsday from the catalog.",
             f"Source: {REPO}", "", "## Watch orders", ""]
    for p in packs:
        nodes = {n["key"]: n for n in p["nodes"]}
        lines.append(f'- [{p["name"]} watch order]({SITE}/{p["id"]}/): {count_phrase(p)}; routes: {joined(route_names(p))}.')
        for r in p["routes"].values():
            lines.append(f'  - {r["name"]}: ' + "; ".join(node_label(nodes[k]) for k in r["keys"]))
    return "\n".join(lines) + "\n"


def sitemap(packs):
    today = max(p["_updated"] for p in packs)
    urls = [(f"{SITE}/", today)] + [(f'{SITE}/{p["id"]}/', p["_updated"]) for p in packs]
    body = "".join(f"<url><loc>{u}</loc><lastmod>{d}</lastmod></url>" for u, d in urls)
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{body}</urlset>\n'


def main():
    out = pathlib.Path(sys.argv[1])
    if out.exists():
        shutil.rmtree(out)
    (out / "og").mkdir(parents=True)
    here = pathlib.Path(__file__).resolve().parent
    shutil.copy(here / "style.css", out / "style.css")
    shutil.copy(ROOT / "docs/brand/big-shoulders-display-latin-800-normal.woff2", out / "font.woff2")
    shutil.copytree(ROOT / "web/public/emblems", out / "emblems", ignore=shutil.ignore_patterns("*.md"))
    shutil.copy(ROOT / "web/public/emblems/mask.svg", out / "icon.svg")
    (out / "media").mkdir()
    for name in MEDIA:
        shutil.copy(ROOT / "docs/media" / name, out / "media" / name)

    packs = load_packs()
    (out / "index.html").write_text(home_page(packs))
    for p in packs:
        (out / p["id"]).mkdir()
        (out / p["id"] / "index.html").write_text(franchise_page(p))
        (out / "og" / f'{p["id"]}.html').write_text(og_html(p))
    (out / "llms.txt").write_text(llms_txt(packs))
    (out / "stats.json").write_text(stats_json(packs))
    (out / "sitemap.xml").write_text(sitemap(packs))
    (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {SITE}/sitemap.xml\n")
    (out / ".nojekyll").write_text("")
    print(f"built {len(packs)} franchise pages in {out}")


if __name__ == "__main__":
    main()
