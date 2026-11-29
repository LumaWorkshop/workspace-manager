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
- User config is NOT in the repo: it lives in `~/.config/workspace-manager/` (or `$XDG_CONFIG_HOME/workspace-manager/`), holding `config.json` and `.env` (may be a cloned repo)
- `tests/test_workspace.py` — unit tests
- `docs/` — design docs

## Command line

- The CLI follows the [command-line-interface bundle](https://github.com/LumaStack/luma-catalog-prototype/tree/main/catalog/bundles/command-line-interface) and [clig.dev](https://clig.dev). Read its policies before changing a command, flag, help page, or message.
- Decisions that overrule or fill gaps in those guides live in `docs/decisions/` (see its README). Only `provisional` or `stable` records are in force; never promote a `draft` without the owner saying so.
- Help pages are hand-written in `HELP` and `USAGE` in `cli.py`. Add a command there and in `build_parser()` together; the tests fail if they disagree.
- Exit with `EXIT_OK`, `EXIT_FAILED`, or `EXIT_CANNOT_RUN`, never a bare number (ADR-0001).
- Messages go to stderr through `say()` and `refuse()`; only data goes to stdout (ADR-0002). Add every new refusal to `TestMessages.test_refusals`.

## Testing

Run tests: `uv run python -m unittest tests.test_workspace -v`

Run the CLI from source: `uv run workspace <command>`

Test safety architecture:
- `setUpModule()` globally patches `shutil.move` and `subprocess.run`, and redirects `CONFIG_DIR`, `CONFIG_FILE`, and `ENV_FILE` to an empty temp dir so tests never touch the real `~/.config/workspace-manager`
- `safe_shutil_move()` blocks any move from inside `~/Workspace`
- `safe_subprocess_run()` blocks any unpatched shell command
- `SafeTestCase.tearDown()` asserts the real project still exists after every test
- Tests that call `cmd_init` must patch `CONFIG_DIR` and `CONFIG_FILE` to point inside a temp directory
- Keep config paths as module globals in `cli.py` and reference them as `CONFIG_FILE` etc. at call time. If the CLI is split into modules, never `from ... import CONFIG_FILE` — the patches would miss the copy
