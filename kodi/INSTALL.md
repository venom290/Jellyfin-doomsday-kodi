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

Versions are the upstream version plus a build number: `1.0.1.1` is upstream 1.0.1, build 1. The plugin keeps upstream's id, so:

- If you already have upstream's Doomsday 1.0.1, Jellyfin shows this build as an update.
- If you also keep upstream's repository (`https://raw.githubusercontent.com/tjklint/jellyfin-doomsday/gh-pages/manifest.json`), a newer upstream release would replace this build. Remove upstream's repository to stay on this one.
- Either plugin works with the Kodi add-on. This build is where Kodi-specific server features will land.

Maintainers publish a new plugin build with:

```
python3 kodi/tools/publish_plugin.py --branch gh-pages --base-url https://venom290.github.io/Jellyfin-doomsday-kodi/
```

This needs Node 22+ and the .NET 10 SDK. The script builds the map, builds the plugin, runs its tests, and updates `jellyfin/manifest.json`. It keeps the last three versions.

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
