---
type: decision
title: Share studio material from studio/assets/<kind>/<collection>/ at paths that never change
decided: 2026-11-29
stage: draft
reopen_trigger: a kind of material doesn't fit the fixed list, or productions start needing to edit shared assets
---

# ADR-0007: Share studio material from studio/assets/<kind>/<collection>/ at paths that never change

## Summary

Every production references shared material (music, sound effects, LUTs,
templates, graphics) at
`studio/assets/<kind>/<collection>/`. Collection names never change once
referenced, and `productions/` is renamed `video-productions/`.

## Problem

`studio/` mixed two kinds of folders at one level. `productions/` and `design/`
hold work you make. `music/` and `sound-effects/` hold libraries you reuse. That
left no rule for where reusable material goes, so LUTs, templates and graphics
had no home. Material that productions share therefore ends up copied
into each production, or referenced from wherever it happened to land.

The second problem is the one that costs real time. Video editors such as
DaVinci Resolve and Premiere store **absolute paths** to every piece of media. If
an asset moves, gets renamed, or is reorganized, every production that used it
opens with offline media and has to be relinked by hand.

## Decision

We will lay out `studio/` like this:

```
studio/
├── video-productions/        # video projects you make (was productions/)
├── design/                   # standalone design work (unchanged)
├── assets/                   # shared material any production can reference
│   ├── music/<collection>/
│   ├── sound-effects/<collection>/
│   ├── luts/<collection>/
│   ├── templates/<collection>/
│   └── graphics/<collection>/
└── video-editor/             # editor cache and proxies (unchanged)
```

**A kind** is one of the fixed list above. Adding a kind is a change to this
record, not something done ad hoc.

**A collection** is one pack, purchase or library as you got it, named once, for
example `epidemic-cinematic-2026` or `foley-footsteps-pack`.

These rules are what keep the paths predictable:

1. **Collection names are permanent.** Once a production references a
   collection, it isn't renamed, moved, or reorganized inside. A new version of a
   pack becomes a new collection (`foley-footsteps-pack-v2`).
2. **Assets are read-only.** Nothing in `assets/` is edited in place. Anything
   derived from an asset, such as a trimmed music cue or a layered sound
   effect, lives in the production that made it.
3. **Productions reference only `studio/assets/...`.** Never the storage behind
   it. Where the files physically live is [ADR-0008](ADR-0008-asset-storage.md)'s
   concern.
4. **Each collection keeps its license.** The pack's license or terms file
   stays inside the collection folder, so it moves with the files.

**Software isn't an asset.** Fonts, plugins and effects packs are installed into
the system or the editor, not referenced by path, so they aren't kinds.

## Why

**One location per piece of material** means every production finds it at the
same path, and none keeps its own copy.

**Permanent names are what make the path a promise.** A folder in a
predictable place breaks links just as badly as a random one the first time
someone tidies it, so rules 1 and 2 are what make the layout work.

**Splitting "work you make" from "material you reuse" at the top of `studio/`**
gives every new file an obvious home: you made it for this production, you
reuse it across productions, or it's regenerable cache.

**`video-productions/` names the medium.** It leaves room for
`music-productions/` or `podcast-productions/` later without a second rename.

## Alternatives

- **Keep `music/` and `sound-effects/` as top-level categories, and add more
  beside them** (`luts/`, `templates/`): no new level, but it keeps mixing work
  and libraries in one listing, and it gives no single place to set rules like
  "read-only" and "names never change".
- **Assets inside each production:** simplest for one production, but it
  duplicates storage and makes sharing impossible, which is the problem this
  record exists to solve.
- **Flat `assets/<collection>/` with no kind level:** one level shallower, but
  browsing from an editor's media browser gets harder, and "where does a LUT
  go?" stops having one answer.
- **Folder names considered:**
  - `library/` collides with Final Cut Pro, where a Library is the *project*
    container.
  - `collections/` works better as the name for each pack.
  - `media/` is too broad, since a production's own footage is media too.
  - `shared/` says how it's used, not what it is.

## Tradeoffs

**Pros**
- Shared material is stored once and found at the same path from every
  production.
- Links survive as long as the rules hold.
- `studio/` reads as three roles: work, reusable material, and cache.

**Cons**
- Asset paths are four levels deep (`studio/assets/<kind>/<collection>`), past
  the layout's usual two or three. It earns the exception because a stable,
  browsable path is the whole point.
- The rules are conventions. Nothing stops someone renaming a collection, and
  doing so breaks every production that uses it. `validate` can catch a
  configured collection that's missing, but not one that a production
  references and config doesn't list.
- Renaming `productions/` is a breaking change for existing productions. Editors
  will need to relink media that points inside the old path.

## Assumptions

- `design/` stays as it is rather than becoming `design-productions/`, because
  no other kind of production is planned yet.
- Editors store the path they were given. [ADR-0008](ADR-0008-asset-storage.md)
  depends on this and says how to check it.

## Revisit When

- Material turns up that doesn't fit a kind (voice-over, 3D models, photos).
  Extend the list here rather than improvising a folder.
- **Stock footage is left out on purpose.** Whether it's shared (stock b-roll
  reused across productions) or belongs to one production is a grey area, so
  it isn't a kind yet. Add `footage/` once stock clips are clearly reused
  across productions. Until then, footage lives in the production that uses
  it.
- A second kind of production appears. Decide then whether `design/` becomes
  `design-productions/`.
- Productions regularly need to modify shared assets. That would mean rule 2 is
  wrong and assets need versioned, per-production overrides.

## Follow-up

- Update `studio.categories` in the example config, the README layout and
  studio conventions, and `docs/sync-workflow.md`.
- `validate`: report configured collections that are missing.

## References

- [ADR-0008](ADR-0008-asset-storage.md): where each collection's files live.
