"""Control ids and window property names shared by the skin generator
(kodi/tools/gen_skin.py, build time) and the add-on (ui/home.py, run time).

Pure Python, no Kodi imports. See kodi/CONTRACT.md for what each one means.
Kodi lowercases property names, so every name here is lowercase.
"""

# Page layout -------------------------------------------------------------------
MARGIN = 280          # look-ahead margin around every page child (grouplist itemgap = -2 * MARGIN)
HERO_H = 880          # hero content height
TICKER_H = 190        # ticker content height
CONTROLS_H = 160      # route tabs / playlist row content height
CHAPTER_H = 800       # chapter header content height (must stay <= 1080 - MARGIN)
CHAPTER_PLAIN_H = 440 # the same for a chapter that introduces nobody
STOP_H = 280          # one stop row (== core.road.STEP)
FINALE_H = 900        # finale content height
CONTENT_X = 96        # title-safe left edge
CONTENT_W = 1728      # 1920 - 2 * 96

# Home window -------------------------------------------------------------------
PAGE = 100            # vertical grouplist holding everything below

HERO = 101            # page child: hero
HERO_BUTTONS = 120    # horizontal grouplist
BTN_PLAY = 121        # Watch / Resume / Watch again (hidden when nothing is up next)
BTN_DETAILS = 122
BTN_ONMAP = 123       # focus the up-next stop on the map
HERO_EPS = 125        # progress control (episodes watched of the next-up series)

TICKER = 102          # page child: countdown ticker (not focusable)

CONTROLS = 103        # page child: route tabs and playlist
CONTROLS_ROW = 130    # horizontal grouplist
TAB_BASE = 131        # route tab i = TAB_BASE + i (pack route order), at most 8
BTN_PLAYLIST = 141
BTN_PLAYROUTE = 142   # play the route from the up-next title (left of BTN_PLAYLIST; hidden when nothing is owned)
BTN_OPTIONS = 143

FINALE = 9000         # page child: finale
FINALE_BTN = 9001     # invisible focusable button over the finale panel

LOADING = 90          # full-screen loading overlay (visible until dd.ready)


def chapter_group(c: int) -> int:
    return 1000 + 40 * c


def chapter_faces(c: int) -> int:
    """List control with the chapter's debuts (items added from Python)."""
    return 1001 + 40 * c


def chapter_button(c: int) -> int:
    """Invisible focusable button, used when the chapter has no debuts."""
    return 1002 + 40 * c


def stop_group(n: int) -> int:
    return 3000 + 20 * n


def stop_button(n: int) -> int:
    return 3001 + 20 * n


def stop_progress(n: int) -> int:
    return 3002 + 20 * n


def stop_index(control_id: int) -> int:
    """Stop index for a stop button id, else -1."""
    if control_id >= 3000 and control_id < 9000 and (control_id - 3001) % 20 == 0:
        return (control_id - 3001) // 20
    return -1


def chapter_index(control_id: int) -> int:
    """Chapter index for a chapter faces/button id, else -1."""
    if 1000 <= control_id < 3000 and (control_id - 1000) % 40 in (1, 2):
        return (control_id - 1000) // 40
    return -1


# Detail dialog (script-doomsday-detail.xml) ------------------------------------
D_BUTTONS = 200       # horizontal grouplist holding the buttons (default focus, nav target)
D_PLAY = 201
D_EPISODES = 202      # TV only: pick an episode
D_CLOSE = 203
D_PLAYROUTE = 204     # play the route from this title (owned only)
D_EPS = 205           # progress control
D_MORE = 206          # the title's action list (owned only)
D_FACES = 210         # list of characters introduced

# Property names ----------------------------------------------------------------
# Digits: a number is shown as up to K digit images, left to right, in
# properties "<prefix>.d0" ... "<prefix>.d{K-1}"; unused slots are "".
READY = "dd.ready"                # "1" once the first state is applied
USER = "dd.user"                  # user name (skin font)
NEXT_STOP = "dd.nextstop"         # stop button id Down from the controls row jumps to, or "" (the next row)
LOAD = "dd.load"                  # index of a far page child to switch on, to load its textures ahead, or ""

HERO_BACKDROP = "hero.backdrop"   # URL or ""
HERO_LOGO = "hero.logo"           # URL or ""
HERO_TITLE = "hero.title"         # media-relative texture, or "" (then HERO_TITLETEXT is shown)
HERO_TITLETEXT = "hero.titletext"
HERO_META = "hero.meta"           # media-relative texture, or ""
HERO_METATEXT = "hero.metatext"   # fallback text when no texture
HERO_TAG = "hero.tag"             # upnext | continue | caughtup | ""
HERO_PLAY = "hero.play"           # watch | resume | ""  (button hidden when "")
HERO_EPSTEXT = "hero.eps"         # "1 of 2 episodes" or "" (bar hidden when "")
HERO_EPSFILL = "hero.epsfill"     # "1" when the episode bar has a fill (a 0% bar draws only its track)
HERO_EMPTY = "hero.empty"         # "1" when nothing on the route is owned
HERO_ROUTENAME = "hero.routename" # shown as the title when hero.empty

SAGA_PCT = "saga.pct"             # digits, K=3, set "pct"
SAGA_TEXT = "saga.text"           # "[B]9[/B] of 62 watched · 54 in your library"
MET_N = "met.n"                   # digits, K=3, set "met"
MET_SHOW = "met.show"             # "1" if the route has debuts


def saga_seg(n: int) -> str:
    """Saga bar segment texture for stop n (ui/seg_<status>.png, ui/seg_next_<status>.png)."""
    return "saga.seg.{}".format(n)


CD_DAYS = "cd.days"               # digits, K=3 (not padded), set "cd"
CD_HOURS = "cd.hours"             # K=2, padded
CD_MINUTES = "cd.minutes"
CD_SECONDS = "cd.seconds"
CD_OUT = "cd.out"                 # "1" once released (show OUT NOW)
TICKER_DATE = "ticker.date"       # "In theaters Dec 18, 2026"

PL_STATE = "pl.state"             # save | update | saving
PL_NOTE = "pl.note"               # note under the playlist button (may contain [COLOR])


def ch(c: int, name: str) -> str:
    """Chapter properties: scene (URL or ""), owned / watched (digits, K=2, set "facts"), done ("1")."""
    return "c{}.{}".format(c, name)


def stop(n: int, name: str = "") -> str:
    """Stop properties:
      s<n>          status: missing | owned | inprogress | watched
      s<n>.next     "1" when this is the up-next stop
      s<n>.poster   URL
      s<n>.road     media-relative road strip texture
      s<n>.eps      "1" when the tile shows an episode bar (percent via stop_progress(n))
      s<n>.fill     "1" when that bar has a fill (above 0%)
    """
    return "s{}".format(n) + ("." + name if name else "")


FIN_BG = "fin.bg"                 # URL or ""
FIN_DAYS = "fin.days"             # digits, K=3, set "when" ("" when released)
FIN_DAYWORD = "fin.dayword"       # days | day | "" (released)
FIN_FACE = "fin.face"             # URL or ""
FIN_NAME = "fin.name"             # media-relative texture or ""
FIN_NAMETEXT = "fin.nametext"
FIN_ACTOR = "fin.actor"

# Detail dialog properties (on the dialog window)
D_BACKDROP = "d.backdrop"
D_POSTER = "d.poster"
D_STATUS = "d.status"             # missing | owned | inprogress | watched
D_NEXT = "d.next"                 # "1" if up next
D_TITLE = "d.title"               # texture or ""
D_TITLETEXT = "d.titletext"
D_META = "d.meta"                 # texture or ""
D_METATEXT = "d.metatext"
D_STATUSLINE = "d.statusline"     # "Ready to watch" etc.; "" when the episode bar shows (it carries the text)
D_PLAY_LABEL = "d.play"           # watch | resume | again | "" (hidden)
D_TV = "d.tv"                     # "1" for series (Episodes button)
D_EPSTEXT = "d.eps"               # "2 of 6 episodes watched"; "" hides the bar
D_EPSFILL = "d.epsfill"           # "1" when the bar has a fill
D_INTRO = "d.intro"               # "1" if the faces list has items

# List item properties for character faces (chapter lists, detail dialog)
FACE_STATE = "state"              # met | unmet | locked
FACE_INITIALS = "initials"
FACE_KEY = "key"                  # node key of the debut title
# ListItem art: "thumb" = photo URL, "name" = media-relative name texture ("" -> label shown)

# Statuses as written into properties (Kodi compares case-insensitively, but keep one form)
STATUS_PROP = {"missing": "missing", "owned": "owned", "inProgress": "inprogress", "watched": "watched"}
