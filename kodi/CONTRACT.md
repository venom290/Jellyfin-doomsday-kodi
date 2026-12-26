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
   `resources/skins/Default/1080i/script-doomsday-home-<route>.xml` and
   `script-doomsday-detail.xml` from the layouts and the manifest (text image
   sizes come from the manifest, so both are regenerated on every build).
3. `kodi/tools/build_repo.py --base-url URL`: runs 1 and 2, then zips the
   add-on into a Kodi repository under `kodi/dist/repo/`.

Everything under media/, layout/ and the generated XML is gitignored.

Texture paths: a media-relative path set through a property (`road/…png`,
`t/hero/…png`, `d/cd/1.png`, `ui/seg_….png`) resolves from the add-on's
`media/` folder (verified in Kodi 20.5, also for controls that start hidden).
Images masked with a `diffuse` texture use `scalediffuse="false"`, so posters,
photos and backdrops of any aspect ratio are cropped cleanly. During
development Kodi keeps textures cached across window reopens: restart Kodi
after rebuilding media/ (XML changes are picked up on reopen).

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

- `ui/white.png` 8×8 white (tint for solid fills). `ui/play.png` 32×32 play
  triangle (primary buttons), `ui/pill.png` 40×40 (`border="20"`, status pill),
  `ui/sheet_border.png` (`border="24"`), `ui/mask_detail.png` 1400×420 (detail
  backdrop diffuse: rounded top corners, fades out downwards; stretched to the
  sheet's width).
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
- Saga bar segments 16×16 (stretched): `ui/seg_missing.png`,
  `ui/seg_owned.png`, `ui/seg_inProgress.png`, `ui/seg_watched.png`; up next
  20×20 (`border="5"`, red outline 2px outside the fill): `ui/seg_next_owned.png`,
  `ui/seg_next_inProgress.png`. The skin draws a segment whose texture name
  contains `_next_` 4px larger on every side.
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
  btn_episodes, btn_retry, btn_signin, btn_playroute ("PLAY ROUTE"),
  btn_routehere ("PLAY ROUTE FROM HERE"), final_stop, road_ends, introducing,
  cd_days, cd_hours, cd_minutes, cd_seconds, out_now, ribbon_upnext,
  ribbon_continue, met_label, loading, went_wrong, st_missing, st_owned,
  st_inProgress, st_watched, f_owned, f_watched, f_sq (red, untinted),
  fin_days, fin_day, ticker_title, fin_title, fin_when, hero_empty ("NOTHING
  FROM THIS ROUTE IS IN YOUR LIBRARY YET."), fin_name (the finale character's
  name at finale size), ch_<slug(title)>, chnum_01…chnum_NN.
- Digits: `manifest.digits[set]` → `{w (advance), h, cap_top, cap_h, glyphs:
  {"0".."9": {tex, w}, "%"/":"…}}`, sets `cd` (96px), `pct` (110px),
  `pctsign` (40px, only `%`), `met` (62px), `facts` (28px), `when` (30px);
  `pct` is 80px.
  Every digit image of a set is `w`×`h`, so a number is a horizontal grouplist
  of K image controls of width `w`; unused slots have an empty texture and a
  `visible` condition on it, so the grouplist closes the gap (use the
  grouplist `align` to left/centre/right-align the number). The property
  `<prefix>.d<i>` holds the glyph's texture path
  (`manifest.digits[set].glyphs[ch].tex`, e.g. `d/cd/7.png`) or "".
- Per node: `manifest.hero_title[key]` (960×230, text bottom-left, ≤2 lines),
  `manifest.hero_meta[key]` ("2021 · PHASE FOUR · SEASON 1"), `manifest.meta[key]`
  (stop meta static part "2008 · " incl. trailing space), `manifest.name[character
  name]` (180 wide, 2 lines centred).
- Per route (in `layout/<route>.json`): `eyebrow`, `tab`, `tab_count`,
  `hero_name` (route name as a 960×230 hero title, shown when `hero.empty`),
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
eyebrow, tab, tab_count, met_of: text images; hero_name: texture path
debuts, finale (bool)
```

## Home window: `script-doomsday-home-<route>.xml` (WindowXML, 1080i)

Background: full-screen ink. Control `PAGE` (100) is a vertical grouplist at
0,0 1920×1080 with `itemgap = -2·MARGIN` (MARGIN 280). Every direct child is a
group **with an id** whose height is its content height + 2·MARGIN, with its
content offset by MARGIN from the top; the hero has no top margin (height
HERO_H + MARGIN, content at 0) and the finale, the last child, has no bottom
margin (height FINALE_H + MARGIN), so scrolling to the end shows the whole
panel. Kodi scrolls the grouplist just enough to show the focused child, so
the margin gives one full row of look-ahead.
**Grouplist children do not get automatic up/down navigation** (they are
groups): every focusable control gets explicit `<onup>`/`<ondown>` to the
previous/next focusable thing in page order, and `<onleft>`/`<onright>` inside
horizontal rows. Verified in desktop Kodi 20.5.

Page order (children): HERO 101, TICKER 102 (not focusable, only if the pack
has a finale), CONTROLS 103, then per chapter c: chapter_group(c) followed by
stop_group(n) for each of its stops, then FINALE 9000 (if any).

Focus order (down): hero buttons → controls row → chapter 0 faces (or its
button) → stops of chapter 0 → chapter 1 … → finale button. Up reverses.
With the setting `down_to_current` on (Settings > Controls, off by default),
Down from the controls row goes straight to the up-next stop instead. Every
member of CONTROLS_ROW has two conditional `<ondown>`s: the next control in
page order when `dd.nextstop` is empty, else
`SetFocus($INFO[Window.Property(dd.nextstop)])`. Python sets `dd.nextstop` to
the up-next stop's stop_button id when the setting is on, else to "", also
when the setting changes while the map is open.

**Only the rows near the focus show.** Kodi updates every control of the page on
every frame, on screen or not, and a route has up to 3,300. So a page child
is an outer group that is always visible (it keeps the page's layout) around a
content group whose `<visible>` lists `Control.HasFocus(id)` for the controls of
the rows within about a screen of it (`bind.page_rows`, `bind.near_rows`;
`Home.near` in gen_skin.py). Kodi evaluates that itself on each frame, so a
move of the focus needs no Python. Rules that go with it:

- The content group has a `Hidden` animation (100 to 100) longer than the page's
  scroll time. Without it, rows still on the screen would go blank while a
  key is held.
- A chapter's backdrop repeats the condition. Kodi frees the texture of an image
  hidden by its own condition, but keeps the textures of a hidden group.
- The first and last page child hold an empty button that never hides. A
  grouplist scrolls to its very start or end when its first or last
  child that can take the focus gets it.
- `dd.load` = the index of a page child to switch on as well. Python steps it
  through the rows that haven't been shown while the remote rests, so their
  textures are loaded before they scroll into view.
Default focus: BTN_PLAY if visible, else BTN_DETAILS, else the first tab.
The window's `defaultcontrol` is HERO_BUTTONS (first visible hero button), but
visibility is evaluated before Python sets any property, so Python sets the
focus once the first state is applied. Navigation targets that are grouplists
(HERO_BUTTONS from the tabs, CONTROLS_ROW from the hero and chapter 0) return
to the last focused child; CONTROLS_ROW defaults to this window's own tab.
Moving onto a hidden control continues in the same direction (Kodi follows the
hidden control's own navigation), so hidden buttons and empty lists are skipped.
A `LOADING` (90) overlay (ink + "LOADING YOUR PATH" pulsing) sits above the
page while `!String.IsEqual(Window.Property(dd.ready),1)`.

### Hero (content 1920×880)
Backdrop `hero.backdrop` (aspect scale, top-aligned, fadetime 400, WindowOpen
fade + zoom 104→100 over 1200 ms) or `ui/hero_plain.png` + halftone when
empty; `ui/hero_shade.png`; grain. DOOMSDAY wordmark top-left (96, 60); user
name `dd.user` top-right (skin font, muted). Text column (y = cap tops), laid
out bottom-up like upstream: eyebrow 214, tag 254 (h 38): red block with tag
text (`upnext`/`continue`) or white block with ink text (`caughtup`). Title
zone y 316–546: logo `hero.logo` (max 640×193, keep, bottom-left) when set,
else `hero.title` image (960×230, text at the bottom) or the `hero.titletext`
label. The eyebrow and tag slide down by the empty space above the featured
title's text (the generator measures every `hero_title` image), so the tag
always sits just above the title. Meta `hero.meta` at 546. Episode bar (y 600):
HERO_EPS progress 270×6 + `hero.eps` text; when `hero.eps` is empty the whole
column slides down 36 px instead. The progress control only shows when
`hero.epsfill` = 1 (above 0%); at 0% a plain track image of the same size and
colour stands in (a progress control draws a dot of fill even at 0). Buttons at y 636, h 76:
BTN_PLAY (red fill; label watch/resume per `hero.play`, hidden when empty),
BTN_DETAILS, BTN_ONMAP (secondary: ink 60% + line border; focused: white fill,
ink label). BTN_ONMAP shows when `hero.tag` is upnext or continue. Stats,
baseline y 822: saga % (digits `saga.pct`, `%` from `pctsign`, muted),
`saga.text` (font13, muted; may contain [B]/[COLOR]), and right-aligned "N OF M
CHARACTERS MET" (`met.n` digits + `met_of` + `met_label`; hidden unless
`met.show`). Saga bar at y 844, h 12: one image per stop, texture
`saga.seg.<n>`, integer widths summing to 1728 − 3·(count−1), gap 3.
`hero.empty` = 1: the route's `hero_name` image as the title (`hero.routename`
is not shown by the skin), the `hero_empty` words as meta, no tag, no hero
buttons (focus goes to the tabs).

### Ticker (content 190; panel at 96,5 1728×180)
`ui/ticker_bg.png`, halftone tinted doom 16%, `ui/ticker_fade.png`, doom 30%
border (9-slice). Left: `final_stop` (doom), `ticker_title` (fg),
`ticker.date` (font13, muted). Right: four tiles DAYS : HOURS : MINUTES :
SECONDS (tile 150×120, black 70% + doom 25% border; lead tile doom 55% border; digits
`cd.days` (centred, K=3, doom), `cd.hours`/`cd.minutes`/`cd.seconds` (K=2, fg);
dim `:` between tiles; labels under tiles). `cd.out` = 1 replaces the tiles
with `out_now` in doom.

### Controls (content 160)
CONTROLS_ROW horizontal grouplist at (96, 24) h 80: one tab per pack route
(TAB_BASE + i, i = position in `manifest.routes`, which is pack order; text
`tab` + `tab_count`; dim, fg when it is this window's route, with a 3px red
underline on the active route; focused: white fill, ink text like the other
TV buttons), then a spacer that right-aligns BTN_PLAYROUTE (142, secondary
button, `btn_playroute`; hidden when `hero.empty` = 1, a blank image of its
width keeps the others in place), BTN_PLAYLIST (secondary button; label by
`pl.state`: save / update / saving) and BTN_OPTIONS (label MORE). A
1px line under the row; `pl.note` under it, right-aligned (font12, muted).

### Chapter header c (content 800; panel at 96,20 1728×760; a chapter without debuts is 440 tall)
`c<c>.scene` backdrop (aspect scale) + `ui/chapter_shade.png`, or
`ui/chapter_plain.png` + halftone when empty; 1px line border. `chnum_NN` red
at (156, 96); `ch_<slug>` title (fg) below; facts at y 312: the route's
`facts` image (years ▪ N TITLES ▪, coloured) then `c<c>.owned` digits +
`f_owned` + `f_sq` + `c<c>.watched` digits + `f_watched` (muted; fg when
`c<c>.done`). `introducing` (muted) at y 386; chapter_faces(c) list at
(156, 416) 1608×300, horizontal, item 184 wide: 124px circular photo
(`ListItem.Art(thumb)`, mask_circle; dimmed `FF6E6E6E` when unmet, `FF464646`
when locked), initials label under it, ring (red if met, line otherwise), name
image `ListItem.Art(name)` (fg if met, muted if unmet, dim if locked; label
fallback), debut title `ListItem.Label2` (font12, muted) on one fixed row below
the room for a two-line name, so the row lines up. Focused item (list
focused): zoom 108 + white ring. Every faces list has `<onleft>` and
`<onright>` set to `noop`, so Left on the first face and Right on the last
do nothing (a Kodi container with no onleft/onright wraps around). If the
chapter has no debuts, chapter_button(c) (invisible, panel-sized, white
border when focused) is the focus target instead.

### Stop n (content 280, the row is the road)
Road strip `s<n>.road` at (road_x, 0) road_w×280, cropped to the road (layout JSON). Tile group centred at (x, 140),
150×225, rotated by `end = −tilt` (Kodi's positive angle is anticlockwise, SVG's
clockwise: even stops lean anticlockwise, odd clockwise, as upstream), zoom 112
when `s<n>.next`, zoom 106 when the stop button has focus. Inside: shadow, card,
poster `s<n>.poster` (inset 2px, mask_tile; for missing: colordiffuse FF707070
+ dots + lock),
shade (owned), episode bar (stop_progress(n), visible when `s<n>.eps` and
`s<n>.fill` = 1; when `s<n>.eps` = 1 and `s<n>.fill` is empty, a 0% track
image instead),
frame by status (missing / owned / watched / red when inprogress or next;
focus frame when focused), seal when watched, ribbon above the tile when next
(red bar 150×28 with ribbon_continue when inprogress, else ribbon_upnext;
it reaches into the row above). stop_button(n) is a
transparent focusable button over the tile. Label: the stop's `label` image
(fg; dim when missing) beside the tile (`left` → right-aligned ending at
x − 75 − 26; else starting at x + 75 + 26), vertically centred on the tile
together with the meta line under it (meta cap top 22px below the last title
baseline). Meta line: horizontal grouplist (align right when `left`)
of `meta[key]` static part + one status word (`st_*`), muted; red when
inprogress or next.

### Finale (content 900; panel at 96,20 1728×860)
Base fill FF07130D, `fin.bg` (aspect scale, top) at 78%,
`ui/finale_glow.png`, halftone (doom 16%), `ui/finale_shade.png`. Centred
column (cap tops): `road_ends` (doom) 250, `fin_title` (fg) 286, at 470
"`fin.days` DAYS · IN THEATERS DEC 18, 2026" (`fin.days` digits in doom +
`fin_days`/`fin_day` by `fin.dayword` + `fin_when`, muted; just `fin_when`
when `fin.days.d0` is empty), `introducing` 540 (when there is a face), 180px
face `fin.face` with doom ring, the name: when `fin.name` is non-empty the
skin shows the build's `words.fin_name` image (same character, finale size)
tinted doom, else the `fin.nametext` label; `fin.actor` (font13, muted).
FINALE_BTN covers the panel (doom 30% border; focused: doom 4px border).

## Detail dialog: `script-doomsday-detail.xml` (WindowXMLDialog)

Scrim; sheet 1680×820 at (120, 130) (`ui/sheet.png`, ink-2; border
line-strong, doom when watched); `d.backdrop` across the sheet top 1680×420
(dimmed, `ui/mask_detail.png` stretched, fades it into ink-2); poster
`d.poster` 300×450 at the left (missing: dimmed + dots + lock); right column
(x 410, 1210 wide): status pill (`d.status` word: watched doom, inprogress
amber, owned/missing muted; when `d.next`: red "CONTINUE WATCHING" / "UP
NEXT"), title image `d.title` (the 960×230 hero title at 80%) or label, meta
`d.meta`, then one row that holds either `d.statusline` (font13) or, for a
series, the episode bar: D_EPS 360×6 (amber, only when `d.epsfill` = 1; a 0%
track image otherwise) with `d.eps` beside it ("2 of 6 episodes watched"; for
a series with episodes left, Python adds the episode WATCH plays once it has
fetched the list after the sheet opened: "2 of 6 episodes watched · next: S1
E3"). `d.statusline` is empty whenever `d.eps` is set, so the text is never shown
twice. Buttons in D_BUTTONS (200) at a fixed y: D_PLAY (label by `d.play`,
hidden when empty), D_EPISODES (when `d.tv`), D_PLAYROUTE (204,
`btn_routehere`, owned only), D_MORE (206, `btn_options` "MORE", owned only),
D_CLOSE; left/right in that order, hidden ones skipped. The generator asserts
the widest row (WATCH AGAIN + EPISODES + PLAY ROUTE FROM HERE + MORE + CLOSE)
fits the column. D_FACES list (chapter face layout without the debut title,
224 high) when `d.intro`; it is only to look at: the buttons have no
`<ondown>`, so it never takes the focus (every face in it debuts in this
title, so there is nothing to open). Default focus: D_BUTTONS (its first visible button).
Setting the properties before `doModal()` lets that default land on D_PLAY
without a focus change after the dialog opens. `detail.show()` returns the
chosen action id (ui/actions.py: `play`, `episodes`, `route`, or anything from
MORE's list), or None for Close/Back. MORE (and the context-menu key in the
dialog) opens the title's action list over the sheet. Back from the episode
list (EPISODES, or Choose episode in MORE) opens the sheet again.

## Runtime behaviour (Python)

- Properties are set on the window object (`self.setProperty`); only values
  that changed are set again, so a refresh never moves focus.
- All posters, road strips and chapter backdrops are set at once. The skin asks
  for them only near the focus or when `dd.load` names their row.
- Clicks: BTN_PLAY plays the featured title; BTN_DETAILS / stop buttons /
  face items open the detail dialog; BTN_ONMAP focuses the up-next stop; tabs
  switch route (close this window, open the other route's XML); BTN_PLAYROUTE
  plays the route (below); BTN_PLAYLIST saves the route as a Jellyfin
  playlist (a notification confirms it: "Playlist saved: … (54 items)");
  BTN_OPTIONS opens the options menu, headed "Options": Refresh, Not in your
  library (N), Connection check, Check for a new build, Settings
  (`Addon.OpenSettings(script.doomsday)`), Sign out. Closing a title's sheet
  opened from the Not in your library list returns to the list, on that row.
- Title action list (context-menu key on a stop, a face or the hero buttons;
  MORE in the detail dialog), in this order,
  each only when it applies (ui/actions.py): Resume / Watch / Watch again
  (the buttons' words); Play
  from the beginning (in progress); Choose episode (series); Play route from
  here; Mark watched (not watched); Mark unwatched (watched or in progress);
  Open in Kodi library (Jellyfin for Kodi synced it); Details (not in the
  detail dialog); Options… (the options menu). Playing needs an owned
  title; a missing one gets Details and Options… only. The context-menu
  key anywhere else opens the options menu.
- Playing a series, and Choose episode, fetch its episodes under Kodi's busy
  spinner.
- Play route (F22): Kodi's video playlist (id 1) is cleared and filled with
  `Playlist.Add {"movieid"}` / `{"episodeid"}` for titles in Kodi's library
  (jellyfin.db), in route order, then `Player.Open {"item": {"playlistid": 1,
  "position": 0}}`. From BTN_PLAYROUTE: from the up-next title, leaving out
  watched titles and episodes (caught up: asks to play the route again from
  its first owned title). "Play route from here": from that title, watched or
  not; a series there starts at its next episode, later series at their first.
  A series adds the episodes of its own seasons. Titles Kodi doesn't have (or
  refuses: a stale map) go through Jellyfin for Kodi's play URL when it is
  installed, else are skipped and counted. At most 50 videos. The first item
  resumes: a library item seeks to Kodi's resume point once its picture is up
  (playlists start at 0), a plugin item gets `&timestamp=`. Notification:
  "Playing 12 titles from up next, skipping what you’ve watched" (BTN_PLAYROUTE)
  or "Playing 12 titles from Guardians of the Galaxy" (Play route from here),
  + "· N skipped, not in the Kodi library yet".
- Mark watched / unwatched (F24): `POST` / `DELETE
  /UserPlayedItems/{itemId}?userId=` on the Jellyfin server only (never Kodi's
  or Jellyfin for Kodi's files). A movie is one call; a series marks each
  episode of its seasons that changes, after a confirm ("Mark 6 episodes of
  WandaVision season 1 watched?", focus on Mark). Then the route is fetched
  again and the diff applied (focus stays).
- Open in Kodi library (F23): `VideoLibrary.Get{Movie,TVShow,Episode}Details`
  for the mapped id, then `xbmcgui.Dialog().info(ListItem)` with the details
  copied onto the item (InfoTagVideo on Kodi 20+, setInfo on 19). A series
  opens its TV show (videodb://tvshows/titles/<id>/: the dialog's Browse
  button lists its seasons).
- The finale's button offers Play when the server sends the finale's item id
  (`state.finale.item_id`); otherwise it shows its info.
- A countdown thread updates `cd.*` once a second (skips work while video is
  playing) and stops with the window.
- After playback stops, the route is fetched again (after 3 s and 10 s) and the
  diff applied.

### Remote keys (home window)

| Key (Kodi action) | On the 2019 SHIELD remote | Where | Does |
|---|---|---|---|
| Select | OK (centre of the D-pad) | anywhere | the focused control's click |
| Back (`back`, `previousmenu`) | Back | chapter header, stop, finale | focus this route's tab (the controls row) |
| Back | Back | hero, controls row | close Doomsday |
| Down | D-pad | controls row | chapter 0, or the up-next stop with `down_to_current` on (`dd.nextstop`) |
| Context menu (`contextmenu`) | hold OK | stop, face, hero button | the title's action list |
| Context menu | hold OK | anywhere else (tabs, MORE, finale) | the options menu |
| Info (`info`) | hold ⏯ (there is no Info button) | stop, face, hero, finale | the detail dialog (finale: its info) |
| Play / Pause / Play-Pause (`play`, `pause`, `playpause`) | ⏯ | stop, face, hero, finale with an item | play that title (resume) |
| Page Up / Channel Up / Rewind (`pageup`, `channelup`, `rewind`) | ⏪ (no Page or Channel buttons) | map | from a stop: its chapter header; from a header: the previous header (from chapter 0: the controls row); from the finale: the last header |
| Page Down / Channel Down / Fast forward (`pagedown`, `channeldown`, `fastforward`) | ⏩ (no Page or Channel buttons) | hero, controls, map | the next chapter header (past the last: the finale) |
| Left / Right | D-pad | stop, chapter button | previous / next chapter header (the road has no sideways neighbours) |

Play, Fast forward and Rewind are left to Kodi while a video plays
(`Player.HasVideo`). In the detail dialog: Select on its buttons, Context menu
= MORE, Back closes.

The 2019 SHIELD remote has no Info, Page Up/Down, Channel Up/Down or number
keys. Kodi's default keymap (`system/keymaps/keyboard.xml`) turns a long press
of OK into Context menu (`<return mod="longpress">`) and a long press of ⏯
into Info (`<play_pause mod="longpress">`); ⏪ ⏩ cover Page and Channel. The ≡
button reaches Kodi only if it is set to the in-app menu in the SHIELD's
settings (*Remotes & Accessories → Customize Settings button*); Kodi then maps
it to Context menu. So everything in the action list must stay reachable from
the detail sheet's MORE button, and the options menu from the controls row's
MORE button.
