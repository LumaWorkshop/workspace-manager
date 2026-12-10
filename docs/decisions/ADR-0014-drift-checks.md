---
type: decision
title: Detect repos that moved or changed remote, and leave mirroring to the hosts
decided: 2026-12-09
stage: draft
reopen_trigger: transfers that nobody followed up on keep going unnoticed, or people ask this tool to manage mirrors
---

# ADR-0014: Detect repos that moved or changed remote, and leave mirroring to the hosts

## Summary

`validate` and `scan` point out a configured repo that's been moved by hand, and
`validate` points out a clone whose `origin` no longer matches config. Both
print the commands that fix it. Mirroring is out of scope: this tool never knows
whether a repo is mirrored.

## Problem

Repos get moved outside `workspace move`: by hand in a file manager, or by an
agent using `mv`. Repos also change owner on their host, after which someone
updates the clone's `origin` or the config, but not always both. Either way,
config and disk disagree.

Before this, `validate` only said "Missing repo", and `scan` listed the clone at
its new path as a repo config doesn't know. Neither connected the two, so the
person, or the agent helping them, had to work out that they were the same repo.

Some people mirror repos between hosts, such as GitHub and a self-hosted
Forgejo, in one direction or the other. Most people don't. The question was
whether this tool should know about mirrors.

## Decision

We will add two checks, and nothing about mirrors.

**Moved.** When a configured repo isn't at its path, but a clone whose `origin`
matches its URL is somewhere else in the workspace:
- `validate` reports `Missing repo: <path> (a clone of its URL is at <where>)`
  instead of only "Missing repo".
- `scan` lists the clone under *Moved, so config has it at another path*, and
  its `--json` entry gains `config_path`.
- Both print two fixes: `workspace move` to put it back, or `config remove` and
  `config add` to record where it is now, keeping its mode and upstream.

**Remote changed.** When a configured clone's `origin` doesn't match the config's
`url`, `validate` reports `Remote changed: <path> has origin <url>, config has
<url>` as an error, and prints both fixes: record the new URL in config with
`workspace config set-url` ([ADR-0020](ADR-0020-set-url.md)), or reset `origin`
to the one in config.

URLs match when they're equal apart from a trailing `/` or `.git`. An SSH URL
and an HTTPS URL for the same repo count as different, because config and the
clone should use the same one.

Neither check changes anything. They report and print commands.

**Mirroring stays out of this tool.** A mirror is set up on the hosts, such as a
Forgejo push or pull mirror, and managed with the rest of the person's server
setup. This tool only knows the URL in config, which is the one you clone from
and push to.

## Why

**The tool's gap was noticing drift, not making moves.** `workspace move` already
keeps config in step. What it can't do is help after a move it didn't make, and
that's the common case when people tidy up by hand.

**Exact facts make the agent useful.** "Missing repo" leaves an agent guessing.
"A clone of its URL is at code/org-2/app" plus the fixing command is something
it can act on, with the person's OK.

**A folder move can't break a mirror.** Mirrors are tied to server URLs, not to
where a clone sits on disk. Mirrors only matter when the original's URL changes,
and that happens on a host, which this tool never changes
([ADR-0009](ADR-0009-workspace-config-skill.md)).

**This tool can't see most mirrors anyway.** Server-side mirrors don't appear in
a clone's git config. Building support for the few that do would add config
fields that most people never need.

## Alternatives

- **Fix drift automatically:** `validate` could update config itself. But which
  side is right, config or disk, is the person's call. A moved clone may be a
  mistake to undo, and a changed `origin` may be the wrong one.
- **A `mirrors` field on each repo:** lets the tool remind you about mirrors
  after a transfer, but it duplicates what the hosts already know and drifts
  from it.
- **Ask the host whether a repo was transferred:** catches transfers that
  nobody followed up on. GitHub keeps redirecting the old URL, so without asking
  the host, nothing looks wrong. But it needs network access and an account for
  every host. Deferred.
- **Normalize SSH and HTTPS URLs as the same:** fewer reports, but hides a
  config that disagrees with the clone, and hosts don't all map the two the
  same way.

## Tradeoffs

**Pros**
- Hand moves and half-finished remote updates are caught, with the fix printed.
- The tool stays unaware of mirrors, so people who don't use them never see
  them.

**Cons**
- `validate` now runs `git` once for each cloned repo, which is slower on large
  workspaces.
- A transfer whose old URL still works looks fine until someone updates one
  side.
- Recording a moved repo's new path is two commands, `config remove` and
  `config add`. A changed URL has one, `config set-url`
  ([ADR-0020](ADR-0020-set-url.md)).

## Revisit When

- Transfers that nobody followed up on keep going unnoticed. Then consider
  asking the hosts.
- Recording a moved repo's new path is common enough to want one command, as a
  URL now has `config set-url`.
- People ask this tool to manage mirrors.

## References

- [ADR-0009](ADR-0009-workspace-config-skill.md): no host changes without
  permission, and the skill's move flow.
- [ADR-0012](ADR-0012-workspace-move.md): moves made through the tool.
- [ADR-0010](ADR-0010-json-output.md): `config_path` is an added field.
