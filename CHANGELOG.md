# Changelog

Before 1.0.0, commands, flags, exit codes, config and `--json` output may change
between minor versions. Each change that breaks something is listed here, with
how to move over.

## 0.6.0

Config files say which shape they're in, so no version of the tool misreads
another's.

### New

- **`schema_version` in `config.json` and `config.local.json`.** The tool
  refuses a file written by a newer version, or in an older shape such as
  per-section `code.repos` lists, rather than misread it, and says what to do.
  A file in the current shape without the field is read as version 1;
  `workspace doctor` warns, and the tool adds it the next time it writes the
  file. The example config starts with it
  ([ADR-0023](docs/decisions/ADR-0023-schema-version.md)).

## 0.5.0

See what needs attention at a glance: a new `workspace status`, a
`workspace doctor` for this machine's setup, and safer pushes.

### Breaking changes

- **`workspace status` has a new human layout,** and prints everything to
  stdout; the old summary went to stderr. Scripts that read its human output
  should use `workspace status --json`, which only gained fields.

### New

- **`workspace doctor`** checks that the tool is set up correctly on this
  machine, and lists every check as a table: `RESULT` (`[ok]`, `[warning]`,
  `[problem]` or `[skipped]`), `CHECK` and `FOUND`, with the fix under any that
  didn't pass and a closing summary. It checks git, the config, the machine
  name and its settings, the workspace root, the config repo, that
  `config.local.json` stays out of it, `migrations.jsonl` and its
  `.gitattributes` rule, the dotfiles folder and the state folder. Results are
  colored on a terminal, never when piped, with `NO_COLOR` or with
  `--no-color`. It exits 1 only for problems, not warnings, changes nothing,
  and needs no network ([ADR-0022](docs/decisions/ADR-0022-doctor.md)).
- **Look before you push, and merge rather than rebase.** The push commands
  `workspace move` and `config set-url` print now fetch, check the branch, and
  merge with `git pull --no-rebase` before pushing. The `workspace-move` skill
  fetches before every push, proposes merging when the remote has moved on,
  never rebases without being asked, and never force-pushes unless asked, then only after laying out what it would destroy and asking again. Plugin version 0.5.0.

- **`workspace status` shows only what needs attention,** like `git status`: a
  header and counts, then repos config lists that aren't cloned, then a table
  of repos with work that exists only on this machine, by full path, with
  columns for changed files, unpushed commits, commits behind (on the
  checked-out branch), stashes and branches holding unpushed work with no
  upstream. Worktrees with changes, or whose folder is gone, appear under their
  repo. With nothing to show, it's one line. It reads only local git state, in
  parallel, and never fetches. `status --json` still lists every repo, and
  gains `uncommitted`, `unpushed`, `behind`, `no_upstream`, `stashes`, `remote`
  and `worktrees` on each clone, plus an `unsynced` count
  ([ADR-0021](docs/decisions/ADR-0021-status-sync-state.md)).
- **The move record's `time` is now `created_at`,** in the move log and
  `workspace move --json`. Records also gain `migration`.

### New

- **Moves reach your other machines.** When the config directory is a git
  repo, `workspace move` records each move in its `migrations.jsonl` and prints
  the commands to push it. On another machine, after pulling,
  `workspace migrate` replays the moves it hasn't handled, in order, checking
  the disk for each: it moves what's still at the old path, records what's
  already moved or was never there, and stops at a conflict or at a move with
  findings. Handled moves are listed in `config.local.json` as
  `applied_migrations`. `init` and `pull` say when moves are waiting
  ([ADR-0019](docs/decisions/ADR-0019-move-migrations.md)).
- **`workspace config set-url <path> <url>`** changes a repo's URL in config and
  in its clone, keeping its mode and upstream. With a config repo, it records
  the change, and `workspace migrate` updates the other machines' clones.
  `validate` now prints it as the fix for a changed remote
  ([ADR-0020](docs/decisions/ADR-0020-set-url.md)).
- **The `workspace-move` skill** pulls the config repo and replays waiting
  changes before new moves, offers to push afterwards so the other machines get
  them, and uses `config set-url` after a rename on a host. Plugin version
  0.4.0.

## 0.3.0

The first release installed as a command, with config kept outside the repo,
and with a Claude Code plugin. Everything since 0.2.0, which ran from a clone
as `./bin/workspace`.

### Breaking changes

- **Installed with uv,** not run from a clone:
  `uv tool install git+https://github.com/LumaWorkshop/workspace-manager.git`.
  The command is `workspace`.
- **Config lives in `~/.config/workspace-manager/`** (or under
  `$XDG_CONFIG_HOME`), not in the clone's `config/` folder. It may be a cloned
  config repo, or link to one.
- **The machine name lives in `config.local.json`** in that folder, as
  `{"machine": "<name>"}`, or in `$WORKSPACE_MACHINE`. `.env` files and a
  `machine` field in `config.json` are no longer read, because `config.json` is
  shared by every machine. Keep `config.local.json` out of a config repo
  ([ADR-0016](docs/decisions/ADR-0016-config-local.md)).
- **One `repos` list** replaces `code.repos`, `notebooks.repos`,
  `knowledge.repos` and the rest. A repo's section is the first part of its
  path ([ADR-0015](docs/decisions/ADR-0015-one-repos-list.md)).
- **`code.orgs` is gone.** Orgs come from the repos' paths.
- **`machines.<name>.code_orgs` is replaced** by `skip_orgs` (leave these orgs
  out) and `only_orgs` (only these orgs). With both, `skip_orgs` wins
  ([ADR-0013](docs/decisions/ADR-0013-machine-orgs.md)).
- **`studio.categories` is replaced by `layout`:** folders for `init` to
  create, as paths anywhere in the workspace, such as `studio/productions`
  ([ADR-0017](docs/decisions/ADR-0017-layout.md)).
- **`toolkits/` is retired.** A config with `toolkits` repos is refused. Install
  tools with their installer; clone other people's code into `external-code/`
  ([ADR-0006](docs/decisions/ADR-0006-retire-toolkits.md)).
- **Other people's code goes in `external-code/`,** not `code/third-party/`
  ([ADR-0005](docs/decisions/ADR-0005-external-code.md)).
- **`dotfiles` has no default.** The `~/Workspace/dotfiles` link is created and
  checked only when `dotfiles` is set.
- **Exit codes are 0 (fine), 1 (failed), 2 (couldn't run)**
  ([ADR-0001](docs/decisions/ADR-0001-exit-codes.md)), and **messages go to
  stderr,** with only data on stdout
  ([ADR-0002](docs/decisions/ADR-0002-messages-on-stderr.md)). Scripts that
  read the old output may need updating.

### Moving from 0.2.0

1. Install: `uv tool install git+https://github.com/LumaWorkshop/workspace-manager.git`.
2. Move your config to `~/.config/workspace-manager/config.json`, or clone your
   config repo there with `workspace config clone <url>`.
3. Set this machine's name:
   `echo '{"machine": "<name>"}' > "$(workspace config path)/config.local.json"`.
   In a config repo, add `config.local.json` to its `.gitignore`.
4. Rewrite `config.json` in the new shape:

   ```json
   {
     "workspace_root": "~/Workspace",
     "repos": [
       { "url": "git@github.com:you/app.git", "path": "code/personal/app" },
       { "url": "https://github.com/someone/lib.git", "path": "external-code/lib", "mode": "read" }
     ],
     "layout": ["studio/productions"],
     "machines": {
       "macbook-work": { "skip": ["studio"], "only_orgs": ["org-1"] }
     }
   }
   ```

   Merge every `<section>.repos` list into `repos`, drop `code.orgs` and
   `toolkits`, turn `studio.categories` into `layout` entries under `studio/`,
   and turn `code_orgs` into `only_orgs`. Add `dotfiles` if you use the link.
5. Run `workspace validate`. Then move anything under `code/third-party/` with
   `workspace move code/third-party/<repo> external-code/<repo>`.

### New

- **`workspace move`** moves folders safely: it never overwrites, deletes or
  copies between disks, and keeps config in step. It refuses until `--force`
  when it finds something that remembers the old path: virtual environments,
  `.envrc`, worktrees, symlinks, files containing the path, Compose projects,
  Go paths leading out, mise config, and git identity rules. Every move is
  logged and can be undone
  ([ADR-0012](docs/decisions/ADR-0012-workspace-move.md),
  [ADR-0018](docs/decisions/ADR-0018-move-checks.md)).
- **`workspace scan`** lists repos in the workspace that config doesn't, and
  points out repos with no remote.
- **`workspace config add` and `config remove`** edit the repo list.
- **`external-code/`** with `read`, `contrib` and `use` modes, which set up
  remotes (push disabled where it should be) and a guard `CLAUDE.md` for AI
  agents.
- **Drift checks:** `validate` and `scan` spot repos moved by hand, and clones
  whose remote changed, and print the fix
  ([ADR-0014](docs/decisions/ADR-0014-drift-checks.md)).
- **`--json`** on `status`, `validate`, `scan` and `move`
  ([ADR-0010](docs/decisions/ADR-0010-json-output.md)).
- **`scratch/`,** a default folder for throwaway work
  ([ADR-0011](docs/decisions/ADR-0011-scratch.md)).
- **A Claude Code plugin** with a `workspace-move` skill. It moves repos, checks
  and offers to repair what each move breaks, searches for the old path where
  other tools keep state, and asks before every repair and every change on a
  git host:
  `/plugin marketplace add LumaWorkshop/workspace-manager`, then
  `/plugin install workspace@workspace-manager`.
- **Hand-written help pages** for every command, following the
  command-line-interface bundle and clig.dev.
