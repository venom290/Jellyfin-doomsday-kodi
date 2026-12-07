#!/usr/bin/env python3
"""Walk a home window top to bottom and back with Input.Down/Up over JSON-RPC and
check the focused control at every step against the page order (test harness only).

    KODI_INST=2 kodi/dev/preview.sh home release     # open the window first
    python3 kodi/dev/script.ddpreview/navtest.py release [--port 8082]

The expected order is the generator's (gen_skin.Home.plan_rows): hero buttons,
route tabs, then per chapter its faces list (or button) and its stops, then the
finale. Rows without focusable controls (empty lists) are skipped by Kodi, so
the check follows the chain the skin defines.
"""

import argparse
import json
import os
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "kodi", "tools"))
sys.path.insert(0, os.path.join(ROOT, "kodi", "script.doomsday", "resources", "lib"))

import gen_skin  # noqa: E402
from doomsday.ui import ids  # noqa: E402


def rpc(port, method, params=None):
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}).encode()
    req = urllib.request.Request("http://127.0.0.1:%d/jsonrpc" % port, body, {"Content-Type": "application/json"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=10) as r:
        return json.load(r).get("result")


def focused(port):
    return int(rpc(port, "XBMC.GetInfoLabels", {"labels": ["System.CurrentControlId"]})["System.CurrentControlId"] or 0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("route", nargs="?", default="release")
    ap.add_argument("--port", type=int, default=8080 + int(os.environ.get("KODI_INST", "0")))
    ap.add_argument("--delay", type=float, default=0.25)
    args = ap.parse_args()
    home = gen_skin.Home(gen_skin.Skin(), args.route)
    home.plan_rows()
    # Entering a row lands on its default member: hero -> first visible button,
    # controls -> this route's tab, lists/buttons -> themselves.
    expect = []
    for target, members in home.rows:
        if target == ids.HERO_BUTTONS:
            expect.append(None)  # whichever hero button is visible
        elif target == ids.CONTROLS_ROW:
            expect.append(ids.TAB_BASE + home.route_index)
        else:
            expect.append(target)
    start = focused(args.port)
    errors = 0
    seq = [start]
    t0 = time.time()
    for i in range(1, len(expect)):
        rpc(args.port, "Input.Down")
        time.sleep(args.delay)
        f = focused(args.port)
        seq.append(f)
        if expect[i] is not None and f != expect[i]:
            print("down step %d: focus %d, expected %d" % (i, f, expect[i]))
            errors += 1
    # One more Down at the end must not move.
    rpc(args.port, "Input.Down")
    time.sleep(args.delay)
    if focused(args.port) != seq[-1]:
        print("Down at the end moved focus")
        errors += 1
    for i in range(len(expect) - 2, -1, -1):
        rpc(args.port, "Input.Up")
        time.sleep(args.delay)
        f = focused(args.port)
        want = expect[i] if expect[i] is not None else start
        if f != want:
            print("up step %d: focus %d, expected %d" % (i, f, want))
            errors += 1
    print("%s: %d rows down and up in %.1f s, %d errors" % (args.route, len(expect), time.time() - t0, errors))
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
