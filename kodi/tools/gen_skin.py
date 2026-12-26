#!/usr/bin/env python3
"""Write the add-on's window XML from the generated layouts and media manifest.

    python3 kodi/tools/gen_skin.py

Reads  resources/skins/Default/media/manifest.json and resources/layout/<route>.json
(both written by build_assets.py) and writes, under resources/skins/Default/1080i/:
  script-doomsday-home-<route>.xml   one home window per route (CONTRACT.md "Home window")
  script-doomsday-detail.xml         the detail dialog (CONTRACT.md "Detail dialog")

Every control id and property name comes from doomsday/ui/ids.py. Text is drawn
as images (textimg.py convention): a text image's cap height starts cap_top px
below its top, so the helpers below place text by cap top, not by image top.
"""

import argparse
import json
import os
import sys
import xml.etree.ElementTree as ET
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
ADDON = os.path.join(ROOT, "kodi", "script.doomsday")
RES = os.path.join(ADDON, "resources")
SKIN = os.path.join(RES, "skins", "Default")
MEDIA = os.path.join(SKIN, "media")
XML_DIR = os.path.join(SKIN, "1080i")
LAYOUT = os.path.join(RES, "layout")
sys.path.insert(0, os.path.join(RES, "lib"))
sys.path.insert(0, HERE)

from doomsday.core import road  # noqa: E402
from doomsday.ui import bind, ids  # noqa: E402
import textimg as T  # noqa: E402

# Design tokens (CONTRACT.md), Kodi AARRGGBB.
INK, INK2, INK3 = "FF0A0A0B", "FF111113", "FF19191C"
LINE, LINE_STRONG = "1AFFFFFF", "38FFFFFF"
FG, MUTED, DIM = "FFF5F5F4", "FFA3A3A0", "FF64645F"
RED, RED_HI = "FFE62429", "FFF23338"
DOOM, AMBER = "FF5CE39A", "FFF4B13E"
WHITE = "FFFFFFFF"

M = ids.MARGIN
W = 1920
X0 = ids.CONTENT_X            # 96
XW = ids.CONTENT_W            # 1728
X1 = X0 + XW                  # 1824
BTN_H = 76
BTN_PAD = 36
FACE = 124                    # chapter / dialog portrait
FACE_ITEM_W = 184
SCROLL_MS = 300
KEEP_MS = 700        # a row stays this long after the focus moved away: longer than the page scrolls
FREE_MS = 300        # a chapter's row stays this much longer than its backdrop, so that Kodi frees the texture
WHITE_TEX = "ui/white.png"


# -- tiny XML helpers -------------------------------------------------------------

def num(v) -> str:
    if isinstance(v, float):
        r = round(v, 1)
        return str(int(r)) if r == int(r) else str(r)
    return str(v)


def sub(parent: ET.Element, tag: str, text=None, **attrs) -> ET.Element:
    e = ET.SubElement(parent, tag, {k: num(v) for k, v in attrs.items() if v is not None})
    if text is not None:
        e.text = num(text)
    return e


def prop(name: str) -> str:
    return "Window.Property({})".format(name)


def info(name: str) -> str:
    return "$INFO[{}]".format(prop(name))


def eq(name: str, value) -> str:
    return "String.IsEqual({},{})".format(prop(name), value)


def empty(name: str) -> str:
    return "String.IsEmpty({})".format(prop(name))


def full(name: str) -> str:
    return "!" + empty(name)


def both(*conds: Optional[str]) -> Optional[str]:
    cs = [c for c in conds if c]
    if not cs:
        return None
    return " + ".join("[{}]".format(c) if "|" in c else c for c in cs)


def either(*conds: str) -> str:
    return "[" + " | ".join(conds) + "]"


def focus(cid: int) -> str:
    return "Control.HasFocus({})".format(cid)


def ctl(parent: ET.Element, ctype: str, cid: Optional[int] = None, x=None, y=None, w=None, h=None,
        visible: Optional[str] = None) -> ET.Element:
    attrs = {"type": ctype}
    if cid is not None:
        attrs["id"] = str(cid)
    c = ET.SubElement(parent, "control", attrs)
    for tag, v in (("left", x), ("top", y), ("width", w), ("height", h)):
        if v is not None:
            sub(c, tag, v)
    if visible:
        sub(c, "visible", visible)
    return c


def anim(c: ET.Element, trigger: str, effect: str, **attrs) -> ET.Element:
    return sub(c, "animation", trigger, effect=effect, **attrs)


def cond_anim(c: ET.Element, condition: str, effect: str, **attrs) -> ET.Element:
    return anim(c, "Conditional", effect, condition=condition, **attrs)


def keep(c: ET.Element, ms: int) -> None:
    """Leave a control on for `ms` after its condition turned false."""
    anim(c, "Hidden", "fade", start=100, end=100, time=ms, reversible="false")


def group(parent, x=0, y=0, w=None, h=None, cid=None, visible=None) -> ET.Element:
    return ctl(parent, "group", cid, x, y, w, h, visible)


def grouplist(parent, cid, x, y, w, h, horizontal=True, gap=0, align=None, visible=None,
              coords=False) -> ET.Element:
    g = ctl(parent, "grouplist", cid, x, y, w, h, visible)
    sub(g, "orientation", "horizontal" if horizontal else "vertical")
    sub(g, "itemgap", gap)
    if align:
        sub(g, "align", align)
    if coords:
        sub(g, "usecontrolcoords", "true")
    return g


def image(parent, tex: str, x, y, w, h, color=None, visible=None, aspect=None, aligny=None, align=None,
          diffuse=None, border=None, fade=None, background=False) -> ET.Element:
    c = ctl(parent, "image", None, x, y, w, h, visible)
    sub(c, "texture", tex, diffuse=diffuse, border=border, background="true" if background else None)
    if color and color != WHITE:
        sub(c, "colordiffuse", color)
    if aspect:
        sub(c, "aspectratio", aspect, align=align, aligny=aligny,
            scalediffuse="false" if diffuse and aspect == "scale" else None)
    if fade:
        sub(c, "fadetime", fade)
    return c


def fill(parent, x, y, w, h, color, visible=None) -> ET.Element:
    return image(parent, WHITE_TEX, x, y, w, h, color, visible)


def label(parent, text: str, x, y, w, h, font="font13", color=MUTED, align="left", aligny="center",
          visible=None, wrap=False, scroll=False) -> ET.Element:
    c = ctl(parent, "label", None, x, y, w, h, visible)
    sub(c, "label", text)
    sub(c, "font", font)
    sub(c, "textcolor", color)
    sub(c, "align", align)
    sub(c, "aligny", aligny)
    if wrap:
        sub(c, "wrapmultiline", "true")
    if scroll:
        sub(c, "scroll", "true")
    return c


def nav(c: ET.Element, up=None, down=None, left=None, right=None) -> None:
    for tag, v in (("onup", up), ("ondown", down), ("onleft", left), ("onright", right)):
        if v is not None:
            sub(c, tag, v)


def button(parent, cid, x, y, w, h, tex_focus=None, tex_nofocus=None, focus_color=None, nofocus_color=None,
           border=12) -> ET.Element:
    """A focusable area. Text and decoration are separate images (skin fonts are not ours)."""
    b = ctl(parent, "button", cid, x, y, w, h)
    sub(b, "texturefocus", tex_focus or "", border=border if tex_focus else None,
        colordiffuse=focus_color if tex_focus else None)
    sub(b, "texturenofocus", tex_nofocus or "", border=border if tex_nofocus else None,
        colordiffuse=nofocus_color if tex_nofocus else None)
    sub(b, "label", "")
    sub(b, "font", "font13")
    return b


# -- text images and digits --------------------------------------------------------

class Skin:
    """Holds the manifest and layouts, and writes one window at a time."""

    def __init__(self):
        with open(os.path.join(MEDIA, "manifest.json"), encoding="utf-8") as f:
            self.man = json.load(f)
        self.words = self.man["words"]
        self.digit_sets = self.man["digits"]
        self.route_ids = list(self.man["routes"])
        self.layouts = {}
        for rid in self.route_ids:
            with open(os.path.join(LAYOUT, rid + ".json"), encoding="utf-8") as f:
                self.layouts[rid] = json.load(f)
        self._ink_tops: Dict[str, int] = {}
        self.count = 0

    # Text image with its cap top at y; x is the left edge, or the right edge / centre.
    def text(self, parent, t: Dict, x, y, color=FG, visible=None, align="left", w=None, h=None) -> ET.Element:
        tw = t["w"] if w is None else w
        th = t["h"] if h is None else h
        if align == "right":
            x = x - tw
        elif align == "center":
            x = x - tw / 2.0
        return image(parent, t["tex"], int(round(x)), y - t.get("cap_top", 0), tw, th, color, visible)

    def word(self, parent, key: str, x, y, color=FG, visible=None, align="left") -> ET.Element:
        return self.text(parent, self.words[key], x, y, color, visible, align)

    def digits(self, parent, prefix: str, dset: str, k: int, color=FG, visible=None) -> List[ET.Element]:
        """K digit slots (properties <prefix>.d0..d{K-1}: glyph texture or "") inside a grouplist."""
        d = self.digit_sets[dset]
        out = []
        for i in range(k):
            p = "{}.d{}".format(prefix, i)
            out.append(image(parent, info(p), 0, 0, d["w"], d["h"], color, both(visible, full(p))))
        return out

    def number(self, parent, prefix, dset, k, x, cap_y, w, align="left", color=FG, visible=None) -> ET.Element:
        d = self.digit_sets[dset]
        gl = grouplist(parent, None, x, cap_y - d["cap_top"], w, d["h"], align=align, visible=visible)
        self.digits(gl, prefix, dset, k, color)
        return gl

    def baseline_offset(self, base: Dict, other: Dict) -> int:
        """Top offset that puts `other`'s baseline on `base`'s (both text-image dicts)."""
        return (base["cap_top"] + base["cap_h"]) - (other.get("cap_top", 0) + other.get("cap_h", 0))

    def ink_top(self, tex: str) -> int:
        """First row with ink in a (bottom-aligned) text image."""
        if tex not in self._ink_tops:
            with Image.open(os.path.join(MEDIA, *tex.split("/"))) as im:
                bbox = im.convert("RGBA").getchannel("A").getbbox()
            self._ink_tops[tex] = bbox[1] if bbox else 0
        return self._ink_tops[tex]

    # -- shared pieces ---------------------------------------------------------------

    def btn(self, parent, cid, w, labels: Sequence[Tuple[str, Optional[str]]], primary=False, icon=False,
            visible=None, x=0, y=0, h=BTN_H) -> ET.Element:
        """A TV button: a group with the focusable button and its text image(s).

        labels: (word key, visible condition) pairs, one shown at a time.
        Primary: red, white text, white ring on focus. Secondary: ink 60% with a
        line border; focused it turns white with ink text."""
        g = group(parent, x, y, w, h, visible=visible)
        if primary:
            b = button(g, cid, 0, 0, w, h, "ui/btn.png", "ui/btn.png", RED_HI, RED)
            image(g, "ui/btn_focus.png", 0, 0, w, h, WHITE, focus(cid), border=12)
        else:
            b = button(g, cid, 0, 0, w, h, "ui/btn.png", "ui/btn.png", FG, "99" + INK[2:])
            image(g, "ui/btn_border.png", 0, 0, w, h, LINE_STRONG, "!" + focus(cid), border=12)
        for key, cond in labels:
            t = self.words[key]
            tw = t["w"] - 2 - int(0.06 * 30)  # visible width (text images carry a pixel each side + tracking)
            content = tw + (42 if icon else 0)
            x0 = (w - content) / 2.0
            ty = (h - t["cap_h"]) // 2
            if icon:
                image(g, "ui/play.png", int(x0), (h - 32) // 2, 32, 32, WHITE, cond)
                x0 += 42
            if primary:
                self.text(g, t, x0 - 1, ty, WHITE, cond)
            else:
                self.text(g, t, x0 - 1, ty, FG, both(cond, "!" + focus(cid)))
                self.text(g, t, x0 - 1, ty, INK, both(cond, focus(cid)))
        return b

    def btn_width(self, keys: Iterable[str], icon=False, minimum=160) -> int:
        return max(minimum, max(self.words[k]["w"] for k in keys) + 2 * BTN_PAD + (42 if icon else 0))

    def faces_list(self, parent, cid, x, y, w, h, item_h, with_label2: bool, up=None, down=None,
                   visible=None) -> ET.Element:
        """Horizontal list of character portraits (items added from Python).
        Left on the first face and Right on the last do nothing: a container
        without onleft/onright wraps around in Kodi."""
        lst = ctl(parent, "list", cid, x, y, w, h, visible)
        sub(lst, "orientation", "horizontal")
        sub(lst, "scrolltime", 200, tween="cubic", easing="out")
        nav(lst, up=up, down=down, left="noop", right="noop")
        for focused in (False, True):
            lay = sub(lst, "focusedlayout" if focused else "itemlayout", width=FACE_ITEM_W, height=item_h)
            self.face_item(lay, cid, focused, with_label2)
        return lst

    def face_item(self, lay, list_id, focused: bool, with_label2: bool) -> None:
        state = "ListItem.Property({})".format(ids.FACE_STATE)
        met = "String.IsEqual({},met)".format(state)
        locked = "String.IsEqual({},locked)".format(state)
        px = (FACE_ITEM_W - FACE) // 2
        py = 14
        g = group(lay, px, py, FACE, FACE)
        if focused:
            cond_anim(g, focus(list_id), "zoom", end=108, center="auto", time=150, tween="cubic", easing="out")
        image(g, "ui/mask_circle.png", 0, 0, FACE, FACE, INK3)
        label(g, "$INFO[ListItem.Property({})]".format(ids.FACE_INITIALS), 0, 0, FACE, FACE, "font13", DIM,
              "center", "center")
        thumb = "$INFO[ListItem.Art(thumb)]"
        image(g, thumb, 0, 0, FACE, FACE, WHITE, met, aspect="scale", diffuse="ui/mask_circle.png", fade=200)
        image(g, thumb, 0, 0, FACE, FACE, "FF6E6E6E", both("!" + met, "!" + locked), aspect="scale",
              diffuse="ui/mask_circle.png", fade=200)
        image(g, thumb, 0, 0, FACE, FACE, "FF464646", locked, aspect="scale", diffuse="ui/mask_circle.png", fade=200)
        image(g, "ui/ring.png", -4, -4, FACE + 8, FACE + 8, RED, met)
        image(g, "ui/ring_thin.png", -2, -2, FACE + 4, FACE + 4, "2EFFFFFF", "!" + met)
        if focused:
            image(g, "ui/ring.png", -7, -7, FACE + 14, FACE + 14, WHITE, focus(list_id))
        # Name: pre-rendered image (2 lines, centred, 180 wide) or the label.
        nsize = 26
        ncap = T.pad_top(nsize)
        ny = py + FACE + 22
        name_h = ncap + T.cap_metrics(800, nsize)[1] + nsize + T.descent(nsize)
        nx = (FACE_ITEM_W - 180) // 2
        art = "$INFO[ListItem.Art(name)]"
        has = "!String.IsEmpty(ListItem.Art(name))"
        image(lay, art, nx, ny - ncap, 180, name_h, FG, both(has, met))
        image(lay, art, nx, ny - ncap, 180, name_h, MUTED, both(has, "!" + met, "!" + locked))
        image(lay, art, nx, ny - ncap, 180, name_h, DIM, both(has, locked))
        label(lay, "$INFO[ListItem.Label]", 4, ny - 8, FACE_ITEM_W - 8, 56, "font12", FG, "center", "top",
              "String.IsEmpty(ListItem.Art(name))", wrap=True)
        if with_label2:
            # Debut title: one fixed row below room for a two-line name, so a
            # name like THUNDERBOLT ROSS neither crowds nor pushes it.
            label(lay, "$INFO[ListItem.Label2]", 6, ny - ncap + name_h + 4, FACE_ITEM_W - 12, 34, "font12", MUTED,
                  "center", "center")

    def write(self, root: ET.Element, name: str) -> None:
        self.count = sum(1 for _ in root.iter("control"))
        ET.indent(root, space="  ")
        path = os.path.join(XML_DIR, name)
        os.makedirs(XML_DIR, exist_ok=True)
        with open(path, "wb") as f:
            f.write(b'<?xml version="1.0" encoding="UTF-8"?>\n')
            f.write(b"<!-- Generated by kodi/tools/gen_skin.py. Do not edit. -->\n")
            ET.ElementTree(root).write(f, encoding="utf-8", xml_declaration=False)
            f.write(b"\n")


# -- home window --------------------------------------------------------------------

class Home:
    def __init__(self, skin: Skin, rid: str):
        self.s = skin
        self.rid = rid
        self.L = skin.layouts[rid]
        self.route_index = skin.route_ids.index(rid)
        self.stops = self.L["stops"]
        self.chapters = self.L["chapters"]
        self.has_finale = bool(self.L.get("finale"))
        self.children = bind.page_rows(self.L)       # the page's children, for near()
        self.rows: List[Tuple[int, List[int]]] = []  # (target id when entering the row, member ids)

    # Navigation: every focusable control gets explicit up/down (grouplist children are groups).
    def plan_rows(self) -> None:
        rows = [(ids.HERO_BUTTONS, [ids.BTN_PLAY, ids.BTN_DETAILS, ids.BTN_ONMAP])]
        tabs = [ids.TAB_BASE + i for i in range(len(self.s.route_ids))]
        controls = tabs + [ids.BTN_PLAYROUTE, ids.BTN_PLAYLIST, ids.BTN_OPTIONS]
        rows.append((ids.CONTROLS_ROW, controls))
        self.controls_members = set(controls)
        for ch in self.chapters:
            target = ids.chapter_faces(ch["c"]) if ch["debuts"] else ids.chapter_button(ch["c"])
            rows.append((target, [target]))
            for k in range(ch["count"]):
                b = ids.stop_button(ch["offset"] + k)
                rows.append((b, [b]))
        if self.has_finale:
            rows.append((ids.FINALE_BTN, [ids.FINALE_BTN]))
        self.rows = rows
        self.up: Dict[int, int] = {}
        self.down: Dict[int, int] = {}
        self.left: Dict[int, int] = {}
        self.right: Dict[int, int] = {}
        for r, (_, members) in enumerate(rows):
            for i, m in enumerate(members):
                if r > 0:
                    self.up[m] = rows[r - 1][0]
                if r < len(rows) - 1:
                    self.down[m] = rows[r + 1][0]
                if len(members) > 1:
                    if i > 0:
                        self.left[m] = members[i - 1]
                    if i < len(members) - 1:
                        self.right[m] = members[i + 1]

    def nav(self, c: ET.Element, cid: int) -> None:
        if cid in getattr(self, "controls_members", ()):
            # Down from the controls row goes to the first chapter, or straight to
            # the up-next stop with that setting on (Settings > Controls).
            nav(c, self.up.get(cid), None, self.left.get(cid), self.right.get(cid))
            sub(c, "ondown", self.down.get(cid), condition=empty(ids.NEXT_STOP))
            sub(c, "ondown", "SetFocus({})".format(info(ids.NEXT_STOP)), condition=full(ids.NEXT_STOP))
            return
        nav(c, self.up.get(cid), self.down.get(cid), self.left.get(cid), self.right.get(cid))

    def near(self, i: int) -> str:
        """True while page child i can be on the screen: one of the rows around it has the focus."""
        return either(*(focus(b) for f, row in enumerate(self.children) if i in bind.near_rows(self.children, f)
                        for b in row.buttons))

    def page_child(self, page, cid, content_h, top=True, bottom=True, keep_ms=KEEP_MS) -> ET.Element:
        """A page child: content_h plus the look-ahead margins; returns the content group.

        Kodi updates every control of the page on every frame, on screen or
        not, so the content is hidden while the focus is far from it (or
        until it is loaded ahead, ids.LOAD). It stays KEEP_MS longer, while
        the page scrolls away. The outer group is always there, and with it the
        page's layout.

        The first and last child get an empty button that is never hidden: a
        grouplist scrolls to its very top or end when its first or last child
        *that can take the focus* gets it, and with only the near rows switched
        on that could be any row."""
        h = content_h + (M if top else 0) + (M if bottom else 0)
        g = group(page, 0, 0, W, h, cid=cid)
        if not (top and bottom):
            button(g, None, 0, 0, 0, 0)
        i = len(page.findall("control")) - 1
        assert self.children[i].height == content_h
        content = group(g, 0, M if top else 0, W, content_h, visible=either(self.near(i), eq(ids.LOAD, i)))
        keep(content, keep_ms)
        return content

    def build(self) -> ET.Element:
        self.plan_rows()
        root = ET.Element("window")
        sub(root, "defaultcontrol", ids.HERO_BUTTONS, always="true")
        sub(root, "backgroundcolor", "0x" + INK)
        controls = sub(root, "controls")
        fill(controls, 0, 0, W, 1080, INK)
        page = grouplist(controls, ids.PAGE, 0, 0, W, 1080, horizontal=False, gap=-2 * M)
        sub(page, "scrolltime", SCROLL_MS, tween="cubic", easing="out")
        self.hero(page)
        if self.has_finale:
            self.ticker(page)
        self.controls_row(page)
        for ch in self.chapters:
            self.chapter(page, ch)
            for k in range(ch["count"]):
                self.stop(page, self.stops[ch["offset"] + k])
        if self.has_finale:
            self.finale(page)
        self.loading(controls)
        return root

    # -- hero ------------------------------------------------------------------------

    def hero(self, page) -> None:
        s = self.s
        g = self.page_child(page, ids.HERO, ids.HERO_H, top=False)
        H = ids.HERO_H
        image(g, "ui/hero_plain.png", 0, 0, W, H)
        image(g, "ui/halftone_hero.png", 0, 0, W, H, "29FFFFFF", empty(ids.HERO_BACKDROP))
        bd = image(g, info(ids.HERO_BACKDROP), 0, 0, W, H, aspect="scale", aligny="top", fade=400,
                   background=True)
        anim(bd, "WindowOpen", "fade", start=0, end=100, time=1200, tween="cubic", easing="out")
        anim(bd, "WindowOpen", "zoom", start=104, end=100, center="960,300", time=1200, tween="cubic", easing="out")
        image(g, "ui/hero_shade.png", 0, 0, W, H)
        image(g, "ui/grain.png", 0, 0, W, H)
        s.word(g, "wordmark", X0, 60)
        label(g, info(ids.USER), X1 - 600, 56, 600, 40, "font13", MUTED, "right", "center")

        is_empty = eq(ids.HERO_EMPTY, 1)
        not_empty = "!" + is_empty
        has_eps = full(ids.HERO_EPSTEXT)

        # Text column, laid out bottom-up like upstream: it slides down when the
        # episode row is hidden and when a short title leaves room above it.
        TITLE_Y = 316             # title zone 316..546 (960x230 images, text at the bottom)
        META_Y = 546              # cap top
        EPS_Y = 600
        BTN_Y = 636
        col = group(g, 0, 0, W, H)
        cond_anim(col, "!" + has_eps, "slide", end="0,36", time=0)
        top = group(col, 0, 0, W, H)
        self.title_slides(top)
        s.text(top, self.L["eyebrow"], X0, TITLE_Y - 24 - 38 - 40)
        self.hero_tags(top, TITLE_Y - 24 - 38)

        # Title zone: logo, title image, title text, or the route name when nothing is owned.
        image(col, info(ids.HERO_LOGO), X0, TITLE_Y + 4, 640, 193, visible=both(not_empty, full(ids.HERO_LOGO)),
              aspect="keep", align="left", aligny="bottom", fade=300, background=True)
        image(col, info(ids.HERO_TITLE), X0, TITLE_Y, 960, 230,
              visible=both(not_empty, empty(ids.HERO_LOGO), full(ids.HERO_TITLE)))
        label(col, info(ids.HERO_TITLETEXT), X0, TITLE_Y, 960, 230, "font13", FG, "left", "bottom",
              both(not_empty, empty(ids.HERO_LOGO), empty(ids.HERO_TITLE)), wrap=True)
        image(col, self.L["hero_name"], X0, TITLE_Y, 960, 230, visible=is_empty)
        hm = s.words["hero_empty"]
        meta_h = 36
        image(col, info(ids.HERO_META), X0, META_Y - hm["cap_top"], 1200, meta_h, MUTED,
              both(not_empty, full(ids.HERO_META)), aspect="keep", align="left", aligny="top")
        label(col, info(ids.HERO_METATEXT), X0, META_Y - 8, 1200, 40, "font13", MUTED, "left", "center",
              both(not_empty, empty(ids.HERO_META)))
        s.word(col, "hero_empty", X0, META_Y, MUTED, is_empty)

        # Episode bar (series up next). At 0% only the track is drawn: a
        # progress control would still draw a dot of its fill.
        has_fill = eq(ids.HERO_EPSFILL, 1)
        fill(g, X0, EPS_Y, 270, 6, "33FFFFFF", both(not_empty, has_eps, "!" + has_fill))
        eps = ctl(g, "progress", ids.HERO_EPS, X0, EPS_Y, 270, 6, both(not_empty, has_eps, has_fill))
        sub(eps, "texturebg", WHITE_TEX, colordiffuse="33FFFFFF")
        sub(eps, "midtexture", WHITE_TEX, colordiffuse=RED)
        label(g, info(ids.HERO_EPSTEXT), X0 + 290, EPS_Y - 17, 800, 40, "font13", MUTED, "left", "center",
              both(not_empty, has_eps))

        # Buttons.
        row = grouplist(g, ids.HERO_BUTTONS, X0, BTN_Y, 1200, BTN_H, gap=14, visible=not_empty)
        has_next = either(eq(ids.HERO_TAG, "upnext"), eq(ids.HERO_TAG, "continue"))
        b = s.btn(row, ids.BTN_PLAY, s.btn_width(["btn_watch", "btn_resume"], icon=True),
                  [("btn_resume", eq(ids.HERO_PLAY, "resume")), ("btn_watch", "!" + eq(ids.HERO_PLAY, "resume"))],
                  primary=True, icon=True, visible=full(ids.HERO_PLAY))
        self.nav(b, ids.BTN_PLAY)
        b = s.btn(row, ids.BTN_DETAILS, s.btn_width(["btn_details"]), [("btn_details", None)])
        self.nav(b, ids.BTN_DETAILS)
        b = s.btn(row, ids.BTN_ONMAP, s.btn_width(["btn_onmap"]), [("btn_onmap", None)], visible=has_next)
        self.nav(b, ids.BTN_ONMAP)

        self.hero_stats(g)

    def title_slides(self, top) -> None:
        """Keep the tag just above the title: slide eyebrow and tag down by the
        empty space at the top of the featured title image (known per title)."""
        s = self.s
        buckets: Dict[int, List[str]] = {}
        for key in self.L["keys"]:
            tex = s.man["hero_title"].get(key)
            if not tex:
                continue
            dy = s.ink_top(tex) // 4 * 4
            if dy:
                buckets.setdefault(dy, []).append(tex)
        no_logo = empty(ids.HERO_LOGO)
        not_empty = "!" + eq(ids.HERO_EMPTY, 1)
        for dy, texes in sorted(buckets.items()):
            cond = both(not_empty, no_logo, either(*[eq(ids.HERO_TITLE, t) for t in texes]))
            cond_anim(top, cond, "slide", end="0,{}".format(dy), time=0)
        dy = s.ink_top(self.L["hero_name"]) // 4 * 4
        if dy:
            cond_anim(top, eq(ids.HERO_EMPTY, 1), "slide", end="0,{}".format(dy), time=0)

    def hero_tags(self, parent, y) -> None:
        s = self.s
        th = 38
        for key, tag, bg, fg in (("tag_upnext", "upnext", RED, WHITE), ("tag_continue", "continue", RED, WHITE),
                                 ("tag_caughtup", "caughtup", FG, INK)):
            t = s.words[key]
            w = t["w"] - 2 - int(0.16 * 24) + 2 * 16
            grp = group(parent, X0, y, w, th, visible=both("!" + eq(ids.HERO_EMPTY, 1), eq(ids.HERO_TAG, tag)))
            fill(grp, 0, 0, w, th, bg)
            s.text(grp, t, 15, (th - t["cap_h"]) // 2, fg)

    def hero_stats(self, g) -> None:
        s = self.s
        BASE = 822                      # stats baseline
        pct, sign = s.digit_sets["pct"], s.digit_sets["pctsign"]
        row = grouplist(g, None, X0, BASE - pct["cap_top"] - pct["cap_h"], 1100, pct["h"], coords=True)
        s.digits(row, ids.SAGA_PCT, "pct", 3, FG)
        sg = sign["glyphs"]["%"]
        image(row, sg["tex"], 2, s.baseline_offset(pct, sign), sg["w"], sign["h"], MUTED)
        lab_y = pct["cap_top"] + pct["cap_h"] - 30
        label(row, info(ids.SAGA_TEXT), 22, lab_y, 900, 40, "font13", MUTED, "left", "center")
        # N OF M CHARACTERS MET (right).
        met = s.digit_sets["met"]
        mrow = grouplist(g, None, X0, BASE - met["cap_top"] - met["cap_h"], XW, met["h"], align="right",
                         coords=True, visible=eq(ids.MET_SHOW, 1))
        s.digits(mrow, ids.MET_N, "met", 3, FG)
        for t in (self.L["met_of"], s.words["met_label"]):
            image(mrow, t["tex"], 0, s.baseline_offset(met, t), t["w"], t["h"], MUTED)
        # Saga bar: one segment per stop, integer widths, gap 3.
        n = len(self.stops)
        gap = 3
        total = XW - gap * (n - 1)
        base, extra = divmod(total, n)
        x = X0
        for i in range(n):
            w = base + (1 if i < extra else 0)
            p = ids.saga_seg(i)
            is_next = "String.Contains({},_next_)".format(prop(p))
            image(g, info(p), x, BASE + 22, w, 12, visible="!" + is_next)
            image(g, info(p), x - 4, BASE + 18, w + 8, 20, visible=is_next, border=5)
            x += w + gap

    # -- ticker ------------------------------------------------------------------------

    def ticker(self, page) -> None:
        s = self.s
        g = self.page_child(page, ids.TICKER, ids.TICKER_H)
        py, ph = 5, 180
        image(g, "ui/ticker_bg.png", X0, py, XW, ph)
        image(g, "ui/halftone_ticker.png", X0, py, XW, ph, "29" + DOOM[2:])
        image(g, "ui/ticker_fade.png", X0, py, XW, ph)
        image(g, "ui/panel_border.png", X0, py, XW, ph, "4D" + DOOM[2:], border=12)
        lx = X0 + 40
        s.word(g, "final_stop", lx, py + 26, DOOM)
        s.word(g, "ticker_title", lx, py + 56, FG)
        label(g, info(ids.TICKER_DATE), lx, py + 132, 900, 36, "font13", MUTED, "left", "center")
        # Clock: DAYS : HOURS : MINUTES : SECONDS.
        tw, th, sep = 150, 120, 36
        x0 = X1 - 36 - (4 * tw + 3 * sep)
        ty = py + 16
        clock = group(g, 0, 0, W, ids.TICKER_H, visible="!" + eq(ids.CD_OUT, 1))
        cd = s.digit_sets["cd"]
        colon = s.digit_sets["met"]["glyphs"][":"]
        for i, (prefix, word, k) in enumerate(((ids.CD_DAYS, "cd_days", 3), (ids.CD_HOURS, "cd_hours", 2),
                                                (ids.CD_MINUTES, "cd_minutes", 2), (ids.CD_SECONDS, "cd_seconds", 2))):
            x = x0 + i * (tw + sep)
            lead = i == 0
            image(clock, "ui/btn.png", x, ty, tw, th, "B3000000", border=12)
            image(clock, "ui/btn_border.png", x, ty, tw, th, ("8C" if lead else "40") + DOOM[2:], border=12)
            s.number(clock, prefix, "cd", k, x, ty + (th - cd["cap_h"]) // 2, tw, "center", DOOM if lead else FG)
            s.word(clock, word, x + tw // 2, ty + th + 12, MUTED, align="center")
            if i < 3:
                mh = s.digit_sets["met"]["h"]
                image(clock, colon["tex"], x + tw + (sep - colon["w"]) // 2, ty + 18 + (th - mh) // 2 - 18,
                      colon["w"], mh, DIM)
        out = s.words["out_now"]
        s.text(g, out, X1 - 40, py + (ph - out["cap_h"]) // 2, DOOM, eq(ids.CD_OUT, 1), align="right")

    # -- route tabs and playlist -----------------------------------------------------------

    def controls_row(self, page) -> None:
        s = self.s
        g = self.page_child(page, ids.CONTROLS, ids.CONTROLS_H)
        ry, rh = 24, 80
        fill(g, X0, ry + rh, XW, 1, LINE)
        row = grouplist(g, ids.CONTROLS_ROW, X0, ry, XW, rh, gap=10)
        sub(row, "defaultcontrol", ids.TAB_BASE + self.route_index, always="false")
        used = 0
        bh = 72
        for i, rid in enumerate(s.route_ids):
            lay = s.layouts[rid]
            name, count = lay["tab"], lay["tab_count"]
            pad = 22
            w = pad + name["w"] + 12 + count["w"] + pad
            cid = ids.TAB_BASE + i
            active = rid == self.rid
            tg = group(row, 0, 0, w, rh)
            b = button(tg, cid, 0, 0, w, bh, "ui/btn.png", None, FG)
            self.nav(b, cid)
            cy = (bh - name["cap_h"]) // 2
            colour = FG if active else DIM
            self.s.text(tg, name, pad - 1, cy, colour, "!" + focus(cid))
            self.s.text(tg, name, pad - 1, cy, INK, focus(cid))
            oy = s.baseline_offset(name, count)
            cx = pad + name["w"] + 12 - 1
            image(tg, count["tex"], cx, cy - name["cap_top"] + oy, count["w"], count["h"],
                  MUTED if active else DIM, "!" + focus(cid))
            image(tg, count["tex"], cx, cy - name["cap_top"] + oy, count["w"], count["h"], INK, focus(cid))
            if active:
                fill(tg, pad, rh - 4, w - 2 * pad, 3, RED)
            used += w + 10
        prw = s.btn_width(["btn_playroute"])
        pw = s.btn_width(["btn_save", "btn_update", "btn_saving"])
        ow = s.btn_width(["btn_options"])
        spacer = XW - used - prw - 10 - pw - 10 - ow - 10
        if spacer > 0:
            image(row, "", 0, 0, spacer, rh)
        # PLAY ROUTE (hidden when nothing on the route is owned; a blank of its
        # width keeps the buttons right-aligned).
        owned = "!" + eq(ids.HERO_EMPTY, 1)
        image(row, "", 0, 0, prw, rh, visible=eq(ids.HERO_EMPTY, 1))
        b = s.btn(row, ids.BTN_PLAYROUTE, prw, [("btn_playroute", None)], h=bh, visible=owned)
        self.nav(b, ids.BTN_PLAYROUTE)
        b = s.btn(row, ids.BTN_PLAYLIST, pw, [("btn_update", eq(ids.PL_STATE, "update")),
                                               ("btn_saving", eq(ids.PL_STATE, "saving")),
                                               ("btn_save", "!" + either(eq(ids.PL_STATE, "update"),
                                                                         eq(ids.PL_STATE, "saving")))],
                  h=bh)
        self.nav(b, ids.BTN_PLAYLIST)
        b = s.btn(row, ids.BTN_OPTIONS, ow, [("btn_options", None)], h=bh)
        self.nav(b, ids.BTN_OPTIONS)
        label(g, info(ids.PL_NOTE), X0, ry + rh + 12, XW, 36, "font12", MUTED, "right", "center")

    # -- chapter header ----------------------------------------------------------------

    def chapter(self, page, ch) -> None:
        s = self.s
        c = ch["c"]
        has_faces = ch["debuts"] > 0
        content_h = ids.CHAPTER_H if has_faces else ids.CHAPTER_PLAIN_H
        g = self.page_child(page, ids.chapter_group(c), content_h, keep_ms=KEEP_MS + FREE_MS)
        px, py, pw, ph = X0, 20, XW, content_h - 40
        scene = ids.ch(c, "scene")
        image(g, "ui/chapter_plain.png", px, py, pw, ph)
        image(g, "ui/halftone_chapter.png", px, py, pw, ph, "29FFFFFF")
        # The page's largest images. Kodi frees the texture of an image that
        # hides by its own condition, but not of one in a hidden group: so the
        # backdrop has the condition too, and goes before the group does.
        backdrop = image(g, info(scene), px, py, pw, ph, aspect="scale", aligny="top", fade=300, background=True,
                         visible=self.near(len(page.findall("control")) - 1))
        keep(backdrop, KEEP_MS)
        image(g, "ui/chapter_shade.png", px, py, pw, ph, visible=full(scene))
        image(g, "ui/panel_border.png", px, py, pw, ph, LINE, border=12)
        lx = px + 60
        s.word(g, "chnum_%02d" % (c + 1), lx, py + 76, RED)
        s.word(g, "ch_" + self.slug(ch["title"]), lx, py + 118, FG)
        # Facts: years ▪ N TITLES ▪ (static image) + owned ▪ watched.
        facts = ch["facts"]
        fy = py + 292
        row = grouplist(g, None, lx, fy - facts["cap_top"], 1500, facts["h"], coords=True)
        image(row, facts["tex"], 0, 0, facts["w"], facts["h"])
        done = eq(ids.ch(c, "done"), 1)
        s.digits(row, ids.ch(c, "owned"), "facts", 2, MUTED)
        for key in ("f_owned",):
            t = s.words[key]
            image(row, t["tex"], 0, s.baseline_offset(facts, t), t["w"], t["h"], MUTED)
        sq = s.words["f_sq"]
        image(row, sq["tex"], 0, facts["cap_top"] - 4, sq["w"], sq["h"])
        for colour, cond in ((MUTED, "!" + done), (FG, done)):
            s.digits(row, ids.ch(c, "watched"), "facts", 2, colour, cond)
            t = s.words["f_watched"]
            image(row, t["tex"], 0, s.baseline_offset(facts, t), t["w"], t["h"], colour, cond)
        cid = ids.chapter_faces(c) if has_faces else ids.chapter_button(c)
        if has_faces:
            s.word(g, "introducing", lx, py + 366, MUTED)
            lst = s.faces_list(g, cid, lx, py + 396, pw - 120, 300, 300, True)
            self.nav(lst, cid)
        else:
            b = button(g, cid, px, py, pw, ph, "ui/btn_focus.png", None, WHITE)
            self.nav(b, cid)

    @staticmethod
    def slug(text: str) -> str:
        import re
        s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
        return s or "x"

    # -- one stop on the road --------------------------------------------------------------

    def stop(self, page, st) -> None:
        s = self.s
        n = st["i"]
        g = self.page_child(page, ids.stop_group(n), ids.STOP_H)
        image(g, info(ids.stop(n, "road")), st["road_x"], 0, st["road_w"], ids.STOP_H)
        status = ids.stop(n)
        is_ = {k: eq(status, k) for k in ("missing", "owned", "inprogress", "watched")}
        nxt = eq(ids.stop(n, "next"), 1)
        bid = ids.stop_button(n)
        foc = focus(bid)
        red = either(is_["inprogress"], nxt)
        tw, th = road.TILE_W, road.TILE_H
        cx = int(round(st["x"]))
        tile = group(g, cx - tw // 2, (ids.STOP_H - th) // 2, tw, th)
        cond_anim(tile, "true", "rotate", end=-st["tilt"], center="auto")
        cond_anim(tile, nxt, "zoom", end=112, center="auto", time=200, tween="cubic", easing="out")
        cond_anim(tile, foc, "zoom", end=106, center="auto", time=150, tween="cubic", easing="out")
        image(tile, "ui/shadow_tile.png", -40, -40, tw + 80, th + 80)
        image(tile, "ui/card.png", 0, 0, tw, th)
        # Poster inset 2px so the frame's anti-aliased edge never shows poster colour outside it.
        poster = info(ids.stop(n, "poster"))
        image(tile, poster, 2, 2, tw - 4, th - 4, visible="!" + is_["missing"], aspect="scale",
              diffuse="ui/mask_tile.png", fade=200, background=True)
        image(tile, poster, 2, 2, tw - 4, th - 4, "FF707070", is_["missing"], aspect="scale",
              diffuse="ui/mask_tile.png", fade=200, background=True)
        image(tile, "ui/dots_tile.png", 0, 0, tw, th, visible=is_["missing"])
        image(tile, "ui/lock.png", (tw - 64) // 2, (th - 64) // 2, 64, 64, visible=is_["missing"])
        image(tile, "ui/shade_tile.png", 0, 0, tw, th, visible="!" + is_["missing"])
        bar, has_fill = eq(ids.stop(n, "eps"), 1), eq(ids.stop(n, "fill"), 1)
        fill(tile, 0, th - 6, tw, 6, "B3000000", both(bar, "!" + has_fill))   # 0%: the track only
        p = ctl(tile, "progress", ids.stop_progress(n), 0, th - 6, tw, 6, both(bar, has_fill))
        sub(p, "texturebg", WHITE_TEX, colordiffuse="B3000000")
        sub(p, "midtexture", WHITE_TEX, colordiffuse=RED)
        image(tile, "ui/frame_missing.png", 0, 0, tw, th, visible=both(is_["missing"], "!" + nxt, "!" + foc))
        image(tile, "ui/frame_owned.png", 0, 0, tw, th, visible=both(is_["owned"], "!" + nxt, "!" + foc))
        image(tile, "ui/frame_watched.png", 0, 0, tw, th, visible=both(is_["watched"], "!" + nxt, "!" + foc))
        image(tile, "ui/frame_red.png", 0, 0, tw, th, visible=both(red, "!" + foc))
        image(tile, "ui/frame_focus.png", 0, 0, tw, th, visible=foc)
        image(tile, "ui/seal.png", tw - 2 - 22, 2 - 22, 44, 44, visible=is_["watched"])
        rib = group(tile, 0, -31, tw, 28, visible=nxt)
        fill(rib, 0, 0, tw, 28, RED)
        for key, cond in (("ribbon_continue", is_["inprogress"]), ("ribbon_upnext", "!" + is_["inprogress"])):
            t = s.words[key]
            s.text(rib, t, tw / 2.0 + 0.18 * 18 / 2, (28 - t["cap_h"]) // 2, WHITE, cond, align="center")
        b = button(tile, bid, 0, 0, tw, th)
        self.nav(b, bid)
        self.stop_label(g, st, is_, red, nxt)

    def stop_label(self, g, st, is_, red, nxt) -> None:
        s = self.s
        lab = st["label"]
        meta = s.man["meta"][st["key"]]
        L = lab["lines"]
        lh = lab["lh"]
        gap_meta = 22                                    # last title baseline -> meta cap top
        block = lab["cap_h"] + (L - 1) * lh + gap_meta + meta["cap_h"]
        cap0 = (ids.STOP_H - block) // 2                 # cap top of the first title line
        cx = int(round(st["x"]))
        edge = road.TILE_W // 2 + road.LABEL_GAP
        if st["left"]:
            x = cx - edge - lab["w"]
        else:
            x = cx + edge
        y = cap0 - lab["cap_top"]
        image(g, lab["tex"], x, y, lab["w"], lab["h"], FG, "!" + is_["missing"])
        image(g, lab["tex"], x, y, lab["w"], lab["h"], DIM, is_["missing"])
        my = cap0 + lab["cap_h"] + (L - 1) * lh + gap_meta - meta["cap_top"]
        row = grouplist(g, None, x, my, lab["w"], meta["h"], align="right" if st["left"] else None)
        image(row, meta["tex"], 0, 0, meta["w"], meta["h"], MUTED, "!" + red)
        image(row, meta["tex"], 0, 0, meta["w"], meta["h"], RED, red)
        for key, colour, cond in (
                ("st_watched", MUTED, is_["watched"]),
                ("st_owned", MUTED, both(is_["owned"], "!" + nxt)),
                ("st_owned", RED, both(is_["owned"], nxt)),
                ("st_inProgress", RED, is_["inprogress"]),
                ("st_missing", MUTED, is_["missing"])):
            t = s.words[key]
            image(row, t["tex"], 0, 0, t["w"], t["h"], colour, cond)

    # -- finale ------------------------------------------------------------------------------

    def finale(self, page) -> None:
        s = self.s
        # Last child: no bottom margin, so scrolling to the end shows the whole panel.
        g = self.page_child(page, ids.FINALE, ids.FINALE_H, bottom=False)
        px, py, pw, ph = X0, 20, XW, ids.FINALE_H - 40
        cx = W // 2
        fill(g, px, py, pw, ph, "FF07130D")
        image(g, info(ids.FIN_BG), px, py, pw, ph, "C7FFFFFF", aspect="scale", aligny="top", fade=400,
              background=True)
        image(g, "ui/finale_glow.png", px, py, pw, ph)
        image(g, "ui/halftone_finale.png", px, py, pw, ph, "29" + DOOM[2:])
        image(g, "ui/finale_shade.png", px, py, pw, ph)
        s.word(g, "road_ends", cx + 3, py + 230, DOOM, align="center")
        s.word(g, "fin_title", cx, py + 266, FG, align="center")
        # "11 DAYS · IN THEATERS DEC 18, 2026"
        when = s.words["fin_when"]
        wd = s.digit_sets["when"]
        wy = py + 450
        row = grouplist(g, None, px, wy - wd["cap_top"], pw, wd["h"], align="center", coords=True)
        s.digits(row, ids.FIN_DAYS, "when", 3, DOOM)
        for key, word in (("fin_days", "days"), ("fin_day", "day")):
            t = s.words[key]
            image(row, t["tex"], 0, s.baseline_offset(wd, t), t["w"], t["h"], MUTED,
                  both(full(ids.FIN_DAYS + ".d0"), eq(ids.FIN_DAYWORD, word)))
        image(row, when["tex"], 0, s.baseline_offset(wd, when), when["w"], when["h"], MUTED)
        has_face = either(full(ids.FIN_FACE), full(ids.FIN_NAME), full(ids.FIN_NAMETEXT))
        s.word(g, "introducing", cx + 3, py + 520, MUTED, has_face, align="center")
        fs = 180
        fy = py + 552
        image(g, "ui/mask_circle.png", cx - fs // 2, fy, fs, fs, "FF0B1A12", full(ids.FIN_FACE))
        image(g, info(ids.FIN_FACE), cx - fs // 2, fy, fs, fs, aspect="scale", diffuse="ui/mask_circle.png",
              fade=300, background=True)
        image(g, "ui/ring.png", cx - fs // 2 - 6, fy - 6, fs + 12, fs + 12, "8C" + DOOM[2:], full(ids.FIN_FACE))
        ny = fy + fs + 24
        if "fin_name" in s.words:
            s.word(g, "fin_name", cx, ny, DOOM, full(ids.FIN_NAME), align="center")
        else:
            image(g, info(ids.FIN_NAME), cx - 90, ny - 4, 180, 60, DOOM, full(ids.FIN_NAME))
        label(g, info(ids.FIN_NAMETEXT), px, ny - 6, pw, 44, "font13", DOOM, "center", "center",
              both(empty(ids.FIN_NAME), full(ids.FIN_NAMETEXT)))
        label(g, info(ids.FIN_ACTOR), px, ny + 44, pw, 36, "font13", MUTED, "center", "center")
        b = button(g, ids.FINALE_BTN, px, py, pw, ph, "ui/btn_focus.png", "ui/panel_border.png", DOOM, "4D" + DOOM[2:])
        self.nav(b, ids.FINALE_BTN)

    # -- loading overlay ---------------------------------------------------------------------

    def loading(self, controls) -> None:
        s = self.s
        g = group(controls, 0, 0, W, 1080, cid=ids.LOADING, visible="!" + eq(ids.READY, 1))
        anim(g, "Hidden", "fade", start=100, end=0, time=400)
        fill(g, 0, 0, W, 1080, INK)
        s.word(g, "wordmark", X0, 60)
        t = s.word(g, "loading", W // 2, 524, MUTED, align="center")
        anim(t, "Conditional", "fade", start=100, end=35, time=900, pulse="true", condition="true")


# -- detail dialog -------------------------------------------------------------------------

class Detail:
    SX, SY, SW, SH = 120, 130, 1680, 820   # wide enough for five buttons (a watched series)

    def __init__(self, skin: Skin):
        self.s = skin

    def build(self) -> ET.Element:
        s = self.s
        root = ET.Element("window", type="dialog")
        sub(root, "defaultcontrol", ids.D_BUTTONS, always="true")
        controls = sub(root, "controls")
        scrim = image(controls, "ui/scrim.png", 0, 0, W, 1080)
        anim(scrim, "WindowOpen", "fade", start=0, end=100, time=150)
        anim(scrim, "WindowClose", "fade", start=100, end=0, time=150)
        g = group(controls, self.SX, self.SY, self.SW, self.SH)
        anim(g, "WindowOpen", "fade", start=0, end=100, time=200)
        anim(g, "WindowOpen", "slide", start="0,24", end="0,0", time=200, tween="cubic", easing="out")
        anim(g, "WindowClose", "fade", start=100, end=0, time=150)
        status = {k: eq(ids.D_STATUS, k) for k in ("missing", "owned", "inprogress", "watched")}
        nxt = eq(ids.D_NEXT, 1)
        image(g, "ui/sheet.png", 0, 0, self.SW, self.SH, INK2, border=24)
        image(g, info(ids.D_BACKDROP), 0, 0, self.SW, 420, "FF7A7A7A", aspect="scale", aligny="top",
              diffuse="ui/mask_detail.png", fade=300, background=True)
        image(g, "ui/sheet_border.png", 0, 0, self.SW, self.SH, LINE_STRONG, "!" + status["watched"], border=24)
        image(g, "ui/sheet_border.png", 0, 0, self.SW, self.SH, "73" + DOOM[2:], status["watched"], border=24)
        # Poster.
        pxp, pyp, pw, ph = 60, 60, 300, 450
        image(g, "ui/shadow_tile.png", pxp - 80, pyp - 80, pw + 160, ph + 160)
        image(g, "ui/card.png", pxp, pyp, pw, ph)
        poster = info(ids.D_POSTER)
        image(g, poster, pxp, pyp, pw, ph, visible="!" + status["missing"], aspect="scale",
              diffuse="ui/mask_tile.png", fade=200, background=True)
        image(g, poster, pxp, pyp, pw, ph, "FF707070", status["missing"], aspect="scale",
              diffuse="ui/mask_tile.png", fade=200, background=True)
        image(g, "ui/dots_tile.png", pxp, pyp, pw, ph, visible=status["missing"])
        image(g, "ui/lock.png", pxp + (pw - 96) // 2, pyp + (ph - 96) // 2, 96, 96, visible=status["missing"])
        image(g, "ui/frame_owned.png", pxp, pyp, pw, ph, visible="!" + status["missing"])
        image(g, "ui/frame_missing.png", pxp, pyp, pw, ph, visible=status["missing"])
        # Right column.
        cx0 = 410
        colw = self.SW - cx0 - 60
        top = group(g, 0, 0, self.SW, self.SH)
        self.title_slides(top)
        self.pill(top, cx0, 60, status, nxt)
        scale = 0.8
        tw, th = int(960 * scale), int(230 * scale)
        ty = 104
        image(g, info(ids.D_TITLE), cx0, ty, tw, th, visible=full(ids.D_TITLE))
        label(g, info(ids.D_TITLETEXT), cx0, ty, colw, th, "font13", FG, "left", "bottom", empty(ids.D_TITLE),
              wrap=True)
        my = ty + th + 22
        image(g, info(ids.D_META), cx0, my - 4, colw, 36, MUTED, full(ids.D_META), aspect="keep", align="left",
              aligny="top")
        label(g, info(ids.D_METATEXT), cx0, my - 8, colw, 40, "font13", MUTED, "left", "center", empty(ids.D_META))
        # Status line, or in its place the episode bar with its text ("2 of 6
        # episodes watched"; the status line is empty then, so nothing repeats).
        label(g, info(ids.D_STATUSLINE), cx0, my + 40, colw, 40, "font13", FG, "left", "center",
              full(ids.D_STATUSLINE))
        ey = my + 57
        has_eps, has_fill = full(ids.D_EPSTEXT), eq(ids.D_EPSFILL, 1)
        fill(g, cx0, ey, 360, 6, "14FFFFFF", both(has_eps, "!" + has_fill))   # 0%: the track only
        eps = ctl(g, "progress", ids.D_EPS, cx0, ey, 360, 6, both(has_eps, has_fill))
        sub(eps, "texturebg", WHITE_TEX, colordiffuse="14FFFFFF")
        sub(eps, "midtexture", WHITE_TEX, colordiffuse=AMBER)
        label(g, info(ids.D_EPSTEXT), cx0 + 380, ey - 17, colw - 380, 40, "font13", FG, "left", "center", has_eps)
        row = grouplist(g, ids.D_BUTTONS, cx0, my + 104, colw, BTN_H, gap=14)
        play_keys = [("btn_resume", eq(ids.D_PLAY_LABEL, "resume")), ("btn_again", eq(ids.D_PLAY_LABEL, "again")),
                     ("btn_watch", eq(ids.D_PLAY_LABEL, "watch"))]
        faces = eq(ids.D_INTRO, 1)
        owned = full(ids.D_PLAY_LABEL)
        order = [ids.D_PLAY, ids.D_EPISODES, ids.D_PLAYROUTE, ids.D_MORE, ids.D_CLOSE]

        def side(cid):
            i = order.index(cid)
            return {"left": order[i - 1] if i > 0 else None, "right": order[i + 1] if i < len(order) - 1 else None}

        b = s.btn(row, ids.D_PLAY, s.btn_width([k for k, _ in play_keys], icon=True), play_keys, primary=True,
                  icon=True, visible=owned)
        nav(b, **side(ids.D_PLAY))
        b = s.btn(row, ids.D_EPISODES, s.btn_width(["btn_episodes"]), [("btn_episodes", None)],
                  visible=eq(ids.D_TV, 1))
        nav(b, **side(ids.D_EPISODES))
        b = s.btn(row, ids.D_PLAYROUTE, s.btn_width(["btn_routehere"]), [("btn_routehere", None)], visible=owned)
        nav(b, **side(ids.D_PLAYROUTE))
        b = s.btn(row, ids.D_MORE, s.btn_width(["btn_options"]), [("btn_options", None)], visible=owned)
        nav(b, **side(ids.D_MORE))
        b = s.btn(row, ids.D_CLOSE, s.btn_width(["btn_close"]), [("btn_close", None)])
        nav(b, **side(ids.D_CLOSE))
        widest = (s.btn_width([k for k, _ in play_keys], icon=True) + s.btn_width(["btn_episodes"])
                  + s.btn_width(["btn_routehere"]) + s.btn_width(["btn_options"]) + s.btn_width(["btn_close"]) + 4 * 14)
        assert widest <= colw, "detail buttons need {} px, the column has {}".format(widest, colw)
        # Characters introduced: not focusable (no control navigates to it).
        # Every one of them debuts in this title, so there is nothing to open.
        s.word(g, "introducing", pxp, 566, MUTED, faces)
        s.faces_list(g, ids.D_FACES, pxp - 30, 590, self.SW - 2 * pxp + 60, 224, 224, False, up=ids.D_BUTTONS,
                     visible=faces)
        return root

    def pill(self, parent, x, y, status, nxt) -> None:
        s = self.s
        h = 40
        variants = (
            ("tag_continue", RED, both(nxt, status["inprogress"])),
            ("tag_upnext", RED, both(nxt, "!" + status["inprogress"])),
            ("st_watched", DOOM, both("!" + nxt, status["watched"])),
            ("st_inProgress", AMBER, both("!" + nxt, status["inprogress"])),
            ("st_owned", MUTED, both("!" + nxt, status["owned"])),
            ("st_missing", MUTED, both("!" + nxt, status["missing"])),
        )
        for key, colour, cond in variants:
            t = s.words[key]
            w = t["w"] + 2 * 18
            pg = group(parent, x, y, w, h, visible=cond)
            image(pg, "ui/pill.png", 0, 0, w, h, "2E" + colour[2:], border=20)
            s.text(pg, t, 18, (h - t["cap_h"]) // 2, colour)

    def title_slides(self, top) -> None:
        s = self.s
        buckets: Dict[int, List[str]] = {}
        for key, tex in s.man["hero_title"].items():
            dy = max(0, int(s.ink_top(tex) * 0.8) - 24) // 4 * 4
            if dy:
                buckets.setdefault(dy, []).append(tex)
        for dy, texes in sorted(buckets.items()):
            cond_anim(top, either(*[eq(ids.D_TITLE, t) for t in texes]), "slide", end="0,{}".format(dy), time=0)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--route", action="append", help="only these routes (default: all)")
    args = ap.parse_args()
    skin = Skin()
    for rid in args.route or skin.route_ids:
        root = Home(skin, rid).build()
        name = "script-doomsday-home-{}.xml".format(rid)
        skin.write(root, name)
        print("{}: {} controls".format(name, skin.count))
    skin.write(Detail(skin).build(), "script-doomsday-detail.xml")
    print("script-doomsday-detail.xml: {} controls".format(skin.count))


if __name__ == "__main__":
    main()
