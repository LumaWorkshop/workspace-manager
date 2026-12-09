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

## Phase 2: the plugin and skill v1 (setup)

**Plugin files in this repo.** Confirm the exact layout against the current
Claude Code plugin documentation when starting. Expected shape:

```
.claude-plugin/
└── marketplace.json            # this repo as a marketplace, listing the workspace plugin
plugins/workspace/
├── .claude-plugin/plugin.json  # name: workspace
└── skills/workspace-config/
    └── SKILL.md
```

**`SKILL.md` v1 covers two flows:**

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

## Phase 3: skill v2 (maintenance)

- **Drift report:** `scan` for repos not in config, plus `validate` for entries
  missing on disk, moved by hand, or whose remote changed
  ([ADR-0014](../decisions/ADR-0014-drift-checks.md)). Show the fixes the
  commands print, and ask which side is right before applying one.
- **Add, remove and edit machines,** through `workspace` commands.
- **Cleanup and layout migrations,** through `workspace move` only (ADR-0012):
  - **Plan:** propose the moves the layout ADRs call for, as a table grouped by
    kind (for example `code/third-party/*` into `external-code/`), and nothing
    more. Moving costs something, so don't reorganize for its own sake.
  - **Check:** run `workspace move --dry-run --json` for each, and show every
    finding before asking.
  - **Apply:** move only the groups the person approves, adding `--force` only
    for moves whose findings they approved, then run `workspace validate`.
  - **After each move, handle the agent's own path-keyed state** using the old
    and new absolute paths from the move record, following that tool's current
    documentation. For Claude Code, say where the old sessions and memory are;
    offer to *copy* memory only once the new location has been checked, not
    guessed; and never run `claude purge`. The CLI does none of this.
  - **Finish:** print the config repo commit.
  - **Things it can't place stay where they are.** There's no review folder
    (ADR-0011).
- **Move a repo to another org.** One flow, every step after the first only
  when it applies:
  1. **Move the folder:** `workspace move --dry-run`, then the move, as in
     cleanup.
  2. **Transfer it on its host,** only if it should change owner there too.
     Many moves only tidy the local folders. This is a host change, so it needs
     the person's permission (ADR-0009).
  3. **Record the new URL** in `origin` and in config, only after a transfer.
  4. **Check the git identity,** only if the new org uses a different email.
  5. **Mirrors:** most people don't have any, so don't ask by default. Only
     when the person has mentioned mirrors, or the repo's git config shows a
     second push target, remind them to update the mirror wherever they manage
     it. Never set one up.
  6. **The agent's own path-keyed state,** as in cleanup.
- **Offer to run outward commands,** with a confirmation, alongside printing
  them, once v1 has been in use long enough (ADR-0009, *Revisit When*).

## Later, separately

- **Discovering repos outside `~/Workspace`** and proposing moves into it. This
  gets its own ADR, because moving repos is the risk this plan avoids.
- **Further skills in the `workspace` plugin,** such as one for adding repos.
- **An interactive `workspace config init`,** if people without Claude Code ask
  for it.
