---
type: decision
title: --json output only ever gains fields
decided: 2026-11-29
stage: draft
reopen_trigger: a field has to change meaning or type, or a caller needs a format version to branch on
---

# ADR-0010: --json output only ever gains fields

## Summary

`status`, `validate`, `scan` and `move` take `--json` and print one JSON object
to stdout. From 1.0.0, the shapes below are a contract: fields may be added, but
none is renamed, removed, or changes type. Before 1.0.0, we avoid breaking them
but don't promise.

## Problem

[ADR-0002](ADR-0002-messages-on-stderr.md) put people-facing reports on stderr,
and named `--json` as the next step once a program needs machine-readable
output. The `workspace-config` skill ([ADR-0009](ADR-0009-workspace-config-skill.md))
is that program, and scripts will follow. Once anything parses this output,
changing a field breaks it silently. So the shapes need to be written down, and
so does the rule for changing them.

## Decision

We will print these shapes, as 2-space JSON, to stdout:

**`workspace status --json`**

```json
{
  "machine": "macbook-personal",
  "workspace_root": "/Users/you/Workspace",
  "config_dir": "/Users/you/.config/workspace-manager",
  "config_repo": "/Users/you/Workspace/code/personal/workspace-config",
  "directories": [{ "name": "code", "status": "ok" }],
  "repos": [
    { "section": "code", "path": "code/personal/app", "url": "git@github.com:you/app.git", "status": "ok" },
    { "section": "external-code", "path": "external-code/lib", "url": "https://github.com/someone/lib.git", "status": "missing", "mode": "read" }
  ]
}
```

- `machine` is `null` when no machine name is set.
- `config_repo` is the config repo's absolute path, with symlinks resolved, or
  `null` when the config directory isn't a git repo. With `config_dir` linked to
  a clone elsewhere, this is where that clone really is.
- A directory's `status` is `ok`, `missing` or `skipped`.
- A repo's `status` is `ok` or `missing`. Repos this machine doesn't get, through
  `skip` or `code_orgs`, are left out.
- `mode` appears only on `external-code` repos.

**`workspace validate --json`**

```json
{ "errors": ["Missing directory: notebooks/"], "warnings": [] }
```

- Each entry is the same sentence the human report prints. **The exit code is
  the verdict**, unchanged by `--json`: `0` with no errors, `1` with errors.

**`workspace scan --json`**

```json
{ "repos": [{ "path": "code/personal/new", "section": "code", "url": "git@github.com:you/new.git" }] }
```

- `url` is the repo's `origin` URL, or `null` when it has none.
- `config_path` appears only on a clone that config has at another path, and
  names that path ([ADR-0014](ADR-0014-drift-checks.md)).

**`workspace move --json`** prints the record it logs, defined in
[ADR-0012](ADR-0012-workspace-move.md).

**These rules apply to all four.** Rules 1 to 3 bind from 1.0.0 (see *Before
1.0.0*). Rules 4 and 5 bind now.

1. **Fields are only ever added.** No field is renamed or removed, and no field
   changes type or meaning. Callers must ignore fields they don't know.
2. **Values are stable words**, such as `ok`, `missing` and `skipped`, always
   lowercase. Adding a new value counts as a change to this record, because a
   caller's `if` statement doesn't know about it.
3. **Paths are relative to the workspace root**, in the same form config
   uses, including for repos `scan` found that aren't in config. The exceptions
   are `workspace_root`, `config_dir`, and fields ending in `_abs`, which are
   absolute.
4. **Exit codes are unchanged by `--json`** ([ADR-0001](ADR-0001-exit-codes.md)).
5. **Refusals still go to stderr in their usual shape**, and stdout stays empty.
   A caller that gets no JSON reads the exit code and stderr.

### Before 1.0.0

Until 1.0.0 we avoid breaking these shapes, but may rename, remove or retype a
field when using it shows the shape was wrong. Each such change is listed in the
release notes. From 1.0.0, breaking rules 1 to 3 takes a new major version.

## Why

**Additive-only is the cheapest promise that still lets the output grow.** A
caller written today keeps working after any change this record allows, which
is the whole point of a machine-readable format.

**The promise starts at 1.0.0** because the shapes haven't met their first real
caller yet. The `workspace-config` skill ships from this project and changes in
step with the tool, and building it is how wrong fields get found. Freezing them
first would mean guessing.

**The exit code stays the verdict** so that `workspace validate --json || ...`
behaves the same as without `--json`, and nothing needs parsing to know whether
something failed.

**`validate` reuses its human sentences** rather than inventing error codes,
because nothing needs to branch on a specific error yet. Splitting them into
structured fields later is an addition this record allows.

## Alternatives

- **A `version` field, with breaking changes allowed under a new version:**
  more freedom to change shapes, but every caller has to check it, and the tool
  has to keep old versions alive. Deferred until a field really has to change.
- **Structured `validate` findings (`{"kind": "missing_directory", "path": ...}`):**
  easier to branch on, but it invents a vocabulary before anything needs one. It
  can be added later as new fields beside the sentences.
- **JSON Lines for `scan`:** good for streaming, but `scan` is small and one
  object per command keeps all three consistent.

## Tradeoffs

**Pros**
- Scripts and the skill can depend on the output without reading help text.
- Each shape is small enough to check in a test.

**Cons**
- A badly chosen field name is permanent. The way out is a new field and a
  supersession of this record, not a rename.
- `validate`'s entries are sentences, so a caller matching on their wording is
  depending on prose. This record doesn't promise the wording.

## Revisit When

- A field has to change meaning or type. Then supersede this record, probably
  with a `version` field.
- A caller needs to branch on a specific `validate` finding. Add structured
  fields beside the sentences.

## References

- [ADR-0002](ADR-0002-messages-on-stderr.md): stdout is for data.
- Tests: `TestJsonOutput` and `TestScan` in `tests/test_workspace.py`.
