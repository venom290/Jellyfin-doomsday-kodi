"""Doomsday skin preview (desktop test harness only, never shipped).

Opens a window of the script.doomsday skin and fills it from a JSON file of
sample window properties, so the generated XML can be checked without the
add-on runtime or a server. See kodi/dev/README.md ("Skin preview").

    RunScript(script.ddpreview, home, release)          # samples/release.json
    RunScript(script.ddpreview, home, release, /path/sample.json)
    RunScript(script.ddpreview, detail, release, 9)     # detail dialog for stop 9
    RunScript(script.ddpreview, xml, script-doomsday-x.xml, /path/sample.json)

Sample JSON: {"props": {name: value}, "lists": {"<control id>": [item, ...]},
"focus": control id, "detail": {"<stop>": {"props": ..., "lists": ...}}}
with item = {"label", "label2", "art": {...}, "props": {...}}.
While a window is open the sample file is re-read when it changes (props only),
so a test can flip states without reopening. Clicking a stop opens its detail.
"""

import json
import os
import sys
import threading
import time

import xbmc
import xbmcaddon
import xbmcgui

HERE = os.path.dirname(os.path.abspath(__file__))
DD_PATH = xbmcaddon.Addon("script.doomsday").getAddonInfo("path")
ACTION_BACK = (9, 10, 92, 13)  # parent dir, previous menu, back, stop


def log(msg):
    xbmc.log("ddpreview: " + msg, xbmc.LOGINFO)


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def list_items(items):
    out = []
    for it in items:
        li = xbmcgui.ListItem(it.get("label", ""), it.get("label2", ""), offscreen=True)
        if it.get("art"):
            li.setArt(it["art"])
        for k, v in (it.get("props") or {}).items():
            li.setProperty(k, v)
        out.append(li)
    return out


class Filler(object):
    """Applies a sample to a window and keeps it in sync with the file."""

    def __init__(self, win, sample_path, sample=None):
        self.win = win
        self.path = sample_path
        self.sample = sample if sample is not None else load(sample_path)
        self.applied = {}
        self.stop = threading.Event()

    def apply(self, first=False):
        t0 = time.time()
        props = self.sample.get("props", {})
        for k, v in props.items():
            if self.applied.get(k) != v:
                self.win.setProperty(k, v)
                self.applied[k] = v
        for k in list(self.applied):
            if k not in props:
                self.win.clearProperty(k)
                del self.applied[k]
        if first:
            for cid, items in (self.sample.get("lists") or {}).items():
                try:
                    ctl = self.win.getControl(int(cid))
                    ctl.reset()
                    ctl.addItems(list_items(items))
                except Exception as e:  # noqa: BLE001 (harness)
                    log("list %s: %s" % (cid, e))
            for cid, pct in (self.sample.get("progress") or {}).items():
                try:
                    self.win.getControl(int(cid)).setPercent(float(pct))
                except Exception as e:  # noqa: BLE001
                    log("progress %s: %s" % (cid, e))
            if self.sample.get("focus"):
                self.win.setFocusId(int(self.sample["focus"]))
        log("applied %d props in %.0f ms" % (len(props), (time.time() - t0) * 1000))

    def watch(self):
        if not self.path:
            return
        mtime = os.path.getmtime(self.path)
        while not self.stop.wait(0.4):
            try:
                m = os.path.getmtime(self.path)
                if m != mtime:
                    mtime = m
                    self.sample = load(self.path)
                    self.apply()
            except Exception as e:  # noqa: BLE001
                log("reload: %s" % e)


class Home(xbmcgui.WindowXML):
    sample_path = None
    route_sample = None

    def onInit(self):
        log("onInit %.0f ms after construction" % ((time.time() - self.t_open) * 1000))
        self.filler = Filler(self, self.sample_path)
        self.filler.apply(first=True)
        threading.Thread(target=self.filler.watch).start()

    def onClick(self, cid):
        log("click %d" % cid)
        n = -1
        if 3000 <= cid < 9000 and (cid - 3001) % 20 == 0:
            n = (cid - 3001) // 20
        if n >= 0:
            show_detail(self.filler.sample, n)

    def onAction(self, action):
        if action.getId() in ACTION_BACK:
            self.filler.stop.set()
            self.close()


class Detail(xbmcgui.WindowXMLDialog):
    sample = None

    def prepare(self):
        # Properties before doModal(), so the default focus (D_BUTTONS) sees the right buttons.
        self.filler = Filler(self, None, self.sample)
        self.filler.apply()

    def onInit(self):
        self.filler.apply(first=True)

    def onClick(self, cid):
        log("detail click %d" % cid)
        if cid == 203:
            self.close()

    def onAction(self, action):
        if action.getId() in ACTION_BACK:
            self.close()


def show_detail(sample, n):
    d = (sample.get("detail") or {}).get(str(n))
    if not d:
        log("no detail sample for stop %d" % n)
        return
    w = Detail("script-doomsday-detail.xml", DD_PATH, "Default", "1080i")
    w.sample = d
    w.prepare()
    w.doModal()
    del w


def main(args):
    mode = args[0] if args else "home"
    if mode in ("home", "detail"):
        route = args[1] if len(args) > 1 else "release"
        xml = "script-doomsday-home-%s.xml" % route
        sample = os.path.join(HERE, "samples", route + ".json")
        if mode == "home" and len(args) > 2:
            sample = args[2]
    else:
        xml, sample = args[1], args[2]
    if mode == "detail":
        show_detail(load(sample), int(args[2]) if len(args) > 2 else 0)
        return
    t = time.time()
    w = Home(xml, DD_PATH, "Default", "1080i")
    w.t_open = t
    w.sample_path = sample
    log("open %s with %s (constructed in %.0f ms)" % (xml, sample, (time.time() - t) * 1000))
    w.doModal()
    del w


main(sys.argv[1:])
