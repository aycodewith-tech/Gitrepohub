#!/usr/bin/env python3
"""
GitHub Repo Hub — single-file search + installer for GitHub repositories.

Search by category, niche, language, and popularity. Install a repo directly
to a local folder with git clone (or a zip download when git is unavailable).

Run:  python3 github_repo_hub.py
"""

import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

APP_NAME = "GitHub Repo Hub"
APP_VERSION = "1.0.0"
API = "https://api.github.com"
CACHE_DIR = Path.home() / ".github_repo_hub"
CACHE_FILE = CACHE_DIR / "cache.json"
SETTINGS_FILE = CACHE_DIR / "settings.json"
DEFAULT_INSTALL_DIR = Path.home() / "GitHubRepos"

CATEGORIES = {
    "AI & LLM": 'llm OR ai OR "gpt" OR machine-learning',
    "Automation": "automation OR bot OR workflow",
    "Web Dev": "web OR frontend OR backend OR api",
    "Data & Analytics": "data OR analytics OR etl OR pandas",
    "Trading & Finance": "trading OR finance OR quant OR backtest",
    "DevOps": "devops OR docker OR kubernetes OR ci",
    "Security": "security OR pentest OR ctf",
    "CLI Tools": "cli OR terminal OR tui",
    "GUI & Desktop": "gui OR desktop OR tkinter OR qt",
    "Mobile": "android OR ios OR flutter OR react-native",
}

SORTS = {
    "Best match": None,
    "Most stars": "stars",
    "Most recently updated": "updated",
    "Newest": "created",
}

LICENSE_FILTERS = ["Any", "MIT", "Apache-2.0", "GPL-3.0", "BSD-3-Clause"]


# --------------------------------------------------------------------------
# Settings + cache
# --------------------------------------------------------------------------
def _load_json(path, default):
    try:
        return json.loads(path.read_text())
    except Exception:
        return default


def _save_json(path, data):
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2))
        tmp.replace(path)
    except Exception:
        pass


@dataclass
class Settings:
    token: str = ""
    install_dir: str = str(DEFAULT_INSTALL_DIR)

    @classmethod
    def load(cls):
        d = _load_json(SETTINGS_FILE, {})
        s = cls()
        if isinstance(d, dict):
            s.token = d.get("token", "") or ""
            s.install_dir = d.get("install_dir") or str(DEFAULT_INSTALL_DIR)
        return s

    def save(self):
        _save_json(SETTINGS_FILE, {"token": self.token,
                                   "install_dir": self.install_dir})


class Cache:
    """Tiny TTL cache so the 10 req/min anonymous rate limit is survivable."""

    def __init__(self, ttl=900):
        self.ttl = ttl
        self.data = _load_json(CACHE_FILE, {})

    def get(self, key):
        hit = self.data.get(key)
        if hit and time.time() - hit.get("t", 0) < self.ttl:
            return hit.get("v")
        return None

    def put(self, key, value):
        self.data[key] = {"t": time.time(), "v": value}
        if len(self.data) > 200:
            keep = sorted(self.data.items(),
                          key=lambda kv: kv[1].get("t", 0))[-150:]
            self.data = dict(keep)
        _save_json(CACHE_FILE, self.data)


# --------------------------------------------------------------------------
# GitHub API
# --------------------------------------------------------------------------
@dataclass
class Repo:
    full_name: str
    description: str
    stars: int
    forks: int
    language: str
    updated: str
    url: str
    clone_url: str
    license: str
    topics: list = field(default_factory=list)

    @classmethod
    def from_api(cls, d):
        lic = (d.get("license") or {}).get("spdx_id") or "None"
        return cls(
            full_name=d.get("full_name") or "?",
            description=(d.get("description") or "").strip() or "(no description)",
            stars=d.get("stargazers_count") or 0,
            forks=d.get("forks_count") or 0,
            language=d.get("language") or "-",
            updated=(d.get("pushed_at") or d.get("updated_at") or "")[:10],
            url=d.get("html_url") or "",
            clone_url=d.get("clone_url") or "",
            license=lic,
            topics=d.get("topics") or [],
        )


class GitHubError(Exception):
    pass


class GitHub:
    def __init__(self, settings, cache):
        self.settings = settings
        self.cache = cache
        self.session_opener = urllib.request.build_opener()

    def _get(self, path, params=None):
        url = API + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        key = url
        cached = self.cache.get(key)
        if cached is not None:
            return cached

        req = urllib.request.Request(url)
        req.add_header("Accept", "application/vnd.github+json")
        req.add_header("User-Agent", f"{APP_NAME}/{APP_VERSION}")
        if self.settings.token:
            req.add_header("Authorization", f"Bearer {self.settings.token}")
        try:
            with self.session_opener.open(req, timeout=20) as r:
                payload = json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if e.code == 403 and "rate limit" in (e.read() or b"").decode(
                    "utf-8", "ignore").lower():
                raise GitHubError(
                    "GitHub rate limit reached. Add a personal access token in "
                    "Settings, or wait about a minute.") from e
            if e.code == 401:
                raise GitHubError("Bad GitHub token — check Settings.") from e
            raise GitHubError(f"GitHub API error {e.code}") from e
        except urllib.error.URLError as e:
            raise GitHubError(f"Network error: {e.reason}") from e
        except json.JSONDecodeError as e:
            raise GitHubError("Malformed response from GitHub") from e

        self.cache.put(key, payload)
        return payload

    def search(self, query, language="", min_stars=0, license_="Any",
               sort=None, limit=60):
        q = query.strip()
        if language and language != "Any":
            q += f" language:{language}"
        if min_stars:
            q += f" stars:>={int(min_stars)}"
        if license_ and license_ != "Any":
            q += f" license:{license_}"
        params = {"q": q or "stars:>1000", "per_page": min(limit, 100)}
        if sort:
            params["sort"] = sort
            params["order"] = "desc"
        data = self._get("/search/repositories", params)
        return [Repo.from_api(x) for x in data.get("items", [])]


# --------------------------------------------------------------------------
# Install
# --------------------------------------------------------------------------
def safe_dirname(name):
    # Split on BOTH separators: "/" (POSIX) and "\" (Windows), otherwise a
    # Windows-style "../..\evil" survives as ".._.._evil" instead of "evil".
    base = re.split(r"[\\/]", name or "")[-1]
    return re.sub(r"[^A-Za-z0-9._-]", "_", base) or "repo"


def unique_target(parent: Path, base: str) -> Path:
    target = parent / base
    n = 1
    while target.exists():
        n += 1
        target = parent / f"{base}-{n}"
    return target


def install_repo(repo: Repo, parent_dir: Path, log, ci=None):
    """Clone (preferred) or zip-download a repo. Returns the install path."""
    parent_dir = Path(parent_dir).expanduser()
    parent_dir.mkdir(parents=True, exist_ok=True)
    target = unique_target(parent_dir, safe_dirname(repo.full_name))
    log(f"Installing {repo.full_name} → {target}")

    git = shutil.which("git")
    if git and repo.clone_url:
        log(f"git clone (shallow) {repo.clone_url}")
        p = subprocess.Popen(
            [git, "clone", "--depth", "1", repo.clone_url, str(target)],
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
            env={**os.environ, "GIT_TERMINAL_PROMPT": "0"})
        if ci:
            ci["proc"] = p
        for line in p.stdout:
            line = line.rstrip()
            if line:
                log(line)
        rc = p.wait()
        if rc == 0:
            log(f"Done ✓  {target}")
            return target
        log(f"git clone failed (exit {rc}); falling back to zip download")
        shutil.rmtree(target, ignore_errors=True)

    if not repo.url:
        raise GitHubError("No download URL available")
    owner_repo = repo.full_name
    zip_url = f"{repo.url}/archive/refs/heads/HEAD.zip"
    for branch in ("main", "master"):
        candidate = f"{repo.url}/archive/refs/heads/{branch}.zip"
        try:
            log(f"Downloading {candidate}")
            req = urllib.request.Request(
                candidate, headers={"User-Agent": f"{APP_NAME}/{APP_VERSION}"})
            with urllib.request.urlopen(req, timeout=60) as r:
                data = r.read()
            tmp_zip = parent_dir / f".{safe_dirname(owner_repo)}.zip"
            tmp_zip.write_bytes(data)
            with zipfile.ZipFile(tmp_zip) as z:
                z.extractall(target)
            tmp_zip.unlink(missing_ok=True)
            # archive contains a single top folder — flatten it
            children = list(target.iterdir())
            if len(children) == 1 and children[0].is_dir():
                inner = children[0]
                flat = unique_target(parent_dir, safe_dirname(owner_repo))
                inner.rename(flat)
                target.rmdir()
                target = flat
            log(f"Done ✓  {target}")
            return target
        except Exception as e:  # noqa: BLE001
            log(f"{branch} failed: {type(e).__name__}: {e}")
    raise GitHubError("Could not download repository as a zip")


# --------------------------------------------------------------------------
# GUI
# --------------------------------------------------------------------------
def launch_gui():
    import tkinter as tk
    from tkinter import messagebox, ttk

    settings = Settings.load()
    cache = Cache()
    gh = GitHub(settings, cache)

    root = tk.Tk()
    root.title(f"{APP_NAME}  v{APP_VERSION}")
    root.geometry("1120x720")
    root.minsize(900, 560)

    bg = "#0f1115"
    panel = "#171a21"
    fg = "#e6e9ef"
    muted = "#8b93a7"
    accent = "#2f81f7"

    root.configure(bg=bg)
    style = ttk.Style()
    try:
        style.theme_use("clam")
    except tk.TclError:
        pass
    style.configure(".", background=bg, foreground=fg, fieldbackground=panel)
    style.configure("TFrame", background=bg)
    style.configure("TLabel", background=bg, foreground=fg)
    style.configure("Muted.TLabel", background=bg, foreground=muted)
    style.configure("TButton", background=panel, foreground=fg, padding=6)
    style.map("TButton", background=[("active", accent)])
    style.configure("TEntry", fieldbackground=panel, foreground=fg)
    style.configure("TCombobox", fieldbackground=panel, foreground=fg)
    style.configure("Treeview", background=panel, fieldbackground=panel,
                    foreground=fg, rowheight=26, borderwidth=0)
    style.configure("Treeview.Heading", background="#22262f", foreground=fg)
    style.map("Treeview", background=[("selected", accent)])

    # ---------------- state
    results = []
    busy = False
    work_q = queue.Queue()

    # ---------------- layout
    header = ttk.Frame(root, padding=(14, 12, 14, 6))
    header.pack(fill="x")
    ttk.Label(header, text="⬢ GitHub Repo Hub",
              font=("Helvetica", 18, "bold")).pack(side="left")
    status_var = tk.StringVar(value="Ready")
    ttk.Label(header, textvariable=status_var,
              style="Muted.TLabel").pack(side="right")

    searchbar = ttk.Frame(root, padding=(14, 0, 14, 8))
    searchbar.pack(fill="x")

    query_var = tk.StringVar()
    q_entry = ttk.Entry(searchbar, textvariable=query_var, font=("Helvetica", 13))
    q_entry.pack(side="left", fill="x", expand=True, ipady=4)

    def do_search(*_):
        if busy:
            return
        q = query_var.get().strip()
        cat = cat_var.get()
        if cat and cat != "Any category":
            term = CATEGORIES.get(cat, "")
            q = f"{q} {term}".strip() if q else term
        if not q:
            messagebox.showinfo(APP_NAME,
                                "Type a keyword or pick a category first.")
            return
        set_busy(True)
        status_var.set("Searching…")
        tree.delete(*tree.get_children())

        def work():
            try:
                sort = SORTS.get(sort_var.get())
                lang = lang_var.get()
                items = gh.search(q, language=lang,
                                  min_stars=_int(stars_var.get()),
                                  license_=lic_var.get(), sort=sort)
                root.after(0, lambda: show(items))
            except GitHubError as e:
                root.after(0, lambda: fail(str(e)))
            except Exception as e:  # noqa: BLE001
                root.after(0, lambda: fail(f"{type(e).__name__}: {e}"))

        threading.Thread(target=work, daemon=True).start()

    def _int(v):
        try:
            return int(v)
        except Exception:
            return 0

    q_entry.bind("<Return>", do_search)
    ttk.Button(searchbar, text="Search", command=do_search).pack(
        side="left", padx=(8, 0), ipadx=10)

    filters = ttk.Frame(root, padding=(14, 0, 14, 8))
    filters.pack(fill="x")

    def add_filter(label, var, values, width):
        ttk.Label(filters, text=label, style="Muted.TLabel").pack(side="left")
        cb = ttk.Combobox(filters, textvariable=var, values=values,
                          width=width, state="readonly")
        cb.pack(side="left", padx=(4, 14))
        return cb

    cat_var = tk.StringVar(value="Any category")
    add_filter("Category", cat_var,
               ["Any category"] + list(CATEGORIES), 18)
    lang_var = tk.StringVar(value="Any")
    add_filter("Language", lang_var,
               ["Any", "Python", "JavaScript", "TypeScript", "Go", "Rust",
                "Java", "C++", "C", "C#", "Ruby", "PHP", "Swift", "Kotlin",
                "Shell", "Jupyter Notebook"], 16)
    stars_var = tk.StringVar(value="0")
    add_filter("Min stars", stars_var, ["0", "50", "100", "500", "1000",
                                        "5000", "10000"], 10)
    lic_var = tk.StringVar(value="Any")
    add_filter("License", lic_var, LICENSE_FILTERS, 14)
    sort_var = tk.StringVar(value="Most stars")
    add_filter("Sort", sort_var, list(SORTS), 20)

    # ---------------- results tree
    mid = ttk.Frame(root, padding=(14, 0, 14, 0))
    mid.pack(fill="both", expand=True)

    cols = ("stars", "lang", "license", "updated")
    tree_frame = ttk.Frame(mid)
    tree_frame.pack(fill="both", expand=True)
    tree = ttk.Treeview(tree_frame, columns=cols, show="tree headings")
    tree.heading("#0", text="Repository")
    tree.column("#0", width=430, anchor="w")
    for c, t, w in (("stars", "★ Stars", 90), ("lang", "Language", 110),
                    ("license", "License", 110), ("updated", "Updated", 100)):
        tree.heading(c, text=t)
        tree.column(c, width=w, anchor="w")
    sb = ttk.Scrollbar(tree_frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=sb.set)
    tree.pack(side="left", fill="both", expand=True)
    sb.pack(side="right", fill="y")

    # ---------------- detail pane
    detail = ttk.Frame(root, padding=(14, 8, 14, 0))
    detail.pack(fill="x")
    desc_var = tk.StringVar(value="Select a repository to see details.")
    ttk.Label(detail, textvariable=desc_var, wraplength=1050,
              justify="left").pack(fill="x")

    # ---------------- actions
    actions = ttk.Frame(root, padding=(14, 8, 14, 12))
    actions.pack(fill="x")

    log_box = tk.Text(root, height=7, bg=panel, fg=fg, insertbackground=fg,
                      relief="flat", font=("Menlo", 11))
    log_box.pack(fill="both", padx=14, pady=(0, 12))

    def log(msg):
        log_box.insert("end", f"[{time.strftime('%H:%M:%S')}] {msg}\n")
        log_box.see("end")
        root.update_idletasks()

    lnk = threading.Lock()
    log_lock = threading.Lock()

    def set_busy(v):
        nonlocal busy
        busy = v
        for b in action_buttons:
            b.configure(state=("disabled" if v else "normal"))
        root.configure(cursor="watch" if v else "")

    def show(items):
        results.clear()
        results.extend(items)
        tree.delete(*tree.get_children())
        for r in items:
            tree.insert("", "end", text=f"{r.full_name}  —  {r.description[:110]}",
                        values=(f"{r.stars:,}", r.language, r.license,
                                r.updated))
        set_busy(False)
        status_var.set(f"{len(items)} repositories")
        if items:
            tree.selection_set(tree.get_children()[0])
            tree.focus(tree.get_children()[0])
            on_select()

    def fail(msg):
        set_busy(False)
        status_var.set("Error")
        log(f"ERROR: {msg}")
        messagebox.showerror(APP_NAME, msg)

    def selected_repo():
        sel = tree.selection()
        if not sel:
            messagebox.showinfo(APP_NAME, "Select a repository first.")
            return None
        idx = tree.index(sel[0])
        if 0 <= idx < len(results):
            return results[idx]
        return None

    def on_select(*_):
        r = selected_repo()
        if not r:
            return
        topics = ("  •  " + ", ".join(r.topics)) if r.topics else ""
        desc_var.set(f"{r.full_name}\n{r.description}{topics}")

    tree.bind("<<TreeviewSelect>>", on_select)
    tree.bind("<Double-1>", lambda e: open_in_browser())

    def open_in_browser():
        r = selected_repo()
        if not r:
            return
        opener = "open" if sys.platform == "darwin" else "xdg-open"
        try:
            subprocess.Popen([opener, r.url])
            log(f"Opened {r.url}")
        except Exception as e:  # noqa: BLE001
            log(f"Could not open browser: {e}")

    def install_selected():
        r = selected_repo()
        if not r:
            return
        parent = Path(settings.install_dir).expanduser()
        set_busy(True)
        status_var.set(f"Installing {r.full_name}…")
        log(f"--- install {r.full_name} ---")

        def work():
            try:
                path = install_repo(r, parent, log, ci={"proc": None})
                root.after(0, lambda: done(path))
            except Exception as e:  # noqa: BLE001
                root.after(0, lambda: fail(f"{type(e).__name__}: {e}"))

        def done(path):
            set_busy(False)
            status_var.set("Installed")
            if messagebox.askyesno(
                    APP_NAME,
                    f"Installed to:\n{path}\n\nOpen the folder now?"):
                open_path(path)

        threading.Thread(target=work, daemon=True).start()

    def open_path(path):
        path = str(path)
        if sys.platform == "darwin":
            subprocess.Popen(["open", path])
        elif os.name == "nt":
            os.startfile(path)  # type: ignore[attr-defined]
        else:
            subprocess.Popen(["xdg-open", path])

    def open_install_dir():
        p = Path(settings.install_dir).expanduser()
        p.mkdir(parents=True, exist_ok=True)
        open_path(p)

    def show_settings():
        import tkinter.simpledialog as sd
        win = tk.Toplevel(root)
        win.title("Settings")
        win.configure(bg=bg)
        win.geometry("560x260")
        win.transient(root)
        ttk.Label(win, text="GitHub personal access token (optional)",
                  style="Muted.TLabel").pack(anchor="w", padx=16, pady=(16, 2))
        tok = tk.StringVar(value=settings.token)
        ttk.Entry(win, textvariable=tok, width=64, show="•").pack(
            padx=16, fill="x")
        ttk.Label(win, text="Raises rate limit from 10 to 30 searches/min. "
                            "Token is stored locally in ~/.github_repo_hub.",
                  style="Muted.TLabel", wraplength=520).pack(
            anchor="w", padx=16, pady=(4, 12))
        ttk.Label(win, text="Install folder",
                  style="Muted.TLabel").pack(anchor="w", padx=16)
        idir = tk.StringVar(value=settings.install_dir)
        ttk.Entry(win, textvariable=idir, width=64).pack(padx=16, fill="x")

        def save():
            settings.token = tok.get().strip()
            settings.install_dir = idir.get().strip() or str(DEFAULT_INSTALL_DIR)
            settings.save()
            log(f"Settings saved (install dir: {settings.install_dir})")
            win.destroy()

        ttk.Button(win, text="Save", command=save).pack(pady=16)

    action_buttons = [
        ttk.Button(actions, text="Install selected", command=install_selected),
        ttk.Button(actions, text="Open on GitHub", command=open_in_browser),
        ttk.Button(actions, text="Open install folder", command=open_install_dir),
        ttk.Button(actions, text="Settings", command=show_settings),
        ttk.Button(actions, text="Clear log",
                   command=lambda: log_box.delete("1.0", "end")),
    ]
    for b in action_buttons:
        b.pack(side="left", padx=(0, 8), ipadx=6)

    log(f"{APP_NAME} v{APP_VERSION} ready. Install dir: {settings.install_dir}")
    log("Tip: pick a Category + language, then press Search.")

    q_entry.focus_set()
    root.mainloop()


# --------------------------------------------------------------------------
# Self-test (headless)
# --------------------------------------------------------------------------
def selftest():
    ok = 0
    fail = 0

    def check(name, cond, extra=""):
        nonlocal ok, fail
        if cond:
            ok += 1
            print(f"  PASS  {name}")
        else:
            fail += 1
            print(f"  FAIL  {name}  {extra}")

    print("== unit tests ==")
    check("safe_dirname strips path", safe_dirname("a/b") == "b")
    check("safe_dirname sanitises", safe_dirname("a/b c$d") == "b_c_d")
    check("safe_dirname fallback", safe_dirname("") == "repo")

    import tempfile
    with tempfile.TemporaryDirectory() as td:
        p = Path(td)
        (p / "x").mkdir()
        check("unique_target avoids clash", unique_target(p, "x").name == "x-2")

    repo = Repo.from_api({"full_name": "foo/bar", "description": None,
                          "stargazers_count": 5, "language": "Python",
                          "html_url": "https://github.com/foo/bar",
                          "clone_url": "https://github.com/foo/bar.git",
                          "license": None})
    check("Repo parses null description", repo.description == "(no description)")
    check("Repo parses null license", repo.license == "None")
    check("Repo stars", repo.stars == 5)

    d = Repo.from_api({"full_name": "a/b", "license": {"spdx_id": "MIT"}})
    check("Repo parses spdx license", d.license == "MIT")

    # live API
    print("== live API ==")
    s = Settings()
    c = Cache(ttl=60)
    g = GitHub(s, c)
    try:
        items = g.search("automation", language="Python", min_stars=100,
                         sort="stars", limit=15)
        check("search returns results", len(items) > 0, f"got {len(items)}")
        if items:
            top = items[0]
            check("result has full_name", "/" in top.full_name)
            check("result sorted by stars desc",
                  all(items[i].stars >= items[i + 1].stars
                      for i in range(len(items) - 1)))
            check("language filter respected",
                  all(i.language == "Python" for i in items),
                  str({i.language for i in items}))
            check("min star filter respected",
                  all(i.stars >= 100 for i in items))
    except GitHubError as e:
        print(f"  SKIP  live search ({e})")

    # cache round-trip (no network)
    c2 = Cache(ttl=60)
    c2.put("k", {"v": 1})
    check("cache round-trip", Cache(ttl=60).get("k") == {"v": 1})

    # install via zip fallback into temp dir
    print("== install (zip fallback) ==")
    with tempfile.TemporaryDirectory() as td:
        try:
            lines = []
            path = install_repo(
                Repo(full_name="octocat/Hello-World", description="",
                     stars=0, forks=0, language="", updated="",
                     url="https://github.com/octocat/Hello-World",
                     clone_url="", license="None"),
                Path(td), lines.append)
            check("zip install created dir", path.is_dir(), str(path))
            check("zip install non-empty", any(path.iterdir()))
        except Exception as e:  # noqa: BLE001
            print(f"  SKIP  zip install ({type(e).__name__}: {e})")

    print(f"\n{ok} passed, {fail} failed")
    return 1 if fail else 0


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    launch_gui()
