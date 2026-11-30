---
type: decision
title: Each asset collection's storage is configured per machine behind its fixed path
decided: 2026-11-29
stage: provisional
reopen_trigger: an editor turns out to store a symlink's target instead of the path it was given
---

# ADR-0008: Each asset collection's storage is configured per machine behind its fixed path

## Summary

A collection's path (`studio/assets/<kind>/<collection>/`) is the same
everywhere. What sits at that path is a local folder, a symlink to a NAS or
external drive, or a `placeholder` pointer to cloud storage, chosen per
collection and per machine in config.

## Problem

[ADR-0007](ADR-0007-studio-assets.md) gives every collection a permanent path,
but collections are large. One may fit on a laptop, another lives on a NAS, and
another in cloud storage. Mount points also differ between machines
(`/Volumes/media` on macOS, `/mnt/media` on Linux). If productions referenced
storage locations directly, every machine difference would break links, which is
the failure ADR-0007 exists to prevent.

## Decision

We will keep the path fixed and make storage a per-collection setting, resolved
per machine:

| Collection stored | What is at `studio/assets/<kind>/<collection>` |
| --- | --- |
| on this disk | a normal folder |
| on a NAS (NFS, SMB) or external drive | a symlink into the mounted storage |
| in cloud storage (S3 and similar) | a `placeholder` pointer that fetches and caches files |

**Storage is named once and mapped per machine** in the existing `machines`
section. Each collection says which named storage it uses, and a collection
with no `storage` is a local folder:

```json
{
  "studio": {
    "assets": [
      { "path": "music/epidemic-cinematic-2026", "storage": "nas" },
      { "path": "sound-effects/foley-footsteps-pack" }
    ]
  },
  "machines": {
    "macbook-personal": { "storage": { "nas": "/Volumes/media/assets" } },
    "linux-workstation": { "storage": { "nas": "/mnt/media/assets" } }
  }
}
```

**`workspace` handles the symlink cases.** `init` links
`studio/assets/<path>` to `<storage root>/<path>` on this machine, the same way
it already creates the `dotfiles` symlink. `validate` reports links that are
missing, point somewhere else, or are broken (for example, the NAS isn't
mounted).

**`placeholder` handles cloud storage.** Cloud needs a fetch-and-cache step that
a symlink can't do. That stays in the separate `placeholder` tool from
`docs/open-questions.md`, which keeps that tool to one job: pointers to storage
that isn't a mounted filesystem.

## Why

**Only the path is part of the contract.** Productions store
`studio/assets/...`, and the symlink takes on each machine's difference. Moving
a collection from local disk to the NAS is a config change plus a file move, and
no production notices.

**A logical storage name keeps machine details in one place.** Changing where
the NAS is mounted on a machine is one line in that machine's config, not one
symlink per collection.

**Symlinks are already part of how this tool works.** `init` and `validate`
already create and check the `dotfiles` link, so mounted storage needs no new
mechanism and no new dependency.

## Alternatives

- **Productions reference storage paths directly**
  (`/Volumes/media/...`): breaks on any machine with a different mount
  point, or when a collection moves.
- **Copy every collection locally:** always works offline, but duplicates
  hundreds of gigabytes per machine, which is the cost `placeholder` was
  proposed to remove.
- **`placeholder` for every storage type, symlinks included:** one tool for
  all storage, but it gives a separate tool a job `workspace` already does for
  `dotfiles`, and it makes the common NAS case depend on a tool that doesn't
  exist yet.
- **The editor's own path mapping only** (such as DaVinci Resolve's path
  mapping): needs no tooling, but has to be set up per editor and per machine,
  and every editor does it differently.

## Tradeoffs

**Pros**
- Collections can move between local disk, NAS and cloud without breaking a
  production.
- Each machine stores only the collections it needs locally.
- The common case (local or NAS) needs nothing beyond `workspace`.

**Cons**
- **Everything depends on how each editor treats symlinks.** If an editor
  resolves the link and saves the target path, links break on machines with
  different mount points. Untested so far (see Assumptions).
- When storage is offline, the collection's media shows as offline in the
  editor. It should come back on its own once the storage is mounted again,
  because the path never changed, but that's untested too.
- Cloud-stored collections wait on `placeholder`, which is only a proposal.

## Assumptions

- **Editors store the path they were given, not the symlink's target.** This
  holds the decision together and **has not been tested**. To check an editor:
  import a sound effect through a `studio/assets/...` symlink, save, reopen, and
  look at the stored path in the file's properties or the relink dialog. Then
  unmount the storage, remount it, and confirm the sound effect comes back
  without relinking.
- The workspace root expands to the same absolute path on every machine, which
  means the same username. Editors store absolute paths, so
  `/Users/alice/Workspace` and `/Users/al/Workspace` are different paths to them.

## Revisit When

- An editor stores the symlink's target. Then for that editor, use its own path
  mapping, and say so in this record's Follow-up rather than changing the
  storage design.
- Machines can't share a username. The workspace root then needs a fixed
  location outside home (such as `/Workspace`), which is a separate decision.
- `placeholder` is built, or dropped. That decides how cloud-stored collections
  work.

## Follow-up

- Run the editor test above for each editor in use, and record the results here.
- Config: `studio.assets` entries with optional `storage`, and
  `machines.<name>.storage` roots.
- `init`: create the symlinks. `validate`: report missing, wrong, or broken
  ones.
- Update `docs/open-questions.md` (the `placeholder` scope and its open
  sub-question about mount paths) and `docs/sync-workflow.md`.

## References

- [ADR-0007](ADR-0007-studio-assets.md): the fixed path this record stores
  behind.
- `docs/open-questions.md`, the `placeholder` section.
