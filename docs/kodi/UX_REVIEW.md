# Doomsday for Kodi: usability review

Review of `script.doomsday` as the owner uses it: NVIDIA SHIELD TV Pro, the 2019 SHIELD remote, Kodi 21, a third-party skin, a 4K TV, Jellyfin for Kodi.

This is a review only. Nothing here has been implemented. Items marked "needs owner approval" change something a user would notice and wait for the owner's decision.

- **Build reviewed:** branch `claude/kodi-features-179662791019640` at `df5c64e` ("Opening the add-on opens the map; routes stay in Doomsday"), 7 Dec 2026.
- **How:** desktop Kodi under Xvfb (`kodi/dev/`), Estuary skin, `kodi/tools/fake_server.py` as the server, Jellyfin for Kodi's sign-in faked with `jf4k_profile.sh`. Kodi was driven only with inputs the SHIELD remote can produce:
  - `Input.Up/Down/Left/Right/Select/Back`;
  - `Input.ExecuteAction` for `contextmenu`, `playpause`, `rewind` and `fastforward`;
  - `Input.ButtonEvent` with a 1.2 s `holdtime` for long presses. This goes through Kodi's own keymap, so it does what a held key does.
- **Limits:**
  - The harness runs Kodi 20.5. The keymap entries this review relies on are identical in Kodi 21's source (see [The remote](#2-the-remote)).
  - The harness has no Kodi video library, so playback itself could not run. Only the error paths of Play and Play route were seen.
  - Timings come from a desktop PC; the SHIELD will be slower.
  - Kodi's own dialogs (lists, yes/no, keyboard, notifications) are Estuary's here and will look different in the owner's skin. Doomsday's own windows (map, detail sheet) look the same in every skin.
- **Screenshots:** in [`ux-review/`](ux-review/), at 50% scale. They show only the fake server's placeholder art.

### Already fixed (not part of this review)

| Owner's report | Status |
|---|---|
| Opening Doomsday from the skin showed a Kodi list menu instead of the map | **Fixed** in `df5c64e`. Video add-ons, `RunAddon` and the add-on's Open button now open the map directly. Confirmed in the harness. |
| Release order / Chronological / Road to Doomsday in that menu dropped into a Kodi list | **Fixed** in `df5c64e`. They open the map on that route (`RunScript(script.doomsday,route=ID)`). Confirmed in the harness. |
| The countdown row's text overlapped | **Fixed** in `df5c64e`. It is now one label, "Avengers: Doomsday in 11 days". The day count still differs from the map's: see UX-10. |

---

## 1. Summary

The map works well on a remote:
- Resuming what's up next is one press.
- Down from the route tabs jumps straight to the up-next stop.
- Fast forward and Rewind move between chapters.
- Errors offer *Try again* and *Connection check*.
- Marking a title watched updates the map in place without moving the focus.
- Everything in the long-press list can also be reached from the detail sheet's MORE button, so nothing depends on long-press alone.

No blockers were found. The most important problems:

1. **The focus is hard to see on watched titles** (UX-01).
   - A focused tile gets a 5 px white frame and a 6% zoom. A watched tile already has a 4 px white frame.
   - Below up next, focus stands out well enough. Above it, where the road is mostly watched, two neighbouring tiles look almost the same, and the title label never changes.
   - [Screenshot](ux-review/05-focus-on-watched-stop.png): Winter Soldier is focused and Thor: The Dark World is not.
2. **When nothing on a route is owned, the focus is off screen** (UX-02).
   - The route tab has the focus, but the page stays scrolled to the hero, so no highlight is visible anywhere.
   - Back and Up have the same problem.
   - The hero has nothing to press and doesn't say what to do next.
   - This is the state a new user sees whenever the library isn't matched yet.
3. **Left/Right on a stop jumps a whole chapter** (UX-03).
   - On the SHIELD's round D-pad, a sideways slip throws you up to 17 rows away, with no way back to where you were.
   - In the character row one step up, the same keys move one face at a time.
   - Fast forward and Rewind already do chapter jumps.
4. **The hidden controls are never shown on screen** (UX-04). Nothing on screen mentions these shortcuts:
   - hold OK for the action list;
   - Play/Pause plays the focused title;
   - Rewind/Fast forward jump chapters;
   - holding Play/Pause opens the details.
5. **Finding things off the main path takes many presses** (UX-05, UX-06).
   - *What's missing* is behind MORE → "Missing titles (8)": 9 presses.
   - A character's debut needs you to know the phase, then step through up to 32 faces. Its title is shown in small dim text cut to about 12 characters ("Shang-Chi a…").

Smaller items:
- The day count differs between the map (10) and the widget/start-up notification (11) at the same moment (UX-10).
- *Check for a new build* blocks for 30 s, and its Cancel button does nothing (UX-09).
- Back from the episode picker, or from a title opened from the Missing list, lands on the map instead of where you came from (UX-08).
- Watch, Play, MORE and Options are used inconsistently for the same things (UX-14).

---

## 2. The remote

### What the 2019 SHIELD remote sends, and what Doomsday does with it

The "Kodi receives" column is the default translation in Kodi 21 for Android:
- Android key → Kodi key: [`AndroidKey.cpp`](https://github.com/xbmc/xbmc/blob/Omega/xbmc/platform/android/activity/AndroidKey.cpp).
- Kodi key → action: [`system/keymaps/keyboard.xml`](https://github.com/xbmc/xbmc/blob/Omega/system/keymaps/keyboard.xml), global section.

Line numbers below are from the Omega branch at `f8815ee`.

| Button | Kodi receives by default | Doomsday today |
|---|---|---|
| D-pad ↑ ↓ | Up / Down | Moves down the page: hero buttons → route tabs → (Down from the tabs goes straight to the up-next stop) → chapter headers and stops → finale. Up reverses. |
| D-pad ← → | Left / Right | Moves along a row: hero buttons, tabs and controls, character faces, sheet buttons. **On a stop, or a chapter without faces: jumps to the previous / next chapter header** (UX-03). |
| Select (centre) | Select (`DPAD_CENTER` → `return` → `Select`; AndroidKey.cpp l. 49, keyboard.xml l. 42) | Presses the focused control. Hero RESUME/WATCH plays; DETAILS opens the sheet; FIND ON MAP focuses the up-next stop; a tab switches route; PLAY ROUTE, SAVE AS PLAYLIST and MORE do what they say; a stop or face opens the sheet; the finale shows its date. |
| **Hold** Select | ContextMenu (`<return mod="longpress">`, keyboard.xml l. 43; Kodi's documented way to open the context menu: [Kodi wiki: Context menu](https://kodi.wiki/view/Context_menu)) | On a stop, face or hero button: the title's action list ([screenshot](ux-review/08-action-list.png)). Anywhere else (tabs, controls, finale): the options menu. In the sheet: the same list as MORE. |
| Back | Back (`BACK` → `backspace` → `Back`; l. 30 / l. 48) | Closes a dialog or the sheet. On the map: goes to this route's tab. On the hero or the tabs: closes Doomsday, with no confirmation. A long press has no special mapping. |
| Home | Handled by Android | Leaves Kodi. Doomsday stays open underneath and is still there when you come back. |
| ≡ (the "Settings" / menu button) | **Nothing by default.** The SHIELD opens its own Settings. It can be reassigned under *Settings → Remotes & Accessories → Customize Settings button* ([NVIDIA: Know your SHIELD TV](https://www.nvidia.com/en-us/shield/support/shield-tv/know-your-shield-tv/)). Users report that it has to be set to the in-app menu before apps receive it ([Emby forum](https://emby.media/community/topic/86321-2019-nvidia-shield-menuguide-button)). If it reaches Kodi as `MENU`, Kodi maps it to ContextMenu, and a long press to Menu (AndroidKey.cpp l. 108, keyboard.xml l. 59–60). | Unused unless remapped. Remapped, it would do the same as holding Select. |
| Play/Pause | PlayPause (`MEDIA_PLAY_PAUSE`, l. 165 / l. 129) | On a stop, face or hero button: plays that title, resuming where you stopped. On the finale: plays it once the server has it. While a video plays, it pauses as usual. |
| **Hold** Play/Pause | **Info** (`<play_pause mod="longpress">Info</play_pause>`, keyboard.xml l. 130) | Opens the title's sheet ([screenshot](ux-review/09-detail-in-progress.png)); on the finale, its date. **Undocumented:** this is the only way to send Info from this remote. |
| Rewind | Rewind (l. 169 / l. 132) | From a stop: its chapter header. From a header: the previous one. From chapter 1: the route tabs. Left to the player while a video plays. |
| Fast forward | FastForward (l. 170 / l. 131) | The next chapter header. After the last one: the finale. Works from the hero and the tabs too. |
| Volume ± | Android / TV volume | Not used by Kodi. |
| Mic | Google Assistant (Android) | Not used by Kodi. |
| Netflix button | Starts Netflix. It can only be remapped with a third-party app ([Notebookcheck](https://www.notebookcheck.net/The-new-SHIELD-TV-remote-has-a-Netflix-branded-button-but-it-can-be-re-assigned-or-disabled.440607.0.html), [HotHardware](https://hothardware.com/news/how-remap-nvidia-shield-tv-remotes-netflix-button)) | Not available. |

The remote's button set (D-pad ring with centre select, Back, Home, ≡, Play/Pause, Rewind, Fast forward, volume, mic, Netflix; backlit; lost-remote finder) is as described by [Stark Insider's review](https://starkinsider.com/?p=201844) and NVIDIA's support pages. The two NVIDIA pages could not be opened from the review environment, so the button behaviour above comes from their search-result text and Kodi's source. **Check on the device:** holding Play/Pause and the ≡ remap.

### Gaps

- **No Info, Page Up/Down, Channel Up/Down or number keys.**
  - CONTRACT.md lists `info`, `pageup`/`channelup` and `pagedown`/`channeldown` as shortcuts. On this remote:
    - Page and Channel are covered by Rewind/Fast forward, so nothing is lost.
    - Info only exists as *hold Play/Pause*. Nobody will find that unless it is written down (UX-04, quick fix Q12).
- **≡ does nothing in Kodi by default**, so the action list depends on holding Select.
  - That is acceptable only because every item in that list is also in the sheet's MORE list, and the options menu is the MORE button in the controls row. Keep that rule.
- **Long-press reliability.** Holding a button is the least discoverable and least reliable input on a TV remote. Holding Select in Doomsday is safe either way: if it registers as a short press, it opens the sheet, which has the same actions under MORE.
- **On-screen keyboard (sign-in):**
  - Kodi's keyboard keymap turns Play/Pause into voice input and *hold Play/Pause* into Done (keyboard.xml l. 193–203).
  - Kodi's keyboard also has an *IP address* button.
  - Both help when typing a server address with the remote. They are worth a line in INSTALL.md once checked on the SHIELD.

---

## 3. Task results

Starting point: the map has just opened on Release order with RESUME focused, which is how it opens for the owner.
- ↓ ↑ ← → are D-pad presses; OK is Select.
- "Hold OK" and "hold ⏯" are long presses; ⏪ ⏩ are Rewind and Fast forward.
- Times are from the desktop harness.

| # | Task | Presses (best way) | Without shortcuts | Friction |
|---|---|---|---|---|
| 1 | Resume what's up next | **1** (OK on RESUME, or ⏯) | 1 | None. |
| 2a | Play Thor: Ragnarok (stop 17 of 62, Phase Three) | **9**: ↓ ↓ (up next) ⏩ (Phase Three) ↓×5 ⏯ | 12: ↓×10, OK, OK | You have to know which phase it is in. There is no "go to title". |
| 2b | Play Loki (Season 1) | **8**: ↓ ↓ ⏩ ⏩ ↓×3 ⏯ (next episode); picking an episode: ↓ ↓ ⏩ ⏩ ↓×3 OK → OK ↓… OK | 12 or more | WATCH doesn't say which episode will play (UX-15). Back from the episode list drops you on the map, not the sheet (UX-08). |
| 3 | Switch route | **3**: ↓ → OK, about 1–2 s with a spinner | 3 | None. You stay in Doomsday with the new route's tab focused. |
| 4 | Mark a title watched | Movie **4**: hold OK, ↓↓, OK. Series **7**: hold OK, ↓↓↓, OK, ←, OK (the confirm opens on Cancel) | 7–9: OK (sheet) →→ OK (MORE) ↓↓ OK, plus the confirm for a series | The action list has no title on it (UX-07). The series confirm defaults to Cancel (UX-11). Feedback is good: spinner, the seal appears, notification, about 1 s ([screenshot](ux-review/13-mark-watched-done.png)). |
| 5 | See what's missing | **4**: ↓, hold OK on a tab, ↓, OK | 9: ↓ →×5 (MORE) OK ↓ OK | Buried under MORE and called "Missing titles" there but "Not in your library yet" in the list (UX-06). Back from a title's sheet closes the list (UX-08). |
| 6 | Save the route as a playlist | **6**: ↓ →×4 OK, about 1 s | 6 | Success is only a small note at the right edge ([screenshot](ux-review/16-playlist-saved.png), UX-16). |
| 7 | Play the whole route | **5**: ↓ →×3 OK | 5 | It plays from up next and skips watched titles (up to 50 videos), but the label doesn't say so (UX-14). Couldn't play in the harness; the "nothing can play" dialog was clear. |
| 8 | Look up a character's debut (Shang-Chi) | **15**: ↓ ↓ ⏩ ⏩ (Phase Four faces) →×10, then OK for the full title | 20 or more | You must know the phase. The debut title under the face is small, dim and cut to "Shang-Chi a…" ([screenshot](ux-review/06-chapter-faces-debuts.png), UX-05). |
| 9 | Reach the finale and get back to the top | **7** ⏩ from the hero, then Back ↑ (**2**) | Down ×59 on Release order (more than 70 on Chronological, which has 20 chapters), then Back ↑ | Scrolling keeps up: about 0.14 s per press including the RPC round trip, so holding Down takes about 8 s. Every frame captured mid-scroll had its posters. |
| 10 | Exit | **1** from the hero or tabs, **2** from the map | same | No confirmation. Fine as a rule, but see P9. |

First run:
- **With Jellyfin for Kodi signed in:** the map opens straight away, in under 1 s on the desktop.
  - There is no tip about the remote.
  - The background update check may later show "Updated to X. Close and reopen Doomsday to use it."
- **Without it:** a yes/no explains sign-in, then you type the server address (empty unless Jellyfin for Kodi knows one), pick Quick Connect or a password, and wait for approval. The map opens as soon as the code is approved.
  - Typing an address such as `192.168.1.10:8096` with the D-pad is the slowest step: there is no server discovery (UX-18).
  - Errors were clear. A wrong password showed "Jellyfin didn't accept that user name and password." with *Try again* focused.

States:
- **Everything watched:** "YOU'RE CAUGHT UP", featuring the latest title, with DETAILS only ([screenshot](ux-review/18-all-watched.png)). PLAY ROUTE asks whether to play the route again from the start. Good.
- **Nothing owned:** see UX-02.
- **Server stopped:**
  - At launch: a list titled "Can't reach Jellyfin at …" with Try again / Connection check / Sign in another way / Close ([screenshot](ux-review/19-server-unreachable.png)).
  - Mid-session: switching route shows an error notification, and you stay on the map. Good.

---

## 4. Findings

Severity:
- **blocker:** stops a task;
- **major:** a task is much harder, or users will get lost;
- **minor:** friction with a workaround;
- **polish:** cosmetic.

Size: S = under half a day, M = 1–2 days, L = more.

| ID | Area | Problem | Severity | Evidence | Proposed fix | Size | Needs owner approval |
|---|---|---|---|---|---|---|---|
| UX-01 | Map focus | Focus on a watched stop is nearly invisible. Focus frame (white 5 px) vs watched frame (white 4 px), plus a 6% zoom; the label doesn't change. The red primary button's focus is only a thin white outline, so with DETAILS focused, two filled buttons look "on". | major | [05](ux-review/05-focus-on-watched-stop.png), [04](ux-review/04-up-next-stop.png), [02](ux-review/02-hero-details-focused.png) | P1 | M | yes |
| UX-02 | Empty route | Nothing owned: the first tab has the focus, but the page stays at the hero, so no highlight is visible. Up from chapter 1 and Back also scroll to the top with the focus out of view. The hero offers nothing to press and no next step. (Only in this state: with owned titles, Up and Back show the tabs.) | major | [17](ux-review/17-nothing-owned-no-focus.png) | P2 | S–M | yes (the button); the scroll bug alone: no |
| UX-03 | Remote | Left/Right on a stop or chapter button jumps to the previous/next chapter header. A slip on the D-pad ring loses your place by up to 17 rows. In the faces row the same keys move one face. ⏪ ⏩ already jump chapters. | major | press log, task 2 | P3 | S | yes |
| UX-04 | Discoverability | None of the shortcuts is shown anywhere: hold OK = actions, ⏯ = play, ⏪ ⏩ = chapters, ←/→ on the road = chapters, hold ⏯ = details. CONTRACT.md and INSTALL.md mention keys the SHIELD doesn't have (Info, Page, Channel). | major | [03](ux-review/03-controls-row.png) (no hints anywhere) | P4; docs Q12 | S | yes (on-screen hints); docs: no |
| UX-05 | Characters | Debut titles under faces are `font12` in *dim* (3.3:1 contrast on ink) and cut to about 12 characters. Looking up a character needs its phase, then up to 32 faces. | minor | [06](ux-review/06-chapter-faces-debuts.png), task 8 | Q6 (colour) + P6 (full caption) | S / M | colour: no; caption: yes |
| UX-06 | Missing titles | Only reachable through MORE → "Missing titles (8)". The plan's visible control (PORTING_PLAN §7.4, F21) and upstream's "12 not in your library" are gone. Called "Missing titles" in one place and "Not in your library yet" in the next. | minor | [14](ux-review/14-options-menu.png), [15](ux-review/15-missing-list.png) | P5 | S | yes |
| UX-07 | Action list | Kodi's context menu has no heading, and it covers the focused tile and its label, so you can't see which title the list is for. | minor | [08](ux-review/08-action-list.png) | P7 | S | yes |
| UX-08 | Back behaviour | Back from the episode picker returns to the map, not the sheet you came from. A sheet opened from the Missing list returns to the map, not the list. | minor | [11](ux-review/11-episode-picker.png), [15](ux-review/15-missing-list.png) | Q4 | S | no |
| UX-09 | Check for a new build | With no new build it always waits the full 30 s. Cancel and Back do nothing: `check_now` never reads `iscanceled()`. | minor | [21](ux-review/21-check-new-build.png) | Q1 | S | no |
| UX-10 | Countdown | At 20:50 on Dec 7, the map says **10** DAYS (whole days, floored) while the widget and start-up notification say **11** days (calendar days, `widgets.days_left`). | minor | [07](ux-review/07-finale.png), [01](ux-review/01-hero-on-open.png); widget text | Q2 | S | no |
| UX-11 | Confirms | "Mark 6 episodes of Loki (Season 1) watched?" opens on Cancel: 2 extra presses for an action just chosen. Sign-in confirms open on the action, so the two kinds behave differently. | minor | [12](ux-review/12-mark-watched-confirm.png) | Q3 | S | no |
| UX-12 | Faces lists | In the sheet, the INTRODUCING faces take focus but OK does nothing (a dead stop). In chapter rows, ← on the first face wraps to the last and scrolls the row. | polish | [09](ux-review/09-detail-in-progress.png) | Q5 | S | no |
| UX-13 | Exit | Back from anywhere on the map goes to the tabs; Back again closes Doomsday without asking. | polish | task 10 | P9 (option) | S | yes |
| UX-14 | Wording | The same thing has different names:<br>• "WATCH" (buttons) vs "Play" (action list).<br>• "MORE" (button) vs "More options…" (list item) vs "Doomsday" (that menu's heading).<br>• "Missing titles" vs "Not in your library yet" vs "NOT IN LIBRARY".<br>• "user name" vs "username" in sign-in.<br>Labels that don't say what they do:<br>• PLAY ROUTE (starts at up next, skips watched) vs PLAY ROUTE FROM HERE (includes watched).<br>• The playlist note under PLAY ROUTE ("Plays this route in order on your TV…") reads as if it described PLAY ROUTE. | minor | [03](ux-review/03-controls-row.png), [08](ux-review/08-action-list.png), [14](ux-review/14-options-menu.png) | Q7 | S | no (text only) |
| UX-15 | Series | The sheet's WATCH and the hero don't say which episode will play. The sheet shows only "0 of 6 episodes watched". | minor | [10](ux-review/10-detail-series.png) | Q8 | S | no |
| UX-16 | Feedback | Saving a playlist reports success only in a `font12` note at the right edge. Playing a series fetches its episodes on the GUI thread with no spinner (`home._play` → `player.play`), so on a slow server the press looks ignored. | polish | [16](ux-review/16-playlist-saved.png); code | Q9 | S | no |
| UX-17 | Settings | Settings can't be reached from inside Doomsday. MORE has Refresh, Missing, Connection check, Check for a new build and Sign out, but no Settings. | polish | [14](ux-review/14-options-menu.png) | Q10 | S | no |
| UX-18 | Own sign-in | The Quick Connect code is body-size text inside Kodi's progress dialog. That dialog is skin-dependent: 4 lines here, and other skins may show fewer. There is no server discovery, so the address is typed with the D-pad. Affects only users without Jellyfin for Kodi. | minor | [20](ux-review/20-quick-connect.png) | P8 | M–L | yes |
| UX-19 | Connection check | Jellyfin for Kodi's account is shown as a hex user id ("as 4a6f686e…"), not a name. | polish | (text viewer) | Q11 | S | no |
| UX-20 | Safe area | At the top of the page the countdown's DAYS / HOURS / MINUTES / SECONDS labels sit at about y = 1040 of 1080, outside the 90% title-safe area. They are only at risk on a TV that overscans; everything else stays inside 5%. | polish | [01](ux-review/01-hero-on-open.png) | Check on the owner's TV first; if clipped, raise the hero stats and ticker by about 30 px | S | yes (if moved) |

What already works well, and should stay:
- The ±8-row poster window kept up with fast scrolling.
- Focus stays where it was after a refresh and after marking a title watched.
- Errors say what happened and offer the next step.
- Route switching stays inside Doomsday.
- Tabs, faces, chapter panels and the finale all have a clear focus state. Only the tiles (UX-01) and the red primary button are weak.
- Text inside Doomsday's own windows is large enough at 1080p. Stop meta caps are about 18 px; *muted* text is 7.8:1 on ink. Only the *dim* text (3.3:1) is a problem.

---

## 5. Proposed changes for approval

### P1. A focus you can see on every tile (UX-01)

**Why:** the map is the whole add-on, and on the watched part of the road the focus is close to invisible from the sofa.

**Options:**
- **A. A stronger focus frame:**
  - focus becomes an 8 px white frame with a soft outer glow (pre-rendered) and a 112% zoom;
  - the watched frame drops to 2 px white at about 60%, and the seal keeps saying "watched";
  - the primary button gets the same white frame when focused.
- **B. A marker next to the tile:** a small red bar or chevron beside the focused stop's label (left or right, matching the label side). It is visible whatever the tile's state.
- **C. Spotlight:** non-focused tiles and labels drop to about 70%.

**Recommendation:** A plus B.
- C changes the look of the whole map and fights the watched/missing tints.
- Size M: new textures and `gen_skin.py`, no Python changes.

### P2. An empty route that tells you what to do (UX-02)

**Why:** when nothing is matched, a new user sees no focus and no next step. That is easy to hit, for example while Jellyfin for Kodi is still syncing, or when titles have no TMDB id.

**Options:**
- **A. Fix the scrolling only:** with the hero empty, focusing the tabs must scroll the page so they are visible. No visible change.
- **B. Add hero buttons for the empty state:**
  - SEE WHAT'S MISSING (opens the Missing list, 62 titles) and CONNECTION CHECK, with the focus on the first;
  - one line of muted text: "Doomsday matches titles by their TMDB id. If they are in Jellyfin, run the connection check."

**Recommendation:** B, which also takes care of A.

### P3. Left/Right on the road (UX-03)

**Why:** an accidental sideways press should never cost your place. ⏪ ⏩ already move between chapters, and they are on the SHIELD remote.

**Options:**
- **A. Do nothing on a stop.**
- **B. Move to the previous/next stop**, like Up/Down.
- **C. Keep the chapter jumps.**

**Recommendation:** A. It is the most predictable; B gives two keys the same job.

### P4. Show the shortcuts (UX-04)

**Why:** the remote's best shortcuts (hold OK, ⏯, ⏪ ⏩, hold ⏯) are invisible.

**Options:**
- **A. A hint line** under the controls row, left side, `font12` muted: "Hold OK: more · ⏯ Play · ⏪ ⏩ Chapters". Static, one line.
- **B. A one-time tip** the first time the map opens: a notification with the same text.
- **C. A "Remote buttons" entry in MORE** that shows a short text page.

**Recommendation:** A plus C. B is easy to miss and shows only once.

### P5. Make the missing titles visible (UX-06)

**Why:** "what should I get next" is a main reason to look at the map. The plan (§7.4, F21) and upstream both show a count.

**Options:**
- **A. A button in the controls row**, right after the tabs, for example "8 NOT IN LIBRARY", opening the existing list.
- **B. Make the hero's "54 in your library" statistic focusable**, opening the same list.
- **C. Keep it in MORE** and only rename it (Q7).

**Recommendation:** A. It needs one more text image and a control in the row; the row has room.

### P6. Character debuts you can read (UX-05)

**Why:** the debut title is the point of the faces row, and today it is the smallest and dimmest text on the page.

**Options:**
- **A. A caption for the focused face:** one line under the row, `font13` muted, for example "Shang-Chi · Simu Liu · first appears in *Shang-Chi and the Legend of the Ten Rings* (2021)". Unfocused faces keep their short label.
- **B. An "All characters" list:** selecting the hero's "24 OF 122 CHARACTERS MET" opens a list with photos, grouped by chapter; OK opens the title's sheet (PORTING_PLAN §7.8). This turns task 8 into a scroll through one list.

**Recommendation:** A now. B later if the owner wants it (size M).

### P7. Name the title in its action list (UX-07)

**Options:**
- **A. Use Kodi's select dialog** with the title as its heading, like the Options menu, instead of the headless context menu.
- **B. Keep the context menu.**

**Recommendation:** A. It looks like a list dialog rather than a pop-up menu in every skin.

### P8. Doomsday's own sign-in screen (UX-18)

**Why:** this is planned in PORTING_PLAN §7.11 and §9.3: a Doomsday window with a large Quick Connect code and server discovery, so nobody types an IP address with a D-pad.

**Priority:** low for this owner, who signs in through Jellyfin for Kodi. Worth doing before anyone else installs the add-on.

### P9. Exit (UX-13)

The owner asked that Doomsday "stay open until the user chooses to exit".

**Options:**
- **A. Keep it:** Back at the top exits. Pressing Back twice on the map is a deliberate choice.
- **B. Back on the tabs goes to the hero first**, and Back on the hero exits.
- **C. Ask "Leave Doomsday?"**

**Recommendation:** A or B. C adds a dialog to every exit. Reopening takes about a second, so an accidental exit costs little.

---

## 6. Quick fixes

These don't change the design and need no approval.

| # | Fix | For |
|---|---|---|
| Q1 | *Check for a new build*: close on Cancel/Back (check `DialogProgress.iscanceled()` in the wait loop). Stop waiting once Kodi has refreshed the repository and the server's version is known, instead of always waiting 30 s. | UX-09 |
| Q2 | Use one day count everywhere. Recommended: the map's floored whole days (`countdown.days_until`, upstream's rule), also in `widgets.days_left` and the start-up notification. On the last day before release, when 0 whole days are left, the widget says "tomorrow" rather than "out now". Otherwise the home screen says 11 while the map says 10. | UX-10 |
| Q3 | Open the series "Mark … watched?" confirm on **Mark** (`defaultbutton`, as sign-in's `ask()` already does). | UX-11 |
| Q4 | Back returns to where you came from: cancelling the episode picker reopens that title's sheet, and closing a sheet opened from the Missing list reopens the list on the same row. | UX-08 |
| Q5 | Faces: make the sheet's INTRODUCING row non-focusable, and stop the chapter rows from wrapping around. | UX-12 |
| Q6 | Debut titles under faces: *dim* → *muted* (3.3:1 → 7.8:1). | UX-05 |
| Q7 | Wording (text only):<br>• action list "Play" → "Watch", matching the buttons;<br>• "More options…" → "Options…" and the Options menu's heading "Doomsday" → "Options" (the MORE button's label stays as it is);<br>• "Missing titles (8)" → "Not in your library (8)";<br>• one spelling of "user name" throughout sign-in;<br>• playlist note → "Save as playlist keeps this route in order for any Jellyfin app.";<br>• the *Play route* notification says "from up next, skipping what you've watched". | UX-14 |
| Q8 | Series sheet: put the next episode in the episode line, for example "0 of 6 episodes watched · next: S1 E1". | UX-15 |
| Q9 | Feedback: a notification after *Save as playlist* succeeds, and the busy spinner while a series' episodes are fetched for Play / Choose episode. | UX-16 |
| Q10 | Add *Settings* (`Addon.OpenSettings(script.doomsday)`) to the Options menu. | UX-17 |
| Q11 | Connection check: show the user name returned by `/Doomsday/api/me` instead of Jellyfin for Kodi's user id. | UX-19 |
| Q12 | Docs:<br>• CONTRACT.md's key table: note which keys the SHIELD remote has (no Info, Page or Channel; hold ⏯ = Info).<br>• INSTALL.md: a short "Remote" section with hold OK, ⏯, ⏪ ⏩, hold ⏯, the ≡ remap option, and the keyboard's voice input and *IP address* button for sign-in (once checked on the device). | UX-04 |
| Q13 | If P2 is not approved, at least fix the scrolling (P2 option A), so the focused tab is on screen in the empty state. | UX-02 |

---

## Sources

- Kodi source, branch Omega (Kodi 21): [`xbmc/platform/android/activity/AndroidKey.cpp`](https://github.com/xbmc/xbmc/blob/Omega/xbmc/platform/android/activity/AndroidKey.cpp) and [`system/keymaps/keyboard.xml`](https://github.com/xbmc/xbmc/blob/Omega/system/keymaps/keyboard.xml). Line numbers as of commit `f8815ee`.
- [Kodi wiki: Context menu](https://kodi.wiki/view/Context_menu): a long press of OK opens it.
- [NVIDIA: Know your SHIELD TV](https://www.nvidia.com/en-us/shield/support/shield-tv/know-your-shield-tv/): the Settings (≡) button opens Settings by default and can be customised.
- [Emby forum: 2019 NVIDIA SHIELD menu/guide button](https://emby.media/community/topic/86321-2019-nvidia-shield-menuguide-button): users report the menu button must be set to pass through to apps.
- [Stark Insider: NVIDIA SHIELD TV remote](https://starkinsider.com/?p=201844): button set, backlight, mic, remote finder.
- [Notebookcheck](https://www.notebookcheck.net/The-new-SHIELD-TV-remote-has-a-Netflix-branded-button-but-it-can-be-re-assigned-or-disabled.440607.0.html) and [HotHardware](https://hothardware.com/news/how-remap-nvidia-shield-tv-remotes-netflix-button): remapping the Netflix button.
