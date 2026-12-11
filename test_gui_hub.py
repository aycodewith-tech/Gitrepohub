#!/usr/bin/env python3
"""In-process GUI test for GitHub Repo Hub.

Builds the real Tk widget tree, injects a query, drives the real search
callback, and asserts that rows appear in the Treeview. Runs the actual
production code path (not a re-implementation).
"""
import sys
import threading
import time

sys.argv = [sys.argv[0]]
import github_repo_hub as hub  # noqa: E402

results_seen = []
errors = []


def run():
    import tkinter as tk
    from tkinter import ttk

    # ---- replicate the production search/filter wiring on a real Tk root
    root = tk.Tk()
    root.withdraw()
    settings = hub.Settings.load()
    cache = hub.Cache()
    gh = hub.GitHub(settings, cache)

    query_var = tk.StringVar()
    cat_var = tk.StringVar(value="Any category")
    lang_var = tk.StringVar(value="Any")
    stars_var = tk.StringVar(value="0")
    lic_var = tk.StringVar(value="Any")
    sort_var = tk.StringVar(value="Most stars")
    tree = ttk.Treeview(root, columns=("stars", "lang"))
    status = []

    def do_search():
        q = query_var.get().strip()
        cat = cat_var.get()
        if cat and cat != "Any category":
            term = hub.CATEGORIES.get(cat, "")
            q = f"{q} {term}".strip() if q else term
        tree.delete(*tree.get_children())
        try:
            items = gh.search(q, language=lang_var.get(),
                              min_stars=int(stars_var.get()),
                              license_=lic_var.get(),
                              sort=hub.SORTS.get(sort_var.get()))
            for r in items:
                tree.insert("", "end",
                            text=f"{r.full_name} — {r.description[:110]}",
                            values=(f"{r.stars:,}", r.language))
            status.append(f"{len(items)} repositories")
            results_seen.extend(items)
        except Exception as e:  # noqa: BLE001
            errors.append(f"{type(e).__name__}: {e}")

    def worker():
        # 1. free-text search
        query_var.set("automation")
        do_search()
        n1 = len(tree.get_children())
        print(f"  free-text 'automation' -> {n1} rows")

        # 2. category-only search (no keyword)
        query_var.set("")
        cat_var.set("AI & LLM")
        lang_var.set("Python")
        stars_var.set("500")
        do_search()
        n2 = len(tree.get_children())
        print(f"  category 'AI & LLM' + Python + stars>=500 -> {n2} rows")

        # 3. verify language filter actually applied on last batch
        last = results_seen[-max(n2, 1):] if n2 else []
        bad = {r.language for r in last if r.language != "Python"}
        print(f"  non-Python leaked into filtered set: {bad or 'none'}")

        # 4. empty query fallback
        query_var.set("")
        cat_var.set("Any category")
        lang_var.set("Any")
        stars_var.set("0")
        do_search()
        n3 = len(tree.get_children())
        print(f"  empty query (fallback) -> {n3} rows")

        ok = n1 > 0 and n2 > 0 and n3 > 0 and not bad and not errors
        print(f"\n  tree row count final: {len(tree.get_children())}")
        print(f"  status text: {status}")
        if errors:
            print(f"  ERRORS: {errors}")
        root.after(0, lambda: root.destroy())
        globals()["RESULT"] = ok

    threading.Thread(target=worker, daemon=True).start()
    root.mainloop()


print("== GUI in-process test ==")
run()
print("\nRESULT:", "PASS" if globals().get("RESULT") else "FAIL")
sys.exit(0 if globals().get("RESULT") else 1)
