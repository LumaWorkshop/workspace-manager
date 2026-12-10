# Workspace Design

Why the workspace is structured the way it is, and the principles that guide decisions.

## Why not flat?

### AI context boundaries

This is the most important reason today. Claude Code walks up the directory tree and loads every `CLAUDE.md` it finds. If all projects sit in a flat directory, you can't layer shared context without polluting unrelated projects.

Grouping lets you place org-level or domain-level instructions at the grouping directory and project-specific ones at the leaf. A `CLAUDE.md` at `code/org-1/` automatically applies to every project inside it.

Note: this only works for `CLAUDE.md` files. `.claude/settings.json` and `.mcp.json` do NOT cascade — they're only read at the project root. See `docs/ai-tooling.md` for the full picture.

### Security and credential scoping

MCP servers, API keys, and tool permissions should be scoped to the work that needs them. You don't want your personal project's Claude config having access to your employer's Slack MCP server, or vice versa.

Directory hierarchy provides natural isolation. Projects under different orgs have separate `.mcp.json` files and can't accidentally inherit each other's MCP servers. User-scope servers (in `~/.claude.json`) are available everywhere — use them only for truly universal tools.

### Cognitive load when navigating

Tab-completing through 80 flat directories is worse than 8 groups of 10. Two levels to a project root is the sweet spot — deep enough to scope, shallow enough to navigate without friction.

### Selective sync and backup

Different machines get different subtrees. A work laptop only needs `code/org-1/`. A personal machine needs `code/personal/` and `code/org-2/`. The top-level structure stays identical everywhere; only the contents vary by machine.

## Principles

### Group by context-switch boundary

When you switch orgs or clients, you switch mental models, credentials, git configs, and AI configs. That's the natural directory boundary. Everything that changes together should live together. If switching between two projects requires changing your mental model, credentials, or tooling, they belong in different groups.

### Two levels max before you hit a project root

Deeper nesting creates friction. `code/<org>/<project>` is the sweet spot — deep enough to scope AI context and credentials, shallow enough to navigate quickly.

The only exception is `code/` itself, which earns the extra level because the org layer drives context-switching efficiency and scopes tab-completion. `external-code/` is flat — each entry is a repo at `external-code/<repo>/`.

### Group by nature of work, not technology

Don't organize by language or framework (`~/go/`, `~/python/`, `~/rust/`). You work on projects, not languages. Technology choices are a property of a project, not a grouping axis.

**studio/ follows the same rule.** Creative work is organized by the role each folder plays, not by medium ([ADR-0007](decisions/ADR-0007-studio-assets.md)): `productions/` holds every finished piece, whatever its medium; `assets/<kind>/<collection>/` holds shared material such as music, sound effects and LUTs, at paths that never change so productions can link to them; and `video-editor/` holds the editor's own cache and backups. An earlier version grouped studio by medium, but a production pulls from several mediums at once, which made it the exception the rule couldn't hold.

### Group by nature of work, not who it's for

The "who" (org) is a property of code projects and lives one level down inside `code/`. Everything else is grouped by what kind of work it is: research, creative production, knowledge management.

**The one exception is ownership of code**, which splits `code/` from `external-code/` at the top level — see *Separate your code from other people's*. It earns the exception because, for code, whose it is changes the git identity, the conventions, what an AI agent is told, and whether it's safe to run. Other people's non-code material still goes by kind of work.

### What qualifies as an "org"

An org is an identity you work under that determines credentials, conventions, and AI tool access. Examples: `org-1/` (employer), `org-2/` (owned company), `personal/` (your own projects).

One special-purpose directory sits alongside orgs but isn't an org itself:
- **`experiments/`** — experiments and prototypes. No shared conventions because nothing here is meant to last.

It earns its place as a peer because it represents a distinct working mode, not because it shares the org properties of conventions + credentials + AI access.

Code other people own is not an org and doesn't live in `code/` at all — see the next principle.

### Separate your code from other people's

*Decided in [ADR-0005](decisions/ADR-0005-external-code.md) (provisional).*

`code/` holds code you own, one folder per identity you work under. Code other people own goes in `external-code/`, flat, named after the repo:

```
~/Workspace/
├── code/              # code you own, by identity
└── external-code/     # code other people own
    ├── CLAUDE.md      #   guard: untrusted code, upstream's conventions
    └── <repo>/
```

**Ownership is the boundary that matters for code.** It decides git identity, which conventions apply, what an AI agent should be told, and whether the code is safe to run. Someone else's repo brings its own install scripts, git hooks, and possibly text written to steer an AI agent — and under `code/`, it would inherit every `CLAUDE.md` you wrote for your own work.

**How you use an external repo is a mode in config, not a folder:**

| Mode | For | Git setup |
|---|---|---|
| `read` | reviewing or evaluating | push disabled |
| `contrib` | sending changes upstream | `origin` is your fork, `upstream` is theirs |
| `use` | something with no installer that a project loads by path | push disabled; `pull` keeps it current |

Changing modes changes remotes, not location. A repo you both use and contribute to gets two clones (`some-server/` and `some-server-fork/`) so projects never run your work-in-progress branch.

**Only code goes in `external-code/`.** Other people's non-code material goes where its kind of work goes: books and reference repos in `knowledge/`, footage and LUTs in `studio/`, datasets in their `notebooks/` project. For text files: if a program loads it by path, it's `external-code/`; if a person reads it, it's `knowledge/`.

### Separate building from consuming

*Decided in [ADR-0006](decisions/ADR-0006-retire-toolkits.md) (provisional).*

You build in `code/`. You consume by installing — `uv tool install`, `brew`, `npx`/`uvx` for MCP servers, plugin marketplaces for AI tools. The package manager keeps the consumed copy stable, versioned, and separate from the source, which is what a cloned tools directory used to promise and did less well.

Only files with no installer are cloned: someone else's go in `external-code/` in `use` mode, and yours are referenced straight from their repo in `code/<org>/`.

### Groupings are portable

Every top-level directory is activity-based. Not all directories need to be present on every machine — only create what the machine is used for:

- **code/** — present on every dev machine
- **external-code/** — present wherever you read, evaluate, or contribute to other people's code
- **notebooks/** — present wherever you do research and analysis
- **studio/** — present on creative workstations
- **knowledge/** — present wherever you manage personal knowledge, reference material, or documents
- **dotfiles** — present wherever you manage config

The top-level structure is a menu, not a mandate. A work laptop might only have `code/`, `external-code/`, and `dotfiles`. A creative workstation adds `studio/`. The structure is consistent where it exists — the same directories always mean the same thing.

Only the contents inside `code/` vary by machine (your work laptop might only have `org-1/`, your personal machine has `personal/` + `org-2/`).

### Keep active and archive separate

If you accumulate many projects under an org, consider an `_archive/` directory within it. This keeps tab-completion snappy and makes the active working set obvious at a glance.

Archival candidates: projects with no commits in 6+ months. The process is simply `mv project _archive/project`. To reactivate, move it back. The `_archive/` directory should be excluded from AI context loading where possible to avoid noise.

### Don't over-engineer it

The best workspace layout is one you actually maintain. If a structure requires constant gardening to stay organized, it's too complex. The layout should be obvious enough that new projects find their home without deliberation.
