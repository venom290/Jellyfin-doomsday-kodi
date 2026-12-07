# Contributing

Thanks for helping. Small, focused PRs are easiest to review.

- **Fix a debut or add a title:** edit [`packs/mcu.json`](packs/mcu.json) (TMDB ids, `introduces` for character debuts), then run `dotnet test`. Most contributions are this.
- **New franchise:** add a pack next to `mcu.json` following [`packs/schema.json`](packs/schema.json).
- **Code:** set up with the *Develop* steps in the [README](README.md), check your change on `dev/up.sh`, and make sure `npm run check` (in `web/`) and `dotnet test` pass.
- **Commits:** [conventional commits](https://www.conventionalcommits.org/) (`feat:`, `fix:`, `docs:`…).
- **Bugs and ideas:** open an issue with your Jellyfin version and what you saw.
