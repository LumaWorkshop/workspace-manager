---
type: issue
title: A repo replaced by an unrelated one at the same path and URL replays wrongly
raised: 2026-12-15
status: open
related: ADR-0019, ADR-0020, docs/issues/record-a-move-already-made.md
---

# A repo replaced by an unrelated one at the same path and URL replays wrongly

## Summary

When an old repo moves aside and an unrelated new repo takes its path and URL,
migrations can't tell the two apart. They identify a repo only by **where it
is** (`path_from`, `path`) and **what its `origin` says** (`url_from`), and in a
replacement both are reused by a different repo. Depending on the machine's
state and the order commands run in, a replay can act on the wrong repo.

## How it came up

A repo was split on its host:

- `org-1/app` (long history) was renamed to `org-1/app-prototype`, made
  private, and later transferred to `org-2/app-prototype`.
- A new, unrelated `org-1/app` was created (a fresh `git init`, no shared
  history) and took the old name and URL.

Config lists `code/org-1/app` with the URL `git@github.com:org-1/app.git`, which
now means the new repo. Every machine that had cloned the repo before the split
still has the **old** history at `code/org-1/app`. What those machines need:

1. `code/org-1/app` → `code/org-2/app-prototype` (a move)
2. its `origin` → `git@github.com:org-2/app-prototype.git` (a URL change)
3. a fresh clone of the new `org-1/app` at `code/org-1/app`

Steps 1 and 2 can be recorded as migrations, though only by redoing a move
that was already made (see
[record-a-move-already-made.md](record-a-move-already-made.md)). But replaying
them is only correct on a machine that has the **old** repo at `code/org-1/app`.

## Failure cases

- **A machine that cloned the new repo first.** Suppose a machine is set up, or
  runs `init`, after the split, so it has the **new** repo at `code/org-1/app`
  and nothing at `code/org-2/app-prototype`. Replaying "move `code/org-1/app` →
  `code/org-2/app-prototype`" sees *from exists, to missing* and proposes moving
  the **new** repo. The following URL migration sees `origin` = `url_from` and
  repoints it at the prototype. The result is the new repo's files, named and
  pointed as the prototype, with no warning.
- **Order against `init`.** If `init` had already cloned the prototype at
  `code/org-2/app-prototype`, the same move stops as a conflict. The same
  migrations give different results depending on which command ran first.
- **Nothing warns a machine that hasn't caught up.** Its `code/org-1/app` holds
  the old history, and its `origin` matches config's URL, so `validate` reports
  no "Remote changed". `workspace pull` fails on unrelated histories without
  saying why.
- **`set-url` compares URLs, not content.** Pointing a clone at a URL that now
  hosts an unrelated repo succeeds without complaint.

The core question: **how does a replay know it's looking at the repo the
migration was recorded for, and not a different repo that has taken its place?**

## Possible directions

These aren't mutually exclusive:

- **Record the repo's identity in the migration,** not only its path and URL.
  A commit the folder must contain, such as the moved repo's root commit(s) or
  its `HEAD` at the time of the move, tells unrelated histories apart without
  the network. On replay, a folder at `path_from` that doesn't contain that
  commit isn't the repo the migration means, so the step is recorded as not
  applying here (or stops and asks), and the folder is never moved. URL
  migrations get the same check.
- **Make replacement a first-class operation,** recorded as one migration (for
  example `kind: "replace"`) that says "the repo at P moved to Q, and an
  unrelated repo now uses P and its URL". Replay can then order it correctly:
  move the old history out, repoint it, then let `init` clone the new repo at P.
- **Have `init` wait for pending migrations** that touch a path it would clone
  into, so cloning a missing path can't get ahead of the move that frees it.
- **Check for shared history before repointing.** `set-url` and the URL replay
  could fetch the new URL and warn when the clone shares no history with it,
  which is the sign of a replacement rather than a rename. This needs the
  network, so it should be a check that can be skipped, not a requirement.
- **Detect a replacement when it's recorded.** When `set-url` is given a URL
  that another configured repo already uses, or `config add` is given a path
  that a pending migration moves away, say so and point to the replacement
  workflow.

## Open questions

- Is a repo's identity its root commit, a recent commit, or both? Root commits
  fail for repos that share an ancestor (forks, or a "new" repo started from a
  copy of the old one). A recent commit fails if the old history is later
  rewritten.
- Should a migration whose identity doesn't match the folder be **skipped**
  (recorded as not applying) or **stop** the replay? Skipping keeps replay
  moving. Stopping is safer when the identity check itself might be wrong.
- Does the new repo's arrival at the old path need to be part of the same
  migration, so it's ordered after the old repo leaves?
- How should the `workspace-move` skill guide a split? It has no workflow for
  "rename on the host, then create a new repo under the old name".
- Likely outcome: an ADR amending ADR-0019 and ADR-0020.

## Related

- [record-a-move-already-made.md](record-a-move-already-made.md): recording a
  move after it's been made, which this case also needs.
