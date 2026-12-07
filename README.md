<div align="center">

# DOOMSDAY

**The whole MCU as a road map in your Jellyfin, counting down to *Avengers: Doomsday*.**

<img src="docs/media/demo.gif" alt="Scrolling the Doomsday map: hero, countdown, Phase One chapter, posters along the road" width="720">

![Jellyfin 12.4+](https://img.shields.io/badge/Jellyfin-12.4%2B-00a4dc?style=for-the-badge&logo=jellyfin&logoColor=white)
![.NET 10](https://img.shields.io/badge/.NET-10-512bd4?style=for-the-badge&logo=dotnet&logoColor=white)
![Svelte 5](https://img.shields.io/badge/Svelte-5-ff3e00?style=for-the-badge&logo=svelte&logoColor=white)
[![Downloads](https://img.shields.io/github/downloads/tjklint/jellyfin-doomsday/total?style=for-the-badge&logo=github&label=Downloads)](https://github.com/tjklint/jellyfin-doomsday/releases)
[![Sponsor](https://img.shields.io/badge/Sponsor-tjklint-ea4aaa?style=for-the-badge&logo=githubsponsors&logoColor=white)](https://github.com/sponsors/tjklint)

</div>

## What you get

- **Three routes:** release order, chronological, or *Road to Doomsday* (the 20 essentials).
- **Your real progress:** watched titles light up from your Jellyfin history on any client. Titles you don't own show as locked, grayscale posters.
- **Characters you've met:** each phase introduces its heroes (122 hand-curated debuts), in colour once you've seen them.
- **One-click playlists:** save a route as a native Jellyfin playlist that plays in order on your TV, phone, or any app.
- **A countdown** to Dec 18, 2026, and Doctor Doom waiting at the end of the road.

<table>
  <tr>
    <td width="66%"><img src="docs/media/chapter.jpg" alt="Phase One chapter with character debuts and the road of posters"></td>
    <td rowspan="2"><img src="docs/media/mobile.jpg" alt="The map on a phone"></td>
  </tr>
  <tr>
    <td><img src="docs/media/finale.jpg" alt="The Avengers: Doomsday finale, with Doctor Doom on his throne"></td>
  </tr>
</table>

No Marvel artwork ships with the plugin: posters, logos and photos come from your own library, or once through your server's TMDB provider and are cached there.

## Install

Needs **Jellyfin 12.4+**. In *Dashboard → Plugins → Repositories*, add:

```
https://raw.githubusercontent.com/tjklint/jellyfin-doomsday/gh-pages/manifest.json
```

Install **Doomsday** from the catalog and restart. Or unzip `Jellyfin.Plugin.Doomsday.dll` from a [release](https://github.com/tjklint/jellyfin-doomsday/releases) into `<config>/plugins/Doomsday/` and restart.

## Use

Open `https://<your-jellyfin>/Doomsday/`. You're signed in automatically if you use Jellyfin's web app in that browser; otherwise use Quick Connect or your password.

Optional, for a built-in feel: with [File Transformation](https://github.com/IAmParadox27/jellyfin-plugin-file-transformation) installed, a **Doomsday** button appears in Jellyfin's header; add [Plugin Pages](https://github.com/IAmParadox27/jellyfin-plugin-pages) too and the map opens inside Jellyfin, with a side-menu entry.

<img src="docs/media/inapp.jpg" alt="The map open inside Jellyfin, with the Doomsday button in the header" width="720">

## Develop

Node 22+, Docker, and the .NET 10 SDK (or Docker).

```bash
cd web && npm ci && npm run build && cd ..   # builds the map into the plugin
dotnet build -c Release && dotnet test -c Release
dev/up.sh                                    # Jellyfin 12.4 on :8097 with placeholder media, login dev/dev
```

`cd web && npm run dev` gives live UI reloads against the dev server. Franchises are JSON packs in [`packs/`](packs/) keyed by TMDB id ([schema](packs/schema.json)); `dotnet test` validates them.

## Contributing

Debut fixes, new titles and new franchises are welcome; see [CONTRIBUTING.md](CONTRIBUTING.md).

## Sponsors

If Doomsday made your rewatch better, you can [sponsor me on GitHub](https://github.com/sponsors/tjklint). ❤️

## License

[GPL-3.0](LICENSE)
