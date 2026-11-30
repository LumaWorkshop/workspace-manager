---
type: decision
title: Keep decisions in docs/decisions/
decided: 2026-11-29
stage: provisional
reopen_trigger: this project adopts luma-foreman or another tool that reads .luma/records/decisions/
---

# ADR-0004: Keep decisions in docs/decisions/

## Summary

This project keeps its decision records in `docs/decisions/`, one file per
decision.

## Problem

The command-line-interface bundle only lets a recorded decision overrule
clig.dev, so this project needs somewhere to record decisions. The
decision-records bundle's procedure looks in `.luma/records/decisions/`, then
`.records/decisions/`, then `docs/DECISIONS.md`, then `DECISIONS.md`.
`docs/decisions/` isn't on that list.

## Decision

We will keep decisions in `docs/decisions/` as `ADR-NNNN-<slug>.md`, using the
decision-records bundle's template and stage ladder. This was the owner's
explicit choice.

## Why

**The rest of the project's documentation is in `docs/`.** A reader browsing the
repository finds decisions next to the design docs they explain, with no hidden
directory to know about.

**One file per decision from the start.** Each record gets its own history and
can be linked to and superseded on its own, so no later migration from a single
file is needed.

## Tradeoffs

**Pros**
- Visible to anyone browsing the repository on GitHub.

**Cons**
- Tools that follow the decision-records procedure won't find these records
  without being told where they are.

## Revisit When

- This project adopts a tool that reads `.luma/records/decisions/`. Move the
  records there in one commit and repoint every link to them.
