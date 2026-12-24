# Changelog

All notable changes to Trackarr are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/), and versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [1.1.0] - 2026-12-24

### Added
- **Activity shows who did what**, with a filter by user (automatic work is "System").
- **Test all** button for indexers, and a **Wanted** filter on the Tracks page.
- **Quality upgrades**: optionally grab a better format (e.g. MP3 → FLAC) for songs you already
  have, and replace the old file. Works from both the scheduled search and the RSS feed.
- **Recycle bin auto-purge**: delete recycle-bin files older than a chosen number of days.
- **Recycle bin**: deleted songs are moved to a folder instead of being erased (optional).
- **Collapsed release list**: the Add Track page shows the best edition, with "Show all N editions".
- **Auto-stop seeding** after a chosen ratio.
- **Move files** to follow a changed root folder (Settings → Maintenance).
- **Preferred countries** (default `US,CA`) for search results and automatic grabbing, with
  an "all countries" override on the Add Track page for songs only released elsewhere.
- **Media Management** (**Settings → Media Management**): a root folder for your music with
  free-space display, a live naming-format preview, and automatic folder creation (on by
  default).
- **Per-artist root folders**: give an artist its own folder (**Artists → Edit**), or leave it
  empty to use the default.

### Changed
- Build the Docker image on Alpine, cutting reported vulnerabilities from ~390 to ~20.

## [1.0.1] - 2026-12-23

### Changed
- Publish the Docker image to Docker Hub (`dabuseck/trackarr`) as well as ghcr.io.
- Keep the Docker Hub overview in sync with the GitHub README automatically.

## [1.0.0] - 2026-12-23

### Added
- First release: single-track music automation with search, download, import, accounts,
  and a sortable Downloads page.
