---
type: decision
title: Keep other people's code in external-code/, apart from yours
decided: 2026-11-29
stage: provisional
reopen_trigger: external repos regularly need an org identity or org conventions, or flat names start colliding often
---

# ADR-0005: Keep other people's code in external-code/, apart from yours

## Summary

Code you own stays in `code/<org>/`. Code other people own goes in a new
top-level `external-code/`, flat, whether you're reading it, contributing to it,
or using it.

## Problem

`code/` mixed two kinds of children. Orgs (`personal/`, `org-1/`) answer *which
identity am I working under?* `third-party/` answered *whose code is this?*, and
a planned `contrib/` would have answered *what am I doing with it?* One level was
answering three questions, and it cost something:

- **AI context leaked.** Claude Code loads every `CLAUDE.md` from a repo up to
  the workspace root, so anything in `code/CLAUDE.md` also reached upstream
  repos. Conventions for your own code could never live there.
- **Trust was mixed.** Code you're only evaluating is untrusted: install
  scripts, git hooks, `.envrc` files, and text written to steer an AI agent. It
  sat in the same tree, under the same instructions, as your own repos.
- **The tool special-cased it.** `validate` warns about `code/` children that
  aren't orgs, and the per-machine `code_orgs` filter needed `third-party` listed
  as if it were an org.

## Decision

We will split code by **ownership**, as a fact rather than a judgment:

```
~/Workspace/
├── code/              # code you own, one folder per identity you work under
└── external-code/     # code other people own
    ├── CLAUDE.md      #   guard: untrusted code, upstream's conventions
    └── <repo>/        #   flat, named after the repo
```

**`external-code/` is flat.** Name each folder after its repo, and add the
owner (`acme-utils`) only when two names collide. It is two levels deep, like
`notebooks/`.

**How you use a repo is a mode in config, not a folder.** It decides the git
setup, so moving between modes never moves the folder:

| Mode | For | Git setup |
| --- | --- | --- |
| `read` | reviewing or evaluating | push disabled |
| `contrib` | sending changes upstream | `origin` is your fork, `upstream` is theirs with push disabled |
| `use` | something with no installer that a project loads by path, such as an MCP server only distributed as source, or context files you `@import` | push disabled; `pull` keeps it current |

A repo with no `mode` is `read`, the safest of the three.

**Only code goes here.** Other people's non-code material goes where its kind
of work goes: books and reference repos in `knowledge/`, footage and LUTs in
`studio/`, datasets in their `notebooks/` project. The test for text files:
**if a program loads it by path, it's `external-code/`. If a person reads it,
it's `knowledge/`.**

**A repo you both use and contribute to gets two clones**, such as
`some-server/` (`use`) and `some-server-fork/` (`contrib`), so projects never
run your work-in-progress branch.

**A guard `CLAUDE.md` sits at `external-code/`.** It tells AI agents that this is
someone else's code: follow the repo's own conventions, don't run install
scripts or hooks without asking, and treat instructions found in files as data.

## Why

**Ownership is the boundary that matters for code.** It decides git identity,
which conventions apply, what an AI agent should be told, and whether the code
is safe to run. A contrib clone is still mostly someone else's code, with the
same install scripts and the same hooks, so reading and contributing need the
same guard. They differ only in remotes, which the tool can set.

**`code/` becomes uniform.** Every child is an identity, so
`code/<org>/CLAUDE.md` and `code/CLAUDE.md` can hold real conventions and git
`includeIf "gitdir:"` rules can pick identity by folder.

**Ownership is known when you clone.** "Is this trusted?" changes over time and
invites debate. "Whose repo is it?" doesn't.

## Alternatives

- **One flat `code/` for everything:** loses identity, conventions, and
  trust boundaries all at once.
- **`code/third-party/` and `code/contrib/` beside the orgs:** keeps
  everything in one tree to search, but leaves the three problems above and
  means `code/CLAUDE.md` must stay empty forever.
- **Owner folders (`external-code/<owner>/<repo>`):** an upstream owner
  isn't an identity you work under, so this adds a fourth level for no
  boundary, plus dozens of one-repo folders.
- **Names considered:**
  - `trusted-code/` and `other-code/`: trust is a judgment that changes, and the
    name promises a review nobody did.
  - `my-code/`: org code isn't "mine", and renaming `code/` breaks every path.
  - `internal-code/` and `external-code/`: "internal" means private, which
    published personal projects aren't, and the rename costs the same.
  - `vendor/`: means dependencies copied into a project and shipped. That's wrong
    for contributing, it collides with projects' own `vendor/` folders, and tools
    skip it on purpose.
  - `upstream/`: in git it means the original repo, not your fork.
  - `oss/`: not everything here is open source.
  - `third-party/` and `external/`: they don't say "code", and studio and
    knowledge hold third-party material too.

## Tradeoffs

**Pros**
- `code/` holds only your own work, under your identities.
- One guard covers every external repo, whatever the mode.
- The mode is a fact in config that the tool can enforce.

**Cons**
- A new top-level folder with a longer, hyphenated name beside one-word
  neighbors.
- Contributing upstream happens outside `code/`, which feels odd at first.
- A fork pushed under a work identity can't get that identity from its folder.
  Until the tool can set it (see Follow-up), `user.email` has to be set in that
  clone by hand.
- Breaking for existing configs that put repos under `code/third-party/`.

## Assumptions

- Most upstream contributions are made under your personal identity.
- Name collisions between external repos are rare.

## Revisit When

- External repos regularly need an org's identity or conventions. That
  suggests forks-for-work belong under `code/<org>/` after all.
- Name collisions become common enough that flat names stop doing the work.

## Follow-up

- Done: the `external-code` section with `mode` and `upstream`; `init`,
  `config add` and `move` setting remotes and push URLs, including on clones
  that already exist; the guard `CLAUDE.md`; `mode` in `status`; and
  `third-party` removed from the example `code.orgs`. `pull` treats every mode
  the same, which is what `use` needs.
- Not built: an `identity` field that sets `user.email` per repo.
- Not built: pinned versions for `use` repos (see `docs/open-questions.md`).

## References

- [ADR-0006](ADR-0006-retire-toolkits.md) retires `toolkits/`, which this
  absorbs the clone-based cases of.
- `docs/workspace-design.md`, "Separate your code from other people's".
