---
type: decision
title: Move folders only through workspace move, which detects, refuses and logs
decided: 2026-11-29
stage: draft
reopen_trigger: moves need undoing often enough that replaying the log by hand hurts, or a move problem keeps being missed
---

# ADR-0012: Move folders only through workspace move, which detects, refuses and logs

## Summary

Reorganizing the workspace goes through `workspace move <from> <to>`. It only
renames, never deletes or overwrites, refuses when it finds something the move
would break until `--force` accepts it, and logs every move so it can be
reversed. It hands the paths to the model and doesn't
try to understand any agent tool's internals.

## Problem

Cleaning up a workspace means moving folders: `code/third-party/*` into
`external-code/`, course repos into `knowledge/`, and so on. Moves are where data
gets lost. This project was once destroyed by a test calling `shutil.move`, and
`shutil.move` silently copies and then deletes when the destination is on
another disk.

A move also breaks things that remember the old absolute path:
- Python virtual environments
- direnv's approval of an `.envrc`
- git worktrees
- symlinks pointing into the folder
- AI agent tools, which key session history, memory and trust by folder path

None of these tell you they broke.

The agent tools change often, and there will be more of them. Code in this
project that understood how Claude Code stores memory would be wrong the next
time Claude Code changed, and would know nothing about the next tool.

## Decision

We will make **`workspace move <from> <to>`** the only way the tool, or anything
driving it, moves a folder.

### It only ever renames

1. **It never overwrites.** If `<to>` exists, it refuses. It never merges
   folders.
2. **It never copies and deletes.** It uses a plain rename, which fails across
   disks rather than falling back to copying. A move to another disk is refused.
3. **It stays inside the workspace.** Both paths must be inside the workspace
   root, and `<to>`'s parent is created if needed.
4. **It keeps config in step.** If `<from>` is a configured repo, its `path`
   becomes `<to>`.
5. **There is no delete.** The tool has no command that removes a folder, and
   the skill's guardrails forbid `rm`, `git clean` and `git reset`.

### It detects and refuses, and doesn't fix

Before moving, it checks for things that break when a folder's path changes. If
it finds any, it refuses, lists each one, and moves nothing. It fixes none of
them. It checks only facts any
filesystem has, not how any particular tool works:

| Finds | Why it matters |
| --- | --- |
| a Python virtual environment (`pyvenv.cfg`) | stores absolute paths and needs recreating |
| an `.envrc` | direnv must re-allow it at the new path |
| linked git worktrees, or the folder being one | git records worktree paths and rejects moved ones |
| symlinks elsewhere in the workspace that point into the folder | they'll dangle |
| text files in the folder that contain its own absolute path | anything written with the old path will break |

**`--force` accepts the findings and moves anyway.** That is all it does:

- **It never passes the rules in *It only ever renames*.** Overwriting, moving
  across disks, and paths outside the workspace are refused with or without
  `--force`, because those are the ways a move destroys data.
- **Only real findings cause a refusal.** A move with nothing in the table above
  goes ahead without `--force`.
- **The forced move's log line records what was accepted.**

`--dry-run` shows the same findings and moves nothing. The skill always runs it
first, shows the findings, and adds `--force` only after the person has approved
those specific findings.

**What it can't see, it says so.** Every report ends with a note that other
tools may remember the old path, such as editors and AI agents. It doesn't
attempt a list, and **the note never causes a refusal**. It's true of every
move, so if it did, every move would need `--force` and the flag would mean
nothing.

### It logs every move

Each move appends one line to `$XDG_STATE_HOME/workspace-manager/moves.jsonl`
(default `~/.local/state/workspace-manager/moves.jsonl`). The line holds:
- when it happened, as `created_at`
- the machine name
- the workspace root
- `path_from` and `path_to`, and the same as absolute paths in `path_from_abs`
  and `path_to_abs`
- what the check found
- the migration it recorded or replayed, if any
  ([ADR-0019](ADR-0019-move-migrations.md))

**A move is reversed by moving it back,** which is itself logged. The log lives
in the state folder, not the config folder, because the config folder can be a
git repo shared between machines, and moves happen on one machine.

### It hands the paths to the model

`workspace move --json` prints the same record it logs. The `workspace-config`
skill, or any agent, uses the old and new absolute paths to take care of its own
tool's path-keyed state, using that tool's current documentation. **The tool
never reads, writes or reasons about any agent tool's files.** That knowledge
lives in the skill's instructions and the model's understanding at the time,
where it can be kept current.

## Why

**One place to enforce the never-destroy rule.** Instructions alone have failed
here before, so a command with no destructive path is the stronger guarantee.

**Detecting facts, not tool behavior, keeps it correct as tools change.** A
`pyvenv.cfg` file or a symlink's target are stable facts. How Claude Code lays
out `~/.claude/` isn't, and it's that tool's business.

**The model is the right place for the logistics.** It can read current
documentation, ask the user, and adapt to whichever agent it's running in. The
tool's job is to give it exact paths and a complete record.

**Refusing until the findings are seen is what makes them count.** This is the
style guide's rule: a warning printed after the move is useless, and a prompt
before it breaks scripts. A refusal that names each finding, with a flag to
accept them, works for people and scripts alike, and the flag can only ever
accept findings, never permit destruction.

**A log beats an undo command for now.** Every move can be reversed from the log
by hand, and an undo command can be added later without changing the log.

## Alternatives

- **Report findings but move anyway, with no `--force`:** fewer steps, since
  every finding can be fixed after the move. But the report arrives after the
  damage, which is the warning the style guide calls useless, and a script would
  never notice it.
- **`--force` also passing the safety rules:** one flag for everything, but
  then `--force` means "destroy if needed", and the never-destroy rule rests on
  people remembering not to type it.
- **Fix what it finds** (recreate venvs, re-run `direnv allow`, repair
  worktrees): helpful, but each fix runs other tools with the user's environment
  and can fail halfway. Deferred, perhaps forever. The model can do these with
  the user watching.
- **Migrate agent tools' state** (copy Claude Code memory to the new path's
  key): the most useful single fix, but it depends on undocumented, changing
  formats, and one tool's case doesn't cover the others. Left to the model.
- **Log in the config folder:** one less folder, but the log would be committed
  and synced to machines where those moves never happened.
- **`git mv`-style moves inside repos:** not applicable. These are whole repos
  moving between workspace folders, not files inside a repo.

## Tradeoffs

**Pros**
- No code path in the tool can delete, overwrite or silently copy a folder.
- Every move can be reversed from the log.
- The tool keeps working as agent tools change, and supports tools it has never
  heard of.

**Cons**
- The findings are listed and the person or model fixes them. A forced move
  that breaks a venv still breaks it.
- Moving a repo with findings takes two steps: see them, then `--force`.
- Searching text files for the old path takes time on large folders, so it's
  bounded (skipping `.git`, virtual environments and dependency folders, and
  large files), which means it can miss things.
- Reversing many moves means moving each one back.

## Revisit When

- Reversing moves happens often enough to want `workspace move --undo`.
- The same problem keeps being missed by the check. Add a detection for it,
  using a filesystem fact rather than a tool's internals.
- Moves to another disk become a real need. That's a copy, which needs its own
  decision.

## Follow-up

- Implement `workspace move [--dry-run] [--force] [--json] <from> <to>`, with
  the checks, the log, and help text.
- Add moving to the skill plan, covering cleanup and layout migrations.

## References

- [ADR-0009](ADR-0009-workspace-config-skill.md): the skill decides, the CLI
  acts.
- [ADR-0005](ADR-0005-external-code.md), [ADR-0007](ADR-0007-studio-assets.md):
  the layouts cleanup moves things into.
- `CLAUDE.md`: "Never use `rm` when reorganizing", and the history behind it.
