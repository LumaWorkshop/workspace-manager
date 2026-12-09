---
type: decision
title: List the folders init creates as one layout, anywhere in the workspace
decided: 2026-12-09
stage: draft
reopen_trigger: layout entries need settings of their own, such as per-machine storage
---

# ADR-0017: List the folders init creates as one layout, anywhere in the workspace

## Summary

`studio.categories` becomes a top-level `layout`: a list of folders, as paths in
the workspace, that `init` creates.

## Problem

`studio.categories` listed folders for `init` to create under `studio/`. Studio
was the only section with such a list, so the field was named for one section,
and nothing could set up a folder elsewhere, such as an empty `notebooks/`
grouping.

## Decision

We will replace `studio.categories` with a top-level `layout`:

```json
"layout": ["studio/productions", "studio/assets/music", "studio/video-editor"]
```

- **Each entry is a path in the workspace.** A path that's absolute, starts
  with `~`, or contains `..` is refused (exit 2).
- **`init` creates each folder** that's missing. It never removes one.
- **A machine that skips a top-level folder skips its layout folders,** so
  `"skip": ["studio"]` still means no studio folders.
- **Entries are plain paths.** Per-machine storage for asset collections
  ([ADR-0008](ADR-0008-asset-storage.md)) varies by machine, so it belongs with
  the machine ([ADR-0016](ADR-0016-config-local.md)), keyed by path, not here.

## Why

**`layout` names the whole shape,** which is how the README and ADRs already
describe the tree. It stays accurate whichever sections the folders are in.

**Shared entries stay plain.** The list is shared by every machine, so anything
that differs per machine can't live in it.

## Alternatives

- **`folders` or `directories`:** says exactly what it is, but plainly, and
  reads as a list of everything rather than the shape to set up.
- **`locations`:** suggests each entry carries more than a path, such as its
  storage. That only fits if storage lives here, and it can't.
- **`skeleton`, `scaffold`:** the right idea, but obscure, or suggests one-time
  generation.
- **Keep `studio.categories`:** no change, but a field named for one section.

## Tradeoffs

**Pros**
- One field for every folder `init` sets up, in any section.

**Cons**
- Breaking for configs with `studio.categories`.

## Revisit When

- Layout entries need settings of their own.

## References

- [ADR-0007](ADR-0007-studio-assets.md): the studio folders this lists.
