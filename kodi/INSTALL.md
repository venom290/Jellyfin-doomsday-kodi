# Installing Doomsday for Kodi on an NVIDIA SHIELD

These are development builds for testing. You install them once from Kodi's File manager. After that, new builds arrive by themselves.

## What you need first

- **Jellyfin 12.4 or newer** with the **Doomsday** plugin installed. To install it, open Jellyfin and go to *Dashboard → Plugins → Repositories*. Add `https://raw.githubusercontent.com/tjklint/jellyfin-doomsday/gh-pages/manifest.json`. Then install **Doomsday** from the catalog and restart Jellyfin.
- **Kodi 21** on the SHIELD. *Jellyfin for Kodi* (plugin.video.jellyfin) is optional but recommended:
  - If it is signed in, Doomsday uses its sign-in, so you don't sign in again.
  - If it syncs your library, playback goes through your Kodi library, so resume points and watched status work as usual.
- **A web address that serves the builds.** This is the "source" you add in the File manager. See [Where the builds are served from](#where-the-builds-are-served-from) below.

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

The SHIELD has to download the builds over HTTP. There are two options:

| | **A. GitHub Pages (recommended)** | **B. A computer on your network** |
|---|---|---|
| Address | `https://<you>.github.io/<builds-repo>/` | `http://<computer-ip>:8090/` |
| New builds reach the SHIELD | About 1 minute after they are pushed, from anywhere | When that computer has pulled them |
| What you do once | Create one public repository for the builds and add it to the Claude session | Leave a small Python server running on a PC, NAS or the Jellyfin box |
| Privacy | The built add-on is public: GPL code and generated artwork. No server addresses, tokens or personal data | Stays on your network |

**A. GitHub Pages.**
1. Create an empty public repository, for example `doomsday-kodi-builds`.
2. Turn on Pages for it: *Settings → Pages → Deploy from a branch → `main` / root*.
3. Each build is pushed to that repository.

**B. Local server.**
1. Pick a computer that stays on, and give it a fixed address on your network.
2. Each build is committed to the `kodi-dist` branch of this repository, with that address built in. The repository add-on has to know where to look for updates, so the address must be fixed before building.
3. On the computer, clone that branch.
4. Run its `serve_repo.py`. Use `serve_repo.py`, not `python -m http.server`: Kodi's *Install from zip file* needs HTTP range requests.
5. Pull the branch to get each new build.

## Troubleshooting

- **"Requested range was not delivered by the server"**: the web server doesn't support range requests. Use `serve_repo.py` or GitHub Pages.
- **A new file doesn't appear when browsing the source**: Kodi caches the folder listing. Back out of the source and open it again, or restart Kodi.
- **"Could not connect to repository"**: open the build address in a browser on another device. Check that `addons.xml` and `addons.xml.md5` load.
- **Something looks wrong in Doomsday**: open *Options → Connection check*. It checks the device, Jellyfin for Kodi, the server and the Doomsday plugin. It saves the report to `addon_data/script.doomsday/check.txt`. Send that file along with any bug report. Access tokens are never written to it.
- **Kodi's log**: turn on *Settings → System → Logging → Enable debug logging*. The log is at `/sdcard/Android/data/org.xbmc.kodi/files/.kodi/temp/kodi.log` on the SHIELD. You can also open it through *File manager → Profile directory → … → temp*. Doomsday's lines start with `[script.doomsday]`.
