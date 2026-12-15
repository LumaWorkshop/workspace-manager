---
type: issue
title: A move made outside workspace can't be recorded without undoing it
raised: 2026-12-15
status: open
related: ADR-0019, ADR-0020, docs/issues/replaced-repo-at-same-path-and-url.md
---

# A move made outside `workspace` can't be recorded without undoing it

## Summary

`workspace move` only records a migration ([ADR-0019](../decisions/ADR-0019-move-migrations.md))
by doing the move. If a folder was moved some other way, by hand, by another
tool, or by an agent, the only way to record it for the other machines is to put
the folder back and move it again with `workspace move`. The person has to undo
a correct state in order to describe it.

## How it came up

A repo at `code/org-1/app` was copied by hand to `code/org-2/app-prototype` as
part of splitting it on its host (see
[replaced-repo-at-same-path-and-url.md](replaced-repo-at-same-path-and-url.md)).
To get the move to the other machines, the only option was to rename folders
back to how they were before, by hand (which the `workspace-move` skill forbids),
and then redo the move with `workspace move`.

## The gap

- `workspace move` refuses with "Nothing to move" when the source is missing,
  so it can't record a move that already happened.
- `workspace config set-url` already handles the equivalent case for URLs: when
  the clone's `origin` already has the new URL, it updates config and records
  the migration without changing the clone ([ADR-0020](../decisions/ADR-0020-set-url.md)).
  Moves have nothing equivalent.
- ADR-0019 lists this under *Cons*: "Moves made by hand, outside
  `workspace move`, aren't recorded." That's accepted there as a limitation, but
  folders do get moved outside the tool, so there should be a supported way to
  catch up.

## Possible direction

A record-only form, such as `workspace move <from> <to> --already-moved` (name
to decide), that:

- requires `<from>` to be missing and `<to>` to exist, the same check replay
  uses for "already done";
- moves the config entries for repos inside the folder, as a real move does;
- appends the migration and marks it handled here;
- still runs the checks that look at the destination (venv, `.envrc`, worktrees,
  `includeIf` identity) and reports them as findings, because the move already
  happened and they may already be broken;
- leaves the `workspace-move` skill's repairs (agent history and so on) to run
  as usual, which means the skill needs a path for this form too.

## Open questions

- Should `--already-moved` need `--force` when the destination has findings, as
  a real move does? Nothing is moved, so refusing protects nothing. But a
  finding left unreported here is never reported anywhere else.
- Should `validate` suggest this command when it sees a configured repo missing
  at its path and a clone of the same URL somewhere else in the workspace?

## Related

- [replaced-repo-at-same-path-and-url.md](replaced-repo-at-same-path-and-url.md):
  the case where this came up. Recording the move alone isn't enough there:
  a replay also has to tell the moved repo apart from the new repo that took its
  place.
