---
type: decision
title: Messages go to stderr, data to stdout
decided: 2026-11-29
stage: draft
reopen_trigger: someone needs init, pull or validate output as machine-readable data
---

# ADR-0002: Messages go to stderr, data to stdout

## Summary

Only answers someone asked for go to stdout. Everything about the run, including
progress, reports, warnings and refusals, goes to stderr.

## Problem

Everything printed to stdout, errors included. Redirecting or piping a command's
output swallowed its errors, and a script reading `workspace config path` could
have read an error message instead of a path.

clig.dev says primary output goes to stdout and messaging to stderr, but each
tool has to decide which of its outputs is primary. That's not obvious for
commands like `init` and `validate`, whose whole output is a report.

## Decision

We will treat these as **data** on stdout:

- `status`, the workspace listing
- `config show`, the config file
- `config path`, the config directory
- `--help` and `--version`

Everything else goes to stderr through `say()` or `refuse()` in
`src/workspace/cli.py`: the progress and summaries of `init`, `pull` and
`validate`, every `config` action's report, and every refusal.

Refusals and reports use the output-patterns shape: a heading, indented detail,
then either a lead-in ending in a colon with the command indented on the next
line, or a sentence stating what has to change first.

## Why

**The test is whether someone would pipe it.** `workspace config path` gets used
as `cd "$(workspace config path)"`, so it has to be clean. Nobody pipes `init`'s
progress. They read it, and the exit code carries the result.

**`validate` reports on stderr because its result is the exit code.** The
listing of errors is an explanation for a person. A script asks "is it in sync?"
and the code answers that.

## Tradeoffs

**Pros**
- Errors stay visible when output is redirected.
- `config path` and `config show` can be used in scripts.

**Cons**
- `workspace init > log.txt` captures nothing. It needs `2>&1`.
- `status` output is meant for people but sits on stdout, so changing its
  layout could break someone's script. clig.dev's answer is a `--plain` or
  `--json` flag, which doesn't exist yet.

## Revisit When

- Someone wants `validate`'s findings or `init`'s results as data. Add a `--json`
  flag that writes to stdout rather than moving the human report.
- `status` output is scraped by a script, which means it needs `--plain`.

## References

- [output-patterns policy](https://github.com/LumaStack/luma-catalog-prototype/blob/main/catalog/bundles/command-line-interface/policy/output-patterns.md)
- [clig.dev: The Basics](https://clig.dev/#the-basics)
