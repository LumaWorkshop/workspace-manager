---
type: decision
title: Exit codes are 0 fine, 1 failed, 2 could not run
decided: 2026-11-29
stage: provisional
reopen_trigger: a caller needs to tell two outcomes apart that currently share a code
---

# ADR-0001: Exit codes are 0 fine, 1 failed, 2 could not run

## Summary

Every `workspace` command uses three exit codes, with the same meaning in each.

## Problem

Before this, exit codes were picked wherever a command happened to exit, and
they disagreed:

- A failed `git clone` during `init`, a failed `config clone` and a failed
  `config download` printed an error and exited 0, so a script saw success.
- A missing config exited 1 from `init` and `validate` but 0 from `status`,
  `pull` and `config show`.
- Code 1 meant both "there is no config" and "validate found problems", two
  outcomes that need different responses from a caller.

clig.dev asks for non-zero on failure but leaves the meaning of each number to
the tool. The command-line-interface bundle's exit-codes policy asks for one set
per tool, with a subcommand using a subset and never giving a number a meaning
of its own.

## Decision

We will use these codes in every command:

| Code | Meaning | Examples |
| --- | --- | --- |
| `0` | fine, **including nothing to do** | `config init` when a config exists, `validate` with warnings only |
| `1` | the command ran but something failed, was refused, or is out of sync | a clone or pull failed, `validate` found errors, an existing config is in the way of `clone` or `download` |
| `2` | the command could not run | bad usage, or no usable config (missing, invalid JSON, a repo without `url` or `path`, a relative `workspace_root`) |

The numbers are defined once, as `EXIT_OK`, `EXIT_FAILED` and `EXIT_CANNOT_RUN`
in `src/workspace/cli.py`. Code never exits with a bare number. Each command's
`--help` states which of these it can return.

## Why

**A caller can act on the code alone.** `1` means look at the workspace or the
network and try again. `2` means fix the invocation or the config first,
because running the same command again will fail the same way.

**Nothing to do is success.** Treating an already-settled state as a failure
makes every wrapper report a problem where there is none.

**`2` lines up with argparse.** The parser already exits 2 on bad usage, so a
missing config sits beside "you typed it wrong" rather than beside "a remote
was down".

## Tradeoffs

**Pros**
- Scripts can tell "retry later" from "fix something first".
- One table to read and one place to change.

**Cons**
- This changes behavior scripts can see: `status`, `pull` and `config show`
  without a config now exit 2 instead of 0, and the clone and download failures
  above now exit 1 instead of 0.
- `1` still covers several outcomes: a failed pull, an out-of-sync tree, and a
  refusal. A caller can't distinguish them by code.

## Revisit When

- A caller needs to treat two outcomes that share `1` differently, for example
  "validate found drift" versus "a pull failed". Add a new code to this table
  rather than redefining an existing one.

## Known gaps

`config edit` doesn't follow this record yet, and should be fixed. It exits `0`
when the editor fails, and an `$EDITOR` that doesn't exist crashes with a
traceback instead of being refused.

## References

- [exit-codes policy](https://github.com/LumaStack/luma-catalog-prototype/blob/main/catalog/bundles/command-line-interface/policy/exit-codes.md)
- [clig.dev: The Basics](https://clig.dev/#the-basics)
