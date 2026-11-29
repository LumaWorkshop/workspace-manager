# Workspace Manager — Development Guide

All memories and preferences should be stored in this file, not in Claude's memory system, so they work across all machines.

## Rules

- **Always commit and push before running tests.** Tests previously destroyed this project via `shutil.move`. Safety guards exist but the commit-first rule is non-negotiable.
- **Always run `git status` before claiming the tree is clean.** The user edits files outside of Claude. Never say "already pushed" or "nothing to commit" without checking first.
- **Never use `rm` when reorganizing.** Move files to their new location with `mv` or `git mv`. Removing and recreating loses git history.
- **Python 3 stdlib only.** No third-party runtime dependencies (`dependencies = []` in `pyproject.toml`). The `uv_build` build backend is build-time only and is allowed.

## Project structure

- `pyproject.toml` — package metadata; `[project.scripts]` installs the `workspace` command
- `src/workspace/cli.py` — the CLI (stdlib only)
- `src/workspace/config.example.json` — example config, shipped inside the package
- User config is NOT in the repo: it lives in `~/.config/workspace/` (or `$XDG_CONFIG_HOME/workspace/`), holding `config.json` and `.env` (may be a cloned repo)
- `tests/test_workspace.py` — unit tests
- `docs/` — design docs

## Testing

Run tests: `uv run python -m unittest tests.test_workspace -v`

Run the CLI from source: `uv run workspace <command>`

Test safety architecture:
- `setUpModule()` globally patches `shutil.move` and `subprocess.run`, and redirects `CONFIG_DIR`, `CONFIG_FILE`, and `ENV_FILE` to an empty temp dir so tests never touch the real `~/.config/workspace`
- `safe_shutil_move()` blocks any move from inside `~/Workspace`
- `safe_subprocess_run()` blocks any unpatched shell command
- `SafeTestCase.tearDown()` asserts the real project still exists after every test
- Tests that call `cmd_init` must patch `CONFIG_DIR` and `CONFIG_FILE` to point inside a temp directory
- Keep config paths as module globals in `cli.py` and reference them as `CONFIG_FILE` etc. at call time. If the CLI is split into modules, never `from ... import CONFIG_FILE` — the patches would miss the copy
