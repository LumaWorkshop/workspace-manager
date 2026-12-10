---
type: decision
title: Change a repo's URL with workspace config set-url, recorded as a migration for the other machines
decided: 2026-12-10
stage: draft
reopen_trigger: URL replays keep stopping on clones with an unexpected origin, or an upstream change needs replaying too
---

# ADR-0020: Change a repo's URL with workspace config set-url, recorded as a migration for the other machines

## Summary

`workspace config set-url <path> <url>` changes a repo's URL in config and in
this machine's clone, and records the change in `migrations.jsonl`. On the other
machines, `workspace migrate` replays it by checking each clone's `origin`, as
it checks the disk for moves.

## Problem

A repo's URL changes when it's renamed or transferred on its host, or moved to
another host. Today that takes two `workspace` commands that don't say what
they mean (`config remove`, then `config add`, re-entering the mode and
upstream), plus a `git remote set-url` in the clone. Nothing records it.

On the other machines, after they pull the config, each clone still has the old
`origin`. `validate` reports it as "Remote changed" ([ADR-0014](ADR-0014-drift-checks.md)),
but only when someone runs `validate`, and until then the clone keeps working
only as long as the host redirects the old URL.

[ADR-0019](ADR-0019-move-migrations.md) gives moves a way to reach every
machine. URL changes need the same, and one command that makes them in the
first place.

## Decision

### `workspace config set-url <path> <url>`

- **Changes the repo's `url` in config,** keeping its `path`, `mode` and
  `upstream`.
- **Sets the clone's `origin` to the new URL,** when the clone is on this
  machine. For an `external-code` repo, push stays as its mode says.
- **Records a migration,** when the config directory is a git repo, and marks
  it handled here:

  ```json
  {"id": "019a…", "created_at": "2026-12-10T15:20:00Z", "machine": "macbook-personal", "kind": "url", "path": "code/org-1/app", "url_from": "git@github.com:org-1/app.git", "url_to": "git@github.com:org-1/better-app.git"}
  ```

- **Prints the commands that push the config repo,** as `workspace move` does.
- **Never changes anything on a git host.** Renaming or transferring the repo
  there is done first, by the person or with their permission
  ([ADR-0009](ADR-0009-workspace-config-skill.md)).
- **Refuses** a path that isn't in config (exit 2), and a clone whose `origin`
  is neither the old nor the new URL (exit 1), since that clone points
  somewhere nobody expected.

### Replaying a URL change

`workspace migrate` takes `url` migrations in the same `id` order as moves, and
checks the clone at `path`:

| The clone's `origin` | Means | Does |
| --- | --- | --- |
| `url_from` | not changed here yet | sets it to `url_to` |
| `url_to` | already changed | records it as handled |
| no clone at `path` | this machine doesn't have the repo | records it as handled |
| anything else | unexpected | stops and asks |

URLs match as `validate` matches them, ignoring a trailing `/` or `.git`.
Setting a URL has no findings to accept, so it needs no `--force`.

### Migrations gain a `kind`

Move migrations get `"kind": "move"`. A migration with no `kind` is a move, so
existing `migrations.jsonl` files keep working. A `kind` this version doesn't
know stops the replay, rather than being skipped: later migrations may depend
on it.

### `validate`'s fix

When `validate` reports "Remote changed", it prints `workspace config set-url`
as the fix for recording the new URL, in place of `config remove` and
`config add`.

## Why

**One command for one intent.** "This repo's URL changed" was two commands and
a manual git step, which is how half of it gets forgotten.

**The same mechanism as moves.** Replaying by checking each machine's actual
state makes URL changes as safe to repeat as moves, and keeps one ordered
history of what changed.

**`set-url` lives under `config`** because the config is what it changes;
the clone's `origin` follows it, as remotes follow the config elsewhere.

## Alternatives

- **Rely on `validate`'s drift check:** no new command, but nothing happens
  until someone runs `validate`, and the fix stays two commands.
- **Make `validate` or `pull` fix the `origin` itself:** fewer steps, but a
  changed URL may be a mistake in config, and silently repointing a clone hides
  that.
- **A separate `urls.jsonl`:** keeps moves and URLs apart, but loses the single
  order, and a URL change may follow a move of the same repo.
- **Record the change as remove plus add:** no new command, but two entries
  for one change, and the repo's mode and upstream have to be repeated.

## Tradeoffs

**Pros**
- A repo renamed or transferred on its host is updated on every machine.
- The drift check's fix becomes one command.

**Cons**
- One more command, and a second kind of migration.
- Only `origin` is covered. A change to a contrib repo's `upstream` isn't
  replayed.
- A change made with `git remote set-url` alone isn't recorded. `validate`
  still reports it.

## Revisit When

- URL replays keep stopping on clones with an unexpected `origin`.
- A contrib repo's `upstream` changes often enough to need replaying. Then
  `set-url` could take `--upstream`.

## References

- [ADR-0019](ADR-0019-move-migrations.md): migrations and replay.
- [ADR-0014](ADR-0014-drift-checks.md): the "Remote changed" check.
- [ADR-0005](ADR-0005-external-code.md): remotes for each `external-code` mode.
- [ADR-0009](ADR-0009-workspace-config-skill.md): no host changes without
  permission.
