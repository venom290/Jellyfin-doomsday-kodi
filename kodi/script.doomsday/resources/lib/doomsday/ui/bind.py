"""From the user's state to the home window's properties (kodi/CONTRACT.md).

Pure Python, no Kodi imports: ui/home.py and ui/detail.py hand these values to
Kodi, and kodi/tests/test_bind.py checks them.

Inputs:
  state     PathState from the server (the user's route)
  layout    resources/layout/<route>.json (what the skin was generated from)
  manifest  resources/skins/Default/media/manifest.json (texture lookup)
  art       an art URL provider with DoomsdayApi's methods: poster(node, width),
            backdrop(item_id, width), logo(item_id), curated(file),
            character_photo(character, width)

The skin draws the stops of the layout, so stops are matched to the state by
node key. A node or character the build did not know (a newer pack on the
server) gets an empty texture and its *text property, so the skin falls back
to a label.
"""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

from ..core import countdown as cdown
from ..core import logic
from ..core.models import IN_PROGRESS, MISSING, OWNED, WATCHED, Character, Finale, NodeState, PathState
from . import ids

Props = Dict[str, str]

SCREEN_H = 1080
LEAD_PX = ids.STOP_H    # rows this far beyond where the screen can be are switched on
POSTER_W = 300
BACKDROP_W = 1920
SCENE_W = 1600
FACE_W = 240
FINALE_FACE_W = 440

# Digit fields: (set, K, pad)
PCT_DIGITS = ("pct", 3, 0)
MET_DIGITS = ("met", 3, 0)
FACTS_DIGITS = ("facts", 2, 0)
DAYS_DIGITS = ("cd", 3, 0)
CLOCK_DIGITS = ("cd", 2, 2)
WHEN_DIGITS = ("when", 3, 0)

EMPTY_ROUTE_TEXT = "Nothing from this route is in your library yet."
PL_DEFAULT_NOTE = "Save as playlist keeps this route in order for any Jellyfin app."
PL_NOTHING_OWNED = "Nothing on this route is in your library yet."
PL_ERROR = "[COLOR FFFF6B5E]Couldn’t save the playlist. Try again.[/COLOR]"


@dataclass
class Face:
    """One character portrait (a chapter's debuts, the detail dialog, the finale)."""
    name: str
    title: str          # the debut title (ListItem label2)
    photo: str          # URL (ListItem art "thumb")
    name_tex: str       # media-relative texture (ListItem art "name"), "" -> label shown
    state: str          # met | unmet | locked
    initials: str
    key: str            # node key of the debut title
    actor: str = ""


@dataclass
class HomeModel:
    props: Props                                   # every property, posters and roads included
    faces: Dict[int, List[Face]]                   # layout chapter index -> debuts
    finale_faces: List[Face]
    progress: Dict[int, int]                       # progress control id -> percent


@dataclass
class DetailModel:
    node: NodeState
    props: Props
    faces: List[Face] = field(default_factory=list)
    eps_percent: int = 0


# -- small helpers ----------------------------------------------------------------


def _tex(entry: Any) -> str:
    """Manifest entries are either a path or {tex, w, h, ...}."""
    if isinstance(entry, str):
        return entry
    if isinstance(entry, dict):
        return str(entry.get("tex") or "")
    return ""


def _lookup(manifest: Dict[str, Any], table: str, key: str) -> str:
    return _tex((manifest.get(table) or {}).get(key))


def status_prop(status: str) -> str:
    return ids.STATUS_PROP.get(status, "missing")


def percent(done: int, total: int) -> int:
    if total <= 0:
        return 0
    return max(0, min(100, int(done * 100.0 / total + 0.5)))


def digits(manifest: Dict[str, Any], set_name: str, prefix: str, value: Optional[int], k: int, pad: int = 0) -> Props:
    """A number as K digit textures in "<prefix>.d0".."<prefix>.d{K-1}", left to
    right, unused slots "". "<prefix>" itself holds the plain number. None
    clears everything. Numbers too wide for K slots show as K nines."""
    out = {prefix: ""}
    for i in range(k):
        out["{}.d{}".format(prefix, i)] = ""
    if value is None:
        return out
    v = max(0, min(int(value), 10 ** k - 1))
    s = str(v).rjust(pad, "0") if pad else str(v)
    glyphs = ((manifest.get("digits") or {}).get(set_name) or {}).get("glyphs") or {}
    out[prefix] = s
    for i, ch in enumerate(s[:k]):
        out["{}.d{}".format(prefix, i)] = _tex(glyphs.get(ch))
    return out


def _digits(manifest: Dict[str, Any], spec, prefix: str, value: Optional[int]) -> Props:
    set_name, k, pad = spec
    return digits(manifest, set_name, prefix, value, k, pad)


def seg_texture(status: str, is_next: bool) -> str:
    if is_next and status in (OWNED, IN_PROGRESS):
        return "ui/seg_next_{}.png".format(status)
    return "ui/seg_{}.png".format(status if status in (MISSING, OWNED, IN_PROGRESS, WATCHED) else MISSING)


def eps_text(node: Optional[NodeState]) -> str:
    if node and node.episodes and node.episodes.owned > 0:
        return "{} of {} episodes".format(node.episodes.watched, node.episodes.owned)
    return ""


def episode_code(e: Optional[Dict[str, Any]]) -> str:
    """'S1 E3' for a Jellyfin episode, "" without one."""
    if not e:
        return ""
    return "S{} E{}".format(e.get("ParentIndexNumber") or 0, e.get("IndexNumber") or 0)


def detail_eps_text(node: NodeState, next_ep: Optional[Dict[str, Any]] = None) -> str:
    """The sheet's episode line: '2 of 6 episodes watched', and once the
    episode WATCH plays is known (api.doomsday.next_episode), '… · next: S1 E3'."""
    if not eps_text(node):
        return ""
    text = "{} of {} episodes watched".format(node.episodes.watched, node.episodes.owned)
    if next_ep and node.episodes.watched < node.episodes.owned:
        text += " · next: " + episode_code(next_ep)
    return text


def eps_percent(node: Optional[NodeState]) -> int:
    if node and node.episodes and node.episodes.owned > 0:
        return percent(node.episodes.watched, node.episodes.owned)
    return 0


def meta_text(node: NodeState) -> str:
    """The hero meta line as text (same words as the hero_meta texture)."""
    return logic.hero_meta(node).upper().replace("  ", " ")


def hero_play(state: PathState) -> str:
    nu = logic.next_up(state)
    if nu and nu.item_id:
        return "resume" if nu.status == IN_PROGRESS else "watch"
    return ""


def detail_play(node: NodeState) -> str:
    if not node.owned:
        return ""
    if node.status == WATCHED:
        return "again"
    if node.status == IN_PROGRESS:
        return "resume"
    return "watch"


def layout_keys(layout: Dict[str, Any]) -> List[str]:
    return [s["key"] for s in layout.get("stops") or []]


def stop_of_key(layout: Dict[str, Any], key: Optional[str]) -> int:
    """Layout stop index of a node key, -1 if the skin has no stop for it."""
    if key:
        for s in layout.get("stops") or []:
            if s.get("key") == key:
                return int(s["i"])
    return -1


def jump_target(state: PathState, layout: Dict[str, Any], jump: bool) -> str:
    """dd.nextstop: where Down from the controls row goes, "" for the next row
    (the setting is off, or nothing is up next on this map)."""
    nu = logic.next_up(state) if jump else None
    n = stop_of_key(layout, nu.key) if nu else -1
    return str(ids.stop_button(n)) if n >= 0 else ""


def tab_routes(manifest: Dict[str, Any]) -> List[str]:
    """Route ids in tab order (TAB_BASE + i), as the skin was generated."""
    return list((manifest.get("routes") or {}).keys())


def chapter_target(c: int, layout: Dict[str, Any]) -> int:
    """The focus target of chapter header c: its faces list, or its button when it has no debuts."""
    chapters = layout.get("chapters") or []
    if not 0 <= c < len(chapters):
        return 0
    return ids.chapter_faces(c) if int(chapters[c].get("debuts") or 0) > 0 else ids.chapter_button(c)


def chapter_of_stop(n: int, layout: Dict[str, Any]) -> int:
    for ch in layout.get("chapters") or []:
        off, cnt = int(ch["offset"]), int(ch["count"])
        if off <= n < off + cnt:
            return int(ch["c"])
    return -1


def chapter_jump(control_id: int, layout: Dict[str, Any], step: int, has_finale: bool = False) -> int:
    """Where Page Up/Down (and Left/Right on the road) go from `control_id`:
    step -1 to the chapter header above (from a stop, its own chapter's
    header; from the first header, the controls row), step +1 to the next
    header below (from the last chapter, the finale). 0 when there is nowhere
    to go."""
    chapters = layout.get("chapters") or []
    if not chapters:
        return 0
    last = len(chapters) - 1
    n = ids.stop_index(control_id)
    c = ids.chapter_index(control_id)
    if n >= 0:
        cur = chapter_of_stop(n, layout)
        if cur < 0:
            return 0
        if step < 0:
            return chapter_target(cur, layout)
        nxt = cur + 1
    elif c >= 0:
        if step < 0:
            return chapter_target(c - 1, layout) if c > 0 else ids.CONTROLS_ROW
        nxt = c + 1
    elif control_id in (ids.FINALE, ids.FINALE_BTN):
        return chapter_target(last, layout) if step < 0 else 0
    else:
        # Hero and controls row: only down, to the first chapter.
        return chapter_target(0, layout) if step > 0 else 0
    if nxt <= last:
        return chapter_target(nxt, layout)
    return ids.FINALE_BTN if has_finale else 0


def on_map(control_id: int) -> bool:
    """A chapter header, a stop or the finale (Back from there goes to the route tabs)."""
    return (ids.stop_index(control_id) >= 0 or ids.chapter_index(control_id) >= 0
            or control_id in (ids.FINALE, ids.FINALE_BTN))


# -- faces ------------------------------------------------------------------------


def face(ch: Character, node: NodeState, manifest: Dict[str, Any], art, width: int = FACE_W) -> Face:
    return Face(name=ch.name, title=node.title, photo=art.character_photo(ch, width) or "",
                name_tex=_lookup(manifest, "name", ch.name), state=logic.character_state(node),
                initials=logic.initials(ch.name), key=node.key, actor=ch.actor)


def finale_released(finale: Optional[Finale], now: float) -> bool:
    """Finale.svelte: the card counts as released once fewer than a whole day is left."""
    if not finale or not finale.release_date:
        return False
    try:
        return cdown.days_until(finale.release_date, now) <= 0
    except ValueError:
        return False


def finale_faces(state: PathState, manifest: Dict[str, Any], art, now: float) -> List[Face]:
    released = finale_released(state.finale, now)
    out = []
    for ch in state.finale_introduces:
        out.append(Face(name=ch.name, title=state.finale.title if state.finale else "",
                        photo=art.character_photo(ch, FINALE_FACE_W) or "",
                        name_tex=_lookup(manifest, "name", ch.name), state="met" if released else "locked",
                        initials=logic.initials(ch.name), key="", actor=ch.actor))
    return out


# -- countdown ------------------------------------------------------------------------


def countdown(finale: Optional[Finale], manifest: Dict[str, Any], now: float) -> Props:
    """cd.* (ticker) and fin.days / fin.dayword (finale card) at time `now`."""
    if not finale or not finale.release_date:
        return {}
    try:
        p = cdown.parts(finale.release_date, now)
        days = cdown.days_until(finale.release_date, now)
    except ValueError:
        return {}
    out: Props = {}
    out.update(_digits(manifest, DAYS_DIGITS, ids.CD_DAYS, p.days))
    out.update(_digits(manifest, CLOCK_DIGITS, ids.CD_HOURS, p.hours))
    out.update(_digits(manifest, CLOCK_DIGITS, ids.CD_MINUTES, p.minutes))
    out.update(_digits(manifest, CLOCK_DIGITS, ids.CD_SECONDS, p.seconds))
    out[ids.CD_OUT] = "1" if p.released else ""
    out.update(_digits(manifest, WHEN_DIGITS, ids.FIN_DAYS, days if days > 0 else None))
    out[ids.FIN_DAYWORD] = "" if days <= 0 else ("day" if days == 1 else "days")
    return out


def countdown_over(finale: Optional[Finale], now: float) -> bool:
    """Nothing on the clock or the finale card changes any more (or there is no date)."""
    if not finale or not finale.release_date:
        return True
    try:
        return cdown.released(finale.release_date, now) and cdown.days_until(finale.release_date, now) <= 0
    except ValueError:
        return True


# -- playlist ---------------------------------------------------------------------------


def playlist_props(owned: int, busy: bool = False, result=None, error: bool = False) -> Props:
    """PlaylistButton.svelte: label and note for a PlaylistSyncResult (or None)."""
    if busy:
        st = "saving"
    elif result is not None and result.outcome != "nothingOwned":
        st = "update"
    else:
        st = "save"
    if error:
        note = PL_ERROR
    elif result is not None and result.outcome == "nothingOwned":
        note = PL_NOTHING_OWNED
    elif result is not None and result.playlist_id:
        note = "{} [B]{}[/B] · {} items. It plays in order on any Jellyfin app.".format(
            "Saved" if result.outcome == "created" else "Updated", result.name, result.item_count)
    elif owned <= 0:
        # Upstream disables the button with this as its tooltip; a TV has no tooltips.
        note = PL_NOTHING_OWNED
    else:
        note = PL_DEFAULT_NOTE
    return {ids.PL_STATE: st, ids.PL_NOTE: note}


def playlist_done_text(result) -> str:
    """The notification once Save as playlist worked ("" otherwise):
    'Playlist saved: Marvel · Release order (54 items)'."""
    if result is None or result.outcome == "nothingOwned" or not result.playlist_id:
        return ""
    return "Playlist {}: {} ({} {})".format("saved" if result.outcome == "created" else "updated", result.name,
                                            result.item_count, "item" if result.item_count == 1 else "items")


def collection_done_text(result) -> str:
    """'Collection saved: Marvel · Release order (54 items)', or "" when nothing was owned."""
    if result is None or result.outcome == "nothingOwned" or not result.playlist_id:
        return ""
    return "Collection {}: {} ({} {})".format("saved" if result.outcome == "created" else "updated", result.name,
                                              result.item_count, "item" if result.item_count == 1 else "items")


# -- the home window ----------------------------------------------------------------------


def home(state: PathState, layout: Dict[str, Any], manifest: Dict[str, Any], art, user: str = "",
         now: float = 0.0, playlist: Optional[Props] = None, jump: bool = False) -> HomeModel:
    """Every home-window property for `state`, plus face items and progress values.

    The skin itself shows only the rows near the focus (page_rows)."""
    props: Props = {ids.READY: "1", ids.USER: user or ""}
    progress: Dict[int, int] = {}
    by_key = {n.key: n for n in state.nodes}
    nu = logic.next_up(state)
    feat = logic.featured(state)

    # Hero.
    props[ids.HERO_ROUTENAME] = state.route.name or str(layout.get("name") or "")
    props[ids.HERO_TAG] = logic.hero_tag(state) or ""
    props[ids.HERO_PLAY] = hero_play(state)
    props[ids.HERO_EMPTY] = "" if feat else "1"
    if feat:
        has_item = bool(feat.item_id)
        props[ids.HERO_BACKDROP] = art.scene(feat, BACKDROP_W)
        props[ids.HERO_LOGO] = art.logo(feat.item_id) if has_item and feat.has_logo else ""
        props[ids.HERO_TITLE] = _lookup(manifest, "hero_title", feat.key)
        props[ids.HERO_TITLETEXT] = feat.title
        props[ids.HERO_META] = _lookup(manifest, "hero_meta", feat.key)
        props[ids.HERO_METATEXT] = meta_text(feat)
    else:
        for k in (ids.HERO_BACKDROP, ids.HERO_LOGO, ids.HERO_TITLE, ids.HERO_TITLETEXT, ids.HERO_META):
            props[k] = ""
        props[ids.HERO_METATEXT] = EMPTY_ROUTE_TEXT
    props[ids.HERO_EPSTEXT] = eps_text(nu)
    progress[ids.HERO_EPS] = eps_percent(nu)
    props[ids.HERO_EPSFILL] = "1" if progress[ids.HERO_EPS] > 0 else ""
    props[ids.NEXT_STOP] = jump_target(state, layout, jump)

    # Saga stats.
    watched, owned, total = logic.counts(state)
    props.update(_digits(manifest, PCT_DIGITS, ids.SAGA_PCT, logic.saga_percent(state)))
    props[ids.SAGA_TEXT] = "[B]{}[/B] of {} watched · {} in your library".format(watched, total, owned)
    met, debuts = logic.heroes_met(state)
    props.update(_digits(manifest, MET_DIGITS, ids.MET_N, met))
    props[ids.MET_SHOW] = "1" if debuts > 0 else ""

    # Stops (the layout's order) and their saga segments.
    stops = layout.get("stops") or []
    status_of = [by_key[s["key"]].status if s["key"] in by_key else MISSING for s in stops]
    road_of = [""] * len(stops)
    chapters = layout.get("chapters") or []
    faces: Dict[int, List[Face]] = {}
    for ch in chapters:
        c, off, cnt = int(ch["c"]), int(ch["offset"]), int(ch["count"])
        variants = logic.road_variants(status_of[off:off + cnt])
        for k, v in enumerate(variants):
            n = off + k
            if 0 <= n < len(stops):
                road_of[n] = _tex((stops[n].get("road") or {}).get(v))
        nodes = [by_key[s["key"]] for s in stops[off:off + cnt] if s["key"] in by_key]
        owned_c = sum(1 for n in nodes if n.in_library)
        watched_c = sum(1 for n in nodes if n.status == WATCHED)
        # The last owned title with a backdrop sets the scene; with none, the
        # chapter's last title, from the plugin's TMDB copy (Chapter.svelte).
        scene = None
        for n in reversed(nodes):
            if n.item_id and n.has_backdrop:
                scene = n
                break
        if scene is None and nodes:
            scene = nodes[-1]
        props[ids.ch(c, "scene")] = art.scene(scene, SCENE_W) if scene else ""
        props.update(_digits(manifest, FACTS_DIGITS, ids.ch(c, "owned"), owned_c))
        props.update(_digits(manifest, FACTS_DIGITS, ids.ch(c, "watched"), watched_c))
        props[ids.ch(c, "done")] = "1" if cnt > 0 and watched_c == cnt else ""
        faces[c] = [face(person, n, manifest, art) for n in nodes for person in n.introduces]

    for s, status in zip(stops, status_of):
        n = int(s["i"])
        node = by_key.get(s["key"])
        is_next = bool(node and nu and node.key == nu.key)
        props[ids.stop(n)] = status_prop(status)
        props[ids.stop(n, "next")] = "1" if is_next else ""
        props[ids.stop(n, "poster")] = (art.poster(node, POSTER_W) or "") if node else ""
        props[ids.stop(n, "road")] = road_of[n] if n < len(road_of) else ""
        bar = bool(node and node.status == IN_PROGRESS and node.episodes and node.episodes.owned > 0)
        props[ids.stop(n, "eps")] = "1" if bar else ""
        progress[ids.stop_progress(n)] = eps_percent(node) if bar else 0
        props[ids.stop(n, "fill")] = "1" if progress[ids.stop_progress(n)] > 0 else ""
        props[ids.saga_seg(n)] = seg_texture(status, is_next)

    # Ticker and finale.
    fin = state.finale
    props[ids.TICKER_DATE] = ""
    for k in (ids.FIN_BG, ids.FIN_FACE, ids.FIN_NAME, ids.FIN_NAMETEXT, ids.FIN_ACTOR):
        props[k] = ""
    if fin:
        try:
            props[ids.TICKER_DATE] = fin.release_word + " " + cdown.format_date(fin.release_date)
        except ValueError:
            pass
        props[ids.FIN_BG] = art.curated(fin.backdrop) if fin.backdrop else ""
        if state.finale_introduces:
            first = state.finale_introduces[0]
            props[ids.FIN_FACE] = art.character_photo(first, FINALE_FACE_W) or ""
            props[ids.FIN_NAME] = _lookup(manifest, "name", first.name)
            props[ids.FIN_NAMETEXT] = first.name
            props[ids.FIN_ACTOR] = first.actor
    props.update(countdown(fin, manifest, now))

    props.update(playlist if playlist is not None else playlist_props(owned))
    return HomeModel(props=props, faces=faces, finale_faces=finale_faces(state, manifest, art, now) if fin else [],
                     progress=progress)


@dataclass(frozen=True)
class Row:
    """One child of the page, in page pixels."""
    top: int
    height: int
    buttons: Tuple[int, ...] = ()   # the controls on it that take the focus
    kind: str = ""                  # hero, ticker, controls, chapter, stop or finale


def page_rows(layout: Dict[str, Any]) -> List[Row]:
    """The page's children, top to bottom (tools/gen_skin.py builds them from the same layout)."""
    rows: List[Row] = []

    def add(kind: str, height: int, *buttons: int) -> None:
        rows.append(Row(rows[-1].top + rows[-1].height if rows else 0, height, buttons, kind))

    add("hero", ids.HERO_H, ids.BTN_PLAY, ids.BTN_DETAILS, ids.BTN_ONMAP)
    if layout.get("finale"):
        add("ticker", ids.TICKER_H)
    add("controls", ids.CONTROLS_H, *(ids.TAB_BASE + i for i in range(8)),
        ids.BTN_PLAYROUTE, ids.BTN_PLAYLIST, ids.BTN_OPTIONS)
    for ch in layout.get("chapters") or []:
        c, off = int(ch["c"]), int(ch["offset"])
        if int(ch.get("debuts") or 0) > 0:
            add("chapter", ids.CHAPTER_H, ids.chapter_faces(c), ids.chapter_button(c))
        else:
            add("chapter", ids.CHAPTER_PLAIN_H, ids.chapter_button(c))
        for n in range(off, off + int(ch["count"])):
            add("stop", ids.STOP_H, ids.stop_button(n))
    if layout.get("finale"):
        add("finale", ids.FINALE_H, ids.FINALE_BTN)
    return rows


def row_of(control_id: int, rows: Sequence[Row]) -> int:
    """The index of the row a control is on (the hero's for anything unknown)."""
    for i, r in enumerate(rows):
        if control_id in r.buttons:
            return i
    return 0


def near_rows(rows: Sequence[Row], focused: int) -> range:
    """The rows that can be on the screen while row `focused` has the focus (it
    may sit at the top or the bottom), plus LEAD_PX each way."""
    f = rows[focused]
    lo, hi = f.top + f.height - SCREEN_H - LEAD_PX, f.top + SCREEN_H + LEAD_PX
    near = [i for i, r in enumerate(rows) if r.top < hi and r.top + r.height > lo]
    return range(near[0], near[-1] + 1)


def diff(old: Props, new: Props) -> Props:
    """What to set to go from `old` to `new`: changed or new keys, and "" for
    keys that disappeared (a property can't be removed, only emptied)."""
    out = {k: v for k, v in new.items() if old.get(k) != v}
    for k, v in old.items():
        if k not in new and v != "":
            out[k] = ""
    return out


def same_faces(a: Sequence[Face], b: Sequence[Face]) -> bool:
    """Same people in the same order (then only their state/art changed)."""
    return len(a) == len(b) and all(x.name == y.name and x.key == y.key for x, y in zip(a, b))


# -- detail dialog --------------------------------------------------------------------------


def detail(node: NodeState, state: Optional[PathState], manifest: Dict[str, Any], art) -> DetailModel:
    p: Props = {
        ids.D_BACKDROP: art.scene(node, BACKDROP_W),
        ids.D_POSTER: art.poster(node, POSTER_W) or "",
        ids.D_STATUS: status_prop(node.status),
        ids.D_NEXT: "1" if state is not None and state.next_up_key == node.key else "",
        ids.D_TITLE: _lookup(manifest, "hero_title", node.key),
        ids.D_TITLETEXT: node.title,
        ids.D_META: _lookup(manifest, "hero_meta", node.key),
        ids.D_METATEXT: meta_text(node),
        ids.D_STATUSLINE: logic.card_status_line(node),
        ids.D_PLAY_LABEL: detail_play(node),
        ids.D_TV: "1" if node.type == "tv" and node.owned else "",
        ids.D_EPSTEXT: "",
        ids.D_EPSFILL: "",
    }
    if eps_text(node):
        # The bar's text says it all ("2 of 6 episodes watched"); the status
        # line above it would only repeat it.
        p[ids.D_EPSTEXT] = detail_eps_text(node)
        p[ids.D_STATUSLINE] = ""
        p[ids.D_EPSFILL] = "1" if eps_percent(node) > 0 else ""
    faces = [face(ch, node, manifest, art) for ch in node.introduces]
    p[ids.D_INTRO] = "1" if faces else ""
    return DetailModel(node=node, props=p, faces=faces, eps_percent=eps_percent(node))
