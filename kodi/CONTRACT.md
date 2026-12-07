# Doomsday for Kodi: skin ↔ Python contract

The add-on has a generated skin (one home window per route, written at build
time) and a Python runtime that fills it with the user's state through window
properties. This file is what both sides agree on. Ids and property names live
in code in `script.doomsday/resources/lib/doomsday/ui/ids.py`: change them
there, then here.

## Build pipeline

1. `kodi/tools/build_assets.py`: draws every texture, text image, digit
   sprite and road strip into `resources/skins/Default/media/`, and writes
   `media/manifest.json` and `resources/layout/<route>.json`.
2. `kodi/tools/gen_skin.py`: writes
   `resources/skins/Default/1080i/script-doomsday-home-<route>.xml` from the
   layouts and the manifest.
3. `kodi/tools/build_repo.py --base-url URL`: runs 1 and 2, then zips the
   add-on into a Kodi repository under `kodi/dist/repo/`.

Hand-written XML (not generated): `script-doomsday-detail.xml`.
Everything under media/, layout/ and the generated XML is gitignored.

## Design tokens (Kodi AARRGGBB)

| token | value | use |
|---|---|---|
| ink / ink-2 / ink-3 | FF0A0A0B / FF111113 / FF19191C | page, panels |
| line / line-strong | 1AFFFFFF / 38FFFFFF | borders |
| fg / muted / dim | FFF5F5F4 / FFA3A3A0 / FF64645F | text tiers |
| red / red-deep | FFE62429 / FF9E1418 | action, progress, next up |
| doom / doom-deep | FF5CE39A / FF0F3D27 | finale and ticker only |
| amber | FFF4B13E | in-progress pill |
| danger | FFFF6B5E | errors |

Text images are white and tinted with `colordiffuse` unless noted (the
eyebrow and chapter facts images carry their own colours). Body text uses the
skin's fonts: `font13` (body), `font12` (small). Do not rely on other font names:
the owner's skin is not Estuary.

## Media (paths relative to `resources/skins/Default/media/`)

- `ui/white.png` 8×8 white (tint for solid fills).
- Tiles (150×225): `ui/mask_tile.png` (poster `diffuse` mask), `ui/card.png`,
  `ui/shadow_tile.png` (230×305, place at tile −40,−40), `ui/frame_missing.png`
  (dashed 14%), `ui/frame_owned.png` (40%), `ui/frame_watched.png` (white 4px),
  `ui/frame_red.png` (red 5px: in progress or next up), `ui/frame_focus.png`
  (white 5px), `ui/shade_tile.png`, `ui/dots_tile.png` (halftone for locked),
  `ui/lock.png` (64×64, centre of a locked tile), `ui/seal.png` (44×44 watched
  check, centred on the tile's top-right corner).
- Portraits: `ui/mask_circle.png` (diffuse mask), `ui/ring.png` (6px),
  `ui/ring_thin.png` (3px), both white, tint red/doom/line.
- 9-slice (use `border="12"` on 48×48 sources): `ui/panel.png`,
  `ui/panel_border.png`, `ui/btn.png`, `ui/btn_border.png`, `ui/btn_focus.png`,
  `ui/sheet.png` (radius 22; use `border="24"`).
- Saga bar segments 16×16 (`border="4"`): `ui/seg_missing.png`,
  `ui/seg_owned.png`, `ui/seg_inProgress.png`, `ui/seg_watched.png`,
  `ui/seg_next_owned.png`, `ui/seg_next_inProgress.png`.
- Full-size shades/fields: `ui/hero_shade.png` 1920×880, `ui/hero_plain.png`
  (stretch), `ui/halftone_hero.png` 1920×880, `ui/grain.png` (stretch to
  1920×880), `ui/chapter_shade.png` / `ui/chapter_plain.png` /
  `ui/halftone_chapter.png` 1728×760, `ui/ticker_bg.png` / `ui/ticker_fade.png` /
  `ui/halftone_ticker.png` 1728×170, `ui/finale_shade.png` / `ui/finale_glow.png` /
  `ui/halftone_finale.png` 1728×860, `ui/scrim.png` (stretch, dialogs).
- Text: `manifest.words[key]` → `{tex, w, h, cap_top, cap_h}`. The text's cap
  height starts `cap_top` px below the image top. Keys: wordmark, tag_upnext,
  tag_continue, tag_caughtup, btn_watch, btn_resume, btn_again, btn_details,
  btn_onmap, btn_save, btn_update, btn_saving, btn_options, btn_close,
  btn_episodes, btn_retry, btn_signin, final_stop, road_ends, introducing,
  cd_days, cd_hours, cd_minutes, cd_seconds, out_now, ribbon_upnext,
  ribbon_continue, met_label, loading, went_wrong, st_missing, st_owned,
  st_inProgress, st_watched, f_owned, f_watched, f_sq (red, untinted),
  fin_days, fin_day, ticker_title, fin_title, fin_when, ch_<slug(title)>,
  chnum_01…chnum_NN.
- Digits: `manifest.digits[set]` → `{w (advance), h, cap_top, cap_h, glyphs:
  {"0".."9": {tex, w}, "%"/":"…}}`, sets `cd` (96px), `pct` (110px),
  `pctsign` (48px, only `%`), `met` (62px), `facts` (28px), `when` (30px).
  Every digit image of a set is `w`×`h`, so a number is a horizontal grouplist
  of K image controls of width `w`; unused slots have an empty texture and a
  `visible` condition on it, so the grouplist closes the gap (use the
  grouplist `align` to left/centre/right-align the number).
- Per node: `manifest.hero_title[key]` (960×230, text bottom-left, ≤2 lines),
  `manifest.hero_meta[key]` ("2021 · PHASE FOUR · SEASON 1"), `manifest.meta[key]`
  (stop meta static part "2008 · " incl. trailing space), `manifest.name[character
  name]` (180 wide, 2 lines centred).
- Per route (in `layout/<route>.json`): `eyebrow`, `tab`, `tab_count`,
  `met_of` (" OF 119 "), per stop `label` (title lines, aligned to its side,
  `w` = room, `lh` = line height) and `road` `{unlit, in, full}` (840×280 strips
  placed at x = 540, covering the whole row), per chapter `facts`.

## Layout JSON (`resources/layout/<route>.json`)

```
route, name, pack, keys[]           route order of node keys
stops[]: i, key, x (tile centre), tilt (deg, SVG sense: + is clockwise),
         left (label left of tile), room, label{tex,w,h,cap_top,cap_h,lh,lines},
         type (movie|tv), road{unlit,in,full}, chapter
chapters[]: c, title, offset, count, facts{tex,w,h,cap_top,cap_h}, debuts
eyebrow, tab, tab_count, met_of: text images
debuts, finale (bool)
```

## Home window: `script-doomsday-home-<route>.xml` (WindowXML, 1080i)

Background: full-screen ink. Control `PAGE` (100) is a vertical grouplist at
0,0 1920×1080 with `itemgap = -2·MARGIN` (MARGIN 280). Every direct child is a
group **with an id** whose height is its content height + 2·MARGIN, with its
content offset by MARGIN from the top; the hero has no top margin (height
HERO_H + MARGIN, content at 0). Kodi scrolls the grouplist just enough to show
the focused child, so the margin gives one full row of look-ahead.
**Grouplist children do not get automatic up/down navigation** (they are
groups): every focusable control gets explicit `<onup>`/`<ondown>` to the
previous/next focusable thing in page order, and `<onleft>`/`<onright>` inside
horizontal rows. Verified in desktop Kodi 20.5.

Page order (children): HERO 101, TICKER 102 (not focusable, only if the pack
has a finale), CONTROLS 103, then per chapter c: chapter_group(c) followed by
stop_group(n) for each of its stops, then FINALE 9000 (if any).

Focus order (down): hero buttons → controls row → chapter 0 faces (or its
button) → stops of chapter 0 → chapter 1 … → finale button. Up reverses.
Default focus: BTN_PLAY if visible, else BTN_DETAILS, else the first tab.
A `LOADING` (90) overlay (ink + "LOADING YOUR PATH" pulsing) sits above the
page while `!String.IsEqual(Window.Property(dd.ready),1)`.

### Hero (content 1920×880)
Backdrop `hero.backdrop` (aspect scale, top-aligned, fadetime 400, WindowOpen
fade + zoom 104→100 over 1200 ms) or `ui/hero_plain.png` + halftone when
empty; `ui/hero_shade.png`; grain. DOOMSDAY wordmark top-left (96, 56); user
name `dd.user` top-right (skin font, muted). Eyebrow at y 236. Tag (y 286):
red block with tag text (`upnext`/`continue`) or white block with ink text
(`caughtup`). Title zone y 330–560: logo `hero.logo` (max 640×210, keep,
bottom-left) when set, else `hero.title` image (960×230 bottom-left) or the
`hero.titletext` label. Meta `hero.meta` at y 584. Episode bar (y 640):
HERO_EPS progress 270×6 + `hero.eps` text. Buttons at y 676, h 76:
BTN_PLAY (red fill; label watch/resume per `hero.play`, hidden when empty),
BTN_DETAILS, BTN_ONMAP (secondary: ink 60% + line border; focused: white fill,
ink label). Stats at y 770: saga % (digits `saga.pct`, `%` from `pctsign`,
muted), `saga.text` (font13), and right-aligned "N OF M CHARACTERS MET"
(`met.n` digits + `met_of` + `met_label`; hidden unless `met.show`). Saga bar
at y 852, h 12: one image per stop, texture `saga.seg.<n>`, widths =
(1728 − 3·(count−1)) / count, gap 3. `hero.empty` = 1: show
`hero.routename` as the title, "Nothing from this route is in your library
yet." as meta, no tag, no buttons except the tabs below.

### Ticker (content 190; panel at 96,10 1728×170)
`ui/ticker_bg.png`, halftone tinted doom 16%, `ui/ticker_fade.png`, 1px doom
30% border (9-slice). Left: `final_stop` (doom), `ticker_title` (fg), 
`ticker.date` (font13, muted). Right: four tiles DAYS : HOURS : MINUTES :
SECONDS (tile 150×120, ink 70% + line border; lead tile doom border; digits
`cd.days` (centred, K=3, doom), `cd.hours`/`cd.minutes`/`cd.seconds` (K=2, fg);
dim `:` between tiles; labels under tiles). `cd.out` = 1 replaces the tiles
with `out_now` in doom.

### Controls (content 160)
CONTROLS_ROW horizontal grouplist at (96, 24) h 80: one tab per pack route
(TAB_BASE + i; text `tab` + `tab_count`; dim, muted when focused, fg when it
is this window's route, with a 3px red underline on the active route), then
BTN_PLAYLIST (secondary button; label by `pl.state`: save / update / saving),
then BTN_OPTIONS (label MORE). `pl.note` under the row at y 118 (font12, muted).

### Chapter header c (content 800; panel at 96,20 1728×760)
`c<c>.scene` backdrop (aspect scale) + `ui/chapter_shade.png`, or
`ui/chapter_plain.png` + halftone when empty; 1px line border. `chnum_NN` red
at (156, 110); `ch_<slug>` title (fg) below; facts at y ≈ 330: the route's
`facts` image (years ▪ N TITLES ▪, coloured) then `c<c>.owned` digits +
`f_owned` + `f_sq` + `c<c>.watched` digits + `f_watched` (muted; fg when
`c<c>.done`). `introducing` (muted) at y 400; chapter_faces(c) list at
(156, 440) 1608×300, horizontal, item 170 wide: 124px circular photo
(`ListItem.Art(thumb)`, mask_circle; dimmed `FF6E6E6E` unless state met),
initials label under it, ring (red if met, line otherwise), name image
`ListItem.Art(name)` (fg if met, dim otherwise; label fallback), debut title
`ListItem.Label2` (font12, dim). Focused item: zoom 108 + white ring. If the
chapter has no debuts, chapter_button(c) (invisible, panel-sized, white
border when focused) is the focus target instead.

### Stop n (content 280, the row is the road)
Road strip `s<n>.road` at (540, 0) 840×280. Tile group centred at (x, 140),
150×225, rotated by −tilt in Kodi's sense (check the screenshot: even stops
lean one way, odd the other, like upstream), zoom 112 when `s<n>.next`, zoom
106 when the stop button has focus. Inside: shadow, card, poster
`s<n>.poster` (mask_tile; for missing: colordiffuse FF707070 + dots + lock),
shade (owned), episode bar (stop_progress(n), visible when `s<n>.eps`),
frame by status (missing / owned / watched / red when inprogress or next;
focus frame when focused), seal when watched, ribbon above the tile when next
(red bar 150×28 with ribbon_upnext / ribbon_continue). stop_button(n) is a
transparent focusable button over the tile. Label: the stop's `label` image
(fg; dim when missing) beside the tile (`left` → right-aligned ending at
x − 75 − 26; else starting at x + 75 + 26), vertically centred with the
meta line under it. Meta line: horizontal grouplist (align right when `left`)
of `meta[key]` static part + one status word (`st_*`), muted; red when
inprogress or next.

### Finale (content 900; panel at 96,20 1728×860)
`fin.bg` (aspect scale, top) at 78%, `ui/finale_glow.png`, halftone (doom
16%), `ui/finale_shade.png`, doom 30% border. Centred column: `road_ends`
(doom), `fin_title` (fg), "`fin.days` DAYS · IN THEATERS DEC 18, 2026"
(`fin.days` digits in doom + `fin_days`/`fin_day` + `fin_when`, muted; just
`fin_when` when released), `introducing`, 220px face `fin.face` with doom
ring, `fin.name` image tinted doom, `fin.actor` (font13, muted).
FINALE_BTN covers the panel (focus: doom border).

## Detail dialog: `script-doomsday-detail.xml` (WindowXMLDialog)

Scrim; sheet 1400×820 centred (`ui/sheet.png`, ink-2); `d.backdrop` across
the sheet top 1400×420 with a fade to ink-2; poster `d.poster` 300×450 at the
left (missing: dimmed + dots + lock); right column: status pill (`d.status`,
amber for inprogress, red for next), title image `d.title` (960×230) or label,
meta `d.meta`, `d.statusline` (font13), episode bar (D_EPS + `d.eps`),
buttons D_PLAY (label by `d.play`, hidden when empty), D_EPISODES (when
`d.tv`), D_CLOSE; D_FACES list (same item layout as chapter faces) when
`d.intro`.

## Runtime behaviour (Python)

- Properties are set on the window object (`self.setProperty`); only values
  that changed are set again, so a refresh never moves focus.
- Posters and road strips are only set for stops within ±8 rows of the focused
  stop (texture memory on the SHIELD); everything else is "".
- Clicks: BTN_PLAY plays the featured title; BTN_DETAILS / stop buttons /
  face items open the detail dialog; BTN_ONMAP focuses the up-next stop; tabs
  switch route (close this window, open the other route's XML); BTN_PLAYLIST
  saves the route as a Jellyfin playlist; BTN_OPTIONS and the context-menu key
  open the options menu (refresh, missing titles, connection check, check for
  a new build, sign out). Back closes Doomsday.
- A countdown thread updates `cd.*` once a second (skips work while video is
  playing) and stops with the window.
- After playback stops, the route is fetched again (after 3 s and 10 s) and the
  diff applied.
