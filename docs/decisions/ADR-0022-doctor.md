---
type: decision
title: workspace doctor checks that the tool itself is set up correctly on this machine
decided: 2026-12-10
stage: draft
reopen_trigger: people expect doctor to report on their repos too, or a setup problem keeps being missed
---

# ADR-0022: workspace doctor checks that the tool itself is set up correctly on this machine

## Summary

`workspace doctor` checks the tool's own setup on this machine, the things that
make other commands fail or misbehave, and lists only problems, each with its
fix. It doesn't report on repos: that's `status` ([ADR-0021](ADR-0021-status-sync-state.md))
and `validate`.

## Problem

When setup is wrong, the symptoms show up somewhere else: every command refuses
for want of a machine name, a move doesn't reach the other machines because the
config repo has no remote, `config.local.json` gets committed and every machine
takes the same name. Each problem has a fix, but finding the cause means knowing
the tool's internals.

`doctor` is what tools like `brew doctor` and `flutter doctor` have taught
people to run when something seems off with the tool itself.

## Decision

`workspace doctor` runs these checks, in order:

| Check | A problem when |
| --- | --- |
| git | `git` isn't on `PATH` |
| config | there's no `config.json`, or it can't be read or used |
| machine name | none is set in `config.local.json` or `$WORKSPACE_MACHINE` |
| machine settings | the name has no entry under `machines`, while other machines do |
| workspace root | it doesn't exist, or isn't a folder |
| config repo | it's a git repo with no remote, or with config changes not committed or pushed |
| local config kept local | in a config repo, `config.local.json` isn't ignored by git |
| migrations | `migrations.jsonl` can't be read, or `.gitattributes` lacks its `merge=union` rule |
| dotfiles | `dotfiles` is set, but its folder doesn't exist |
| state folder | the move log's folder can't be written |

- **Every check is listed,** as a table under `RESULT`, `CHECK` and `FOUND`
  headings, the way the best-regarded doctor tools do (flutter, pnpm, chezmoi):

  ```
  RESULT     CHECK                    FOUND
  [ok]       git                      /opt/homebrew/bin/git
  [ok]       machine name             macbook-personal
  [warning]  config repo              2 not pushed
                                      Look first, then commit and push: git -C ~/.config/workspace-manager status
  [skipped]  migrations               no migrations.jsonl yet

  All checks passed, with 1 warning.
  ```

- **Four results:** `ok`; `warning`, which matters but doesn't stop the tool
  working; `problem`, where it can't work properly; and `skipped`, with why.
- **Problems:** no git, no usable config, no machine name, `config.local.json`
  committed to the config repo, an unreadable `migrations.jsonl`, and a state
  folder that can't be written. **Warnings:** the config repo has no remote or
  unpushed changes, `config.local.json` isn't ignored, this machine has no
  `machines` entry while others do, the workspace root or dotfiles folder
  doesn't exist, and `.gitattributes` lacks the `migrations.jsonl` rule.
- **The fix sits under the check** that needs it, in the `FOUND` column.
- **A closing line:** "All checks passed.", "All checks passed, with N
  warnings.", or "N problems found, and M warnings."
- **Color on a terminal only:** the result word in green, yellow, red or dim,
  never when output is piped or redirected, when `NO_COLOR` is set, or with
  `--no-color`. The word carries the meaning; colour only adds to it.
- **Exit codes:** `0` with no problems, warnings or not; `1` with problems;
  `2` when it couldn't run.
- **`--json`** prints every check as `name`, `status`, `detail` and `fix`, with
  `problems` and `warnings` counts.
- **Everything goes to stdout.** It's the report the person asked for.
- **It changes nothing.** Fixes are printed, never applied.
- **Offline.** It doesn't check for a newer release.

`doctor` keeps running after a failed check where it can: no config still lets
it check git and the machine name.

## Why

**One command for "is the tool itself OK here?"** Its checks are about this
machine's setup, which no other command reports on as a whole.

**Repos stay out of it.** Their state is `status`'s job, and their match with
config is `validate`'s. Mixing them in would make `doctor` the slowest and
noisiest command, and blur what it's for.

**Read-only, with printed fixes,** like the drift checks
([ADR-0014](ADR-0014-drift-checks.md)): which fix is right is the person's call.

## Alternatives

- **Fold these checks into `validate`:** one command, but `validate` answers
  "does the disk match config", and its exit code is what scripts rely on.
  Adding setup problems would change what a failure means.
- **Make `doctor` the place for everything, repos included:** one command to
  remember, but slow and noisy, and it duplicates `status` and `validate`.
- **Check for a newer release:** useful, but needs a network on every run.
  Left out for now.

## Tradeoffs

**Pros**
- Setup problems are found in one place, with their fixes.
- Safe to run any time: it only reads.

**Cons**
- One more command.
- Its list of checks has to grow as the tool does, or it goes stale.

## Revisit When

- People expect `doctor` to report on their repos too.
- A setup problem keeps being missed. Add a check.

## References

- [ADR-0021](ADR-0021-status-sync-state.md): repo sync state in `status`.
- [ADR-0016](ADR-0016-config-local.md): `config.local.json`.
- [ADR-0019](ADR-0019-move-migrations.md): migrations and the config repo.
