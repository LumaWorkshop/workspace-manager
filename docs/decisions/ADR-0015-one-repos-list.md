---
type: decision
title: List every repo in one repos list, with its section taken from its path
decided: 2026-12-09
stage: draft
reopen_trigger: a section needs settings of its own beyond its repos
---

# ADR-0015: List every repo in one repos list, with its section taken from its path

## Summary

Config lists every repo in one `repos` list. Each repo's section is the first
part of its path, so there are no per-section lists.

## Problem

Repos were grouped as `code.repos`, `external-code.repos`, `notebooks.repos`
and `knowledge.repos`, but each path already starts with its section. That
stated the section twice. A repo could be filed under one section with a path in
another, and the tool had to refuse that. It's the same duplication
[ADR-0013](ADR-0013-machine-orgs.md) removed for orgs.

## Decision

We will list every repo in one top-level `repos` list:

```json
"repos": [
  { "url": "git@github.com:you/app.git", "path": "code/personal/app" },
  { "url": "https://github.com/someone/lib.git", "path": "external-code/lib", "mode": "read" },
  { "url": "git@github.com:you/notes.git", "path": "knowledge/notes" }
]
```

- **The section is the first part of the path:** `code`, `external-code`,
  `notebooks` or `knowledge`.
- **Refused (exit 2):** a path outside those sections, a code repo with no org
  (`code/<org>/<name>`), and `mode` or `upstream` on a repo outside
  `external-code/`.
- **The section still appears in `--json` output,** worked out from the path.
- **Old configs with per-section lists aren't supported.** Before 1.0.0, with
  one user, they're converted by hand.

## Why

**State each fact once.** The path says the section, so a section key could
only ever agree with it or contradict it.

**Fewer shapes to learn.** Every repo looks the same, whichever section it's in,
and moving one between sections changes only its path.

## Alternatives

- **Keep the per-section lists and check they match their paths:** the check
  the tool already did, plus a key that adds nothing.
- **Key repos by path (`"repos": {"code/personal/app": {...}}`):** makes
  duplicate paths impossible, but an object's key order is easy to lose, and it
  reads less like a list of repos.

## Tradeoffs

**Pros**
- Config can't contradict itself about sections.
- One shape for every repo.

**Cons**
- A repo's section isn't a heading any more. The path shows it.
- Breaking for existing configs.

## Revisit When

- A section needs settings of its own beyond its repos. Then it gets its own key
  again, holding those settings, not its repos.

## References

- [ADR-0013](ADR-0013-machine-orgs.md): orgs come from paths too.
