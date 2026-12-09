# Sync Workflow

How the workspace layout stays consistent across machines while allowing each machine to carry only what it needs.

## Strategy

Each project is its own git repo. There is no monorepo or sync daemon. Machines clone what they need.

## What syncs how

| Directory | Sync method | Notes |
|---|---|---|
| `code/<org>/<project>/` | Git clone per project | Each project is an independent repo |
| `notebooks/<project>/` | Git clone per project | Some may be local-only (no remote) |
| `studio/<medium>/<project>/` | Git + LFS, or manual backup | Large binary assets need special handling |
| `external-code/<repo>/` | Git clone per repo | Other people's code; `read`, `contrib`, or `use` mode sets the remotes ([ADR-0005](decisions/ADR-0005-external-code.md), provisional) |
| `knowledge/<item>/` | Git, cloud sync, or git clone | PKM vault syncs via cloud or git; reference items cloned via git |
| `dotfiles` | Symlink to dotfiles manager | Path configured in config.json, defaults to chezmoi |

## Per-machine config

Each machine has a different subset of the workspace. The `machines` section of `config.json` controls what gets set up on each machine:

```json
{
  "machine": "macbook-personal",
  "machines": {
    "macbook-personal": {
      "skip": [],
      "skip_orgs": ["org-1"]
    },
    "macbook-work": {
      "skip": ["studio", "notebooks"],
      "only_orgs": ["org-1"]
    }
  }
}
```

- **`skip`** — top-level directories to skip entirely on this machine
- **`skip_orgs`** — orgs under `code/` this machine doesn't get
- **`only_orgs`** — the only orgs under `code/` this machine gets. An org in both is skipped ([ADR-0013](decisions/ADR-0013-machine-orgs.md))

A bootstrap script reads the manifest and clones the repos. This can be as simple as a shell script or as structured as an Ansible playbook.

## Path portability

The workspace root is configurable via `workspace_root` in config.json, but should be the same path on every machine. Ideally use `~` so the path is user-agnostic (e.g., `~/Workspace` works regardless of username). This means:

- Absolute paths in `@path` imports and tool references work everywhere: `@~/Workspace/code/personal/shared-context/foo.md`
- Config files can be shared across machines without editing paths
- Each repo in `external-code/` is its own clone — if a machine doesn't need it, just don't clone it

## Large files and creative assets

`studio/` projects often contain large binary files (video, audio, project files). These don't belong in plain git. Options:

- **Git LFS** for versioned large files
- **External backup** (Time Machine, Backblaze, NAS) for project archives
- **Cloud storage** (Google Drive, iCloud) for active project media

The workspace layout doesn't change — `studio/` always has the same structure. The sync mechanism varies by asset size.
