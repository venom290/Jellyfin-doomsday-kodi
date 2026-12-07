#!/usr/bin/env python3
"""Build a Kodi add-on repository for Doomsday that Kodi can browse and update from.

    python3 kodi/tools/build_repo.py --base-url https://example.github.io/doomsday-kodi-repo/

Writes kodi/dist/repo/, ready to serve as static files from any web host:

  index.html                              browsable from Kodi's File manager (Add source)
  repository.doomsday-<v>.zip             install once with "Install from zip file"
  script.doomsday-<v>.zip                 the add-on itself
  plugin.video.doomsday-<v>.zip           Doomsday Lists, the widget lists (a dependency of script.doomsday)

Install through the repository: it brings Doomsday Lists along. Without it,
"Install from zip file" needs the Doomsday Lists zip first, then the add-on's.
  addons.xml, addons.xml.md5              what the repository add-on reads for updates
  <addon id>/<addon id>-<version>.zip     where Kodi downloads installs and updates
  <addon id>/icon.png, fanart.jpg         artwork for Kodi's add-on browser

--base-url is where that folder will be served from. It is baked into the
repository add-on, so the repository zip only changes when the URL does.

Each build stamps script.doomsday and Doomsday Lists with the same fresh
version (0.1.<build>) so Kodi sees both as an update; script.doomsday requires
that exact Doomsday Lists build, so they update together. Pass --version to
choose one yourself.
"""

import argparse
import hashlib
import html
import os
import re
import shutil
import subprocess
import sys
import time
import zipfile
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
KODI = os.path.abspath(os.path.join(HERE, ".."))
ROOT = os.path.abspath(os.path.join(KODI, ".."))
ADDON_DIR = os.path.join(KODI, "script.doomsday")
LISTS_ID = "plugin.video.doomsday"
LISTS_DIR = os.path.join(KODI, LISTS_ID)
DIST = os.path.join(KODI, "dist", "repo")

REPO_ID = "repository.doomsday"
REPO_VERSION = "1.0.0"
ADDON_ID = "script.doomsday"
# Dev builds count minutes from this moment, so every build is a newer version.
EPOCH = datetime(2026, 12, 1, tzinfo=timezone.utc)
KEEP = 3  # old add-on zips kept in the repository for rollback

EXCLUDE_DIRS = {"__pycache__", ".pytest_cache"}
EXCLUDE_EXT = {".pyc", ".pyo"}


def dev_version(base: str) -> str:
    major, minor = base.split(".")[:2]
    build = int((datetime.now(timezone.utc) - EPOCH).total_seconds() // 60)
    return "{}.{}.{}".format(major, minor, build)


def zip_version(name: str) -> tuple:
    """(0, 1, 9124) for script.doomsday-0.1.9124.zip, so old builds sort by version."""
    m = re.search(r"-(\d+(?:\.\d+)*)\.zip$", name)
    return tuple(int(x) for x in m.group(1).split(".")) if m else ()


def read(path: str) -> str:
    with open(path, encoding="utf-8") as f:
        return f.read()


def stamp_version(addon_xml: str, version: str) -> str:
    return re.sub(r'(<addon\b[^>]*\bversion=")[^"]*(")', r"\g<1>{}\g<2>".format(version), addon_xml, count=1)


def stamp_import(addon_xml: str, addon_id: str, version: str) -> str:
    """Require `version` of `addon_id` (the matching Doomsday Lists build)."""
    pat = r'(<import\s+addon="{}"\s+version=")[^"]*(")'.format(re.escape(addon_id))
    out, n = re.subn(pat, r"\g<1>{}\g<2>".format(version), addon_xml, count=1)
    if n != 1:
        raise SystemExit("{} doesn't import {}".format(ADDON_ID, addon_id))
    return out


def addon_body(addon_xml: str) -> str:
    """The <addon> element without the XML declaration, for addons.xml."""
    return re.sub(r"^\s*<\?xml[^>]*\?>\s*", "", addon_xml).strip()


def zip_dir(src: str, dest_zip: str, top: str, overrides: dict) -> None:
    """Zip src under a top-level folder; overrides maps relative paths to text."""
    os.makedirs(os.path.dirname(dest_zip), exist_ok=True)
    with zipfile.ZipFile(dest_zip, "w", zipfile.ZIP_DEFLATED) as z:
        for dp, dns, fns in os.walk(src):
            dns[:] = sorted(d for d in dns if d not in EXCLUDE_DIRS and not d.startswith("."))
            for fn in sorted(fns):
                if os.path.splitext(fn)[1] in EXCLUDE_EXT or fn.startswith("."):
                    continue
                full = os.path.join(dp, fn)
                rel = os.path.relpath(full, src).replace(os.sep, "/")
                arc = top + "/" + rel
                if rel in overrides:
                    z.writestr(arc, overrides[rel])
                else:
                    z.write(full, arc)
        for rel, text in overrides.items():
            if not os.path.exists(os.path.join(src, rel)):
                z.writestr(top + "/" + rel, text)


def repository_addon_xml(base_url: str) -> str:
    return """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<addon id="{id}" name="Doomsday repository" version="{v}" provider-name="Doomsday for Kodi">
  <extension point="xbmc.addon.repository" name="Doomsday repository">
    <dir>
      <info compressed="false">{b}addons.xml</info>
      <checksum>{b}addons.xml.md5</checksum>
      <datadir zip="true">{b}</datadir>
      <hashes>false</hashes>
    </dir>
  </extension>
  <extension point="xbmc.addon.metadata">
    <summary lang="en_GB">Installs and updates Doomsday for Kodi</summary>
    <description lang="en_GB">Development builds of Doomsday for Kodi, served from {b}</description>
    <platform>all</platform>
    <license>GPL-3.0-only</license>
    <assets>
      <icon>icon.png</icon>
    </assets>
  </extension>
</addon>
""".format(id=REPO_ID, v=REPO_VERSION, b=html.escape(base_url))


def index_html(title: str, entries) -> str:
    # Kodi's HTTP directory parser needs <a href="X">X</a>: the link text must
    # equal the (decoded) link, with an optional trailing slash for folders.
    rows = "\n".join('<li><a href="{0}">{0}</a></li>'.format(html.escape(e)) for e in entries)
    return """<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>{t}</title></head>
<body>
<h1>{t}</h1>
<ul>
{rows}
</ul>
</body></html>
""".format(t=html.escape(title), rows=rows)


def build(base_url: str, version: str, skip_assets: bool) -> str:
    if not base_url.endswith("/"):
        base_url += "/"
    if not skip_assets:
        for tool in ("build_assets.py", "gen_skin.py"):
            path = os.path.join(HERE, tool)
            if os.path.exists(path):
                subprocess.check_call([sys.executable, path])

    # Keep older add-on zips that are already in dist (rollback), drop the rest.
    keep = {}
    for aid in (ADDON_ID, LISTS_ID):
        adir = os.path.join(DIST, aid)
        old = sorted((f for f in os.listdir(adir) if f.endswith(".zip")), key=zip_version) \
            if os.path.isdir(adir) else []
        for f in old[-(KEEP - 1):] if KEEP > 1 else []:
            with open(os.path.join(adir, f), "rb") as fh:
                keep[(aid, f)] = fh.read()
    shutil.rmtree(DIST, ignore_errors=True)
    for aid in (ADDON_ID, LISTS_ID):
        os.makedirs(os.path.join(DIST, aid))
    for (aid, f), data in keep.items():
        with open(os.path.join(DIST, aid, f), "wb") as fh:
            fh.write(data)

    # The add-on, and Doomsday Lists at the same version (Doomsday requires it).
    adir = os.path.join(DIST, ADDON_ID)
    addon_xml = stamp_import(stamp_version(read(os.path.join(ADDON_DIR, "addon.xml")), version), LISTS_ID, version)
    licences = {"resources/LICENSES/OFL.txt": read(os.path.join(KODI, "fonts", "OFL.txt"))}
    addon_zip = os.path.join(adir, "{}-{}.zip".format(ADDON_ID, version))
    zip_dir(ADDON_DIR, addon_zip, ADDON_ID, dict(licences, **{"addon.xml": addon_xml}))
    ldir = os.path.join(DIST, LISTS_ID)
    lists_xml = stamp_version(read(os.path.join(LISTS_DIR, "addon.xml")), version)
    lists_zip = os.path.join(ldir, "{}-{}.zip".format(LISTS_ID, version))
    zip_dir(LISTS_DIR, lists_zip, LISTS_ID, {"addon.xml": lists_xml})
    for src, dst in ((ADDON_DIR, adir), (LISTS_DIR, ldir)):
        for art in ("icon.png", "fanart.jpg"):
            shutil.copy(os.path.join(src, art), os.path.join(dst, art))

    # The repository add-on (built from text, plus the add-on's icon).
    rdir = os.path.join(DIST, REPO_ID)
    os.makedirs(rdir)
    repo_xml = repository_addon_xml(base_url)
    staging = os.path.join(KODI, "dist", "_repo_src")
    shutil.rmtree(staging, ignore_errors=True)
    os.makedirs(staging)
    shutil.copy(os.path.join(ADDON_DIR, "icon.png"), os.path.join(staging, "icon.png"))
    repo_zip = os.path.join(rdir, "{}-{}.zip".format(REPO_ID, REPO_VERSION))
    zip_dir(staging, repo_zip, REPO_ID, {"addon.xml": repo_xml})
    shutil.copy(os.path.join(staging, "icon.png"), os.path.join(rdir, "icon.png"))
    shutil.rmtree(staging)

    # addons.xml + md5.
    addons = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<addons>\n{}\n</addons>\n'.format(
        "\n".join(addon_body(x) for x in (addon_xml, lists_xml, repo_xml)))
    with open(os.path.join(DIST, "addons.xml"), "w", encoding="utf-8") as f:
        f.write(addons)
    with open(os.path.join(DIST, "addons.xml.md5"), "w") as f:
        f.write(hashlib.md5(addons.encode("utf-8")).hexdigest())

    # Top-level copies so "Install from zip file" finds the zips in one place
    # (without the repository: Doomsday Lists first, then script.doomsday).
    top_repo = os.path.basename(repo_zip)
    top_addon = os.path.basename(addon_zip)
    top_lists = os.path.basename(lists_zip)
    for z in (repo_zip, addon_zip, lists_zip):
        shutil.copy(z, os.path.join(DIST, os.path.basename(z)))

    # Browsable listings. Every file must be listed: once Kodi has browsed a web
    # folder it caches the listing, and treats anything missing from it as not
    # existing (addons.xml.md5 then "fails to read" without a request).
    def listing(d, title, first=()):
        names = [x for x in sorted(os.listdir(d)) if x not in ("index.html", ".nojekyll")]
        entries = list(first) + [x + "/" if os.path.isdir(os.path.join(d, x)) else x
                                 for x in names if x not in first]
        with open(os.path.join(d, "index.html"), "w") as f:
            f.write(index_html(title, entries))
    listing(adir, ADDON_ID)
    listing(ldir, LISTS_ID)
    listing(rdir, REPO_ID)
    listing(DIST, "Doomsday for Kodi", first=(top_repo, top_addon, top_lists))
    # GitHub Pages: serve files as they are.
    open(os.path.join(DIST, ".nojekyll"), "w").close()
    return addon_zip


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--base-url", default=os.environ.get("DOOMSDAY_REPO_URL", ""),
                    help="URL the repo folder is served from (or set DOOMSDAY_REPO_URL)")
    ap.add_argument("--version", help="add-on version (default: a fresh dev build number)")
    ap.add_argument("--skip-assets", action="store_true", help="reuse the media and skin already generated")
    args = ap.parse_args()
    if not args.base_url:
        ap.error("--base-url is required (where kodi/dist/repo/ will be served from)")
    base = read(os.path.join(ADDON_DIR, "addon.xml"))
    m = re.search(r'<addon\b[^>]*\bversion="([^"]+)"', base)
    version = args.version or dev_version(m.group(1) if m else "0.1.0")
    t0 = time.time()
    z = build(args.base_url, version, args.skip_assets)
    print("built {} ({:.1f} MB) in {:.0f}s -> {}".format(os.path.basename(z), os.path.getsize(z) / 1e6,
                                                         time.time() - t0, DIST))


if __name__ == "__main__":
    main()
