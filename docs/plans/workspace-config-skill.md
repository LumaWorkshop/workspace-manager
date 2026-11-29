# Plan: the workspace-config skill

How to build what [ADR-0009](../decisions/ADR-0009-workspace-config-skill.md)
decides. The ADR says *why*; this says *what, in what order*. Update it as work
lands, and delete it once everything here is done.

Each phase is its own branch and pull request, and ends with the tests passing.
Per CLAUDE.md, commit and push before running them.

## Phase 1: CLI commands the skill needs — done

Built on the `config-commands` branch. The open choices below were settled as
recommended: `config add` refuses with candidate commands rather than guessing,
writes 2-space JSON in key order (through a symlinked `config.json`), and the
`--json` shapes are [ADR-0010](../decisions/ADR-0010-json-output.md). It also
adds a new org to `code.orgs`, which the plan didn't call for, so `validate`
doesn't warn about it.

Each is useful without the skill, and follows the command-line-interface bundle:
hand-written help pages, the exit-code table, and messages on stderr.

| Command | Does | Exit codes |
| --- | --- | --- |
| `workspace scan` | Lists git repos under the workspace that aren't in config, with their remote URLs | 0 nothing found or listed, 2 no usable config |
| `workspace config add <url> [--path <path>] [--mode <mode>]` | Adds a repo entry, inferring `path` from the URL when not given, then validates the config | 0 added or already present, 1 refused (path taken by another repo), 2 bad usage or no usable config |
| `workspace config remove <path>` | Removes the entry for a path. Never touches files on disk | 0 removed or not present, 2 bad usage or no usable config |
| `--json` on `status`, `validate`, `scan` | Machine-readable output on stdout | unchanged |

**Decide before starting:**
- **Where `config add` puts a repo** whose URL doesn't say which section it
  belongs in. Recommendation: require `--path` when it can't be inferred, and
  refuse with candidate commands rather than guess. That's the style guide's
  rule for operands.
- **How `config add` writes JSON.** Recommendation: load, change, and write back
  with 2-space indentation and keys in their existing order. Comments aren't
  possible in JSON, so nothing is lost.
- **`--json` output shapes.** Record them in an ADR, since scripts will depend on
  them.

**Depends on:** `--mode` needs the `external-code` config section from ADR-0005.
Build this phase together with that work, or add `--mode` afterwards.

**Tests:** each new refusal joins `TestMessages.test_refusals`. `config add` and
`remove` get round-trip tests: config unchanged except for the one entry, and
the result still validates.

## Phase 2: the plugin and skill v1 (setup)

**Plugin files in this repo.** Confirm the exact layout against the current
Claude Code plugin documentation when starting. Expected shape:

```
.claude-plugin/
└── marketplace.json            # this repo as a marketplace, listing the workspace plugin
plugins/workspace/
├── .claude-plugin/plugin.json  # name: workspace
└── skills/workspace-config/
    └── SKILL.md
```

**`SKILL.md` v1 covers two flows:**

1. **First-time setup**
   - Check `workspace --version`. If missing, print the `uv tool install`
     command.
   - Check for existing config with `workspace config path`.
   - Explain local versus private repo, and recommend a private repo when there's
     more than one machine.
   - **For a repo:** print `gh repo create <name> --private` and the
     `workspace config clone <url>` that follows. Don't run either.
   - Suggest a machine name from the hostname, then write `.env` and make sure
     `.env` is in the config repo's `.gitignore`.
   - Run `workspace scan --json`. Classify each repo by comparing its remote
     owner with `gh api user` and `gh api user/orgs` when `gh` is available, and
     ask the person to confirm.
   - Apply with `workspace config add`, then `workspace validate`, then show
     `workspace init --dry-run`. Offer `workspace init` only after that.
   - **For a repo:** print the `git add`, `git commit` and `git push` commands
     for the config repo.
2. **New machine**
   - Print the clone command, set the machine name, and set this machine's `skip`
     and `code_orgs`.
   - Dry-run, then offer `init`.

**The guardrails** from ADR-0009 go at the top of `SKILL.md`, before any flow.

**Testing the skill:** run each flow against a throwaway `XDG_CONFIG_HOME` and a
temporary workspace root containing a few fixture repos (one yours, one external,
one with no remote). Check that the config validates, nothing on disk moved, and
no outward command ran.

**Docs:** a README section on installing the plugin, and a line in
`docs/ai-tooling.md`.

## Phase 3: skill v2 (maintenance)

- **Drift report:** `scan` for repos not in config, plus `validate` for entries
  missing on disk.
- **Add, remove and edit machines,** through `workspace` commands.
- **Layout migrations,** after ADR-0005 and ADR-0007 are implemented: list every
  folder move and config change, show it as a dry run, apply it with `mv` after a
  yes, validate, then print the config repo commit.
- **Offer to run outward commands,** with a confirmation, alongside printing
  them, once v1 has been in use long enough (ADR-0009, *Revisit When*).

## Later, separately

- **Discovering repos outside `~/Workspace`** and proposing moves into it. This
  gets its own ADR, because moving repos is the risk this plan avoids.
- **Further skills in the `workspace` plugin,** such as one for adding repos.
- **An interactive `workspace config init`,** if people without Claude Code ask
  for it.
