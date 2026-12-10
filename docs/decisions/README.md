# Decisions

One record per decision, named `ADR-NNNN-<slug>.md` with the next unused
four-digit number. Records follow the
[decision-records](https://github.com/LumaStack/luma-catalog-prototype/tree/main/catalog/bundles/decision-records)
bundle: Summary, Problem, Decision and Why are required, and the other sections
appear only when they have something real in them.

**`stage` says how settled a record is and what may be edited:**

| `stage` | means | what you may edit |
| --- | --- | --- |
| `draft` | proposed, not yet decided | anything. Citing it is discouraged |
| `provisional` | decided and in force, on trial | the explanation, not the decision |
| `stable` | settled | the explanation only, with approval |
| `archived` | no longer the answer | nothing. It moves to `archived/` |

**A record leaves `draft` only when its owner says so.** Using a draft does not
promote it. Under the
[command-line-interface](https://github.com/LumaStack/luma-catalog-prototype/tree/main/catalog/bundles/command-line-interface)
bundle, only a `provisional` or `stable` record can overrule clig.dev.

**A changed decision gets a new number.** Archive the old record with
`superseded_by` pointing at the new one. Never reverse a position under the
number it was decided under.

## One record per decision

**Combine decisions in one record only when they stand or fall together:**
- **They'd be reversed together.** If one changed, the other would have to
  change with it, so they share one `reopen_trigger`.
- **One depends on the other** and makes no sense without it.
- **They answer the same problem** and weigh the same alternatives.

**Split them when any of these is true:**
- **You could approve one and reject the other.** This is the main test.
- **They solve different problems,** or would be revisited for different
  reasons.
- **They only came up together,** in the same review, PR or conversation. Being
  near each other is not a reason to combine.

**Signs of a bundle:** a title joining unrelated things with "and", a Problem
section listing separate problems, or a `reopen_trigger` that has to cover
unrelated cases.

**Not everything needs a record:**
- **A fix to a bad default or a bug** goes in the commit message, and in the
  docs if behavior changes.
- **A change an existing record already allows,** such as adding a `--json`
  field under [ADR-0010](ADR-0010-json-output.md), needs no new record.
- **A change to a draft** is made in that draft.

## Records

| Record | Stage |
| --- | --- |
| [ADR-0001 Exit codes are 0 fine, 1 failed, 2 could not run](ADR-0001-exit-codes.md) | provisional |
| [ADR-0002 Messages go to stderr, data to stdout](ADR-0002-messages-on-stderr.md) | provisional |
| [ADR-0003 Group top-level commands by how often they are run](ADR-0003-top-level-command-grouping.md) | provisional |
| [ADR-0004 Keep decisions in docs/decisions/](ADR-0004-decisions-in-docs.md) | provisional |
| [ADR-0005 Keep other people's code in external-code/, apart from yours](ADR-0005-external-code.md) | provisional |
| [ADR-0006 Retire toolkits/ and consume tools through installers](ADR-0006-retire-toolkits.md) | provisional |
| [ADR-0007 Organize studio/ by role, with shared assets at paths that never change](ADR-0007-studio-assets.md) | provisional |
| [ADR-0008 Each asset collection's storage is configured per machine behind its fixed path](ADR-0008-asset-storage.md) | provisional |
| [ADR-0009 Help with config through a workspace-config skill that drives the CLI](ADR-0009-workspace-config-skill.md) | draft |
| [ADR-0010 --json output only ever gains fields](ADR-0010-json-output.md) | draft |
| [ADR-0011 Make scratch/ a default top-level folder for throwaway work](ADR-0011-scratch.md) | draft |
| [ADR-0012 Move folders only through workspace move, which detects, refuses and logs](ADR-0012-workspace-move.md) | draft |
| [ADR-0013 Orgs come from repo paths, and machines choose them with skip_orgs and only_orgs](ADR-0013-machine-orgs.md) | draft |
| [ADR-0014 Detect repos that moved or changed remote, and leave mirroring to the hosts](ADR-0014-drift-checks.md) | draft |
| [ADR-0015 List every repo in one repos list, with its section taken from its path](ADR-0015-one-repos-list.md) | draft |
| [ADR-0016 config.json is shared by every machine, and config.local.json belongs to one](ADR-0016-config-local.md) | draft |
| [ADR-0017 List the folders init creates as one layout, anywhere in the workspace](ADR-0017-layout.md) | draft |
| [ADR-0018 Check a move in three layers: known markers, a search for the old path, and trying it](ADR-0018-move-checks.md) | draft |
| [ADR-0019 Share moves between machines as migrations in the config repo, replayed by checking the disk](ADR-0019-move-migrations.md) | draft |
| [ADR-0020 Change a repo's URL with workspace config set-url, recorded as a migration for the other machines](ADR-0020-set-url.md) | draft |
| [ADR-0021 workspace status shows each repo's unsaved and unpushed work, offline](ADR-0021-status-sync-state.md) | draft |
| [ADR-0022 workspace doctor checks that the tool itself is set up correctly on this machine](ADR-0022-doctor.md) | draft |
| [ADR-0023 config.json and config.local.json carry a schema_version, so the tool never misreads an older or newer shape](ADR-0023-schema-version.md) | draft |
