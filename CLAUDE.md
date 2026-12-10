# Workspace Manager — Development Guide

All memories and preferences should be stored in this file, not in Claude's memory system, so they work across all machines.

## Rules

- **Look before you push.** Run `git fetch` and compare with the remote before every push. If it has moved on, behind or diverged, show the incoming commits and propose how to bring them in, by default a merge (`git pull --no-rebase`). Don't push, merge, or rebase until the owner says yes.
- **Merge, don't rebase.** Rebasing rewrites history, so rebase only when the owner asks. This repo's pull requests are merged with merge commits for the same reason.
- **Pushing never overwrites the remote.** Never force-push unless the owner asks. Nothing in this project's workflow needs one. If asked, check once more before doing it, and lay out what it would destroy: the remote commits it would discard (`git log --oneline <local>..<remote branch>`), who else has them (other machines, pull requests, CI), and any tags or releases pointing at them. Then ask again, and force-push only if the owner confirms after seeing all of that.
- The `workspace` plugin's skills follow these three rules too, and the push commands `workspace` prints include the fetch and a merging pull.
- **Always commit and push before running tests.** Tests previously destroyed this project via `shutil.move`. Safety guards exist but the commit-first rule is non-negotiable.
- **Always run `git status` before claiming the tree is clean.** The user edits files outside of Claude. Never say "already pushed" or "nothing to commit" without checking first.
- **Never use `rm` when reorganizing.** Move files to their new location with `mv` or `git mv`. Removing and recreating loses git history.
- **Python 3 stdlib only.** No third-party runtime dependencies (`dependencies = []` in `pyproject.toml`). The `uv_build` build backend is build-time only and is allowed.
- **Keep the maintainer's environment out of the project.** See the next section. The repo is public.

## Keep the maintainer's environment out

The maintainer's machine, accounts, and workspace are not project material. Running this tool on them is how it gets tested, so their details pass through every session. None of it may land in anything that's shared.

**Where this applies:** code, tests and fixtures, the example config, docs and ADRs, help text, commit messages, branch names, and pull request and issue titles, descriptions, and comments.

**Never include:**
- usernames, home directory paths (`/Users/<name>`, `/home/<name>`), or hostnames and machine names
- email addresses, other than the git author's GitHub noreply address that git adds itself
- names of the maintainer's orgs, repos, or projects, other than this project's own public ones (`LumaWorkshop/workspace-manager`, and the `LumaStack/luma-catalog-prototype` policies it follows)
- the maintainer's own hosts and URLs, such as self-hosted git servers or NAS paths
- what's in their workspace: folder and repo names from `workspace scan`, notebook titles, file names
- temp and session paths (`/private/tmp/...`, `/var/folders/...`, scratchpad paths)
- secrets of any kind: tokens, keys, passwords
- their infrastructure and setup: that they self-host anything, how their servers are configured, what software and apps they run, and what permissions their tokens have. A finding from a real run is written as general guidance about the tool, never as an account of their setup

**Use placeholders instead**, the ones the project already uses: `you` and `someone` for owners, `personal`, `org-1`, and `org-2` for orgs, `macbook-personal` and `macbook-work` for machines, `~/Workspace` for the workspace root, `/Users/you` when an absolute path is unavoidable, and `example.com` for hosts.

**Describe real runs without their data.** "Ran scan on a real workspace: 62 repos found, 15 with no remote" is fine. The list it printed is not. The same goes for pasted command output, test failures, and tracebacks: replace real paths and names with placeholders before quoting them.

**Check before every commit and every PR.** Review the staged diff and the message for the items above. This catches the common ones without the project naming anyone:

```bash
git diff --cached | grep -n -i -E "$HOME|$USER|$(hostname -s)"
```

That command can't know the maintainer's org and repo names, or recognise a description of their setup, so read the diff as well. If anything matches, fix it before committing.

**If something already pushed is affected, stop and tell the maintainer, and do nothing else.** Don't close pull requests, open replacements, delete branches, or rewrite history to cover it: each of those leaves its own visible trace, and GitHub keeps every pull request's commits regardless. Say what was exposed and where, and let the maintainer choose. Removing a pull request's commits from GitHub takes a request to GitHub Support.

## Project structure

- `pyproject.toml` — package metadata; `[project.scripts]` installs the `workspace` command
- `src/workspace/cli.py` — the CLI (stdlib only)
- `src/workspace/config.example.json` — example config, shipped inside the package
- User config is NOT in the repo: it lives in `~/.config/workspace-manager/` (or `$XDG_CONFIG_HOME/workspace-manager/`), holding the shared `config.json` (may be a cloned repo) and this machine's `config.local.json`
- `tests/test_workspace.py` — unit tests
- `docs/` — design docs

## Command line

- The CLI follows the [command-line-interface bundle](https://github.com/LumaStack/luma-catalog-prototype/tree/main/catalog/bundles/command-line-interface) and [clig.dev](https://clig.dev). Read its policies before changing a command, flag, help page, or message.
- Decisions that overrule or fill gaps in those guides live in `docs/decisions/` (see its README). Only `provisional` or `stable` records are in force; never promote a `draft` without the owner saying so. One record per decision: combine decisions only when they stand or fall together, never because they came up together (see the README's *One record per decision*).
- Help pages are hand-written in `HELP` and `USAGE` in `cli.py`. Add a command there and in `build_parser()` together; the tests fail if they disagree.
- Exit with `EXIT_OK`, `EXIT_FAILED`, or `EXIT_CANNOT_RUN`, never a bare number (ADR-0001).
- Messages go to stderr through `say()` and `refuse()`; only data goes to stdout (ADR-0002). Add every new refusal to `TestMessages.test_refusals`.

## Testing

Run tests: `uv run python -m unittest tests.test_workspace -v`

Run the end-to-end test: `uv run python -m unittest tests.test_e2e -v`. It builds the wheel, installs it with `uv tool install` into temporary tool folders, and takes a throwaway workspace through config, init, scan, move, drift and pull against real git repos. Config, state, git's global config and the workspace root are all temporary, so it never touches the real ones. Needs `uv` and `git`; set `E2E_WHEEL` to test a wheel you've already built.

Run the CLI from source: `uv run workspace <command>`

Test safety architecture:
- `setUpModule()` globally patches `shutil.move` and `subprocess.run`, and redirects `CONFIG_DIR`, `CONFIG_FILE`, and `LOCAL_CONFIG_FILE` to an empty temp dir, and sets `$WORKSPACE_MACHINE` to `test-machine`, so tests never touch the real `~/.config/workspace-manager`
- `safe_shutil_move()` and `safe_os_rename()` block any move from inside `~/Workspace`
- `MOVE_LOG` is redirected to a temp file, so tests never write the real move log
- `safe_subprocess_run()` blocks any unpatched shell command
- `SafeTestCase.tearDown()` asserts the real project still exists after every test
- Tests that call `cmd_init` must patch `CONFIG_DIR` and `CONFIG_FILE` to point inside a temp directory
- Keep config paths as module globals in `cli.py` and reference them as `CONFIG_FILE` etc. at call time. If the CLI is split into modules, never `from ... import CONFIG_FILE` — the patches would miss the copy

## Releasing

Follow [docs/releasing.md](docs/releasing.md). Merging, tagging and publishing each change GitHub, so each needs the owner's yes.
