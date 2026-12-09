---
type: decision
title: One repos list, the machine name in config.local.json, and dotfiles only when set
decided: 2026-12-09
stage: draft
reopen_trigger: a setting needs to differ per machine and there's no place for it, or sections need settings of their own
---

# ADR-0015: One repos list, the machine name in config.local.json, and dotfiles only when set

## Summary

Config lists every repo in one `repos` list, and each repo's section comes from
its path. A machine's name lives in its own `config.local.json`, never in the
shared `config.json`. The dotfiles link is managed only when `dotfiles` is set.

## Problem

A review of every config field found three problems:

- **Sections were stated twice.** Repos were grouped as `code.repos`,
  `external-code.repos` and so on, but each path already starts with its
  section. A repo could be filed under one section with a path in another, and
  the tool had to refuse that. This is the same duplication
  [ADR-0013](ADR-0013-machine-orgs.md) removed for orgs.
- **The machine name was in a shared file.** `config.json` is shared through a
  config repo, so `"machine": "macbook-personal"` told every machine it was the
  personal laptop unless a `.env` file overrode it.
- **Dotfiles defaulted to chezmoi.** Without `dotfiles` set, the tool assumed
  `~/.local/share/chezmoi`. Anyone without it got "Missing dotfiles symlink"
  from `validate` on every run, and could only fix it by creating a link they
  didn't want.

## Decision

**One `repos` list.** Each entry has `url` and `path`, plus `mode` and
`upstream` for `external-code/` repos. The section is the first part of the
path. A path outside the repo sections, a code repo with no org, or `mode` on a
repo outside `external-code/` is refused (exit 2).

**Two config files, in `~/.config/workspace-manager/`:**

| File | Shared? | Holds |
| --- | --- | --- |
| `config.json` | yes, by every machine | what the workspace should contain |
| `config.local.json` | no, kept out of a config repo | this machine's name, as `machine` |

`$WORKSPACE_MACHINE` overrides the name. A `machine` field in `config.json` is
ignored. `.env` is no longer read.

**`dotfiles` has no default.** The link is created and checked only when
`dotfiles` is set.

`status --json` gains each repo's `url`, and the move record names its paths
`path_from`, `path_to`, `path_from_abs` and `path_to_abs`
([ADR-0010](ADR-0010-json-output.md), [ADR-0012](ADR-0012-workspace-move.md)).

Old configs aren't supported. Before 1.0.0, with one user, they're converted by
hand.

## Why

**State each fact once.** The path says the section, so a section key can only
ever agree with it or contradict it.

**What belongs to a machine lives on that machine.** The config folder is the
right place for the name, but the shared file in it isn't.
`config.local.json` sits next to `config.json`, says what it is, and follows a
pattern people already know from Claude Code's `settings.local.json`.

**A setting you didn't choose shouldn't fail your checks.** The dotfiles link
is a convenience for people who keep dotfiles. Assuming everyone does made
`validate` fail for everyone else.

## Alternatives

- **Keep the sections, and check they match their paths:** the same check the
  tool already did, plus a key that adds nothing.
- **Keep `.env` for the machine name:** it worked, but a file named for
  environment variables, holding one setting, is hard to find and understand.
- **Name the shared file `shared-config.json`:** says what it is, but
  `config.json` is what people expect, and the `.local` file next to it makes
  the difference plain.
- **Default the machine name to the hostname:** nothing to set up, but
  hostnames change and aren't always meaningful, and a wrong name silently
  applies another machine's settings.

## Tradeoffs

**Pros**
- Config can't contradict itself about sections.
- A shared config repo works on every machine without an override.
- `validate` passes for people without dotfiles.

**Cons**
- A config file to create by hand on each machine, until the skill does it.
- Each repo entry no longer shows its section at a glance. The path does.
- Breaking for existing configs.

## Revisit When

- A setting needs to differ per machine and `machines.<name>` in the shared
  file isn't the right place. `config.local.json` is where it would go.
- A section needs settings of its own beyond its repos.

## References

- [ADR-0013](ADR-0013-machine-orgs.md): orgs come from paths too.
- [ADR-0009](ADR-0009-workspace-config-skill.md): the skill writes
  `config.local.json` on a new machine.
