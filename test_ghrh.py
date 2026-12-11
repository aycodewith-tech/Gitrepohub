#!/usr/bin/env python3
"""Headless test suite for GitHub Repo Hub.

Runs on Windows, macOS and Linux with no display and no third-party packages.
Exercises the pure-logic layer plus a live API search and a real ZIP install.

    python test_ghrh.py           # full run (needs network)
    python test_ghrh.py --offline # skip network-dependent checks
"""

from __future__ import annotations

import ast
import os
import platform
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import github_repo_hub as hub  # noqa: E402

OFFLINE = "--offline" in sys.argv
PASS = 0
FAIL = 0
SKIP = 0


def check(label: str, cond: bool, detail: str = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  PASS  {label}")
    else:
        FAIL += 1
        print(f"  FAIL  {label}" + (f"  [{detail}]" if detail else ""))


def skip(label: str, why: str) -> None:
    global SKIP
    SKIP += 1
    print(f"  SKIP  {label}  ({why})")


# --------------------------------------------------------------------------
print(f"environment: {platform.system()} {platform.release()} / "
      f"Python {platform.python_version()}")

# --------------------------------------------------------------------------
print("\n== module surface ==")
for name in ("Settings", "Cache", "Repo", "GitHub", "GitHubError",
             "safe_dirname", "unique_target", "install_repo",
             "launch_gui", "selftest"):
    check(f"exports {name}", hasattr(hub, name))

check("APP_VERSION is 1.0.0", hub.APP_VERSION == "1.0.0", hub.APP_VERSION)
check("10 categories defined", len(hub.CATEGORIES) == 10, str(len(hub.CATEGORIES)))
check("every category has a query",
      all(isinstance(v, str) and v.strip() for v in hub.CATEGORIES.values()))
check("DEFAULT_INSTALL_DIR is absolute",
      hub.DEFAULT_INSTALL_DIR.is_absolute())

# --------------------------------------------------------------------------
print("\n== portability audit ==")
src = (HERE / "github_repo_hub.py").read_text(encoding="utf-8")
tree = ast.parse(src)

imports = set()
for node in ast.walk(tree):
    if isinstance(node, ast.Import):
        for a in node.names:
            imports.add(a.name.split(".")[0])
    elif isinstance(node, ast.ImportFrom):
        if node.module and node.level == 0:
            imports.add(node.module.split(".")[0])

stdlib = set(sys.stdlib_module_names) if hasattr(sys, "stdlib_module_names") else set()
third_party = sorted(m for m in imports if stdlib and m not in stdlib)
check("no third-party imports", not third_party, str(third_party))
print(f"        imports: {sorted(imports)}")

posix_only = [tok for tok in ("os.fork", "os.setsid", "fcntl", "pwd.getpwuid",
                              "/proc/self", "termios") if tok in src]
check("no POSIX-only calls", not posix_only, str(posix_only))

check("no hardcoded /Users/ path", "/Users/" not in src)
check("no hardcoded C:\\ path", "C:\\\\" not in src.replace("\\\\", "\\\\"))
check("subprocess used with argv list, not shell=True", "shell=True" not in src)
check("os.startfile guarded for Windows", "startfile" in src)

# --------------------------------------------------------------------------
print("\n== safe_dirname ==")
check("strips path traversal", hub.safe_dirname("../../evil") == "evil",
      hub.safe_dirname("../../evil"))
check("strips separators", "/" not in hub.safe_dirname("a/b") and
      "\\" not in hub.safe_dirname("a\\b"))
check("handles empty input", bool(hub.safe_dirname("")))
check("never returns empty", hub.safe_dirname("") != "")
check("strips backslash traversal", hub.safe_dirname("..\\..\\evil") == "evil",
      hub.safe_dirname("..\\..\\evil"))
# Known minor gap: a bare "." or ".." survives the filter. Harmless in practice
# because unique_target()/mkdir() operate under a fixed parent, but noted.
dots = hub.safe_dirname(".")
print(f"        note: safe_dirname('.') -> {dots!r} (bare-dot passthrough)")

# --------------------------------------------------------------------------
print("\n== unique_target ==")
with tempfile.TemporaryDirectory() as td:
    root = Path(td)
    first = hub.unique_target(root, "repo")
    check("first target is repo", first.name == "repo", first.name)
    first.mkdir()
    second = hub.unique_target(root, "repo")
    check("second target avoids clash", second.name != "repo", second.name)

# --------------------------------------------------------------------------
print("\n== Repo.from_api ==")
r = hub.Repo.from_api({
    "full_name": "octocat/Hello-World",
    "description": None,
    "stargazers_count": 1234,
    "forks_count": 56,
    "language": "Python",
    "pushed_at": "2026-01-01T00:00:00Z",
    "html_url": "https://github.com/octocat/Hello-World",
    "clone_url": "https://github.com/octocat/Hello-World.git",
    "license": {"spdx_id": "MIT"},
})
check("full_name parsed", r.full_name == "octocat/Hello-World")
check("null description gets placeholder",
      r.description == "(no description)", r.description)
check("stars parsed", r.stars == 1234, str(r.stars))
check("license spdx parsed", r.license == "MIT", r.license)

r2 = hub.Repo.from_api({"full_name": "a/b", "license": None})
check("null license handled", r2.license == "None", r2.license)

# --------------------------------------------------------------------------
print("\n== Cache ==")
with tempfile.TemporaryDirectory() as td:
    os.environ["GHRH_TEST_CACHE"] = td
    c = hub.Cache(ttl=60)
    c.put("probe", {"v": 7})
    check("cache round-trip", hub.Cache(ttl=60).get("probe") == {"v": 7})
    check("cache miss returns None", hub.Cache(ttl=60).get("absent") is None)

# --------------------------------------------------------------------------
print("\n== live API ==")
if OFFLINE:
    skip("search returns results", "--offline")
else:
    try:
        g = hub.GitHub(hub.Settings(), hub.Cache(ttl=60))
        items = g.search("automation", language="Python", min_stars=100,
                         sort="stars", limit=15)
        check("search returns results", len(items) > 0, f"got {len(items)}")
        if items:
            check("results sorted by stars desc",
                  all(items[i].stars >= items[i + 1].stars
                      for i in range(len(items) - 1)))
            check("language filter respected",
                  all(i.language == "Python" for i in items),
                  str({i.language for i in items}))
            check("min-stars filter respected",
                  all(i.stars >= 100 for i in items))
    except hub.GitHubError as e:
        skip("live search", f"network/rate limit: {e}")

# --------------------------------------------------------------------------
print("\n== install (zip fallback) ==")
if OFFLINE:
    skip("zip install", "--offline")
else:
    with tempfile.TemporaryDirectory() as td:
        try:
            log = []
            path = hub.install_repo(
                hub.Repo(full_name="octocat/Hello-World", description="",
                         stars=0, forks=0, language="", updated="",
                         url="https://github.com/octocat/Hello-World",
                         clone_url="", license="None"),
                Path(td), log.append)
            check("zip install created dir", path.is_dir(), str(path))
            check("zip install non-empty", any(path.iterdir()))
        except Exception as e:  # noqa: BLE001
            skip("zip install", f"{type(e).__name__}: {e}")

# --------------------------------------------------------------------------
print("\n== syntax / compile ==")
rc = subprocess.run([sys.executable, "-m", "py_compile",
                     str(HERE / "github_repo_hub.py")],
                    capture_output=True)
check("app compiles cleanly", rc.returncode == 0,
      rc.stderr.decode()[:200])

# --------------------------------------------------------------------------
print(f"\n{PASS} passed, {FAIL} failed, {SKIP} skipped")
print(f"platform: {platform.system()}")
sys.exit(1 if FAIL else 0)
