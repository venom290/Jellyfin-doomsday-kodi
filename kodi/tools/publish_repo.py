#!/usr/bin/env python3
"""Build the Kodi repository and push it to a git branch that a web host serves.

    # GitHub Pages: a public builds repository, Pages serving its main branch
    python3 kodi/tools/publish_repo.py \\
        --remote https://github.com/<you>/doomsday-kodi-builds.git --branch main \\
        --base-url https://<you>.github.io/doomsday-kodi-builds/

    # A computer on your network: a branch of this repository, served with serve_repo.py
    python3 kodi/tools/publish_repo.py --branch kodi-dist --with-server \\
        --base-url http://192.168.1.20:8090/

Each publish replaces the Kodi repository files on the branch with a fresh
build and keeps the previous add-on zips there (the last three builds stay
installable, for rollback). The jellyfin/ folder (the server plugin's
repository, see publish_plugin.py) is left as it is. Creates the branch if needed.
"""

import argparse
import html
import os
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
KODI = os.path.abspath(os.path.join(HERE, ".."))
DIST = os.path.join(KODI, "dist", "repo")
ADDON_ID = "script.doomsday"
LISTS_ID = "plugin.video.doomsday"  # Doomsday Lists


def git(*args, cwd=None, check=True, capture=False):
    kw = {"cwd": cwd, "check": check}
    if capture:
        kw.update(stdout=subprocess.PIPE, universal_newlines=True)
    return subprocess.run(["git"] + list(args), **kw)


def checkout(remote: str, branch: str, work: str) -> None:
    """A clean checkout of remote/branch in work, or an empty orphan branch."""
    if not os.path.isdir(os.path.join(work, ".git")):
        shutil.rmtree(work, ignore_errors=True)
        os.makedirs(work)
        git("init", "-q", cwd=work)
        git("remote", "add", "origin", remote, cwd=work)
    else:
        git("remote", "set-url", "origin", remote, cwd=work)
    exists = git("ls-remote", "--exit-code", "--heads", "origin", branch, cwd=work, check=False,
                 capture=True).returncode == 0
    if exists:
        git("fetch", "-q", "--depth", "1", "origin", branch, cwd=work)
        git("checkout", "-q", "-B", branch, "FETCH_HEAD", cwd=work)
        git("reset", "-q", "--hard", "FETCH_HEAD", cwd=work)
        git("clean", "-qfdx", cwd=work)
    else:
        git("checkout", "-q", "--orphan", branch, cwd=work)
        git("rm", "-rqf", "--ignore-unmatch", ".", cwd=work)
        git("clean", "-qfdx", cwd=work)


def seed_old_builds(work: str) -> None:
    """Put the published add-on zips back in dist so build_repo.py keeps them."""
    for aid in (ADDON_ID, LISTS_ID):
        src = os.path.join(work, aid)
        if not os.path.isdir(src):
            os.makedirs(src)
        dst = os.path.join(DIST, aid)
        os.makedirs(dst, exist_ok=True)
        # Only what is published counts as an old build, not local test builds.
        for f in os.listdir(dst):
            if f.endswith(".zip"):
                os.remove(os.path.join(dst, f))
        for f in os.listdir(src):
            if f.endswith(".zip") and not os.path.exists(os.path.join(dst, f)):
                shutil.copy2(os.path.join(src, f), os.path.join(dst, f))


# Other things published on the same branch, left alone (the Jellyfin plugin
# repository written by publish_plugin.py).
KEEP_DIRS = {".git", "jellyfin"}


def replace_contents(work: str, with_server: bool) -> None:
    for name in os.listdir(work):
        if name in KEEP_DIRS:
            continue
        path = os.path.join(work, name)
        shutil.rmtree(path) if os.path.isdir(path) else os.remove(path)
    for name in os.listdir(DIST):
        src = os.path.join(DIST, name)
        dst = os.path.join(work, name)
        shutil.copytree(src, dst) if os.path.isdir(src) else shutil.copy2(src, dst)
    if with_server:
        # Not listed in index.html, so Kodi never sees it; it serves its own folder.
        shutil.copy2(os.path.join(HERE, "serve_repo.py"), os.path.join(work, "serve_repo.py"))


PLUGIN_START = "<!-- jellyfin-plugin -->"
PLUGIN_END = "<!-- /jellyfin-plugin -->"


def link_plugin(work: str, base_url: str) -> None:
    """Mention the Jellyfin plugin repository (jellyfin/) on the front page.

    The front page is also Kodi's folder listing. Kodi only lists links whose
    text is the link itself, so these descriptive links stay out of Kodi."""
    index = os.path.join(work, "index.html")
    if not os.path.exists(index):
        return
    with open(index, encoding="utf-8") as f:
        page = f.read()
    page = re.sub(re.escape(PLUGIN_START) + ".*?" + re.escape(PLUGIN_END) + "\n?", "", page, flags=re.S)
    if os.path.exists(os.path.join(work, "jellyfin", "manifest.json")):
        url = html.escape(base_url + "jellyfin/manifest.json")
        section = (PLUGIN_START + "\n<h2>Jellyfin server plugin</h2>\n"
                   "<p>In Jellyfin, add this under Dashboard &rarr; Plugins &rarr; Repositories, "
                   "then install Doomsday from the catalog:</p>\n"
                   "<p><code>" + url + "</code></p>\n"
                   '<p><a href="jellyfin/">Plugin builds and manifest</a></p>\n' + PLUGIN_END + "\n")
        page = page.replace("</body>", section + "</body>")
    with open(index, "w", encoding="utf-8") as f:
        f.write(page)


def commit_and_push(work: str, branch: str, message: str, trailers, no_push: bool, done: str) -> None:
    git("add", "-A", cwd=work)
    if git("diff", "--cached", "--quiet", cwd=work, check=False).returncode == 0:
        print("nothing changed")
        return
    if trailers:
        message += "\n\n" + "\n".join(trailers)
    git("commit", "-q", "-m", message, cwd=work)
    if no_push:
        print("committed in {} (not pushed)".format(work))
        return
    for attempt in range(4):
        if git("push", "-q", "origin", "HEAD:refs/heads/" + branch, cwd=work, check=False).returncode == 0:
            print(done)
            return
        print("push failed, retrying", file=sys.stderr)
        time.sleep(2 ** (attempt + 1))
    sys.exit("push failed")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--remote", default="", help="git URL to push to (default: this repository's origin)")
    ap.add_argument("--branch", required=True, help="branch that holds the built repository")
    ap.add_argument("--base-url", required=True, help="URL that branch is served from")
    ap.add_argument("--with-server", action="store_true", help="include serve_repo.py (for a LAN computer)")
    ap.add_argument("--skip-assets", action="store_true", help="reuse the media and skin already generated")
    ap.add_argument("--no-push", action="store_true", help="commit but don't push")
    ap.add_argument("--trailer", action="append", default=[], help="line added to the end of the commit message")
    args = ap.parse_args()

    remote = args.remote or git("remote", "get-url", "origin", cwd=KODI, capture=True).stdout.strip()
    work = os.path.join(KODI, "dist", "publish-" + args.branch.replace("/", "-"))
    checkout(remote, args.branch, work)
    seed_old_builds(work)

    cmd = [sys.executable, os.path.join(HERE, "build_repo.py"), "--base-url", args.base_url]
    if args.skip_assets:
        cmd.append("--skip-assets")
    subprocess.check_call(cmd)
    replace_contents(work, args.with_server)
    link_plugin(work, args.base_url if args.base_url.endswith("/") else args.base_url + "/")

    with open(os.path.join(DIST, "addons.xml"), encoding="utf-8") as f:
        m = re.search(r'<addon id="{}"[^>]*\bversion="([^"]+)"'.format(ADDON_ID), f.read())
    version = m.group(1) if m else "?"
    commit_and_push(work, args.branch, "Build {}".format(version), args.trailer, args.no_push,
                    "published {} to {} ({})".format(version, args.branch, args.base_url))

if __name__ == "__main__":
    main()
