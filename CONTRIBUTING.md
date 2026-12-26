# Contributing

Small, focused PRs are easiest to review.

- **Fix a debut or add a title:** edit the pack in [`packs/`](packs/) and run `dotnet test`.
- **New franchise:** add `packs/<id>.json` (copy [`final-destination.json`](packs/final-destination.json); fields are in [`schema.json`](packs/schema.json)).
  - Every node needs its TMDB id, plus `imdb`, and `tvdb` for shows.
  - Routes: `release` and `chronological` (leave `chronological` out if it would be the same as release order), plus a third only if fans really use it (give it a short `tagline`).
  - Emblem: pick an icon on [game-icons.net](https://game-icons.net) and run `scripts/emblem.sh <artist>/<icon>`, or leave it out for Doomsday's mask. No studio logos.
  - Run `dotnet test` and check it on `dev/up.sh`. CI draws the covers; `scripts/covers.sh <id>` previews them.
- **Code:** follow *Develop* in the [README](README.md); `npm run check` (in `web/`) and `dotnet test` must pass.
- **Commits:** [conventional commits](https://www.conventionalcommits.org/).
- **Bugs and ideas:** open an issue with your Jellyfin version.
