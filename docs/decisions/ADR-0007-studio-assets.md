---
type: decision
title: Organize studio/ by role, with shared assets at paths that never change
decided: 2026-11-29
stage: provisional
reopen_trigger: a kind of material doesn't fit the fixed list, or productions start needing to edit shared assets
---

# ADR-0007: Organize studio/ by role, with shared assets at paths that never change

## Summary

`studio/` holds three things: `productions/` for everything you make, in any
medium; `assets/<kind>/<collection>/` for shared material at paths that never
change; and `video-editor/` for cache. `design/` moves into `productions/`.

## Problem

`studio/` was grouped by medium and mixed two kinds of folders at one level.
`productions/` and `design/` hold work you make. `music/` and `sound-effects/`
hold libraries you reuse. That caused three problems.

**Reusable material had no rule.** LUTs, templates and graphics had no home, so
material productions share ends up copied into each production, or referenced
from wherever it happened to land.

**Work that spans media had to be split.** A film has a score and a poster, and a
podcast has cover art. With medium folders, the poster either lives in
`design/`, away from its film, or in the film's folder, and then `design/`
doesn't hold all design work. The README's conventions already had to make an
exception ("production-related design assets stay with their production").

**Moved assets break productions.** This is the one that costs real time. Video
editors such as DaVinci Resolve and Premiere store **absolute paths** to every
piece of media. If an asset moves, gets renamed, or is reorganized, every
production that used it opens with offline media and has to be relinked by
hand.

## Decision

We will lay out `studio/` by role:

```
studio/
├── productions/              # everything you make, any medium
│   ├── my-film-2026/         #   a film, with its score and poster inside
│   └── brand-refresh/        #   design work
├── assets/                   # shared material any production can reference
│   ├── music/<collection>/
│   ├── sound-effects/<collection>/
│   ├── luts/<collection>/
│   ├── templates/<collection>/
│   └── graphics/<collection>/
└── video-editor/             # editor cache and proxies (unchanged)
```

### Productions

**One folder per piece of work, whatever its medium.** Everything made for that
piece of work lives inside it: edits, score, artwork, exports. Medium is a
property of a production, not a folder above it, the same way technology is a
property of a code project.

**`productions/` keeps its name**, so existing video productions don't move and
none of their media needs relinking. `design/` moves into it. Name productions so
the medium is clear when it isn't obvious (`my-film-2026`, `brand-refresh`). A
prefix like `film-` or `album-` is enough, and needs no folder.

### Assets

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

**Material made for one production isn't an asset.** It stays in that
production. An asset is something reused, or meant to be reused, across
productions.

## Why

**Three roles give every file an obvious home:** you made it for this piece of
work, you reuse it across pieces of work, or it's regenerable cache.

**A production's files belong together.** Grouping by piece of work keeps a
film's score and poster with the film, where someone opening the production
expects to find them, and no rule is needed for cross-media work.

**Medium still organizes what it should.** `workspace-design.md` groups
`studio/` by medium because each medium has its own tools. That holds most
strongly for assets (a LUT is only for video, a sound effect only for audio),
and assets keep their kinds. A production's medium is one fact about it, and
doesn't need a folder above it.

**This revises a claim in `workspace-design.md`**, which says "a single
production typically lives in one medium with assets pulled in from others."
That's often true of the main work, but the pieces it pulls in from other media,
like a film's poster or a podcast's cover art, are made *for* that production.
They belong with it, not in a medium folder elsewhere.

**One location per piece of material** means every production finds it at the
same path, and none keeps its own copy.

**Permanent names are what make the path a promise.** A folder in a
predictable place breaks links just as badly as a random one the first time
someone tidies it, so rules 1 and 2 are what make the layout work.

**Keeping `productions/` avoids the costliest change on offer.** Renaming the
folder would mean relinking media in every existing production.

## Alternatives

- **Keep grouping by medium (`productions/`, `design/`, `music/` side by
  side):** browsing by medium is easy, but cross-media work has to be split
  or excepted, and reusable material still has no home.
- **Medium folders for productions, renamed `video-productions/`
  (plus `design/`, and later `music-productions/`):** names the medium and leaves
  room to grow, but costs a relink of every existing video production and keeps
  the cross-media split.
- **`projects/` instead of `productions/`:** fits any medium, but in video
  editors a "project" is the `.drp` or `.prproj` file inside the folder, so
  `projects/my-film/my-film.drp` reads as a project inside a project. It also
  costs the same relink as any rename.
- **Keep `music/` and `sound-effects/` as top-level categories, and add more
  beside them** (`luts/`, `templates/`): no new level, but it keeps mixing work
  and libraries in one listing, and it gives no single place to set rules like
  "read-only" and "names never change".
- **Assets inside each production:** simplest for one production, but it
  duplicates storage and makes sharing impossible.
- **Flat `assets/<collection>/` with no kind level:** one level shallower, but
  browsing from an editor's media browser gets harder, and "where does a LUT
  go?" stops having one answer.
- **Names considered for `assets/`:**
  - `library/` collides with Final Cut Pro, where a Library is the *project*
    container.
  - `collections/` works better as the name for each pack.
  - `media/` is too broad, since a production's own footage is media too.
  - `shared/` says how it's used, not what it is.

## Tradeoffs

**Pros**
- Each piece of work is in one folder, whatever media it spans.
- Shared material is stored once and found at the same path from every
  production.
- Existing video productions don't move.
- `studio/` reads as three roles: work, reusable material, and cache.

**Cons**
- `ls studio/productions/` mixes films, albums and design work. Names have to
  make the medium clear.
- "Production" is a slightly odd word for a single logo.
- Asset paths are four levels deep (`studio/assets/<kind>/<collection>`), past
  the layout's usual two or three. It earns the exception because a stable,
  browsable path is the whole point.
- The rules are conventions. Nothing stops someone renaming a collection, and
  doing so breaks every production that uses it. `validate` can catch a
  configured collection that's missing, but not one that a production
  references and config doesn't list.
- Moving `design/` into `productions/` breaks any links inside design work that
  point at absolute paths under `design/`.
- `workspace-design.md`'s "Exception: studio/" principle has to be rewritten:
  assets are grouped by kind, productions by piece of work.

## Assumptions

- Editors store the path they were given. [ADR-0008](ADR-0008-asset-storage.md)
  depends on this and says how to check it.
- Design tools reference files by absolute path less than video editors do, so
  moving `design/` into `productions/` costs little.

## Revisit When

- Material turns up that doesn't fit a kind (voice-over, 3D models, photos).
  Extend the list here rather than improvising a folder.
- **Stock footage is left out on purpose.** Whether it's shared (stock b-roll
  reused across productions) or belongs to one production is a grey area, so
  it isn't a kind yet. Add `footage/` once stock clips are clearly reused
  across productions. Until then, footage lives in the production that uses
  it.
- `productions/` grows large enough that mixed media makes it hard to find
  things. That suggests medium folders inside it, or name prefixes made a rule.
- Productions regularly need to modify shared assets. That would mean rule 2 is
  wrong and assets need versioned, per-production overrides.

## Follow-up

- Rewrite the "Exception: studio/" principle in `docs/workspace-design.md`.
- Update the studio folders (now `layout`, [ADR-0017](ADR-0017-layout.md)) in the example config, the README layout and
  studio conventions (dropping the "production-related design assets" exception),
  and `docs/sync-workflow.md`.
- `validate`: report configured collections that are missing.

## References

- [ADR-0008](ADR-0008-asset-storage.md): where each collection's files live.
