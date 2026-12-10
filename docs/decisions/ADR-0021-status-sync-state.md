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

### What's reported, per repo on disk

| Field | Means |
| --- | --- |
| `uncommitted` | changed, staged or new files, as `git status --porcelain` counts them |
| `unpushed` | commits on local branches that no remote has |
| `no_upstream` | local branches with no upstream, or a deleted one, that hold commits no remote has |

A branch whose work is already on a remote, such as one merged and pushed under
another name, counts for neither: nothing would be lost with this machine.
| `stashes` | entries in `git stash list` |
| `remote` | `false` when the repo has no remote at all |

A repo is **unsynced** when any of these is non-zero or `remote` is `false`.
Repos that aren't on disk keep their `missing` status, with no sync fields.

### Human output

The sync state follows each repo's line, and a summary closes the listing,
naming each unsynced repo so none is lost among the rest:

```
  code/org-1/app               ok   2 unpushed
  notebooks/research           ok   11 uncommitted, 1 stash
  notebooks/other              ok

Only on this machine:
  code/org-1/app               2 unpushed
  notebooks/research           11 uncommitted, 1 stash
```

The summary goes to stderr with the other messages, and the listing stays on
stdout ([ADR-0002](ADR-0002-messages-on-stderr.md)). `status` keeps exiting
`0`: it reports, it doesn't judge.

The git checks always run. Repos are checked in parallel, so a workspace of a
few dozen repos takes about a second.

### JSON

`status --json` gains the fields above on each repo that's on disk, which
[ADR-0010](ADR-0010-json-output.md) allows as an addition, plus a top-level
`unsynced` count.

### Offline

`status` reads only what git already knows. `unpushed` is measured against the
last fetch, so it can be stale, and "behind the remote" isn't reported, since
it needs a fetch to be meaningful. `workspace pull` fetches and updates.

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
