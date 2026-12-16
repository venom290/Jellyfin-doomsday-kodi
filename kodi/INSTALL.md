# Installing Doomsday for Kodi on an NVIDIA SHIELD

These are development builds for testing. You install them once from Kodi's File manager. After that, new builds arrive by themselves.

## What you need first

- **Jellyfin 12.4 or newer** with the **Doomsday** plugin installed. See [The Jellyfin plugin](#the-jellyfin-plugin) below.
- **Kodi 21** on the SHIELD. *Jellyfin for Kodi* (plugin.video.jellyfin) is optional but recommended:
  - If it is signed in, Doomsday uses its sign-in, so you don't sign in again.
  - If it syncs your library, playback goes through your Kodi library, so resume points and watched status work as usual.
- **The build address**, `https://venom290.github.io/Jellyfin-doomsday-kodi/`. This is the "source" you add in the File manager. GitHub Pages has to be turned on once; see [Where the builds are served from](#where-the-builds-are-served-from) below.

## The Jellyfin plugin

This repository publishes its own build of the Doomsday server plugin, next to the Kodi builds:

1. In Jellyfin, go to *Dashboard → Plugins → Repositories*, add a repository named `Doomsday for Kodi` with the URL below, and save:

   ```
   https://venom290.github.io/Jellyfin-doomsday-kodi/jellyfin/manifest.json
   ```

2. Go to *Dashboard → Plugins → Catalog*, open **Doomsday** and install it.
3. Restart Jellyfin.

This build is for Jellyfin 12. Upstream numbers its builds by Jellyfin line: 2.4.2.12 is upstream 2.4.2 for Jellyfin 12. Builds here add a build number to the line: `2.4.2.12001` is upstream 2.4.2, build 1. The plugin keeps upstream's id, so:

- If you already have upstream's Doomsday 2.4.2 (or an earlier build from here, such as `1.0.1.3`), Jellyfin shows this build as an update.
- If you also keep upstream's repository (`https://raw.githubusercontent.com/tjklint/jellyfin-doomsday/gh-pages/manifest.json`), a newer upstream release would replace this build. Remove upstream's repository to stay on this one.
- Either plugin works with the Kodi add-on. This build is where Kodi-specific server features will land.

Maintainers publish a new plugin build with:

```
python3 kodi/tools/publish_plugin.py --branch gh-pages --base-url https://venom290.github.io/Jellyfin-doomsday-kodi/
```

This needs Node 22+ and the .NET 10 SDK, and upstream's release tags (`git fetch upstream --tags`): the version comes from the newest one. The script builds the map, builds the plugin for Jellyfin 12, runs its tests, and updates `jellyfin/manifest.json`. It keeps the last three versions.

## One-time setup on the SHIELD

1. **Allow add-ons from outside Kodi's official repository.**
   - Go to *Settings (cog) → System → Add-ons* and turn on **Unknown sources**. Confirm the warning.
   - On the same page, check that **Updates** is set to *Install updates automatically*. This is the default.
2. **Add the build folder as a source.**
   - Go to *Settings → File manager → Add source*. Select `<None>` and type the build address exactly, including `http://` and the trailing `/`.
   - Name the source `doomsday` and press OK.
   - Kodi checks the address when you save. If it says it can't connect, check the address and that the server is running.
3. **Install the repository.**
   - Go to *Settings → Add-ons → Install from zip file*, open **doomsday** and choose `repository.doomsday-1.0.0.zip`.
   - The message "Doomsday repository – Add-on installed" appears after a few seconds.
4. **Install Doomsday.**
   - Go to *Settings → Add-ons → Install from repository → Doomsday repository → Program add-ons → Doomsday → Install*.
5. **Open it.**
   - Go to *Add-ons → Program add-ons → Doomsday*.
   - To put it on your home screen, open the context menu (long-press Select) on Doomsday and choose *Add to favourites*. Skins with a customisable home menu can also add it as a menu item.

The first time it runs, Doomsday tries the following in order:

- the *Jellyfin for Kodi* sign-in;
- otherwise, its own sign-in, by Quick Connect code or by username and password.

## Remote

The 2019 SHIELD remote has no Info, Page or Channel buttons, so a few things in Doomsday are on long presses. On the map:

| Button | Does |
|---|---|
| D-pad | Moves around. Down from the route tabs goes straight to the title that's up next. Left and Right on a title jump to the previous or next chapter. |
| OK | Opens the focused title's details, or presses the focused button. |
| Hold OK | The focused title's actions: Watch, Choose episode, Play route from here, Mark watched and more. Anywhere else it opens the options. |
| ⏯ Play/Pause | Watches the focused title, from where you stopped. |
| Hold ⏯ | Opens the focused title's details. |
| ⏪ ⏩ Rewind, Fast forward | Jump to the previous or next chapter. Past the last chapter, ⏩ goes to the finale. |
| Back | Goes back to the route tabs. On the tabs or at the top, it closes Doomsday. |

While a video plays, ⏯ ⏪ ⏩ control the video as usual.

Nothing depends on a long press. Everything under *hold OK* is also under **MORE** in a title's details, and the options (Refresh, Not in your library, Connection check, Check for a new build, Settings, Sign out) are the **MORE** button next to the route tabs.

The **≡** button does nothing in Kodi at first, because the SHIELD uses it for its own settings. To use it in Kodi, go to the SHIELD's *Settings → Remotes & Accessories → Customize Settings button* and set it to the app's menu. In Doomsday it then works like holding OK.

## Doomsday on your home screen

Doomsday comes as two add-ons. Kodi installs and updates both together.

- **Doomsday** is under *Add-ons → Program add-ons*. It opens the map, and so does a home menu shortcut to it.
- **Doomsday Lists** is under *Add-ons → Video add-ons*. It holds the lists that skins can show as widgets on the home screen: *Up next*, *Continue watching*, *Next on the route* and *Not in your library*. The same menu has one item per route, which opens the map on that route, and the countdown. *Settings → Home screen → Browse the lists* in Doomsday opens it too.

The lists are a separate add-on because Kodi opens every video add-on in its Videos window first, which briefly showed a menu each time Doomsday was opened. Doomsday Lists uses Doomsday's sign-in and settings and has none of its own.

**What selecting a title does.** It plays the title the same way the map does:

- A title in your Kodi library plays from the library and continues where you stopped, with no resume question.
- For a series, it plays the next episode.
- A title that Jellyfin has but your Kodi library doesn't is played through *Jellyfin for Kodi*.
- A title you don't have opens Doomsday on its route. A route item opens Doomsday on that route, and the countdown opens Doomsday.
- When Doomsday isn't signed in, the lists show a single *Sign in to Doomsday* item, which opens Doomsday.

The lists use the *Jellyfin for Kodi* sign-in or Doomsday's own saved sign-in, and never ask for one.

### Favourites

Favourites work in every skin, including Estuary.

- **The map:** in *Add-ons → Program add-ons*, open the context menu on Doomsday (long-press Select) and choose *Add to favourites*.
- **One list:** in *Add-ons → Video add-ons → Doomsday Lists*, open the context menu on a list, for example *Up next*, and choose *Add to favourites*. The favourite opens that list.

Estuary shows favourites under *Favourites* on the home menu. Most other skins can add a favourites row or a single favourite to their home menu.

**Home menu shortcuts:** a shortcut to Doomsday opens the map, whether the shortcut editor stores `RunScript(script.doomsday)` or `RunAddon(script.doomsday)`. Back on the map returns to where the shortcut was. To open on one route, use the custom action `RunScript(script.doomsday,route=chronological)`. The route ids are `release`, `chronological` and `essentials` (*Road to Doomsday*).

### Widgets

**Estuary** has no custom widgets. Its home *Add-ons* section has a *Program add-ons* row, where Doomsday opens the map, and a *Video add-ons* row, where Doomsday Lists opens the lists. To get one list on Estuary's home screen, add it to favourites (see above), or use a skin with custom widgets.

**Altus:** Doomsday is in the home *Add-ons* section under the *Program add-ons* tab, and Doomsday Lists under the *Video add-ons* tab, which is the one Altus shows first.

**Skins with custom widgets** (Arctic Fuse, Arctic Horizon, Aeon Nox and others):

1. Open the skin's home menu or widget editor. It is usually under *Settings → Skin settings* (*Customise home menu*, *Widgets* or *Manage widgets*). In some skins it is in the context menu of a home menu item.
2. Add a widget. For its source, browse *Video add-ons → Doomsday Lists*, open the list you want, for example *Up next*, and choose *Use as widget* (some skins say *Use this folder*). If the skin asks for a path instead, enter one from the table below.
3. Pick a layout. The lists supply posters and fanart, so poster and landscape layouts both work.
4. Repeat for each list you want. Several Doomsday widgets share one request to Jellyfin.

Menu names differ between skins and versions. These are the usual routes:

- **Arctic Fuse style:** on the home menu item, open the context menu, choose *Edit widgets* (or *Customise → Widgets*), then *Add widget*, and browse *Video add-ons → Doomsday*.
- **Aeon Nox style:** *Settings → Skin settings → Main menu*. Choose a menu item, then *Widget*, then *Video add-ons → Doomsday*.

### Plugin paths

| Path | Shows |
|---|---|
| `plugin://plugin.video.doomsday/` | The Doomsday Lists menu: the lists, one item per route (opens the map on it), the countdown |
| `plugin://plugin.video.doomsday/?list=upnext` | Up next: the next title on your route |
| `plugin://plugin.video.doomsday/?list=continue` | Continue watching: titles you have started |
| `plugin://plugin.video.doomsday/?list=next` | Next on the route: the titles you own that come after Up next and that you haven't finished |
| `plugin://plugin.video.doomsday/?list=missing` | Not in your library: titles on the route that Jellyfin doesn't have |
| `plugin://plugin.video.doomsday/?list=countdown` | The countdown, for example "Avengers: Doomsday in 10 days" |
| `plugin://plugin.video.doomsday/?list=route&route=release` | A whole route, in order. The route ids are `release`, `chronological` and `essentials` (*Road to Doomsday*) |

- The lists follow the route set under *Settings → Home screen → Route for widgets*. By default that is the route you last opened in Doomsday.
- To give one widget its own route, add `&route=<id>`, for example `plugin://plugin.video.doomsday/?list=upnext&route=chronological`.
- For skin makers, the countdown item has two properties. `ListItem.Property(Doomsday.Countdown)` is the number of whole days left, counted the same way as the map, and is 0 on the last day. `ListItem.Property(Doomsday.Released)` is `true` from release day.
- If a skin won't take `?` in a widget path, use `plugin://plugin.video.doomsday/widget/upnext` (and so on) instead.
- Widgets set up before Doomsday Lists existed use `plugin://script.doomsday/...` paths, which no longer work. Change `script.doomsday` to `plugin.video.doomsday` in them, or add them again from *Video add-ons → Doomsday Lists*.

### Keeping widgets up to date

- Kodi reloads add-on widgets by itself when playback starts or stops, and after a library update. The playback reload only happens for widgets the skin doesn't sort, or sorts by last played. Kodi also reloads a widget when its path changes.
- Doomsday keeps a list for up to a minute, so that several widgets can share one request. It clears that copy when playback stops.
- Doomsday's background service sets the home window property `Doomsday.Updated`:
  - after playback stops;
  - after a library change;
  - shortly after midnight, when the countdown moves on.
- If your skin keeps widgets longer than you'd like, add the property to the widget path. Use the skin's custom path option, or its XML:

  ```
  plugin://plugin.video.doomsday/?list=upnext&refresh=$INFO[Window(Home).Property(Doomsday.Updated)]
  ```

### Settings

Under *Add-ons → Program add-ons → Doomsday → Settings → Home screen*:

- **Show the countdown when Kodi starts** (on by default). Shortly after Kodi starts, a notification shows something like "11 days until Avengers: Doomsday · Up next: Guardians of the Galaxy". On release day it says "Avengers: Doomsday is out now".
  - It appears at most once a day, and not while a video is playing.
  - When it is off, the background service makes no network requests at all.
- **Route for widgets:** *Last used* (the default) or a fixed route.
- **Titles in Next on the route:** 1 to 25. The default is 10.

## Getting new builds

You don't need to reinstall anything when there is a new build.

- **On start:** Doomsday asks Kodi to check the repository each time you open it. If there is a newer build, Kodi installs it in the background and a notification says so. Close and reopen Doomsday to use it.
- **Right away:** *Options → Check for a new build* does the same check and waits for the result.
- **By hand, or to roll back:** go to *Add-ons → My add-ons → Program add-ons → Doomsday → Update*. Kodi lists the builds on the server; the last three are kept, so you can go back one or two builds.
- **Kodi on its own:** Kodi checks all repositories once a day.

Each build has a version like `0.1.9124`. The last number goes up with every build. You can see the version under *My add-ons → Doomsday*.

## Where the builds are served from

Builds are published to the `gh-pages` branch of this repository and served by GitHub Pages at:

```
https://venom290.github.io/Jellyfin-doomsday-kodi/
```

That is the address to add as the File manager source. Type it exactly as shown, including the capital letters, the `https://` and the trailing `/`.

**Turning on Pages (once):**
1. On GitHub, open the repository's *Settings → Pages*.
2. Under *Build and deployment*, set *Source* to *Deploy from a branch*.
3. Choose the `gh-pages` branch and the `/ (root)` folder, then *Save*.
4. Wait about a minute, then open the address in a browser. You should see a page listing `repository.doomsday-1.0.0.zip`.

**Notes:**
- GitHub Pages on a private repository needs a paid GitHub plan (Pro or above). On the free plan, *Settings → Pages* asks you to upgrade or make the repository public.
- A Pages site is public even when the repository is private. Only the built add-on is published: GPL code and generated artwork, with no server addresses, tokens or personal data. The source stays private.

**Publishing a build:**

```
python3 kodi/tools/publish_repo.py --branch gh-pages --base-url https://venom290.github.io/Jellyfin-doomsday-kodi/
```

Pages deploys within about a minute of each push.

**Fallback without Pages:** any computer on your network can serve a build with `kodi/tools/serve_repo.py`. Use `serve_repo.py`, not `python -m http.server`: Kodi's *Install from zip file* needs HTTP range requests. Build with `--base-url http://<computer-ip>:8090/` so the repository add-on points there.

## Troubleshooting

- **"Requested range was not delivered by the server"**: the web server doesn't support range requests. Use `serve_repo.py` or GitHub Pages.
- **A new file doesn't appear when browsing the source**: Kodi caches the folder listing. Back out of the source and open it again, or restart Kodi.
- **"Could not connect to repository"**: open the build address in a browser on another device. Check that `addons.xml` and `addons.xml.md5` load.
- **Something looks wrong in Doomsday**: open *Options → Connection check*. It checks the device, Jellyfin for Kodi, the server and the Doomsday plugin. It saves the report to `addon_data/script.doomsday/check.txt`. Send that file along with any bug report. Access tokens are never written to it.
- **Kodi's log**: turn on *Settings → System → Logging → Enable debug logging*. The log is at `/sdcard/Android/data/org.xbmc.kodi/files/.kodi/temp/kodi.log` on the SHIELD. You can also open it through *File manager → Profile directory → … → temp*. Doomsday's lines start with `[script.doomsday]`.
