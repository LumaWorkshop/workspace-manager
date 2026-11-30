---
type: decision
title: Orgs come from repo paths, and machines choose them with skip_orgs and only_orgs
decided: 2026-11-29
stage: draft
reopen_trigger: someone needs an org folder before it has a repo, or needs to skip single repos rather than whole orgs
---

# ADR-0013: Orgs come from repo paths, and machines choose them with skip_orgs and only_orgs

## Summary

There's no list of orgs in config. They're taken from the code repos' paths.
Each machine can leave orgs out with `skip_orgs`, keep only some with
`only_orgs`, or use both, and when an org is in both, it's skipped.

## Problem

Config said which orgs exist twice: in `code.orgs`, and in every code repo's
path (`code/<org>/<repo>`). The list only added orgs with no repos, which `init`
turned into empty folders, and it could drift from the repos. `config add` and
`move` had to keep it in step.

Each machine could limit its orgs with `code_orgs`, a list of the orgs to keep.
That's the right tool for a work laptop, but a personal machine that only wants
to leave one org out had to list every other org, and add each new one.

## Decision

**Orgs are the second part of each code repo's path.** `code.orgs` is removed.
`init` creates `code/<org>/` for each org a machine gets, and `validate` warns
about folders under `code/` that no repo is in.

**Each machine chooses its orgs with two lists,** replacing `code_orgs`:

| Field | Means |
| --- | --- |
| `machines.<name>.skip_orgs` | the orgs this machine doesn't get |
| `machines.<name>.only_orgs` | the only orgs this machine gets |

- **With neither,** the machine gets every org, so new orgs go everywhere.
- **With both, exclude wins.** An org is cloned only if it's in `only_orgs` (or
  there's no `only_orgs`) and not in `skip_orgs`.
- **An org in both lists is skipped,** and `validate` reports it as an error,
  because the config contradicts itself. Nothing is refused, since skipping is
  already the safe outcome.
- **An org name no repo uses is refused** (exit 2) on every command. It's
  probably a typo, and a misspelled `skip_orgs` entry would silently skip
  nothing.
- **They apply to `code/` only,** the only section with orgs. The other sections
  are still chosen with `skip`.

Repos a machine doesn't get are left out of `init`, `validate` and `status`,
including `status --json`.

`code.orgs` and `code_orgs` are removed outright, with no support for configs
that still have them.

## Why

**Orgs with no repos aren't worth a field.** An empty org folder does nothing,
and the folder appears with the first repo cloned into it.

**What matters is what happens when you forget to update a list.** When a new org
is added, a list that skips leaves it on every machine, which is the convenient
default. A list that includes leaves it off, which is the safe default for a
machine that must never hold some code, such as a work laptop. Each kind of
machine needs a different one, so both are offered.

**Exclude wins because its mistakes are safe.** When the lists disagree,
skipping means a repo is missing, which shows up in `status`. Including means a
repo lands somewhere it may not be allowed to.

**A contradiction is reported, not refused,** because refusing would stop every
command, including `pull` for every other repo, over a config whose safe meaning
is clear.

## Alternatives

- **Keep `code.orgs`, optional, for orgs with no repos yet:** one more place for
  config to disagree with itself, for empty folders.
- **Only `skip_orgs`:** less to learn, but a work machine's safety then depends
  on remembering to add every new personal org to its list.
- **Only `only_orgs`, as `code_orgs` was:** safe, but every machine that wants
  nearly everything has to list nearly everything.
- **Refuse both lists on one machine:** simpler to explain, but combining them is
  harmless once exclude wins.
- **`skip` taking org paths such as `code/org-1`:** one field instead of three,
  but it can only exclude.

## Tradeoffs

**Pros**
- Config can't disagree with itself about which orgs exist.
- Each machine uses the list whose mistakes are safe for it.
- Typos in either list are caught.

**Cons**
- An org can't exist without a repo.
- Removing an org's last repo is refused while a machine still names that org,
  until the name is removed from that machine's list.
- Three fields to explain where there was one.

## Revisit When

- Someone needs an org folder before its first repo.
- Someone needs to leave out single repos, not whole orgs. A `skip` that takes
  repo paths is the likely shape.

## References

- [ADR-0010](ADR-0010-json-output.md): what `status --json` leaves out.
- `docs/sync-workflow.md`, per-machine settings.
