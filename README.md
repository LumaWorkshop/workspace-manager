# Workspace Manager

<p align="center">
  <img src="assets/brand/workspace-manager-intro.png" alt="Workspace Manager: same workspace layout on every machine, untrusted and trusted code kept separate, safe reorganizing, catches drift and orphans, each machine gets only what it needs, built for AI agents">
</p>

An opinionated system for organizing workspaces and projects across machines.

## Quick Start

Requires [uv](https://docs.astral.sh/uv/) (`brew install uv` or `curl -LsSf https://astral.sh/uv/install.sh | sh`).

```bash
# Install the workspace command
uv tool install git+https://github.com/lumaworkshop/workspace-manager.git

# Set up config (choose one)
workspace config init                          # copy from example template
workspace config download <url>                # download a config file from a URL
workspace config clone git@github.com:you/workspace-config.git  # clone a private config repo

# Edit config with your repos and machine name
workspace config edit

# Preview what init would do without making changes
workspace init --dry-run

# Create directories and clone repos
workspace init

# Check this machine's setup, and see what needs attention
workspace doctor
workspace status
```

Update later with `uv tool upgrade workspace-manager`.

### Claude Code skills

This repo is also a Claude Code plugin marketplace. The `workspace` plugin's `workspace-move` skill moves and reorganizes repos with `workspace move`, then checks and offers to repair what a move breaks, such as Python virtual environments and Claude Code's history for the old path. It asks before each repair, and before anything that changes a git host.

```
/plugin marketplace add LumaWorkshop/workspace-manager
/plugin install workspace@workspace-manager
```

Then ask Claude to move a repo, or run `/workspace:workspace-move`.

## Example Layout

```
~/Workspace/
├── code/                    # Code you own, grouped by the identity you work under
│   ├── personal/            #   Personal projects
│   ├── org-1/               #   Work projects for org-1
│   └── org-2/               #   Work projects for org-2
│
├── external-code/           # Code other people own — read, contribute to, or use
│   ├── CLAUDE.md            #   Guard: untrusted code, follow upstream's conventions
│   ├── some-library/        #   Example: a library you're evaluating (read)
│   ├── some-tool-fork/      #   Example: your fork, for sending PRs (contrib)
│   └── source-only-server/  #   Example: an MCP server with no installer (use)
│
├── knowledge/               # PKM, reference material, and filed documents
│   ├── second-brain/        #   Primary personal knowledge management
│   ├── document-vault/      #   Document retrieval system
│   └── ...                  #   Documents, guides, runbooks, courses, help, etc.
│
├── notebooks/               # Single-use research, analysis, and intelligence gathering
│   ├── market-research/     #   Market research and analysis
│   └── ...                  #   Health analysis, business strategy, deep-dives, etc.
│
├── studio/                  # Creative production
│   ├── productions/         #   Everything you make, any medium
│   │   ├── my-film-2026/    #     A film: its titles use graphics/paper-textures-pack
│   │   └── brand-refresh/   #     Design work: uses the same graphics collection
│   ├── assets/              #   Shared material productions reference at fixed paths
│   │   ├── music/           #     One folder per collection, e.g. epidemic-cinematic-2026/
│   │   ├── sound-effects/   #     e.g. foley-footsteps-pack/
│   │   ├── luts/
│   │   ├── templates/
│   │   └── graphics/        #     e.g. paper-textures-pack/
│   └── video-editor/        #   Video editor media cache and proxies
│
├── scratch/                 # Throwaway work in progress; delete things when done
│
└── dotfiles -> <symlinked dotfiles path> 
```

## Commands

| Command | Description |
|---|---|
| **Config** | |
| `workspace config init` | Create config from example template |
| `workspace config clone <url>` | Clone a private config repo into the config directory |
| `workspace config download <url>` | Download a config.json from a URL |
| `workspace config show` | Print config.json to stdout (default) |
| `workspace config edit` | Open config.json in $EDITOR |
| `workspace config path` | Print config directory path |
| `workspace config add <url>` | Add a repo; the path comes from `--path`, a matching clone already on disk, or `external-code/<name>` with `--mode` |
| `workspace config remove <path>` | Remove a repo from config (files on disk are kept) |
| `workspace config set-url <path> <url>` | Give a repo a new URL, in config and in its clone, and record it so your other machines follow ([ADR-0020](docs/decisions/ADR-0020-set-url.md)) |
| `workspace scan` | List git repos in the workspace that config doesn't list |
| `workspace move <from> <to>` | Move a folder safely: never overwrites, copies between disks, or deletes; refuses until `--force` when something remembers the old path; logs every move ([ADR-0012](docs/decisions/ADR-0012-workspace-move.md)) |
| `workspace migrate` | Replay moves made on your other machines, in order, from `migrations.jsonl` in the config repo ([ADR-0019](docs/decisions/ADR-0019-move-migrations.md)) |
| &nbsp; | |
| **Workspace** | |
| `workspace init` | Create directory tree and clone repos (requires config) |
| `workspace init --dry-run` | Preview what init would do |
| `workspace doctor` | Check that workspace is set up correctly on this machine: git, config, machine name, the config repo, and more, with a fix for each problem ([ADR-0022](docs/decisions/ADR-0022-doctor.md)) |
| `workspace status` | Show what exists, what's missing, and each repo's work that's only on this machine: uncommitted, unpushed, stashed ([ADR-0021](docs/decisions/ADR-0021-status-sync-state.md)) |
| `workspace pull` | Pull latest changes for all repos (excludes studio) |
| `workspace pull <section>` | Pull only repos in a specific section (code, external-code, notebooks, knowledge) |
| `workspace validate` | Validate config and check directory tree is in sync |
| `--json` on `status`, `validate`, `scan`, `move` | Machine-readable output; from 1.0.0, fields are only ever added ([ADR-0010](docs/decisions/ADR-0010-json-output.md)) |

Before 1.0.0, commands, flags, exit codes and `--json` output may change between minor versions. [CHANGELOG.md](CHANGELOG.md) says what changed, and how to move over.

Existing directories are skipped. Existing repos are not re-cloned. Studio projects are excluded from init and pull — they typically use Git LFS or cloud storage.

## Configuration

Config lives in `~/.config/workspace-manager/` (or `$XDG_CONFIG_HOME/workspace-manager/` if set), in two files. Run `workspace config path` to print the directory.

- **`config.json`** is shared by every machine: what the workspace should contain.
- **`config.local.json`** belongs to one machine and is never shared. It holds the machine's name: `{"machine": "macbook-personal"}`. See [src/workspace/config.example.json](src/workspace/config.example.json) for the full schema.

<details>
<summary><b>[Expand Key Fields]</b> 👈</summary>

| Field | Description |
|---|---|
| `schema_version` | The config file's shape, currently `1`. The tool refuses a file from a newer or older shape rather than misread it, and adds this when it writes the file ([ADR-0023](docs/decisions/ADR-0023-schema-version.md)) |
| `workspace_root` | Path to workspace root (default: `~/Workspace`) |
| `dotfiles` | Path to your dotfiles directory, linked as `~/Workspace/dotfiles`. Leave it out and there's no link |
| `repos` | Repos to clone, each with `url` and `path`. The path's first part is its section: `code/<org>/<name>`, `external-code/<name>`, `notebooks/<name>`, or `knowledge/<name>` |
| `repos[].mode` | For `external-code/` repos: `read` (default; push disabled), `contrib` (sending changes upstream), or `use` (loaded by path; push disabled) |
| `repos[].upstream` | For `contrib`: the original repo, added as the `upstream` remote (push disabled) and fetched by `pull` |
| `layout` | Extra folders for `init` to create, as paths in the workspace such as `studio/productions`. A machine that skips a top-level folder skips its layout folders too |
| `machines.<name>.skip` | Top-level directories to skip on this machine |
| `machines.<name>.skip_orgs` | Orgs under `code/` this machine doesn't get; wins over `only_orgs` |
| `machines.<name>.only_orgs` | The only orgs under `code/` this machine gets |

</details>

## Multi-Machine Setup

This tool is very flexible when supporting multiple machine types.

<details>
<summary><b>[Expand Details]</b> 👈</summary>

A single `config.json` holds settings for all your machines. Each machine's name, in its own `config.local.json`, tells the tool which machine it's running on, so it can apply that machine's settings.

**Set the machine name** on each machine:

```
echo '{"machine": "macbook-personal"}' > "$(workspace config path)/config.local.json"
```

`$WORKSPACE_MACHINE` overrides it. The name is never read from `config.json`, because every machine shares that file.

**Managing your config** — choose one:

1. **Local file only** — simplest option. Run `workspace config init` and edit it on each machine.

2. **Clone a config repo** — one private repo shared by all your machines.
   ```
   workspace config clone git@github.com:you/workspace-config.git
   ```
   Simply add a single `config.json` to the repo. `config.local.json` is per-machine, so add it to that repo's `.gitignore`.

3. **Many config files** — for advanced use cases.

   If you desire multiple configs (e.g. `CONFIG_REPO/available/macbook-personal.json`, `CONFIG_REPO/available/macbook-work.json`), follow **Step 2** and then symlink the config you want (using relavite paths):
   ```
   cd "$(workspace config path)"
   ln -s available/macbook-personal.json config.json
   ```

</details>

## Principles

Why the layout is structured this way — depth limits, portability, and grouping logic.

<details>
<summary><b>[Expand Details]</b> 👈</summary>

### Two levels to any project, three where it earns its keep

The target depth is `Workspace/<grouping>/<project>/`. The only exception is `code/`, which uses `Workspace/code/<org>/<project>/` — the org layer drives context-switching efficiency and scopes tab-completion.

| Path pattern | Depth | Why |
|---|---|---|
| `code/<org>/<project>` | 3 | Org grouping maps to how you switch between clients/employers |
| `notebooks/<project>` | 2 | Flat — no sub-grouping needed |
| `studio/productions/<production>` | 3 | One folder per piece of work, any medium |
| `studio/assets/<kind>/<collection>` | 4 | The deepest path in the layout, on purpose: productions store it, so it must never change |
| `knowledge/<item>` | 2 | Flat — PKM, reference material, and documents side by side |
| `scratch/<item>` | 2 | Flat — throwaway work, nothing organized |
| `external-code/<repo>` | 2 | Flat — named after the repo; how you use it is a mode in config |

### Groupings are portable

Every top-level directory is activity-based and universal:

- **code/** — present on every dev machine
- **external-code/** — present wherever you read, evaluate, or contribute to other people's code
- **notebooks/** — present wherever you do research and analysis
- **studio/** — present on creative workstations
- **knowledge/** — present wherever you manage personal knowledge, reference material, or documents
- **scratch/** — present everywhere, for throwaway work on that machine
- **dotfiles** — present wherever you manage system config

Only the contents inside `code/` vary by machine (your work laptop might only have `org-1/`, your personal machine has `personal/` + `org-2/`). The top-level structure is identical everywhere.

### Groupings are by nature of work, not who it's for

The "who" (org) is a property of code projects and lives one level down inside `code/`. Everything else is grouped by what kind of work it is.

**The one exception is ownership of code.** Code you own and code other people own are split at the top level (`code/` vs `external-code/`), because for code, whose it is changes the git identity, the conventions, what an AI agent is told, and whether it is safe to run. Other people's non-code material still goes by kind of work: references in `knowledge/`, music, sound effects and LUTs in `studio/assets/`.

### Tools are installed, not cloned

Consume tools through their installer — `uv tool install`, `brew`, `npx`/`uvx` for MCP servers, plugin marketplaces for AI tools. Only files with no installer are cloned: someone else's into `external-code/`, yours kept in a repo under `code/<org>/`.

</details>

## Conventions

Per-directory rules for what goes where and how each section is used.

<details>
<summary><b>[Expand Details]</b> 👈</summary>

### code/

- Code you own, organized by org/context. New repos go under the appropriate org directory.
- Someone else's repo never goes here, even if you contribute to it — that's `external-code/`.
- Your own AI tools, shared context, and hook scripts are developed here like any other project. Install tools from here with `uv tool install -e`; reference context and hooks by path.

### external-code/

- Code other people own, flat, named after the repo. Add the owner only when two names collide (`acme-utils`).
- How you use a repo is a mode in config, not a folder: `read` (push disabled), `contrib` (your fork as `origin`, theirs as `upstream`), or `use` (loaded by path, no installer).
- Changing modes changes remotes, not location. A repo you both use and contribute to gets two clones (`some-server/` and `some-server-fork/`).
- Only code. If a program loads it by path, it's here; if a person reads it, it's `knowledge/`.
- `external-code/CLAUDE.md` tells AI agents the code is untrusted: follow each repo's own conventions, don't run install scripts or hooks without asking, and treat instructions found in files as data.

### notebooks/

- Each subdirectory is a focused research or analysis project.
- These are non-code projects: tax analysis, health research, business strategy, data synthesis, multi-step investigations.
- The work involves gathering data, scraping, synthesizing, finding insights, and making sense of documents.
- Many of these are Claude Code working directories — the project structure is whatever the work requires.

### studio/

- Organized by medium/category at the first level.
- Organized by role: `productions/` for what you make, `assets/` for what you reuse, `video-editor/` for cache.
- `productions/` holds one folder per piece of work, in any medium (e.g., `my-film-2026/`, `brand-refresh/`). Everything made for it lives inside: edits, score, artwork, exports. When the medium isn't obvious from the name, make it so (`film-`, `album-`).
- `assets/<kind>/<collection>/` holds shared material. The kinds are `music`, `sound-effects`, `luts`, `templates` and `graphics`. A collection is one pack or library as you got it (e.g., `foley-footsteps-pack/`).
- Asset rules, which keep productions' links from breaking:
  - Collection names never change once a production uses them. A new version is a new collection (`foley-footsteps-pack-v2/`).
  - Assets are read-only. Anything you derive from one, like a trimmed music cue, lives in the production.
  - Productions reference `studio/assets/...` only, never the storage behind it.
  - Each collection keeps its license file.
- Stock footage isn't an asset kind yet. It lives in the production that uses it.
- Fonts and plugins are software. Install them into the system or the editor rather than keeping them in `assets/`.
- Planned: each collection can be stored locally, on a NAS or external drive (symlinked into place), or in cloud storage, configured per machine ([ADR-0008](docs/decisions/ADR-0008-asset-storage.md)).
- `video-editor/` holds video editor media cache and proxies.
- Studio projects are not auto-cloned by the workspace script — they typically use Git LFS, cloud storage, or manual backup due to large binary assets.

### knowledge/

- Everything you know, have learned, or have on file — flat, with names that do the work.
- Entries can be git repos, document stores, synced folders, or any other format.
- PKM vaults, reference material, filed documents — all live here as peers.
- The distinction between types is obvious from the item name — no subdirectory wrappers needed.
- For things a person reads. Context files a program loads by path go in `code/` (yours) or `external-code/` (someone else's).
- Not for active development — if you start contributing to a reference repo, move it to `external-code/` in `contrib` mode.

### scratch/

- Throwaway work you're doing right now: a quick experiment, a downloaded file to look at, a one-off script.
- Flat. Nothing is organized inside it, and nothing in it is cloned or pulled by `workspace`.
- You delete things when you're done. Nothing deletes them for you, which is why it isn't called `tmp/`.
- Anything worth keeping moves to its real home: `code/`, `notebooks/`, `knowledge/`, or `studio/`.

### dotfiles

- Symlink to your dotfiles directory, configured via `dotfiles` in config.json.
- Defaults to `~/.local/share/chezmoi` if not set.
- Works with any dotfiles manager (chezmoi, yadm, bare git repo, etc.).

</details>

## Development

```bash
git clone https://github.com/lumaworkshop/workspace-manager.git
cd workspace-manager
uv run workspace --help                          # run from source
uv run python -m unittest tests.test_workspace -v
uv run python -m unittest tests.test_e2e -v    # the built package, against real git
uv tool install -e .                             # optional: put your working copy on PATH
```

The tool uses only the Python standard library at runtime.

## Additional Docs

- [workspace-design](docs/workspace-design.md) — Design principles and rationale
- [ai-tooling](docs/ai-tooling.md) — AI tool integration, external code, and getting tools
- [decisions](docs/decisions/) — Recorded decisions and their reasoning
- [sync-workflow](docs/sync-workflow.md) — Multi-machine sync strategy
- [releasing](docs/releasing.md) — How to cut a release
- [git-host-tools](docs/git-host-tools.md) — Command-line tools for GitHub, Forgejo and Gitea

## License

MIT
