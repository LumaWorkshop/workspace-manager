---
type: decision
title: config.json and config.local.json carry a schema_version, so the tool never misreads an older or newer shape
decided: 2026-12-10
stage: draft
reopen_trigger: shape changes become frequent enough to want the tool to convert old files itself, or another file needs a version
---

# ADR-0023: config.json and config.local.json carry a schema_version, so the tool never misreads an older or newer shape

## Summary

`config.json` and `config.local.json` each start with `"schema_version": 1`.
The tool refuses a file whose version it doesn't know, rather than guessing,
and says what to do. The version goes up only when a change would make an older
or newer tool misread the file.

## Problem

The shape of `config.json` has changed several times before 1.0.0: one `repos`
list replaced per-section lists, `layout` replaced `studio.categories`, and
`code.orgs` and `code_orgs` went away. Nothing in the file says which shape it
is in.

That makes some mistakes silent. A config still in the old shape,
`"code": {"repos": [...]}`, is read as having **no repos**: no error, just an
empty workspace. A config written by a newer version, opened by an older one on
another machine, can be misread the same way. Each machine in a shared config
repo can run a different version of the tool, so this isn't hypothetical.

## Decision

### The field

```json
{
  "schema_version": 1,
  "workspace_root": "~/Workspace",
  "repos": [ ... ]
}
```

```json
{ "schema_version": 1, "machine": "macbook-personal" }
```

- **An integer,** starting at `1` for the current shapes of both files. It's a
  version of the file's shape, not of the tool, so it isn't semver.
- **Each file has its own,** because they change separately.
- **Not added to `migrations.jsonl` or the move log.** Each migration line
  already has a `kind`, and an unknown kind stops a replay
  ([ADR-0019](ADR-0019-move-migrations.md)). The move log is this machine's
  history, which the tool never reads back.

### What the tool does with it

| The file has | The tool |
| --- | --- |
| the version it knows | reads it |
| a **newer** version | refuses (exit 2): this file was written by a newer workspace-manager; upgrade with `uv tool upgrade workspace-manager` |
| an **older** version | refuses (exit 2), naming the version and pointing to the changelog section on moving over. Converting old files itself is left for later |
| **no version**, in the current shape | reads it as version 1. `doctor` warns that it has none, and the tool adds it the next time it writes the file, such as on `config add` or a move |
| **no version**, in an older shape | refuses (exit 2), naming what it found, such as `code.repos` or `studio.categories`, and pointing to the changelog section on moving over |

Refusing, not guessing, is the point: a file the tool can't be sure of is
never read as something else.

### When the version goes up

- **It goes up** when a change would make a tool of the other version misread
  the file: a field renamed, removed, moved, or given a new meaning.
- **It stays** when a field is only added, and an older tool ignoring it does no
  harm, such as a new optional setting.
- **Each bump is listed in the changelog,** under the release that makes it,
  with how to move over.

### Writing

`workspace config init`, the example config, and every command that rewrites
`config.json` or `config.local.json` write the current `schema_version` first.

## Why

**A silent misread is the worst outcome for a config.** An empty workspace or a
skipped repo looks like a choice, not a bug. A refusal names the problem.

**Two machines on different versions** share one config repo, so the file
outlives any one tool on any one machine. The version tells each tool whether
it can trust what it reads.

**Adding the field when writing** means existing configs get it without anyone
editing JSON by hand.

**Only shape-breaking changes bump it,** so the number stays small and each bump
means something.

## Alternatives

- **Detect the shape from its keys, with no version:** works for the shapes
  known today, but can't recognise a shape from a newer tool, and grows a list
  of special cases.
- **Use the tool's version (`"written_by": "0.5.0"`):** easy to fill in, but
  most releases don't change the file, so it would say "different" when nothing
  is.
- **Convert old files automatically:** the friendliest, but it writes to a
  shared config repo on its own, and needs code for every old shape. Left for
  later, as `workspace config upgrade`.
- **Warn instead of refusing:** keeps working, but a warning scrolls by while
  the misread happens anyway.
- **Name it `version`:** shorter, but could be read as the tool's version.

## Tradeoffs

**Pros**
- Old and new shapes are never misread, on any machine.
- Each refusal says exactly what to do.

**Cons**
- One more field at the top of each file.
- A machine on an older tool stops working with a newer config until it's
  upgraded. That's intended, but it can surprise.
- Converting an old file stays a manual step, guided by the changelog.

## Revisit When

- Shape changes are common enough that converting by hand hurts. Then add
  `workspace config upgrade`.
- Another file needs a version, such as a future per-machine storage file
  ([ADR-0008](ADR-0008-asset-storage.md)).

## References

- [ADR-0015](ADR-0015-one-repos-list.md), [ADR-0016](ADR-0016-config-local.md),
  [ADR-0017](ADR-0017-layout.md): the shape changes this protects against.
- [ADR-0019](ADR-0019-move-migrations.md): migrations carry a `kind` instead.
- [ADR-0022](ADR-0022-doctor.md): `doctor` warns about a missing version.
