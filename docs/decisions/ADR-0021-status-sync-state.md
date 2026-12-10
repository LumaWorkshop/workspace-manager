---
type: decision
title: workspace status shows each repo's unsaved and unpushed work, offline
decided: 2026-12-10
stage: draft
reopen_trigger: people need "behind the remote" without fetching first, or status gets too slow on large workspaces
---

# ADR-0021: workspace status shows each repo's unsaved and unpushed work, offline

## Summary

`workspace status` reports, for every repo on disk, work that exists only on
this machine: uncommitted changes, unpushed commits, branches with nothing to
push to, stashes, and no remote at all. It ends by listing the repos with such work.
It reads only local git state and never fetches, and adds no flags.

## Problem

Work that exists only on one machine is lost with that machine. Finding it
meant running `git status` in each of dozens of repos. Setting up remotes for
repos that had none showed it plainly: after every repo was pushed, five still
had uncommitted changes that nobody had noticed, because nothing pointed at
them.

`status` already lists every repo, but only says whether it's on disk.

## Decision

### What's reported, per clone

| Field | Means |
| --- | --- |
| `uncommitted` | changed, staged or new files, as `git status --porcelain` counts them |
| `unpushed` | commits on local branches that no remote has |
| `behind` | commits the checked-out branch's upstream has that this clone doesn't, as of the last fetch |
| `stashes` | entries in `git stash list` |
| `no_upstream` | local branches with no upstream, or a deleted one, that hold commits no remote has |
| `remote` | `false` when the repo has no remote at all |
| `worktrees` | each linked worktree: its `path`, `branch`, `uncommitted` count, and `stale` when its folder is gone |

A branch whose work is already on a remote, such as one merged and pushed under
another name, counts toward neither `unpushed` nor `no_upstream`: nothing would
be lost with this machine. `behind` counts only the checked-out branch, because
that's the one a push sends; an old branch far behind `main` isn't a risk.

A repo has **local work** when any of `uncommitted`, `unpushed`, `stashes` or
`no_upstream` is non-zero, `remote` is `false`, or a worktree has changes or is
stale. Being only `behind` isn't local work: nothing is lost, and `pull` fixes it.

### Human output: only what needs attention

Like `git status`, it shows only what needs attention, with one line when
nothing does:

```
machine:         macbook-personal
workspace root:  ~/Workspace
config repo:     code/personal/workspace-config
repos:           64: 41 fine, 22 with local work, 1 missing
folders:         all 6 present

MISSING
code/org-1/new-tool  Clone with: workspace init

LOCAL WORK          CHANGED  UNPUSHED  BEHIND  STASH  BRANCHES
code/org-1/app            2         3       1
  worktree  ../app-feature  (feature)  11 changed
code/org-1/infra                    5              1         2
  7 worktrees in .claude/worktrees/, all clean
notebooks/research       11

1 change from other machines is waiting. See them with: workspace migrate --dry-run
```

```
machine:         macbook-personal
workspace root:  ~/Workspace
config repo:     code/personal/workspace-config
repos:           all 64 cloned, committed and pushed
folders:         all 6 present
```

- **A header of labelled lines, values aligned:** machine, workspace root, the
  config repo or folder, the repo counts, and the top-level folders, named only
  when one is missing or skipped.
- **Missing repos** come first, with the command that clones them. Table
  headings are uppercase, like other command-line tools' tables.
- **Local work** is a table of full paths, sorted by path, with one column per
  count and blanks for zero. The name column is as wide as the longest path.
  Full paths, not a tree, so every line can be pasted into a command.
- **Worktrees** go under their repo: one line when all are clean, or a line
  each for those with changes or whose folder is gone, with the cleanup command.
- **Changes waiting from other machines** ([ADR-0019](ADR-0019-move-migrations.md))
  close the output.
- **Everything goes to stdout.** It's the report the person asked for
  ([ADR-0002](ADR-0002-messages-on-stderr.md)). `status` always exits `0`: it
  reports, it doesn't judge.

The git checks always run, in parallel, so a workspace of a few dozen repos
takes about a second.

### JSON

`status --json` lists every repo, fine or not, with the fields above on each
clone, which [ADR-0010](ADR-0010-json-output.md) allows as an addition, plus a
top-level `unsynced` count.

### Offline

`status` reads only what git already knows. `unpushed` and `behind` are as of
the last fetch, so they can be stale. `workspace pull` fetches and updates.

## Why

**`status` is where people look.** `git status` shows uncommitted work, so
`workspace status` doing the same for every repo matches what people already
expect. A separate command would split one question across two places.

**Offline keeps `status` fast and safe to run anywhere,** including without a
network. Unsaved work is a local fact; it doesn't need the remote.

**No flags.** The summary already gives the short view, and scripts can read
every field from `--json`. A filter or a way to skip the git checks can be added
later if they're needed; removing a flag people rely on is harder.

## Alternatives

- **List every repo, fine or not, grouped by folder:** a full inventory, but
  most lines need nothing, and the ones that do get lost. `--json` has the
  inventory.
- **A tree instead of full paths:** shorter lines, but a line can't be pasted
  into a command.
- **A new command, such as `doctor` or `unsynced`:** a focused view, but it
  splits "what's the state of my workspace" in two. `doctor` is kept for the
  tool's own setup ([ADR-0022](ADR-0022-doctor.md)).
- **Fetch first, to report "behind" too:** more complete, but slow, needs a
  network, and changes remote-tracking refs on every `status`.
- **Report ignored data, such as large downloaded datasets:** it's often
  unbacked, but ignoring it is usually deliberate, so it would be noise.
- **A flag to show only unsynced repos (`--only-unpushed`), exiting `1` when
  there are any:** handy for scripts, but the summary and `--json` cover it.
- **A flag to skip the git checks (`--skip-git`):** faster, but checking in
  parallel keeps `status` quick enough without it.

## Tradeoffs

**Pros**
- Unsaved and unpushed work across the whole workspace, in one listing.
- Scriptable through `--json`.

**Cons**
- `status` runs a few git commands per repo, so it's slower on large
  workspaces.
- `unpushed` is only as fresh as the last fetch.
- Files git ignores aren't counted, even when they're the only copy.

## Revisit When

- People need "behind the remote" without running `pull` first.
- `status` is too slow on large workspaces, even in parallel. Then add a flag
  to skip the git checks.
- Scripts keep reimplementing "is anything unsynced?" from `--json`. Then add a
  flag for it.

## References

- [ADR-0010](ADR-0010-json-output.md): fields may be added to `--json`.
- [ADR-0001](ADR-0001-exit-codes.md): exit codes.
