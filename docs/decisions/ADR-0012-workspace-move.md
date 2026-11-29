---
type: decision
title: Move folders only through workspace move, which detects, reports and logs
decided: 2026-11-29
stage: draft
reopen_trigger: moves need undoing often enough that replaying the log by hand hurts, or a move problem keeps being missed
---

# ADR-0012: Move folders only through workspace move, which detects, reports and logs

## Summary

Reorganizing the workspace goes through `workspace move <from> <to>`. It only
renames, never deletes or overwrites, reports what the move may break, and logs
every move so it can be reversed. It hands the paths to the model and doesn't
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

### It detects and reports, and doesn't fix

Before moving, it checks for things that break when a folder's path changes and
reports each one it finds. It fixes none of them. It checks only facts any
filesystem has, not how any particular tool works:

| Finds | Why it matters |
| --- | --- |
| a Python virtual environment (`pyvenv.cfg`) | stores absolute paths and needs recreating |
| an `.envrc` | direnv must re-allow it at the new path |
| linked git worktrees, or the folder being one | git records worktree paths and rejects moved ones |
| symlinks elsewhere in the workspace that point into the folder | they'll dangle |
| text files in the folder that contain its own absolute path | anything written with the old path will break |

**It reports rather than refuses.** Every item above can be fixed after the
move, and refusing would only teach people to add `--force`. `--dry-run` shows
the report and moves nothing. The skill always runs it first.

**What it can't see, it says so.** The report ends with a standing note that
other tools may remember the old path, such as editors and AI agents. It
doesn't attempt a list.

### It logs every move

Each move appends one line to `$XDG_STATE_HOME/workspace-manager/moves.jsonl`
(default `~/.local/state/workspace-manager/moves.jsonl`). The line holds:
- the time
- the machine name
- the workspace root
- `from` and `to`, both relative and absolute
- what the check found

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

**A log beats an undo command for now.** Every move can be reversed from the log
by hand, and an undo command can be added later without changing the log.

## Alternatives

- **Refuse when the check finds anything, unless `--force` is given:** that's
  the style guide's default, but every finding is fixable after the move, so
  `--force` would become a habit and stop meaning anything.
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
- The report lists problems and the person or model fixes them. A move that
  breaks a venv still breaks it.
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

- Implement `workspace move [--dry-run] [--json] <from> <to>`, with the
  checks, the log, and help text.
- Add moving to the skill plan, covering cleanup and layout migrations.

## References

- [ADR-0009](ADR-0009-workspace-config-skill.md): the skill decides, the CLI
  acts.
- [ADR-0005](ADR-0005-external-code.md), [ADR-0007](ADR-0007-studio-assets.md):
  the layouts cleanup moves things into.
- `CLAUDE.md`: "Never use `rm` when reorganizing", and the history behind it.
