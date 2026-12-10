#!/usr/bin/env python3
"""Find where tools outside a folder still refer to its old path (ADR-0018, layer 2).

Searches the places tools usually keep state, outside the folder itself, for
every form the path takes. Read-only: it never changes or deletes anything.
Prints each hit with the file it's in; deciding what owns a hit, and whether it
matters, is left to whoever runs it.

Usage:
  find-old-path.py <old-path> [--new <new-path>] [--json]
"""

import argparse
import json
import os
import subprocess
import sys
import urllib.parse
from pathlib import Path

MAX_DEPTH = 5
MAX_BYTES = 5_000_000
MAX_FILES = 100_000

# Folders that hold downloaded packages, caches, logs or trash, not tool state
SKIP_DIRS = {
    ".git", "node_modules", "__pycache__", ".venv", "venv",
    ".Trash", ".cache", ".npm", ".bun", ".pnpm-store", ".cargo", ".rustup", ".gradle", ".m2",
    "Caches", "CachedData", "Code Cache", "GPUCache", "Service Worker",
    "Logs", "logs", "CrashReporter", "go", "pkg",
}


def forms(path, home):
    """Every form a path commonly takes in other tools' files, as (label, bytes)."""
    path = str(path).rstrip("/")
    found = [("path", path)]
    if path == str(home) or path.startswith(str(home) + "/"):
        found.append(("~ path", "~" + path[len(str(home)):]))
    quoted = urllib.parse.quote(path)
    if quoted != path:
        found.append(("file URL", "file://" + quoted))
    found.append(("dashed", path.replace("/", "-").replace(".", "-")))
    escaped = path.replace("/", "\\/")
    found.append(("JSON-escaped", escaped))
    return [(label, text.encode()) for label, text in found]


def places(home):
    """Where tools usually keep state: (path, how deep to look)."""
    roots = [
        (home / ".config", MAX_DEPTH),
        (home / ".local" / "share", MAX_DEPTH),
        (home / ".local" / "state", MAX_DEPTH),
        (home / "Library" / "Application Support", MAX_DEPTH),
        (home / "Library" / "LaunchAgents", 1),
    ]
    try:
        entries = sorted(home.iterdir())
    except OSError:
        entries = []
    for entry in entries:
        if entry.name.startswith(".") and entry.name not in SKIP_DIRS and entry.name not in (".config", ".local"):
            roots.append((entry, 0 if entry.is_file() else MAX_DEPTH))
    return roots


def inside(path, folder):
    try:
        Path(path).relative_to(folder)
        return True
    except ValueError:
        return False


def search(old, home, exclude, crontab=True):
    """Hits as dicts: file, form, and where (content or name). Plus whether limits were hit."""
    needles = forms(old, home)
    hits, seen, scanned = [], set(), 0
    truncated = False

    def check_name(path):
        for label, needle in needles:
            if label == "dashed" and needle.decode() in path.name:
                hits.append({"file": str(path), "form": label, "where": "name"})
                return

    def check_file(path):
        nonlocal scanned, truncated
        if path in seen or any(inside(path, e) for e in exclude):
            return
        seen.add(path)
        if scanned >= MAX_FILES:
            truncated = True
            return
        try:
            if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_BYTES:
                return
            data = path.read_bytes()
        except OSError:
            return
        scanned += 1
        for label, needle in needles:
            if needle in data:
                hits.append({"file": str(path), "form": label, "where": "content",
                             "binary": b"\0" in data[:8192]})
                return

    for root, depth in places(home):
        if not root.exists() or any(inside(root, e) for e in exclude):
            continue
        if root.is_file():
            check_file(root)
            continue
        base = len(root.parts)
        for dirpath, dirnames, filenames in os.walk(root):
            here = Path(dirpath)
            if any(inside(here, e) for e in exclude):
                dirnames[:] = []
                continue
            check_name(here)
            for name in filenames:
                check_file(here / name)
            if len(here.parts) - base >= depth:
                dirnames[:] = []
            else:
                dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not (here / d).is_symlink()]

    if crontab:
        try:
            result = subprocess.run(["crontab", "-l"], capture_output=True)
            if result.returncode == 0 and any(n in result.stdout for _, n in needles):
                hits.append({"file": "crontab", "form": "path", "where": "content", "binary": False})
        except OSError:
            pass
    return hits, truncated


def owner(file, home):
    """The folder a hit belongs to, two levels into the place it was found, for grouping."""
    path = Path(file)
    if file == "crontab":
        return "crontab"
    for root, _ in sorted(places(home), key=lambda r: -len(r[0].parts)):
        if path == root:
            return str(root)
        if inside(path, root):
            rel = path.relative_to(root).parts
            return str(root.joinpath(*rel[:2])) if len(rel) > 2 else str(root.joinpath(*rel[:-1]) if len(rel) > 1 else path)
    return str(path.parent)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="find-old-path.py", description=__doc__.split("\n\n")[0])
    parser.add_argument("old", help="the folder's old absolute path")
    parser.add_argument("--new", help="the folder's new path, left out of the search")
    parser.add_argument("--json", action="store_true", help="print the hits as JSON")
    parser.add_argument("--home", help=argparse.SUPPRESS)
    parser.add_argument("--no-crontab", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    home = Path(args.home or Path.home())
    old = Path(os.path.expanduser(args.old))
    if not old.is_absolute():
        parser.error("the old path must be absolute")
    exclude = [old] + ([Path(os.path.expanduser(args.new))] if args.new else [])
    hits, truncated = search(old, home, exclude, crontab=not args.no_crontab)

    groups = {}
    for hit in hits:
        groups.setdefault(owner(hit["file"], home), []).append(hit)
    if args.json:
        print(json.dumps({"old": str(old), "groups": [{"owner": o, "hits": h} for o, h in groups.items()],
                          "truncated": truncated}, indent=2))
        return 0
    for group, group_hits in groups.items():
        print(f"{group}  ({len(group_hits)} file{'s' if len(group_hits) != 1 else ''})")
        for hit in group_hits[:3]:
            extra = ", binary" if hit.get("binary") else ""
            print(f"  {hit['file']}  [{hit['form']} in {hit['where']}{extra}]")
        if len(group_hits) > 3:
            print(f"  and {len(group_hits) - 3} more")
    note = f"{len(groups)} place{'s' if len(groups) != 1 else ''} still refer to {old}"
    if truncated:
        note += f"; stopped after {MAX_FILES} files, so there may be more"
    print(note, file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
