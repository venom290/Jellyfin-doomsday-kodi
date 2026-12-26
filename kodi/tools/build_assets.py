#!/usr/bin/env python3
"""Build the add-on's generated media and per-route layouts.

    python3 kodi/tools/build_assets.py [--pack packs/mcu.json]

Writes, under kodi/script.doomsday/resources/:
  skins/Default/media/{ui,t,d,road}/...   textures, text images, digit sprites, road strips
  skins/Default/media/manifest.json       what Python needs to look up at runtime
  layout/<route>.json                     every stop, chapter and text image per route

Nothing here is studio art: every pixel is drawn from code and the OFL font.
Run gen_skin.py afterwards to write the window XML from the layouts.
"""

import argparse
import hashlib
import json
import math
import os
import random
import re
import shutil
import sys
from typing import Any, Dict, List, Tuple

from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
ADDON = os.path.join(ROOT, "kodi", "script.doomsday")
LISTS_ADDON = os.path.join(ROOT, "kodi", "plugin.video.doomsday")  # Doomsday Lists
RES = os.path.join(ADDON, "resources")
MEDIA = os.path.join(RES, "skins", "Default", "media")
LAYOUT = os.path.join(RES, "layout")
sys.path.insert(0, os.path.join(RES, "lib"))
sys.path.insert(0, HERE)

from doomsday.core import logic, road  # noqa: E402
from doomsday.core.models import NodeState  # noqa: E402
import textimg as T  # noqa: E402

# Design tokens (app.css)
INK = (10, 10, 11)
INK2 = (17, 17, 19)
INK3 = (25, 25, 28)
FG = (245, 245, 244)
MUTED = (163, 163, 160)
DIM = (100, 100, 95)
RED = (230, 36, 41)
DOOM = (92, 227, 154)

# Text styles: (weight, px, tracking em)
S = {
    "wordmark": (800, 40, 0.18),
    "eyebrow": (700, 26, 0.2),
    "tag": (800, 24, 0.16),
    "hero_meta": (700, 30, 0.08),
    "btn": (800, 30, 0.06),
    "met_of": (700, 30, 0.1),
    "kicker": (800, 22, 0.3),
    "ticker_title": (800, 84, 0.0),
    "cd_label": (700, 19, 0.2),
    "tab": (800, 32, 0.04),
    "tab_count": (700, 22, 0.06),
    "ch_num": (800, 24, 0.25),
    "ch_title": (800, 180, 0.0),
    "facts": (700, 28, 0.1),
    "name": (800, 26, 0.02),
    "stop_title": (800, 34, 0.01),
    "stop_meta": (700, 21, 0.1),
    "ribbon": (800, 18, 0.18),
    "fin_title": (800, 190, 0.0),
    "fin_when": (700, 30, 0.1),
    "fin_name": (800, 42, 0.02),
    "msg_title": (800, 96, 0.0),
}

HERO_TITLE_BOX = (960, 230)
NAME_W = 180
DIGIT_SETS = {
    # name: (weight, px)
    "cd": (800, 96),
    "pct": (800, 80),
    "pctsign": (800, 40),
    "met": (800, 62),
    "facts": (700, 28),
    "when": (800, 30),
}


def rel(*parts: str) -> str:
    return "/".join(parts)


def out(path_rel: str) -> str:
    return os.path.join(MEDIA, *path_rel.split("/"))


def slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s or "x"


class Builder:
    def __init__(self, pack: dict):
        self.pack = pack
        self.nodes = {n["key"]: n for n in pack["nodes"]}
        self.manifest: Dict = {"pack": pack["id"], "hero_title": {}, "hero_meta": {}, "meta": {}, "name": {},
                               "digits": {}, "words": {}, "routes": {}}
        self.texts: Dict[str, Tuple[int, int]] = {}

    # -- helpers ---------------------------------------------------------------

    def text(self, path_rel: str, lines, style: str, **kw) -> Dict:
        weight, size, tracking = S[style]
        r = T.render(lines, size, weight, tracking, **kw)
        T.save(r.image, out(path_rel))
        w, h = r.size
        return {"tex": path_rel, "w": w, "h": h, "cap_top": r.cap_top, "cap_h": r.cap_h, "lh": r.line_h,
                "lines": r.lines}

    def word(self, key: str, text: str, style: str, **kw) -> Dict:
        info = self.text(rel("t", "w", key + ".png"), [text], style, **kw)
        self.manifest["words"][key] = info
        return info

    # -- static textures ---------------------------------------------------------

    def textures(self) -> None:
        ui = lambda name: out(rel("ui", name))  # noqa: E731
        os.makedirs(os.path.join(MEDIA, "ui"), exist_ok=True)
        Image.new("RGBA", (8, 8), (255, 255, 255, 255)).save(ui("white.png"))

        tw, th = road.TILE_W, road.TILE_H
        rad = 7
        ss = 4

        def rrect(w, h, r, fill=None, outline=None, width=0, dash=None, scale=ss, pad=0):
            W, H = (w + 2 * pad) * scale, (h + 2 * pad) * scale
            im = Image.new("RGBA", (W, H), (255, 255, 255, 0))
            d = ImageDraw.Draw(im)
            box = [pad * scale + width * scale / 2.0, pad * scale + width * scale / 2.0,
                   (pad + w) * scale - width * scale / 2.0 - 1, (pad + h) * scale - width * scale / 2.0 - 1]
            if fill:
                d.rounded_rectangle([pad * scale, pad * scale, (pad + w) * scale - 1, (pad + h) * scale - 1],
                                    r * scale, fill=fill)
            if outline and not dash:
                d.rounded_rectangle(box, r * scale, outline=outline, width=int(width * scale))
            if outline and dash:
                full = Image.new("RGBA", (W, H), (255, 255, 255, 0))
                ImageDraw.Draw(full).rounded_rectangle(box, r * scale, outline=outline, width=int(width * scale))
                mask = Image.new("L", (W, H), 0)
                md = ImageDraw.Draw(mask)
                on, off = dash[0] * scale, dash[1] * scale
                # Dash along the perimeter approximately by masking diagonal-free stripes
                # on each side (good enough for a 2px dashed frame).
                for x in range(0, W, on + off):
                    md.rectangle([x, 0, x + on - 1, int((pad + width + 2) * scale)], fill=255)
                    md.rectangle([x, H - int((pad + width + 2) * scale), x + on - 1, H], fill=255)
                for y in range(0, H, on + off):
                    md.rectangle([0, y, int((pad + width + 2) * scale), y + on - 1], fill=255)
                    md.rectangle([W - int((pad + width + 2) * scale), y, W, y + on - 1], fill=255)
                im.paste(full, (0, 0), mask)
            return im.resize((w + 2 * pad, h + 2 * pad), Image.LANCZOS)

        # Poster mask (white inside the rounded rect) and the card behind it.
        rrect(tw, th, rad, fill=(255, 255, 255, 255)).save(ui("mask_tile.png"))
        rrect(tw, th, rad, fill=(20, 20, 22, 255)).save(ui("card.png"))
        # Soft drop shadow, 40px bleed: dy 12, blur 10 (upstream feDropShadow), 70%.
        sh = Image.new("RGBA", (tw + 80, th + 80), (0, 0, 0, 0))
        ImageDraw.Draw(sh).rounded_rectangle([40, 52, 40 + tw, 52 + th], rad, fill=(0, 0, 0, 180))
        sh.filter(ImageFilter.GaussianBlur(12)).save(ui("shadow_tile.png"))
        # Frames: missing (dashed 14%), owned (40%), watched (white 4), red (5), focus (white 5).
        rrect(tw, th, rad, outline=(255, 255, 255, 46), width=2, dash=(6, 6)).save(ui("frame_missing.png"))
        rrect(tw, th, rad, outline=(255, 255, 255, 102), width=2).save(ui("frame_owned.png"))
        rrect(tw, th, rad, outline=(255, 255, 255, 255), width=4).save(ui("frame_watched.png"))
        rrect(tw, th, rad, outline=RED + (255,), width=5).save(ui("frame_red.png"))
        rrect(tw, th, rad, outline=(255, 255, 255, 255), width=5).save(ui("frame_focus.png"))
        # Bottom shade on owned posters (dd-shade: 60% -> 100% black 0 -> .6).
        shade = Image.new("RGBA", (1, 100))
        for y in range(100):
            a = 0 if y < 60 else int(255 * 0.6 * (y - 60) / 40.0)
            shade.putpixel((0, y), (0, 0, 0, a))
        shade.resize((tw, th)).save(ui("shade_tile.png"))
        # Halftone for locked posters (6px grid, r 0.9, black 35%) scaled for TV (8px, r 1.3).
        dots = Image.new("RGBA", (tw * ss, th * ss), (0, 0, 0, 0))
        dd = ImageDraw.Draw(dots)
        for y in range(4 * ss, th * ss, 8 * ss):
            for x in range(4 * ss, tw * ss, 8 * ss):
                dd.ellipse([x - 1.3 * ss, y - 1.3 * ss, x + 1.3 * ss, y + 1.3 * ss], fill=(0, 0, 0, 90))
        dots.resize((tw, th), Image.LANCZOS).save(ui("dots_tile.png"))
        # Lock badge: dark disc, 35% ring, white padlock (upstream r 19 -> 27).
        L = 64 * ss
        lock = Image.new("RGBA", (L, L), (0, 0, 0, 0))
        ld = ImageDraw.Draw(lock)
        c = L / 2.0
        r = 27 * ss
        ld.ellipse([c - r, c - r, c + r, c + r], fill=(10, 10, 11, 200), outline=(255, 255, 255, 90), width=int(2 * ss))
        k = 1.45 * ss
        ld.rounded_rectangle([c - 9 * k, c - 3 * k, c + 9 * k, c + 10 * k], 2 * k, outline=(255, 255, 255, 255),
                             width=int(2.2 * k))
        ld.arc([c - 6 * k, c - 13.5 * k, c + 6 * k, c - 1.5 * k], 180, 360, fill=(255, 255, 255, 255), width=int(2.2 * k))
        ld.line([c - 6 * k, c - 7.5 * k, c - 6 * k, c - 3 * k], fill=(255, 255, 255, 255), width=int(2.2 * k))
        ld.line([c + 6 * k, c - 7.5 * k, c + 6 * k, c - 3 * k], fill=(255, 255, 255, 255), width=int(2.2 * k))
        lock.resize((64, 64), Image.LANCZOS).save(ui("lock.png"))
        # Watched seal: white disc, black ring and tick (r 13 -> 19).
        L2 = 44 * ss
        seal = Image.new("RGBA", (L2, L2), (0, 0, 0, 0))
        sd = ImageDraw.Draw(seal)
        c = L2 / 2.0
        r = 19 * ss
        sd.ellipse([c - r, c - r, c + r, c + r], fill=(255, 255, 255, 255), outline=(0, 0, 0, 255), width=int(3.5 * ss))
        k = 1.45 * ss
        sd.line([(c - 5.5 * k, c), (c - 1.7 * k, c + 4 * k), (c + 5.8 * k, c - 4.5 * k)], fill=(0, 0, 0, 255),
                width=int(3 * k), joint="curve")
        seal.resize((44, 44), Image.LANCZOS).save(ui("seal.png"))
        # Circle mask and rings for portraits (tinted in the skin).
        C = 256
        m = Image.new("L", (C * ss, C * ss), 0)
        ImageDraw.Draw(m).ellipse([0, 0, C * ss - 1, C * ss - 1], fill=255)
        mask = Image.new("RGBA", (C, C), (255, 255, 255, 0))
        mask.putalpha(m.resize((C, C), Image.LANCZOS))
        mask.save(ui("mask_circle.png"))
        for name, wpx in (("ring.png", 6), ("ring_thin.png", 3)):
            ring = Image.new("RGBA", (C * ss, C * ss), (0, 0, 0, 0))
            ImageDraw.Draw(ring).ellipse([wpx * ss / 2, wpx * ss / 2, C * ss - wpx * ss / 2, C * ss - wpx * ss / 2],
                                         outline=(255, 255, 255, 255), width=wpx * ss)
            ring.resize((C, C), Image.LANCZOS).save(ui(name))
        # Rounded panels for 9-slice use (border 12): fill and 1px/2px outline.
        rrect(48, 48, 8, fill=(255, 255, 255, 255)).save(ui("panel.png"))
        rrect(48, 48, 8, outline=(255, 255, 255, 255), width=2).save(ui("panel_border.png"))
        rrect(48, 48, 6, fill=(255, 255, 255, 255)).save(ui("btn.png"))
        rrect(48, 48, 6, outline=(255, 255, 255, 255), width=2).save(ui("btn_border.png"))
        rrect(48, 48, 6, outline=(255, 255, 255, 255), width=4).save(ui("btn_focus.png"))
        rrect(48, 48, 22, fill=(255, 255, 255, 255)).save(ui("sheet.png"))
        rrect(48, 48, 22, outline=(255, 255, 255, 255), width=2).save(ui("sheet_border.png"))
        rrect(40, 40, 20, fill=(255, 255, 255, 255)).save(ui("pill.png"))
        # Play triangle for primary buttons (upstream M4 2.5v11l9-5.5z on a 16 grid).
        P = 32 * ss
        play = Image.new("RGBA", (P, P), (255, 255, 255, 0))
        ImageDraw.Draw(play).polygon([(8 * ss, 5 * ss), (8 * ss, 27 * ss), (26 * ss, 16 * ss)], fill=(255, 255, 255, 255))
        play.resize((32, 32), Image.LANCZOS).save(ui("play.png"))
        # Detail dialog backdrop mask (diffuse): rounded top corners, fading out downwards.
        DW, DH = 1400, 420
        m = Image.new("L", (DW * 2, DH * 2), 0)
        ImageDraw.Draw(m).rounded_rectangle([0, 0, DW * 2 - 1, DH * 4], 22 * 2, fill=255)
        m = m.resize((DW, DH), Image.LANCZOS)
        fade = Image.new("L", (1, DH))
        fade.putdata([255 if y < DH * 0.35 else int(255 * (1 - (y - DH * 0.35) / (DH * 0.65)) ** 1.6) for y in range(DH)])
        alpha = Image.composite(m, Image.new("L", (DW, DH), 0), fade.resize((DW, DH)))
        dmask = Image.new("RGBA", (DW, DH), (255, 255, 255, 0))
        dmask.putalpha(alpha)
        dmask.save(ui("mask_detail.png"), optimize=True)
        # Saga bar segments 16x16 (stretched): fills and the in-progress split.
        def seg(fill_l, fill_r=None, outline=None):
            im = Image.new("RGBA", (16, 16), fill_l)
            if fill_r:
                ImageDraw.Draw(im).rectangle([8, 0, 15, 15], fill=fill_r)
            if outline:
                ImageDraw.Draw(im).rectangle([0, 0, 15, 15], outline=outline, width=3)
            return im
        w08, w32 = (255, 255, 255, 20), (255, 255, 255, 82)
        fg = FG + (255,)
        red = RED + (255,)
        seg(w08).save(ui("seg_missing.png"))
        seg(w32).save(ui("seg_owned.png"))
        seg(red, w32).save(ui("seg_inProgress.png"))
        seg(fg).save(ui("seg_watched.png"))

        # Up next: 20x20 with a 2px red outline 2px outside the fill (upstream outline-offset),
        # drawn by the skin 4px larger than the segment on every side (9-slice border 5).
        def seg_next(fill_l, fill_r=None):
            im = Image.new("RGBA", (20, 20), (0, 0, 0, 0))
            d = ImageDraw.Draw(im)
            d.rectangle([0, 0, 19, 19], outline=red, width=2)
            d.rectangle([4, 4, 15, 15], fill=fill_l)
            if fill_r:
                d.rectangle([10, 4, 15, 15], fill=fill_r)
            return im
        seg_next(w32).save(ui("seg_next_owned.png"))
        seg_next(red, w32).save(ui("seg_next_inProgress.png"))
        # Gradients and grain.
        self.gradients()

    def gradients(self) -> None:
        ui = lambda name: out(rel("ui", name))  # noqa: E731

        def hgrad(w, stops):
            """1-D gradient of RGBA stops [(pos, (r,g,b,a))] across w pixels."""
            row = []
            for x in range(w):
                p = x / float(max(1, w - 1))
                for (p0, c0), (p1, c1) in zip(stops, stops[1:]):
                    if p0 <= p <= p1:
                        t = 0 if p1 == p0 else (p - p0) / (p1 - p0)
                        row.append(tuple(int(round(c0[i] + (c1[i] - c0[i]) * t)) for i in range(4)))
                        break
                else:
                    row.append(stops[-1][1] if p > stops[-1][0] else stops[0][1])
            im = Image.new("RGBA", (w, 1))
            im.putdata(row)
            return im

        def lin(w, h, stops, vertical=False):
            if vertical:
                return hgrad(h, stops).rotate(-90, expand=True).resize((w, h))
            return hgrad(w, stops).resize((w, h))

        def over(a, b):
            return Image.alpha_composite(a, b)

        ink = INK
        # Hero shade, 1920x880.
        W, H = 1920, 880
        a = lin(W, H, [(0, ink + (242,)), (0.38, ink + (184,)), (0.75, ink + (26,)), (1, ink + (26,))])
        b = lin(W, H, [(0, (0, 0, 0, 0)), (0.45, (0, 0, 0, 0)), (0.74, ink + (153,)), (1, ink + (255,))], vertical=True)
        over(a, b).save(ui("hero_shade.png"))
        # Hero without art: ink-3 -> ink.
        lin(16, 256, [(0, INK3 + (255,)), (1, ink + (255,))], vertical=True).save(ui("hero_plain.png"))
        # Chapter shade, 1728x760.
        W, H = 1728, 760
        a = lin(W, H, [(0, ink + (240,)), (0.45, ink + (179,)), (1, ink + (89,))])
        b = lin(W, H, [(0, (0, 0, 0, 0)), (0.4, (0, 0, 0, 0)), (1, ink + (235,))], vertical=True)
        over(a, b).save(ui("chapter_shade.png"))
        lin(W, H, [(0, INK3 + (255,)), (1, ink + (255,))]).save(ui("chapter_plain.png"))
        # Ticker background (green), 1728x170 and its right fade.
        W, H = 1728, 170
        lin(W, H, [(0, (7, 23, 15, 255)), (0.55, (11, 38, 24, 255)), (1, ink + (255,))]).save(ui("ticker_bg.png"))
        lin(W, H, [(0, (0, 0, 0, 0)), (0.3, (0, 0, 0, 0)), (1, ink + (217,))]).save(ui("ticker_fade.png"))
        # Finale shade, 1728x860: dark green fading up from the bottom.
        W, H = 1728, 860
        b = lin(W, H, [(0, (7, 19, 13, 26)), (0.45, (7, 19, 13, 89)), (1, (7, 19, 13, 235))], vertical=True)
        b.save(ui("finale_shade.png"))
        glow = Image.new("RGBA", (192, 96), (0, 0, 0, 0))
        for y in range(96):
            for x in range(192):
                dx = (x - 96) / (0.6 * 192)
                dy = y / (0.8 * 96)
                d = math.sqrt(dx * dx + dy * dy)
                a = max(0.0, 1 - d / 0.7) * 0.16
                glow.putpixel((x, y), DOOM + (int(255 * a),))
        glow.resize((W, H), Image.BILINEAR).save(ui("finale_glow.png"))
        # Halftone dot fields (white; tinted per use): 7px grid, r 1.1-1.6.
        for name, (w, h), step in (("halftone_ticker.png", (1728, 170), 7), ("halftone_finale.png", (1728, 860), 7),
                                   ("halftone_hero.png", (1920, 880), 8), ("halftone_chapter.png", (1728, 760), 7)):
            im = Image.new("RGBA", (w * 2, h * 2), (0, 0, 0, 0))
            dr = ImageDraw.Draw(im)
            for y in range(step, h * 2, step * 2):
                for x in range(step, w * 2, step * 2):
                    dr.ellipse([x - 2.6, y - 2.6, x + 2.6, y + 2.6], fill=(255, 255, 255, 255))
            T.save(im.resize((w, h), Image.LANCZOS), ui(name))
        # Film grain, 960x440 (stretched x2 over the hero).
        rnd = random.Random(7)
        g = Image.new("L", (960, 440))
        g.putdata([rnd.randrange(0, 256) for _ in range(960 * 440)])
        grain = Image.new("RGBA", (960, 440), (255, 255, 255, 0))
        grain.putalpha(g.point(lambda v: int(v * 0.07)))
        grain.save(ui("grain.png"), optimize=True)
        # Scrim for dialogs.
        Image.new("RGBA", (8, 8), (0, 0, 0, 170)).save(ui("scrim.png"))

    # -- digits ----------------------------------------------------------------

    def digits(self) -> None:
        chars = "0123456789"
        for name, (weight, size) in DIGIT_SETS.items():
            f = T.font(weight, size)
            adv = int(math.ceil(max(f.getlength(c) for c in chars))) + int(size * 0.04)
            top, cap_h = T.cap_metrics(weight, size)
            H = T.pad_top(size) + cap_h + T.descent(size)
            info = {"w": adv, "h": H, "cap_top": T.pad_top(size), "cap_h": cap_h, "glyphs": {}}
            for ch in chars + "%:":
                if name == "pctsign" and ch != "%":
                    continue
                gw = adv if ch.isdigit() else int(math.ceil(f.getlength(ch))) + 4
                im = Image.new("RGBA", (gw, H), (255, 255, 255, 0))
                d = ImageDraw.Draw(im)
                x = (gw - f.getlength(ch)) / 2.0
                T.draw_line(d, x, T.pad_top(size) + cap_h, ch, weight, size, 0)
                p = rel("d", name, ("pct" if ch == "%" else "colon" if ch == ":" else ch) + ".png")
                T.save(im, out(p))
                info["glyphs"][ch] = {"tex": p, "w": gw}
            self.manifest["digits"][name] = info

    # -- fixed words -------------------------------------------------------------

    def words(self) -> None:
        w = self.word
        w("wordmark", "DOOMSDAY", "wordmark")
        w("tag_upnext", "UP NEXT", "tag")
        w("tag_continue", "CONTINUE WATCHING", "tag")
        w("tag_caughtup", "YOU’RE CAUGHT UP", "tag")
        for k, t in (("watch", "WATCH"), ("resume", "RESUME"), ("again", "WATCH AGAIN"), ("details", "DETAILS"),
                     ("onmap", "FIND ON MAP"), ("save", "SAVE AS PLAYLIST"), ("update", "UPDATE PLAYLIST"),
                     ("saving", "SAVING…"), ("options", "MORE"), ("close", "CLOSE"), ("episodes", "EPISODES"),
                     ("retry", "TRY AGAIN"), ("signin", "SIGN IN"), ("playroute", "PLAY ROUTE"),
                     ("routehere", "PLAY ROUTE FROM HERE")):
            w("btn_" + k, t, "btn")
        w("final_stop", "THE FINAL STOP", "kicker")
        w("road_ends", "THE ROAD ENDS HERE", "kicker")
        w("introducing", "INTRODUCING", "kicker")
        for k, t in (("days", "DAYS"), ("hours", "HOURS"), ("minutes", "MINUTES"), ("seconds", "SECONDS")):
            w("cd_" + k, t, "cd_label")
        weight, size, tr = S["ticker_title"]
        w("out_now", "OUT NOW", "ticker_title")
        w("ribbon_upnext", "UP NEXT", "ribbon")
        w("ribbon_continue", "CONTINUE", "ribbon")
        w("met_label", "CHARACTERS MET", "met_of")
        w("loading", "LOADING YOUR PATH", "eyebrow")
        w("went_wrong", "SOMETHING WENT WRONG", "msg_title")
        # Meta status words (stop labels), both alignments share one image.
        for st in logic.STATUS_TEXT:
            w("st_" + st, logic.STATUS_TEXT[st].upper(), "stop_meta")
        # Chapter facts pieces.
        w("f_owned", " OWNED", "facts")
        w("f_watched", " WATCHED", "facts")
        sq = Image.new("RGBA", (40, 28), (0, 0, 0, 0))
        top, cap_h = T.cap_metrics(700, 28)
        y = T.pad_top(28) + cap_h - 5 - 4
        ImageDraw.Draw(sq).rectangle([17, y, 22, y + 5], fill=RED + (255,))
        T.save(sq, out("t/w/f_sq.png"), quantize=False)
        self.manifest["words"]["f_sq"] = {"tex": "t/w/f_sq.png", "w": 40, "h": 28}
        w("hero_empty", "NOTHING FROM THIS ROUTE IS IN YOUR LIBRARY YET.", "hero_meta")
        w("fin_days", " DAYS · ", "fin_when")
        w("fin_day", " DAY · ", "fin_when")

    # -- per node, per character -------------------------------------------------

    def per_node(self) -> None:
        for n in self.pack["nodes"]:
            key = n["key"]
            title = n["title"].upper()
            # Hero title: balanced, <= 2 lines, shrinking until it fits the box.
            for size in range(128, 56, -4):
                lines = T.balanced(title, 800, size, 0.0, HERO_TITLE_BOX[0] - 4, 2)
                block = T.pad_top(size) + T.cap_metrics(800, size)[1] + T.descent(size)
                if lines and block + (len(lines) - 1) * int(size * 0.9) <= HERO_TITLE_BOX[1]:
                    break
            r = T.render(lines, size, 800, 0.0, line_height=int(size * 0.9), width=HERO_TITLE_BOX[0],
                         height=HERO_TITLE_BOX[1], valign="bottom")
            p = rel("t", "hero", key + ".png")
            T.save(r.image, out(p))
            self.manifest["hero_title"][key] = p
            # Hero meta line: "2021 · PHASE FOUR · SEASON 1".
            ns = NodeState.from_json({"Key": key, "Title": n["title"], "Year": n["year"], "Type": n["type"],
                                      "Tmdb": n["tmdb"], "Group": n.get("group"), "Seasons": n.get("seasons")})
            info = self.text(rel("t", "hmeta", key + ".png"), [logic.hero_meta(ns).upper().replace("  ", " ")],
                             "hero_meta")
            self.manifest["hero_meta"][key] = info["tex"]
            # Stop meta, static part: "2008 · " or "2021 · SERIES · ".
            static = "{}{} · ".format(n["year"], " · SERIES" if n["type"] == "tv" else "")
            info = self.text(rel("t", "meta", key + ".png"), [static], "stop_meta")
            self.manifest["meta"][key] = info
            for c in n.get("introduces") or []:
                self.name(c["name"])
        for c in self.pack.get("finale", {}).get("introduces") or []:
            self.name(c["name"])

    def name(self, name: str) -> None:
        if name in self.manifest["name"]:
            return
        weight, size, tr = S["name"]
        lines = T.fit_lines(name.upper(), weight, size, tr, NAME_W - 4, 2) or [name.upper()]
        r = T.render(lines, size, weight, tr, line_height=size, align="center", width=NAME_W,
                     height=T.pad_top(size) + T.cap_metrics(weight, size)[1] + size + T.descent(size))
        p = rel("t", "name", slug(name) + ".png")
        T.save(r.image, out(p))
        self.manifest["name"][name] = p

    # -- per route layout --------------------------------------------------------

    def routes(self) -> None:
        os.makedirs(LAYOUT, exist_ok=True)
        pack = self.pack
        fin = pack.get("finale")
        # Finale text (per pack).
        if fin:
            self.manifest["words"]["ticker_title"] = self.text("t/fin/ticker_title.png", [fin["title"].upper()],
                                                                "ticker_title")
            self.manifest["words"]["fin_title"] = self.text("t/fin/title.png", [fin["title"].upper()], "fin_title")
            from doomsday.core.countdown import format_date
            if fin.get("introduces"):
                # The finale face's name at finale size (the skin shows it when fin.name is set).
                self.word("fin_name", fin["introduces"][0]["name"].upper(), "fin_name")
            self.manifest["words"]["fin_when"] = self.text(
                "t/fin/when.png", ["IN THEATERS " + format_date(fin["releaseDate"]).upper()], "fin_when")
        n_chapters_max = 0
        for rid, route in pack["routes"].items():
            keys = route["keys"]
            groups = [self.nodes[k].get("group") for k in keys]
            chs = logic.chapter_keys(groups)
            n_chapters_max = max(n_chapters_max, len(chs))
            layout = self.route_layout(rid, route, keys, chs, bool(fin))
            with open(os.path.join(LAYOUT, rid + ".json"), "w") as f:
                json.dump(layout, f, indent=1)
            self.manifest["routes"][rid] = {"name": route["name"], "count": len(keys)}
        for i in range(n_chapters_max):
            self.word("chnum_%02d" % (i + 1), "CHAPTER %02d" % (i + 1), "ch_num")
        titles = {(n.get("group") or logic.DEFAULT_GROUP) for n in pack["nodes"]} | {logic.DEFAULT_GROUP}
        for t in sorted(titles):
            weight, size, tr = S["ch_title"]
            self.manifest["words"]["ch_" + slug(t)] = self.text(rel("t", "ch", slug(t) + ".png"), [t.upper()],
                                                                 "ch_title", line_height=int(size * 0.84))

    def route_layout(self, rid: str, route: dict, keys: List[str], chs, has_finale: bool) -> Dict:
        pack = self.pack
        # Eyebrow: "PACK / ROUTE" with a red slash.
        weight, size, tr = S["eyebrow"]
        muted = MUTED + (255,)
        runs = [[(pack["name"].upper() + " ", muted), ("/", RED + (255,)), (" " + route["name"].upper(), muted)]]
        eyebrow = self.text(rel("t", "r", rid, "eyebrow.png"), [""], "eyebrow", runs=runs,
                            width=int(T.line_width(pack["name"].upper() + " / " + route["name"].upper(), weight,
                                                   size, tr)) + 4)
        tab = self.text(rel("t", "r", rid, "tab.png"), [route["name"].upper()], "tab")
        hero_name = T.render([route["name"].upper()], 112, 800, 0.0, width=HERO_TITLE_BOX[0], height=HERO_TITLE_BOX[1],
                             valign="bottom")
        T.save(hero_name.image, out(rel("t", "r", rid, "hero_name.png")))
        tab_count = self.text(rel("t", "r", rid, "tab_count.png"), [str(len(keys))], "tab_count")
        debuts = sum(len(self.nodes[k].get("introduces") or []) for k in keys)
        met_of = self.text(rel("t", "r", rid, "met_of.png"), [" OF {} ".format(debuts)], "met_of")
        stops = []
        weight, size, tr = S["stop_title"]
        for i, key in enumerate(keys):
            n = self.nodes[key]
            left = road.label_left(i)
            room = int(road.label_room(i))
            max_chars = max(9, int(room / (11.0 * size / 23.0)))
            lines = [l.upper() for l in road.wrap(n["title"], max_chars)]
            # Upstream wraps by characters; make sure the pixels fit too.
            while any(T.line_width(l, weight, size, tr) > room for l in lines) and max_chars > 9:
                max_chars -= 1
                lines = [l.upper() for l in road.wrap(n["title"], max_chars)]
            label = self.text(rel("t", "s", rid, key + ".png"), lines, "stop_title", line_height=size,
                              align="right" if left else "left", width=room)
            stops.append({"i": i, "key": key, "x": round(road.stop_x(i), 1), "tilt": road.tilt(i), "left": left,
                          "room": room, "label": label, "type": n["type"]})
        chapters = []
        for ci, (title, offset, count) in enumerate(chs):
            continues = ci < len(chs) - 1 or has_finale
            strips = self.bake_chapter(rid, offset, count, continues)
            for k in range(count):
                stops[offset + k].update(strips[k])
                stops[offset + k]["chapter"] = ci
            node_keys = keys[offset:offset + count]
            ys = [self.nodes[k]["year"] for k in node_keys]
            years = str(min(ys)) if min(ys) == max(ys) else "{} – {}".format(min(ys), max(ys))
            facts = self.facts_static(rid, ci, years, count)
            chapters.append({"c": ci, "title": title, "offset": offset, "count": count, "facts": facts,
                             "debuts": sum(len(self.nodes[k].get("introduces") or []) for k in node_keys)})
        return {"route": rid, "name": route["name"], "pack": pack["id"], "keys": keys, "stops": stops,
                "chapters": chapters, "eyebrow": eyebrow, "tab": tab, "tab_count": tab_count, "met_of": met_of,
                "hero_name": rel("t", "r", rid, "hero_name.png"),
                "debuts": debuts, "finale": has_finale}

    def facts_static(self, rid: str, ci: int, years: str, count: int) -> Dict:
        """'2008 – 2012 ▪ 6 TITLES ▪' drawn with red square separators."""
        weight, size, tr = S["facts"]
        parts = [years, "{} {}".format(count, "TITLE" if count == 1 else "TITLES")]
        gap = 40
        widths = [T.line_width(p, weight, size, tr) for p in parts]
        W = int(sum(widths) + gap * len(parts)) + 2
        r = T.render([""], size, weight, tr, width=W)
        im = r.image
        d = ImageDraw.Draw(im)
        x = 1.0
        base = r.cap_top + r.cap_h
        for p, pw in zip(parts, widths):
            T.draw_line(d, x, base, p, weight, size, tr, MUTED + (255,))
            x += pw
            d.rectangle([x + 17 - 0.5 * size * tr, base - 9, x + 22 - 0.5 * size * tr, base - 4], fill=RED + (255,))
            x += gap
        # Drawn in its final colours (muted text, red squares): not tinted in the skin.
        p = rel("t", "r", rid, "facts_%02d.png" % ci)
        T.save(im, out(p))
        return {"tex": p, "w": im.size[0], "h": im.size[1], "cap_top": r.cap_top, "cap_h": r.cap_h}

    # -- road strips -------------------------------------------------------------

    def bake_chapter(self, rid: str, offset: int, count: int, continues: bool) -> List[Dict[str, Any]]:
        """Per stop: road {variant: texture} and the strip's road_x, road_w (cropped to the road)."""
        pts, height = road.chapter_points(offset, count, continues)
        curve = road.catmull_rom(pts, samples=48)
        x0 = road.STRIP_X0
        W = road.STRIP_X1 - road.STRIP_X0
        ss = 2
        H = height

        def canvas():
            return Image.new("RGBA", (W * ss, H * ss), (0, 0, 0, 0))

        def poly(c):
            return [((x - x0) * ss, y * ss) for x, y in c]

        def stroke(img, c, width, colour):
            d = ImageDraw.Draw(img)
            p = poly(c)
            d.line(p, fill=colour, width=int(width * ss), joint="curve")
            r = width * ss / 2.0
            for (x, y) in (p[0], p[-1]):
                d.ellipse([x - r, y - r, x + r, y + r], fill=colour)

        base = canvas()
        stroke(base, curve, road.EDGE_W, (0, 0, 0, 255))
        stroke(base, curve, road.ROAD_W, (29, 29, 32, 255))
        # Dashes along the arc length.
        d = ImageDraw.Draw(base)
        on, off = road.DASH
        dist = 0.0
        seg_pts = []
        for (ax, ay), (bx, by) in zip(curve, curve[1:]):
            L = math.hypot(bx - ax, by - ay)
            steps = max(1, int(L))
            for s in range(steps):
                t = s / float(steps)
                x = ax + (bx - ax) * t
                y = ay + (by - ay) * t
                phase = dist % (on + off)
                if phase < on:
                    seg_pts.append((x, y))
                elif seg_pts:
                    if len(seg_pts) > 1:
                        d.line(poly(seg_pts), fill=(255, 255, 255, 89), width=int(road.DASH_W * ss))
                    seg_pts = []
                dist += L / steps
        if len(seg_pts) > 1:
            d.line(poly(seg_pts), fill=(255, 255, 255, 89), width=int(road.DASH_W * ss))
        lit = canvas()
        stroke(lit, curve, road.LIT_W, RED + (255,))
        lit_full = Image.alpha_composite(base, lit)
        strips = []
        half = road.STEP // 2
        for k in range(count):
            top = k * road.STEP
            box = (0, top * ss, W * ss, (top + road.STEP) * ss)
            variants = {}
            un = base.crop(box)
            full = lit_full.crop(box)
            inn = un.copy()
            # Lit from the row top to the stop centre only.
            inn.paste(full.crop((0, 0, W * ss, half * ss)), (0, 0))
            # Blend the seam under the tile (hidden there anyway).
            smalls = {name: im.resize((W, road.STEP), Image.LANCZOS)
                      for name, im in (("unlit", un), ("in", inn), ("full", full))}
            boxes = [im.getchannel("A").getbbox() for im in smalls.values()]
            left, right = min(b[0] for b in boxes), max(b[2] for b in boxes)
            for name, im in smalls.items():
                small = im.crop((left, 0, right, road.STEP))
                h = hashlib.sha1(str(small.size).encode() + small.tobytes()).hexdigest()[:12]
                p = rel("road", h + ".png")
                if not os.path.exists(out(p)):
                    T.save(small, out(p))
                variants[name] = p
            strips.append({"road": variants, "road_x": x0 + left, "road_w": right - left})
        return strips

    # -- add-on art (generated, no studio imagery) ---------------------------------

    def addon_art(self) -> None:
        # icon.png 512x512: black, a red road sweep, DOOMSDAY wordmark.
        def road_art(w, h, amp, step, scale):
            im = Image.new("RGBA", (w, h), INK + (255,))
            pts = [(w / 2 + amp * math.sin(i * 0.78), -step / 2 + i * step) for i in range(int(h / step) + 3)]
            c = road.catmull_rom(pts, 24)
            d = ImageDraw.Draw(im)
            d.line(c, fill=(0, 0, 0, 255), width=int(40 * scale), joint="curve")
            d.line(c, fill=(29, 29, 32, 255), width=int(30 * scale), joint="curve")
            d.line(c[: len(c) * 3 // 5], fill=RED + (255,), width=int(8 * scale), joint="curve")
            return im
        icon = road_art(512, 512, 120, 200, 1.4)
        shade = Image.new("RGBA", (512, 512), INK + (150,))
        icon = Image.alpha_composite(icon, shade)
        r = T.render(["DOOMSDAY"], 96, 800, 0.06)
        icon.alpha_composite(r.image, ((512 - r.size[0]) // 2, 512 // 2 - r.size[1] // 2))
        icon.convert("RGB").save(os.path.join(ADDON, "icon.png"), optimize=True)
        fan = road_art(1920, 1080, 340, 280, 1.0)
        fan = Image.alpha_composite(fan, Image.new("RGBA", (1920, 1080), INK + (120,)))
        r = T.render(["DOOMSDAY"], 200, 800, 0.08)
        fan.alpha_composite(r.image, (120, 760))
        fan.convert("RGB").save(os.path.join(ADDON, "fanart.jpg"), quality=88)
        # Doomsday Lists: the same icon with LISTS under the wordmark, and the same fanart.
        if os.path.isdir(LISTS_ADDON):
            lst = road_art(512, 512, 120, 200, 1.4)
            lst = Image.alpha_composite(lst, shade)
            r = T.render(["DOOMSDAY"], 96, 800, 0.06)
            y = 512 // 2 - r.size[1] // 2 - 34
            lst.alpha_composite(r.image, ((512 - r.size[0]) // 2, y))
            sub = T.render(["LISTS"], 64, 800, 0.24, fill=RED + (255,))
            lst.alpha_composite(sub.image, ((512 - sub.size[0]) // 2, y + r.size[1] + 18))
            lst.convert("RGB").save(os.path.join(LISTS_ADDON, "icon.png"), optimize=True)
            fan.convert("RGB").save(os.path.join(LISTS_ADDON, "fanart.jpg"), quality=88)

    def run(self) -> None:
        for d in ("t", "d", "road", "ui"):
            shutil.rmtree(os.path.join(MEDIA, d), ignore_errors=True)
        shutil.rmtree(LAYOUT, ignore_errors=True)
        self.textures()
        self.digits()
        self.words()
        self.per_node()
        self.routes()
        self.addon_art()
        with open(os.path.join(MEDIA, "manifest.json"), "w") as f:
            json.dump(self.manifest, f, indent=1, ensure_ascii=False)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pack", default=os.path.join(ROOT, "packs", "mcu.json"))
    args = ap.parse_args()
    with open(args.pack, encoding="utf-8") as f:
        pack = json.load(f)
    Builder(pack).run()
    n = sum(len(fs) for _, _, fs in os.walk(MEDIA))
    size = sum(os.path.getsize(os.path.join(dp, f)) for dp, _, fs in os.walk(MEDIA) for f in fs)
    print("media: {} files, {:.1f} MB".format(n, size / 1e6))


if __name__ == "__main__":
    main()
