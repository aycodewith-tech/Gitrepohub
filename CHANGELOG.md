# Changelog

All notable changes to GitHub Repo Hub are documented here.
This project follows [Semantic Versioning](https://semver.org/).

## [1.0.0] — 2026-12-11

### Added
- Category browsing across 10 curated niches, each mapped to a GitHub
  search qualifier.
- Free-text keyword search combined with category and filters.
- Filters for language, minimum stars, license, and sort order.
- Sortable results table showing repository, description, stars, language,
  license, and last-updated date.
- One-click install via `git clone --depth 1`, with an automatic ZIP
  download fallback when git is unavailable.
- Collision-safe install naming (`repo`, `repo-2`, …).
- "Open on GitHub" and "Open install folder" actions.
- Activity log reporting the status of every search and install.
- 15-minute response cache to soften GitHub's rate limits.
- Settings dialog for a personal access token and a custom install directory.
- `--selftest` suite: 16 checks covering unit tests, a live API search, and
  a real ZIP install.
- Cross-platform installers: `install.sh` (macOS/Linux) and `install.bat`
  (Windows, CRLF line endings).

### Notes
- Zero third-party dependencies; Python standard library only.
- Requires Python 3.8+.

---

## Planned

- Saved searches and favourites.
- Sort by issue count and recent commit activity.
- In-app README preview before installing.
- Update-all-installed via `git pull`.
- Dark mode.
