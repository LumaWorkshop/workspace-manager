---
type: decision
title: Make scratch/ a default top-level folder for throwaway work
decided: 2026-11-29
stage: draft
reopen_trigger: things waiting to be sorted keep piling up in scratch/ alongside throwaway work
---

# ADR-0011: Make scratch/ a default top-level folder for throwaway work

## Summary

`workspace init` creates `scratch/` on every machine, as a flat folder for
throwaway work in progress. There's no `tmp/`, and no `inbox/` for now.

## Problem

Quick experiments, downloaded files and one-off scripts need somewhere to go.
Without a folder for them, they end up in `~/Downloads`, in `/tmp` (where the
system deletes them), or in a real project folder, where they become clutter
nobody owns. `docs/open-questions.md` had this question open with seven
candidate names, and with the choice between one folder and two.

## Decision

We will add `scratch/` to the folders `workspace init` creates on every machine
(`TOP_LEVEL_DIRS`). It is:

- **for throwaway work you're doing now,** which you delete when you're done
- **flat,** with nothing organized inside it
- **never cloned or pulled** by `workspace`
- **never emptied by the tool.** Nothing in `workspace` deletes anything in it.

**There's no `inbox/`.** A separate folder for things waiting to be sorted is
deferred, not rejected (see Revisit When).

## Why

**`scratch/` over `tmp/`.** The system's own `/tmp` is wiped automatically, so
"tmp" says "safe to delete at any time, and something might". Nothing deletes
`scratch/`, and this project's tools only ever move things. "Scratch" says
throwaway, but yours.

**One folder, not two,** until there's a need. The open question already leaned
this way: two top-level folders is a lot for what may be a small need.

**On every machine,** because throwaway work happens everywhere. A machine can
still drop it with `machines.<name>.skip`.

## Alternatives

- **`tmp/`:** three letters and universally understood, but it implies
  automatic deletion.
- **`inbox/` beside `scratch/`:** separates "waiting to be sorted" from
  "throwaway work in progress". Deferred until things to sort actually pile up.
- **`unsorted/`, `drop/`, `fleeting/`, `ephemeral/`:** see the candidates
  table in `docs/open-questions.md`. Each is less understood than `scratch/` or
  says something it doesn't mean.
- **No folder at all:** keeps the layout smaller, but throwaway work then lands
  somewhere worse.

## Tradeoffs

**Pros**
- Throwaway work has an obvious home that's portable and inside the workspace.
- The workspace layout stays clear of clutter.

**Cons**
- Another top-level folder.
- A folder nothing empties can grow forever. That's what you agree to by
  deleting things yourself.
- `validate` reports a missing `scratch/` as an error, like any default folder.

## Revisit When

- Things waiting for a decision keep piling up in `scratch/` mixed with
  throwaway work. That's the case for `inbox/`.
- A cleanup tool (such as the `workspace-config` skill) needs somewhere to put
  things it can't place. That needs its own decision, because it would be the
  first folder the tool fills by itself.

## References

- `docs/open-questions.md`, "Should the workspace have a top-level scratch/tmp
  directory?"
