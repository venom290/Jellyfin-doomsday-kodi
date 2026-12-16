#!/usr/bin/env python3
"""Build the Doomsday Jellyfin server plugin from this repository and publish it
as a Jellyfin plugin repository, in the jellyfin/ folder of the branch that
also serves the Kodi repository.

    python3 kodi/tools/publish_plugin.py --branch gh-pages \\
        --base-url https://venom290.github.io/Jellyfin-doomsday-kodi/

Then, in Jellyfin: Dashboard -> Plugins -> Repositories, add
<base-url>jellyfin/manifest.json and install Doomsday from the catalog.

Builds the map (web/, npm) into the plugin, builds the plugin (dotnet, Release)
for the Jellyfin 12 line (.NET 10), runs its tests, and writes
jellyfin/doomsday_<version>.zip and jellyfin/manifest.json. Needs Node 22+ and
the .NET 10 SDK.

Upstream releases X.Y.Z (its newest git tag; fetch the upstream remote's tags)
as one build per Jellyfin line, versioned X.Y.Z.<line>: 2.4.2.12 for 12.x.
Builds here are X.Y.Z.<line * 1000 + build>: 2.4.2.12001, 2.4.2.12002, ...
The plugin keeps upstream's id, so a build here replaces the upstream release
it is based on, while a newer upstream release (2.4.3.12) still counts as newer.
"""

import argparse
import datetime
import hashlib
import html
import importlib.util
import json
import os
import re
import subprocess
import sys
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
KODI = os.path.abspath(os.path.join(HERE, ".."))
ROOT = os.path.abspath(os.path.join(KODI, ".."))
PROJECT = os.path.join(ROOT, "src", "Jellyfin.Plugin.Doomsday")
TFM = "net10.0"  # the Jellyfin 12 line; upstream also builds net9.0 (10.11) and net8.0 (10.10)
DLL = os.path.join(PROJECT, "bin", "Release", TFM, "Jellyfin.Plugin.Doomsday.dll")
FOLDER = "jellyfin"
KEEP = 3  # versions kept in the manifest (and their zips), for rollback

sys.path.insert(0, HERE)
from publish_repo import checkout, commit_and_push, git, link_plugin  # noqa: E402


def upstream_manifest_module():
    """scripts/update_manifest.py, for the plugin's id, ABI and catalog text."""
    sys.dont_write_bytecode = True  # no __pycache__ in scripts/
    spec = importlib.util.spec_from_file_location("update_manifest", os.path.join(ROOT, "scripts", "update_manifest.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def base_version() -> str:
    """2.4.2 from upstream's newest release tag in this checkout (v2.4.2). Upstream keeps the
    project's <AssemblyVersion> at 2.0.0.0 and sets the real version from the tag at release."""
    tag = git("describe", "--tags", "--abbrev=0", "--match", "v[0-9]*.[0-9]*.[0-9]*", cwd=ROOT,
              capture=True, check=False).stdout.strip()
    m = re.match(r"^v(\d+\.\d+\.\d+)$", tag)
    if not m:
        sys.exit("no upstream release tag (vX.Y.Z) here: run `git fetch upstream --tags`, or pass --version")
    return m.group(1)


def jellyfin_line() -> tuple:
    """(12, "12.4.0.0"): the line .NET 10 builds for, and the Jellyfin version it's built against."""
    with open(os.path.join(PROJECT, "Jellyfin.Plugin.Doomsday.csproj"), encoding="utf-8") as f:
        text = f.read()
    m = re.search(r"'\$\(TargetFramework\)' == '{}'\">\s*<JellyfinLine>(\d+)</JellyfinLine>\s*"
                  r"<JellyfinVersion>(\d+\.\d+\.\d+)</JellyfinVersion>".format(TFM), text)
    if not m:
        sys.exit("no JellyfinLine/JellyfinVersion for {} in the plugin project".format(TFM))
    return int(m.group(1)), m.group(2) + ".0"


def next_version(manifest: list, guid: str, base: str, line: int) -> str:
    """base.<line * 1000 + n>, one more than the last build of this base and line."""
    first = line * 1000
    builds = [first]
    for plugin in manifest:
        if plugin.get("guid") != guid:
            continue
        for v in plugin.get("versions", []):
            parts = v.get("version", "").split(".")
            if len(parts) == 4 and ".".join(parts[:3]) == base and parts[3].isdigit() \
                    and first <= int(parts[3]) < first + 1000:
                builds.append(int(parts[3]))
    return "{}.{}".format(base, max(builds) + 1)


def run(cmd, cwd):
    print("+", " ".join(cmd), flush=True)
    subprocess.check_call(cmd, cwd=cwd)


def build(version: str, skip_tests: bool) -> str:
    web = os.path.join(ROOT, "web")
    run(["npm", "ci", "--no-audit", "--no-fund"], web)
    run(["npm", "run", "build"], web)
    run(["dotnet", "build", "-c", "Release", "-f", TFM, "-p:AssemblyVersion=" + version,
         "-p:FileVersion=" + version], ROOT)
    if not skip_tests:
        run(["dotnet", "test", "-c", "Release", "-f", TFM, "--no-build"], ROOT)
    return DLL


def owner_from(base_url: str) -> str:
    m = re.match(r"https?://([^./]+)\.github\.io/", base_url)
    return m.group(1) if m else "Doomsday for Kodi"


def write_index(folder: str, base_url: str, manifest: list) -> None:
    """A page for people who open jellyfin/ in a browser."""
    url = html.escape(base_url + FOLDER + "/manifest.json")
    rows = ['<li><a href="manifest.json">manifest.json</a></li>']
    for plugin in manifest:
        for v in plugin.get("versions", []):
            name = html.escape(v["sourceUrl"].rsplit("/", 1)[-1])
            rows.append('<li><a href="{0}">{0}</a> &middot; {1} &middot; Jellyfin {2}</li>'.format(
                name, html.escape(v.get("timestamp", "")[:10]), html.escape(v.get("targetAbi", ""))))
    page = """<!DOCTYPE html>
<html><head><meta charset="utf-8"><title>Doomsday: Jellyfin plugin repository</title></head>
<body>
<h1>Doomsday: Jellyfin plugin repository</h1>
<p>In Jellyfin, go to Dashboard &rarr; Plugins &rarr; Repositories, add this URL, then install Doomsday from the catalog and restart Jellyfin:</p>
<p><code>{url}</code></p>
<ul>
{rows}
</ul>
<p><a href="../">Kodi add-on builds</a></p>
</body></html>
""".format(url=url, rows="\n".join(rows))
    with open(os.path.join(folder, "index.html"), "w", encoding="utf-8") as f:
        f.write(page)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--remote", default="", help="git URL to push to (default: this repository's origin)")
    ap.add_argument("--branch", required=True, help="branch that is served (e.g. gh-pages)")
    ap.add_argument("--base-url", required=True, help="URL that branch is served from")
    ap.add_argument("--version", help="plugin version, four parts (default: next <upstream>.<line * 1000 + build>)")
    ap.add_argument("--changelog", default="", help="text shown for this version in Jellyfin's catalog")
    ap.add_argument("--skip-tests", action="store_true")
    ap.add_argument("--index-only", action="store_true", help="only refresh the index pages, no new build")
    ap.add_argument("--no-push", action="store_true", help="commit but don't push")
    ap.add_argument("--trailer", action="append", default=[], help="line added to the end of the commit message")
    args = ap.parse_args()
    base_url = args.base_url if args.base_url.endswith("/") else args.base_url + "/"
    meta = upstream_manifest_module()

    remote = args.remote or git("remote", "get-url", "origin", cwd=ROOT, capture=True).stdout.strip()
    work = os.path.join(KODI, "dist", "publish-" + args.branch.replace("/", "-"))
    checkout(remote, args.branch, work)
    folder = os.path.join(work, FOLDER)
    os.makedirs(folder, exist_ok=True)
    manifest_path = os.path.join(folder, "manifest.json")
    manifest = []
    if os.path.exists(manifest_path):
        with open(manifest_path, encoding="utf-8") as f:
            manifest = json.load(f)

    if args.index_only:
        write_index(folder, base_url, manifest)
        link_plugin(work, base_url)
        commit_and_push(work, args.branch, "Jellyfin plugin repository pages", args.trailer, args.no_push,
                        "updated the plugin repository pages")
        return

    line, target_abi = jellyfin_line()
    version = args.version or next_version(manifest, meta.GUID, base_version(), line)
    if not re.match(r"^\d+\.\d+\.\d+\.\d+$", version):
        sys.exit("--version needs four parts, like 2.4.2.12001")
    t0 = time.time()
    dll = build(version, args.skip_tests)

    zip_name = "doomsday_{}.zip".format(version)
    zip_path = os.path.join(folder, zip_name)
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(dll, os.path.basename(dll))
    with open(zip_path, "rb") as f:
        checksum = hashlib.md5(f.read()).hexdigest()

    commit = git("rev-parse", "--short", "HEAD", cwd=ROOT, capture=True).stdout.strip()
    plugin = next((p for p in manifest if p.get("guid") == meta.GUID), None)
    if plugin is None:
        plugin = {"guid": meta.GUID, "name": "Doomsday", "category": "General", "versions": []}
        manifest.append(plugin)
    plugin.update(
        owner=owner_from(base_url),
        description=meta.DESCRIPTION + " Built from Jellyfin-doomsday-kodi, a fork of tjklint/jellyfin-doomsday"
                                       " that also serves Doomsday for Kodi.",
        overview=meta.OVERVIEW,
        imageUrl=meta.IMAGE_URL,
    )
    versions = [v for v in plugin["versions"] if v.get("version") != version]
    versions.insert(0, {
        "version": version,
        "changelog": args.changelog or "Doomsday {} for Jellyfin {}.x, built from Jellyfin-doomsday-kodi ({}).".format(
            ".".join(version.split(".")[:3]), line, commit),
        "targetAbi": target_abi,
        "sourceUrl": base_url + FOLDER + "/" + zip_name,
        "checksum": checksum,
        "timestamp": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    })
    plugin["versions"] = versions[:KEEP]
    listed = {v["sourceUrl"].rsplit("/", 1)[-1] for v in plugin["versions"]}
    for f in os.listdir(folder):
        if f.endswith(".zip") and f not in listed:
            os.remove(os.path.join(folder, f))
    with open(manifest_path, "w", encoding="utf-8") as f:
        f.write(json.dumps(manifest, indent=2) + "\n")
    print("built {} ({:.0f} KB) in {:.0f}s".format(zip_name, os.path.getsize(zip_path) / 1024, time.time() - t0))

    write_index(folder, base_url, manifest)
    link_plugin(work, base_url)
    commit_and_push(work, args.branch, "Jellyfin plugin {}".format(version), args.trailer, args.no_push,
                    "published Doomsday plugin {}: add {}{}/manifest.json in Jellyfin".format(version, base_url, FOLDER))

if __name__ == "__main__":
    main()
