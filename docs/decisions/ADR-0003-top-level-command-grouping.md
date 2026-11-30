---
type: decision
title: Group top-level commands by how often they are run
decided: 2026-11-29
stage: provisional
reopen_trigger: a new command is added, or usage shows the frequency order is wrong
---

# ADR-0003: Group top-level commands by how often they are run

## Summary

`workspace --help` lists `pull`, `status` and `validate` as core commands,
`config` and `scan` under configuration, `move` under reorganize, and `init`
and `help` under getting started.

## Problem

The command-line style guide asks for the top-level menu to be grouped and
ordered by how often each command is run, not alphabetically. It leaves the
actual grouping to each tool, and a newcomer reads the grouping as advice on
where to start.

## Decision

We will group the top-level help like this, in this order:

```
CORE COMMANDS
  pull                Pull the latest changes in every cloned repo
  status              Show what exists in the workspace and what is missing
  validate            Check that the workspace tree matches the config

CONFIGURATION
  config              Create, show, and edit the config
  scan                Find repos in the workspace that the config doesn't list

REORGANIZE
  move                Move a folder in the workspace, safely

GETTING STARTED
  init                Create the directory tree and clone repos
  help                Show help for a command
```

Inside `config --help`, the actions are split into CREATE A CONFIG (`init`,
`clone`, `download`), VIEW AND EDIT (`show`, `edit`, `path`), and REPOS (`add`,
`remove`).

**`scan` sits with `config`** because what it finds is what's missing from the
config. It's run when adopting the tool or tidying up, not in the weekly loop.

**`move` gets a group of its own** because it's a different kind of act: it
changes the workspace itself, and it's rare and deliberate.

## Why

**`pull` and `status` are the weekly loop**: bring everything up to date, then
look at what's there. The style guide asks for the pair run together most to
come first.

**`init` isn't core, even though it's essential.** It's run once per machine,
and again only after the config changes. Run-once commands go under GETTING
STARTED.

**CONFIGURATION is a different kind of act from the core loop.** `config`
changes what the workspace should contain and `scan` checks it, while the core
commands act on the workspace. **`move` is alone in its group,** which is
allowed when the group name says what kind of act it is.

## Tradeoffs

**Pros**
- A first-time reader sees the everyday commands first, and the setup commands
  in the section written for them.

**Cons**
- The order is a judgment about usage, not something measured.
- `validate` may be run less often than `config edit`, which would put it in the
  wrong group.

## Assumptions

- Most people run `pull` and `status` more often than they edit config.

## Revisit When

- A command is added. Place it by the same test: would someone who uses the tool
  weekly type it in a normal week?
- It turns out `validate` is mostly run once after `init`. Then it belongs under
  GETTING STARTED.

## References

- [command-line-style-guide](https://github.com/LumaStack/luma-catalog-prototype/blob/main/catalog/bundles/command-line-interface/policy/command-line-style-guide.md)
