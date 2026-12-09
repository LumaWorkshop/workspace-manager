---
type: decision
title: config.json is shared by every machine, and config.local.json belongs to one
decided: 2026-12-09
stage: draft
reopen_trigger: a per-machine setting needs a home and neither machines.<name> nor config.local.json fits
---

# ADR-0016: config.json is shared by every machine, and config.local.json belongs to one

## Summary

The config folder holds two files. `config.json` is shared by every machine,
through a config repo. `config.local.json` belongs to one machine, is kept out of
the config repo, and holds the machine's name.

## Problem

A machine's name was read from `.env` in the config folder, then
`$WORKSPACE_MACHINE`, then a `machine` field in `config.json`. But `config.json`
is shared through a config repo, so `"machine": "macbook-personal"` told every
machine it was the personal laptop unless `.env` overrode it. And `.env`, a file
named for environment variables holding one setting, was hard to find and
understand.

## Decision

We will keep two files in `~/.config/workspace-manager/`:

| File | Shared? | Holds |
| --- | --- | --- |
| `config.json` | yes, by every machine | what the workspace should contain, and each machine's settings under `machines.<name>` |
| `config.local.json` | no, listed in the config repo's `.gitignore` | this machine's own settings, starting with its name |

```json
{ "machine": "macbook-personal" }
```

- **The name comes from `$WORKSPACE_MACHINE`, then `config.local.json`.** The
  environment variable is for overriding it.
- **A `machine` field in `config.json` is ignored,** because every machine
  shares that file.
- **`.env` is no longer read.**
- **An invalid `config.local.json` is refused** (exit 2), like an invalid
  `config.json`.

## Why

**What belongs to a machine lives on that machine.** The config folder is the
right place for the name; the shared file in it isn't.

**The name says what it is.** `config.local.json` sits next to `config.json`, and
follows a pattern people already know, such as Claude Code's `settings.json`
and `settings.local.json`.

**It's the home for future per-machine settings,** such as where an asset
collection is stored on this machine ([ADR-0008](ADR-0008-asset-storage.md)).

## Alternatives

- **Keep `.env`:** it worked, but it's hard to find and understand.
- **Name the shared file `shared-config.json`:** says what it is, but
  `config.json` is what people expect, and the `.local` file next to it makes
  the difference plain.
- **Default the name to the hostname:** nothing to set up, but hostnames change
  and aren't always meaningful, and a wrong name silently applies another
  machine's settings.

## Tradeoffs

**Pros**
- A shared config repo works on every machine without an override.
- Per-machine settings have an obvious place.

**Cons**
- One file to create by hand on each machine, until the skill writes it.
- Two places for per-machine settings: `machines.<name>` in the shared file,
  for what other machines may know, and `config.local.json`, for what only this
  machine needs.

## Revisit When

- A per-machine setting needs a home and it's unclear which of the two places
  it belongs in.

## References

- [ADR-0009](ADR-0009-workspace-config-skill.md): the skill writes
  `config.local.json` on a new machine.
