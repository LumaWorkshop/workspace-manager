---
type: decision
title: Retire toolkits/ and consume tools through installers
decided: 2026-11-29
stage: provisional
reopen_trigger: you keep wanting a stable, separately updated copy of your own path-referenced files
---

# ADR-0006: Retire toolkits/ and consume tools through installers

## Summary

`toolkits/` is removed as a top-level folder. Tools are consumed through package
managers and plugin systems. The rare files with no installer live in
`external-code/` if they're someone else's, or `code/<org>/` if they're yours.

## Problem

`toolkits/` was meant to hold AI tools, harnesses, plugins and shared context,
both your own published tools and other people's, cloned so projects could
reference a stable copy by path. It was never used, not even by the person who
designed it.

The reason is that almost nothing arrives as a clone any more:

| What `toolkits/` was for | How it actually arrives |
| --- | --- |
| CLI tools | `uv tool install`, `brew`, `npm -g` |
| MCP servers | `npx` or `uvx` in `.mcp.json`, or `claude mcp add` |
| Claude Code plugins and skills | plugin marketplaces, `~/.claude/skills/` |
| Your own tools | `uv tool install -e <path>` from your working copy |

## Decision

We will remove `toolkits/` from the workspace layout, from the folders `init`
creates, and from the config sections and `pull`.

**An old config with `toolkits` repos is refused** with exit code 2, naming
`external-code.repos` as where they go, rather than having its repos silently
skipped.

**Consuming means installing.** Anything with an installer is installed, not
cloned.

**Files with no installer go by owner:**
- **Someone else's** (an MCP server only distributed as source, a context repo
  you `@import`): `external-code/<repo>` in `use` mode.
- **Yours** (shared context, hook scripts, templates): a repo in `code/<org>/`,
  referenced directly.

## Why

**Installers already do what `toolkits/` promised, and do it better.** "Separate
building from consuming" is still the right principle, but the package manager
is now the consuming side. It gives you a stable copy apart from the source,
version pinning, upgrades and clean removal. A cloned folder gives you none of
those.

**An unused folder is a cost.** `workspace-design.md` says "if a structure
requires constant gardening to stay organized, it's too complex", and calls the
top-level folders "a menu, not a mandate". A folder nobody has ever used is the
clearest case of that.

## Tradeoffs

**Pros**
- One fewer top-level folder, and a layout that matches how tools are installed.
- The remaining clone-based cases fit the yours/theirs split from ADR-0005.

**Cons**
- Your own path-referenced files (context, hooks) are now loaded from their
  working copy in `code/`, so editing them changes every project that imports
  them right away. There's no separate published copy any more.
- A config that still lists `toolkits` repos stops working until they're
  moved to `external-code`.

## Assumptions

- Nothing currently lives in `toolkits/`, so nothing needs migrating.

## Revisit When

- Edits to your own shared context or hooks keep breaking projects that import
  them. That means a stable copy is worth having again. Consider publishing them
  as a package before bringing back a folder.

## References

- [ADR-0005](ADR-0005-external-code.md): where clone-based third-party tools go
  instead.
- `docs/ai-tooling.md`, "Getting tools".
