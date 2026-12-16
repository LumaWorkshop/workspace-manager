---
type: issue
title: find-old-path misses symlinks, ~/.local/bin and editable installs
raised: 2026-12-16
status: open
related: ADR-0018
---

# `find-old-path` misses symlinks, `~/.local/bin` and editable installs

## Summary

`plugins/workspace/scripts/find-old-path.py` searches the places tools keep
state for an old path ([ADR-0018](../decisions/ADR-0018-move-checks.md), layer
2). Three kinds of reference to a moved folder fall outside what it looks at,
and all three are common for a repo that is also a tool installed from its own
clone.

## How it came up

A folder holding several repos was moved. The dry run and the skill's repairs
came back clean, but afterwards:

- a command in `~/.local/bin` was a symlink into the moved folder, and now
  pointed nowhere;
- two more links in `~/.local/bin` were already broken, by an earlier rename of
  the same folder, and nothing had reported them then either.

## The gaps

- **`~/.local/bin` isn't searched.** `places()` lists `~/.local/share` and
  `~/.local/state`, but not `~/.local/bin`, which is where `uv tool`, `pipx` and
  hand-made links put commands.
- **Symlinks are skipped everywhere.** `check_file()` returns early on
  `is_symlink()`, and the walk doesn't descend into symlinked folders. That
  avoids reading the same file twice, but a link's **target** is never compared
  with the old path, and a link into the moved folder is exactly the kind of
  reference a move breaks.
- **Editable installs are below `MAX_DEPTH`.** A `uv tool` installed as
  editable keeps its path in a `.pth` file in
  `~/.local/share/uv/tools/<tool>/lib/python3.X/site-packages/`, six levels
  under `~/.local/share`; the walk stops at five. The tool's
  `uv-receipt.toml` (three levels down) is found when it names the path, but the
  file that actually makes the tool import from the folder is not.

## Possible direction

- Add `~/.local/bin` to `places()`, at depth 0 or 1.
- For symlinks, read the target with `os.readlink()` and compare it with the
  path forms, reporting hits with `"where": "link"`, without following the link.
  Optionally also report links whose target is already missing, since they're
  usually earlier moves nobody repaired.
- Look for `*.pth` files under tool environments (`uv/tools/*`, `pipx/venvs/*`)
  regardless of depth, or raise the depth just for those roots.

## Open questions

- Should already-broken links that **don't** match the old path be reported? They
  aren't caused by this move, but this is the only time anything looks.
- Is the repair for an editable tool (reinstall from the new path) something the
  skill should suggest, or only report?
