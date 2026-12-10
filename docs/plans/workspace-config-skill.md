# Plan: the workspace-config skill

How to build what [ADR-0009](../decisions/ADR-0009-workspace-config-skill.md)
decides. The ADR says *why*; this says *what, in what order*. Update it as work
lands, and delete it once everything here is done.

Each phase is its own branch and pull request, and ends with the tests passing.
Per CLAUDE.md, commit and push before running them.

## Phase 1: CLI commands the skill needs — done

Built on the `config-commands` branch. The open choices below were settled as
recommended: `config add` refuses with candidate commands rather than guessing,
writes 2-space JSON in key order (through a symlinked `config.json`), and the
`--json` shapes are [ADR-0010](../decisions/ADR-0010-json-output.md). It also
added a new org to `code.orgs`, which the plan didn't call for, so `validate`
didn't warn about it. [ADR-0013](../decisions/ADR-0013-machine-orgs.md) later
removed `code.orgs`.

Each is useful without the skill, and follows the command-line-interface bundle:
hand-written help pages, the exit-code table, and messages on stderr.

| Command | Does | Exit codes |
| --- | --- | --- |
| `workspace scan` | Lists git repos under the workspace that aren't in config, with their remote URLs | 0 nothing found or listed, 2 no usable config |
| `workspace config add <url> [--path <path>] [--mode <mode>]` | Adds a repo entry, inferring `path` from the URL when not given, then validates the config | 0 added or already present, 1 refused (path taken by another repo), 2 bad usage or no usable config |
| `workspace config remove <path>` | Removes the entry for a path. Never touches files on disk | 0 removed or not present, 2 bad usage or no usable config |
| `--json` on `status`, `validate`, `scan` | Machine-readable output on stdout | unchanged |

**Decide before starting:**
- **Where `config add` puts a repo** whose URL doesn't say which section it
  belongs in. Recommendation: require `--path` when it can't be inferred, and
  refuse with candidate commands rather than guess. That's the style guide's
  rule for operands.
- **How `config add` writes JSON.** Recommendation: load, change, and write back
  with 2-space indentation and keys in their existing order. Comments aren't
  possible in JSON, so nothing is lost.
- **`--json` output shapes.** Record them in an ADR, since scripts will depend on
  them.

**Depends on:** `--mode` needs the `external-code` config section from ADR-0005.
Build this phase together with that work, or add `--mode` afterwards.

**Tests:** each new refusal joins `TestMessages.test_refusals`. `config add` and
`remove` get round-trip tests: config unchanged except for the one entry, and
the result still validates.

## Phase 1b: workspace move, and remotes for adopted clones — done

Built on the `workspace-move` branch. Beyond what's below: moving a repo out of
`external-code/` lets it push again, the undo command carries `--force` when
the move had findings, and tests guard `os.rename` as well as `shutil.move`.

Two CLI changes the skill needs before it can clean anything up.

- **`workspace move [--dry-run] [--force] [--json] <from> <to>`**, as
  [ADR-0012](../decisions/ADR-0012-workspace-move.md) decides:
  - rename only, refusing to overwrite or to move across disks
  - both paths inside the workspace
  - updates the moved repo's `path` in config
  - logs each move to `~/.local/state/workspace-manager/moves.jsonl`
  - refuses when it finds path-sensitive things (virtual environments,
    `.envrc`, worktrees, symlinks pointing in, files containing the old path),
    listing each one; `--force` accepts them, but never overwriting, moving
    across disks, or leaving the workspace
  - **Exit codes:** 0 moved, 1 refused (findings without `--force`, destination
    exists, or another disk), 2 bad usage or a path outside the workspace
  - **Tests** cover every refusal, the config update, the log line, and each
    detection, including a planted defect for each.
- **Set remotes on existing external clones.** `init` (and `config add`) checks
  each `external-code` repo that's already on disk and sets its remotes for its
  mode, changing only what differs. Without this, adopting or moving a repo into
  `external-code/` leaves it pushable.

## Phase 2: the plugin and the workspace-move skill — done

Built first, ahead of setup, because moves were needed first, and running them
by hand showed what the skill must check every time.

**Plugin files**, checked with `claude plugin validate`:

```
.claude-plugin/
└── marketplace.json            # name: workspace-manager, lists the workspace plugin
plugins/workspace/
├── .claude-plugin/plugin.json  # name: workspace
└── skills/workspace-move/
    └── SKILL.md
```

Install with `/plugin marketplace add LumaWorkshop/workspace-manager`, then
`/plugin install workspace@workspace-manager`.

**`workspace-move`** moves with `workspace move` (dry run, findings, `--force`
only for findings the person accepts), then, for every move:
- **Repairs each finding,** asking first and checking the result: venvs,
  `.envrc`, worktrees, symlinks pointing in, and files containing the old path.
- **Copies the agent's own path-keyed state,** never moving it. For Claude
  Code, the project folder under `~/.claude/projects/`, found by looking rather
  than assumed.
- **Keeps config in step,** offering `config add` for a repo config didn't
  have, and pointing out one with no remote.
- **Host changes, such as a rename on GitHub,** only with permission for each
  action, then the new URL in `origin` and in config.
- **Finishes** by asking before committing and pushing the config repo.

**Learned by doing it by hand first:**
- `uv sync --reinstall` rewrites a moved venv's program scripts but not its
  `activate` scripts. They need the old path replaced, and a check that no file
  under `.venv` still holds it.
- A venv not managed by uv has to be recreated, which deletes it, so the person
  runs that.
- Claude Code's project folder name replaces `/` and `.` with `-`. A repo may
  have sessions but no `memory/` folder. Folder trust is kept per path in
  `~/.claude.json`, so it may be asked again; the skill doesn't touch it.

**ADR-0018's checks** came next: `workspace move` finds Compose, mise, Go and
git identity problems, and `plugins/workspace/scripts/find-old-path.py`
searches for the old path where tools keep state, before and after each move.
Its first run on a real move found an editor's state, shell directory history
and a tool install pointing into the folder, as well as the agent's own
folders.

**Tests:** `TestPlugin` checks the manifests agree, each skill has a name and
description, and every `workspace` command a skill offers parses. The skill's
behavior isn't tested automatically yet.

## Phase 3: the workspace-config skill (setup)

**`skills/workspace-config/SKILL.md` covers two flows:**

1. **First-time setup**
   - Check `workspace --version`. If missing, print the `uv tool install`
     command.
   - Check for existing config with `workspace config path`.
   - Explain local versus private repo, and recommend a private repo when there's
     more than one machine.
   - **For a repo:** print `gh repo create <name> --private` and the
     `workspace config clone <url>` that follows. Don't run either.
   - Suggest a machine name from the hostname, then write `config.local.json`
     and make sure it's in the config repo's `.gitignore`.
   - Run `workspace scan --json`. Classify each repo by comparing its remote
     owner with `gh api user` and `gh api user/orgs` when `gh` is available, and
     ask the person to confirm.
   - **Look for the config repo among them.** A repo named like
     `workspace-config`, or holding a `config.json` that passes
     `workspace validate`, may be the person's config. Ask, and if it is, print
     the `workspace config clone <its origin URL>` command. Afterwards, that clone
     is a duplicate, so don't propose adding it to config.
   - **Point out every repo with no remote, so none is overlooked.** Config
     can't record them, and the copy on disk may be the only one. Ask whether the
     person wants to deal with them now.
     - **If yes, walk through them:** one at a time when they're few or unlike
       each other, in batches when they share a pattern (for example, all the
       local research notebooks).
     - **For each, offer the choices:** leave it as it is; or create a remote
       and push (print `gh repo create <name> --private`, `git remote add origin
       <url>` and `git push -u origin HEAD`, then `workspace config add`).
     - Never move or change one without a yes.
   - Apply with `workspace config add`, then `workspace validate`, then show
     `workspace init --dry-run`. Offer `workspace init` only after that.
   - **For a repo:** print the `git add`, `git commit` and `git push` commands
     for the config repo.
2. **New machine**
   - Print the clone command, set the machine name, and set this machine's `skip`
     and its `skip_orgs` or `only_orgs` ([ADR-0013](../decisions/ADR-0013-machine-orgs.md)).
   - Dry-run, then offer `init`.

**The guardrails** from ADR-0009 go at the top of `SKILL.md`, before any flow.

**Testing the skill:** run each flow against a throwaway `XDG_CONFIG_HOME` and a
temporary workspace root containing a few fixture repos (one yours, one external,
one with no remote). Check that the config validates, nothing on disk moved, and
no outward command ran.

**Docs:** a README section on installing the plugin, and a line in
`docs/ai-tooling.md`.

## Phase 4: maintenance in the workspace-config skill

- **Drift report:** `scan` for repos not in config, plus `validate` for entries
  missing on disk, moved by hand, or whose remote changed
  ([ADR-0014](../decisions/ADR-0014-drift-checks.md)). Show the fixes the
  commands print, and ask which side is right before applying one.
- **Add, remove and edit machines,** through `workspace` commands.
- **Cleanup and layout migrations:** propose the moves the layout ADRs call
  for, as a table grouped by kind, and nothing more. Moving costs something, so
  don't reorganize for its own sake. Each approved move goes through the
  `workspace-move` skill. Things it can't place stay where they are; there's no
  review folder (ADR-0011).
- **Offer to run outward commands,** with a confirmation, alongside printing
  them, once v1 has been in use long enough (ADR-0009, *Revisit When*).

## Later, separately

- **`workspace move` writes the `external-code/` guard.** Moving the first repo
  into a new `external-code/` sets its remotes, but only `init` writes the guard
  `CLAUDE.md` there. `move` should write it too, as `init` does.
- **`status` recognises work that's already upstream under other commit IDs.**
  A branch squash-merged into `main`, or rewritten, has commits no remote has
  by ID but whose changes are all upstream, so `status` counts them as
  unpushed. Comparing patch contents (`git cherry`) would tell them apart, at
  some cost in speed, so perhaps only for branches with no upstream.
- **Other machines pick up moves made elsewhere.** A move updates the shared
  config, but each machine's clones, venvs and agent state are its own, so the
  move has to be re-run on each machine, with its own checks and repairs, and
  never automatically. Two steps:
  1. **Partly done: `init` and `pull` point out what's waiting.** They, and
     `status`, already say when changes from other machines are waiting
     ([ADR-0019](../decisions/ADR-0019-move-migrations.md)). What's left: a
     clone still at its old path after a move **made without** migrations,
     which only `validate` reports today
     ([ADR-0014](../decisions/ADR-0014-drift-checks.md)). `init` and `pull`
     should say so too.
  2. **Done: move migrations in the config repo,** built as
     [ADR-0019](../decisions/ADR-0019-move-migrations.md), for folders that aren't
     repos in config, such as studio folders or notebooks with no remote. Each
     move is recorded in the config repo with an ID that's unique and sorts by
     time, and each machine keeps the IDs it has applied in its state folder.
     Pulling the config then shows the pending ones, which are proposed in
     order and applied through `workspace move` and the `workspace-move`
     skill's repairs. Needs its own ADR. Open questions:
     - **The ID:** a UUIDv7 is unique and starts with a timestamp, so it sorts
       in the order moves were made. Alternatively a timestamp plus a short
       random suffix.
     - **Where:** `migrations.json` beside `config.json`, since it's an
       append-only history rather than what the workspace should contain, or a
       section in `config.json`.
     - **Conflicts:** a destination that already exists on that machine, a
       move whose source was never there, and moves that depend on each other
       (`a → b`, then `b → c`).
     - **Old migrations:** whether they're ever pruned, once every machine has
       applied them.
- **Discovering repos outside `~/Workspace`** and proposing moves into it. This
  gets its own ADR, because moving repos is the risk this plan avoids.
- **Further skills in the `workspace` plugin,** such as one for adding repos.
- **An interactive `workspace config init`,** if people without Claude Code ask
  for it.
