# GitHub Repo Hub

A small desktop app for **finding GitHub repositories by category and niche, and installing them with one click** — no browser tabs, no copy-pasting clone URLs.

Single file. Pure Python standard library. No `pip install` required.

![Python](https://img.shields.io/badge/python-3.8%2B-blue)
![License](https://img.shields.io/badge/license-MIT-green)
![Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen)

---

## What it does

| Feature | Detail |
|---|---|
| **Category browsing** | 10 curated niches — AI & LLM, Automation, Web Dev, Data & Analytics, Trading & Finance, DevOps, Security, CLI Tools, GUI & Desktop, Mobile. Each maps to a real GitHub search qualifier. |
| **Keyword search** | Free text, combined with category and filters |
| **Filters** | Language (16), minimum stars (0 → 10,000), license (MIT / Apache-2.0 / GPL-3.0 / BSD-3-Clause), sort (best match / most stars / recently updated / newest) |
| **Results table** | Sortable columns: repository, description, ★ stars, language, license, last updated |
| **One-click install** | `git clone --depth 1`, with automatic **ZIP download fallback** if git is unavailable. Collision-safe naming (`repo`, `repo-2`, …) |
| **Open on GitHub** | Jump to the repo page in your default browser |
| **Open install folder** | Reveal the installed repo in Finder / Explorer / file manager |
| **Activity log** | Human-readable status of every search and install |
| **Caching** | 15-minute response cache to survive GitHub's rate limits |
| **Settings** | Personal access token + custom install directory, persisted to disk |

---

## Quick start

```bash
python3 github_repo_hub.py
```

That's it. If Python 3.8+ is installed, it runs.

### Verify your install

```bash
python3 github_repo_hub.py --selftest
```

Runs 16 checks — unit tests, a live GitHub API search, and a real ZIP install into a temp directory. Expect:

```
16 passed, 0 failed
```

---

## Cloning this project

Replace `aycodewith-tech` with your own account if you forked it.

```bash
# HTTPS
git clone https://github.com/aycodewith-tech/Gitrepohub.git
cd Gitrepohub
python3 github_repo_hub.py
```

```bash
# SSH
git clone git@github.com:aycodewith-tech/Gitrepohub.git
cd Gitrepohub
python3 github_repo_hub.py
```

### Pushing it up for the first time

```bash
cd ~/Downloads/Gitrepohub
git init
git add .
git commit -m "GitHub Repo Hub v1.0.0"
git branch -M main
git remote add origin https://github.com/aycodewith-tech/Gitrepohub.git
git push -u origin main
```

---

## Installation per operating system

### macOS

```bash
chmod +x install.sh
./install.sh
```

Creates a `.app` bundle in `~/Applications` and a launcher on your Desktop.

If `tkinter` is missing (rare on macOS, common with certain Homebrew Pythons):

```bash
brew install python-tk
```

### Linux

```bash
chmod +x install.sh
./install.sh
```

Or run the Python file directly. Many minimal distributions ship Python **without** Tkinter — install it first:

| Distro | Command |
|---|---|
| Debian / Ubuntu | `sudo apt install python3-tk` |
| Fedora / RHEL | `sudo dnf install python3-tkinter` |
| Arch | `sudo pacman -S tk` |
| Alpine | `sudo apk add python3-tkinter` |

A `.desktop` entry is installed to `~/.local/share/applications/` so it appears in your application menu.

### Windows

Double-click `install.bat`, or:

```bat
python github_repo_hub.py
```

The official python.org installer includes Tkinter by default. A shortcut is placed on the Desktop, and the app also adds itself to the Start Menu.

> **Note:** `install.bat` uses CRLF line endings — required for `.bat` files to behave correctly under `cmd.exe`.

---

## Using the app

1. **Pick a category** from the left dropdown, or leave it on *All categories*.
2. **Type a keyword** if you want to narrow further, then press **Enter** or click **Search**.
3. **Adjust filters** — language, minimum stars, license, sort order. Changing a filter re-runs the search.
4. **Select a row** to see the full description in the detail panel.
5. Click **Install** to clone it. The repo lands in your install folder (default `~/GitHubRepos`, changeable in **Settings**).
6. Click **Open folder** to reveal it in your file manager.

### Where things are stored

| Path | Purpose |
|---|---|
| `~/.github_repo_hub/settings.json` | Saved token and install directory |
| `~/.github_repo_hub/cache.json` | 15-minute search result cache |
| `~/GitHubRepos/` | Default install location (configurable) |

---

## GitHub rate limits

The unauthenticated GitHub API allows **~10 search requests per minute**. The app caches results for 15 minutes to soften this, but heavy use will still hit the limit.

To raise it to ~30 requests/minute, create a token at
**GitHub → Settings → Developer settings → Personal access tokens → Tokens (classic)**
with **no scopes** (public search needs none), then paste it into the app's **Settings** dialog.

The token is stored in plain text in `~/.github_repo_hub/settings.json` with `0600` permissions. Treat it accordingly.

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| `ModuleNotFoundError: No module named 'tkinter'` | Install Tkinter (see per-OS table above) |
| `403 rate limit exceeded` | Wait a minute, or add a token in Settings |
| `git: command not found` | Install git (`brew install git`, `sudo apt install git`), or the app falls back to ZIP download automatically |
| Window doesn't open on Linux over SSH | Needs a display — use `ssh -X` or run on the desktop session |
| Blank results for an odd keyword | GitHub search qualifiers are literal; try simpler terms |

---

## Architecture

Everything lives in `github_repo_hub.py` (697 lines):

| Component | Responsibility |
|---|---|
| `Settings` | Load/save JSON config |
| `Cache` | TTL-based JSON response cache |
| `Repo` | Dataclass with `from_api()` parser |
| `GitHub` | Search API client with error normalization |
| `install_repo()` | Clone with ZIP fallback, unique target naming |
| `launch_gui()` | Tkinter interface |
| `selftest()` | Headless test suite used by `--selftest` |

Only Python standard library modules are used: `tkinter`, `urllib`, `json`, `subprocess`, `zipfile`, `pathlib`, `threading`, `dataclasses`, `tempfile`.

---

## Roadmap

- [ ] Saved searches / favourites
- [ ] Sort by issue count and recent commit activity
- [ ] In-app README preview before installing
- [ ] Update-all-installed via `git pull`
- [ ] Dark mode

---

## License

MIT — see [LICENSE](LICENSE).

Built by [aycodewith-tech](https://github.com/aycodewith-tech/).
