# Changelog

All notable changes to Trackarr are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/), and versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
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
