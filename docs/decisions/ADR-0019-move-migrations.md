---
type: decision
title: Share moves between machines as migrations in the config repo, replayed by checking the disk
decided: 2026-12-10
stage: draft
reopen_trigger: replays keep hitting conflicts, or migrations.jsonl grows large enough to slow every check
---

# ADR-0019: Share moves between machines as migrations in the config repo, replayed by checking the disk

## Summary

Every `workspace move` appends a migration to `migrations.jsonl` in the config
repo. Other machines pull it, and `workspace migrate` replays the moves they
haven't handled, in order, through `workspace move` and its checks. Each
migration is checked against the disk, so replaying is safe to run any number
of times. A machine records the migrations it has handled in its own
`config.local.json`. Nothing moves without the person's yes.

## Problem

A move on one machine updates the shared config, but each machine's folders are
its own. After pulling the config, another machine has repos and folders at
their old paths.

For repos in config, `validate` already notices: the config has the new path,
and a clone of the same URL is at the old one
([ADR-0014](ADR-0014-drift-checks.md)). But that only covers repos in config,
says nothing until `validate` is run, and loses the order of moves that depend
on each other, such as `a → b` and then `b → c`. Folders that aren't repos in
config, such as studio folders or notebooks with no remote, aren't noticed at
all, because the move log stays on the machine that made the move.

## Decision

### The migrations, in the config repo

`workspace move` appends one line to `migrations.jsonl`, next to `config.json`,
whenever the config directory is a git repo:

```json
{"id": "019a6f2e-7c3d-7b1e-9f2a-3c5d8e1f4a6b", "created_at": "2026-12-10T14:03:22Z", "machine": "macbook-personal", "path_from": "code/org-1/app", "path_to": "code/org-2/app"}
```

- **`id`** is a UUIDv7: unique, and sortable by time, so lines replay in the
  order the moves were made.
- **`created_at`** is when the move was made, in UTC.
- **`machine`** is the machine that made it, for the person's information.
- **`path_from` and `path_to`** are relative to the workspace root. Absolute
  paths differ between machines; the local move log keeps those
  ([ADR-0012](ADR-0012-workspace-move.md)).
- **The file is append-only.** Lines are never edited or removed. A
  `.gitattributes` line, `migrations.jsonl merge=union`, lets git keep both
  sides when two machines append at once.
- **A dry run records nothing.** Undoing a move is moving it back, which is
  recorded as its own migration.

### Replaying, by checking the disk

`workspace migrate` takes each migration this machine hasn't handled, in `id`
order, and checks the disk:

| `path_from` | `path_to` | Means | Does |
| --- | --- | --- | --- |
| exists | missing | not done here yet | proposes the move |
| missing | exists | already done | records it as handled |
| missing | missing | this machine never had it, such as a skipped org | records it as handled |
| exists | exists | conflict | stops and asks. Never merges |

- **Proposing a move means running `workspace move` on this machine,** with its
  own dry run, its own findings, and `--force` only for findings the person
  accepts. The `workspace-move` skill's repairs apply as for any move.
- **It stops at the first move the person declines or that fails,** because
  later migrations may depend on it. It does not skip ahead.
- **`workspace migrate --dry-run`** lists what's pending and what each would do,
  and changes nothing.
- **`init` and `pull` say when migrations are pending,** with the command to see
  them. They never apply them.

### Getting migrations to the other machines

Migrations only reach other machines once the config repo is pushed. So after
every move, the `workspace-move` skill shows the config repo's changes,
including the new lines in `migrations.jsonl`, explains that other machines
need them to catch up, and offers to commit and push. Pushing is a change on a
git host, so it waits for the person's yes ([ADR-0009](ADR-0009-workspace-config-skill.md)).
`workspace move` itself never commits or pushes. It ends by saying the config
repo has unpushed changes.

On the other machines, the skill does the reverse: before moving anything, it
offers to pull the config repo, then runs `workspace migrate --dry-run`.

### What this machine has handled, in `config.local.json`

```json
{
  "machine": "macbook-personal",
  "applied_migrations": ["019a6f2e-7c3d-7b1e-9f2a-3c5d8e1f4a6b"]
}
```

- **Each handled migration's `id` is appended,** whether it was moved, found
  already done, or didn't apply here.
- **The tool rewrites the file safely,** keeping the person's other settings, as
  `config add` does for `config.json`.
- **The disk is the source of truth, not this list.** A lost or stale list only
  means old migrations are checked again and found done. Nothing moves twice.

## Why

**Replaying in order keeps dependent moves right.** `a → b` then `b → c` works
on a machine that has `a`, which a list of current paths can't express.

**Checking the disk makes replay idempotent.** A machine that's half caught up,
was set up after some moves, or never had a folder, ends in the right state by
running the same command again.

**Each machine moves its own folders, with its own checks.** Venvs, agent
history and editor state differ per machine, so replaying is a real move with
its own findings and repairs, never a silent rename.

**The handled list lives in `config.local.json`** because everything about one
machine stays in one file the person can find and read. Machine-written state
would usually go under `$XDG_STATE_HOME`, but here being easy to find matters
more, and the list is small.

## Alternatives

- **Rely on drift checks only:** no new files, but covers only repos in config,
  loses the order, and says nothing until `validate` runs.
- **Share the local move log:** it already exists, but holds absolute paths and
  findings from one machine, which mean nothing on another.
- **Record migrations in `config.json`:** one file, but it mixes a growing
  history into what the workspace should contain, and makes every move a
  change to the config people edit by hand.
- **A sequence number instead of a UUIDv7:** shorter, but two machines moving
  things at once would pick the same number.
- **Keep the handled list in `$XDG_STATE_HOME`:** the usual place for
  machine-written state, but one more file per machine to know about.
- **Apply migrations automatically on `pull`:** no step to remember, but a move
  can break things on that machine, so the person has to see its findings first.

## Tradeoffs

**Pros**
- Every machine catches up on moves made elsewhere, in order, including folders
  that aren't repos in config.
- Safe to run repeatedly, on any machine, in any state.

**Cons**
- One more file in the config repo, which only grows.
- The tool writes `config.local.json`, which until now only people wrote.
- Moves made by hand, outside `workspace move`, aren't recorded. Drift checks
  still catch the repos among them.
- Without a config repo, there's nothing to share, so nothing is recorded.

## Revisit When

- Replays keep hitting conflicts. That suggests machines are moving the same
  things differently.
- `migrations.jsonl` grows large enough to slow every check. Then consider
  pruning migrations every machine has handled.

## Follow-up

- Update the `workspace-move` skill: push the config repo after moves, pull and
  run `workspace migrate --dry-run` before them, and bump the plugin's version.
- Rename the move record's `time` to `created_at`, in the local log and
  `move --json`, to match ([ADR-0012](ADR-0012-workspace-move.md) is a draft).

## References

- [ADR-0012](ADR-0012-workspace-move.md): what a move does and logs.
- [ADR-0014](ADR-0014-drift-checks.md): drift checks for repos in config.
- [ADR-0016](ADR-0016-config-local.md): what `config.local.json` holds.
- `docs/plans/workspace-config-skill.md`, *Later, separately*: where this was
  first planned.
