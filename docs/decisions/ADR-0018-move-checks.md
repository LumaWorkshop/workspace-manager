---
type: decision
title: "Check a move in three layers: known markers, a search for the old path, and trying it"
decided: 2026-12-09
stage: draft
reopen_trigger: moves keep breaking things none of the three layers caught, or the outside search is too slow or too noisy to use
---

# ADR-0018: Check a move in three layers: known markers, a search for the old path, and trying it

## Summary

Before and after a move, three layers look for what it breaks. `workspace move`
reports known problems from marker files in the folder. The `workspace-move`
skill searches for the old path outside the folder, to find what nobody planned
for, and then verifies by running the project's own checks. No layer tries to
list every tool.

## Problem

`workspace move` checks five things: virtual environments, `.envrc`, worktrees,
symlinks pointing in, and files in the folder that contain the old path. The
first real moves showed that isn't enough:

- **Other languages and tools break too.** Go workspaces, Docker Compose project
  names, editable installs, mise trust, editor state and git's per-folder
  identity rules all depend on where a folder is.
- **Much of what breaks is outside the folder.** AI agents keep history and
  trust by path, as do editors, MCP configs, cron jobs and shell aliases. The
  move's own check only looks inside the folder.
- **People use more than one agent and editor,** and new ones keep appearing. A
  list of known tools is always behind.

[ADR-0012](ADR-0012-workspace-move.md) left fixing these to the model, but gave
it no way to find them beyond what it already knew.

## Decision

We will check every move in three layers, each catching what the one before
misses.

### 1. Known markers, in `workspace move`

Files in the folder say which ecosystems it uses, and each has a few known ways
to break. `workspace move` reports them as findings, like the existing five, and
`--force` accepts them. They're facts about the folder, so they're deterministic
and tested. A starting set, extended as moves show what's missing:

| Marker | Finding (`kind`) |
| --- | --- |
| a Compose file at the folder's top, with no `name:` of its own, when the folder is renamed | `compose`: the project is named after the folder, so its containers and volumes are left behind |
| `go.work` or `go.mod` with a relative path that leads out of the folder, such as `../shared` | `outside-ref`: it points somewhere else once the folder moves |
| `mise.toml`, `.mise.toml` and their `.local` variants | `mise`: mise trusts config files by path |
| an `includeIf "gitdir:"` rule in git's global config that matches a repo's old path but not its new one, or the reverse | `identity`: commits may use another name or email |

The `absolute-path` check already covers any other file in the folder that
contains the old path, including an absolute `replace` in `go.mod`. The
`identity` check reads git's own config through `git config`, which is git's,
not another tool's internals.

### 2. A search for the old path, in the skill

Almost everything that breaks does so because it stored the old path. So the
skill searches for the path itself, outside the folder, with a script it ships:

- **Where:** the usual places tools keep state, such as `~/.config`,
  `~/.local/share`, `~/Library/Application Support`, hidden folders and dotfiles
  in the home folder, shell startup files, crontab and LaunchAgents. Bounded by
  size and depth, and read-only.
- **In every form a path takes:** plain, `~/…`, `file://` with escaped
  characters, and with `/` replaced by `-` as some agents name folders.
- **What it reports:** each hit with the file it's in. The model works out which
  tool owns it and whether it matters, using that tool's current
  documentation, and asks before changing anything. A hit it can't identify is
  reported as unknown, not dropped.

After the move and its repairs, the search runs again. What's still found is a
missed repair, or a copy the person chose to keep.

### 3. Ask, and try it, in the skill

- **Before moving, ask once** which editors and AI tools the person uses with
  the folder. That covers tools whose state the search can't read.
- **After moving, offer to run the project's own quick checks,** chosen from its
  markers, such as `git status`, a build, or its tests. That catches breakage
  that leaves no path behind.

### What it says it can't see

The skill tells the person what no layer covers: state stored under a hash of
the path (such as VS Code's workspace storage), binary bookmarks (such as macOS
aliases and Finder favorites), and other machines.

## Why

**Searching for the path finds tools nobody listed.** Any tool that stores a
path as text shows up, including agents and editors released after this was
written. That's the only approach that keeps up without maintenance.

**Markers still earn their place** for breakage the search can't see: a Compose
project name is the folder's name, not its path, and git identity rules match a
pattern, not the exact path.

**Running the project is the final check** because it tests the result, not a
guess about it.

**The search lives in the skill, not the CLI.** ADR-0012 says the `workspace`
command never reads agent tools' files, and that still holds. A script shipped
with the skill keeps the search repeatable and testable, and the judging stays
with the model, where it can use current documentation.

## Alternatives

- **A complete list of tools and what each stores:** precise for the tools on
  it, but always out of date, and blind to anything new.
- **Only the search, no markers:** simpler, but misses breakage that isn't a
  stored path, such as Compose project names.
- **The search in `workspace move`:** one command does everything, but the CLI
  would read other tools' state, which ADR-0012 rules out, and turn every move
  into a slow scan of the home folder.
- **Search the whole home folder:** finds more, but is slow, and reads
  documents and media that have nothing to do with tool state.

## Tradeoffs

**Pros**
- New tools and agents are found without code changes.
- Each layer is the simplest thing that catches its kind of breakage.
- Moves are verified, not assumed to have worked.

**Cons**
- The outside search takes time, and can report harmless hits, such as old
  logs.
- Markers need adding as new kinds of breakage turn up.
- Hashed state, binary bookmarks and other machines are still missed. They're
  named, not fixed.

## Revisit When

- Moves keep breaking things none of the layers caught. Add a marker, or a
  place to search.
- The search is too slow or too noisy to use on every move.

## References

- [ADR-0012](ADR-0012-workspace-move.md): what `workspace move` does, and that
  it never reads agent tools' files.
- [ADR-0009](ADR-0009-workspace-config-skill.md): the skill asks before each
  change.
- `docs/plans/workspace-config-skill.md`, phase 2: what the first moves showed.
