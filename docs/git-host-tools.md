# Command-line tools for git hosts

Which command-line tool to use for each git host, when a person or the
`workspace` plugin's skills need to act on the host itself: create a repo,
rename or transfer one, check its visibility. The `workspace` command never
does these ([ADR-0009](decisions/ADR-0009-workspace-config-skill.md)); every
such action needs the person's yes.

**This is a dated snapshot, researched on 2026-12-10** from each project's
repo, releases, source code, Homebrew and Forgejo's docs. These tools change
quickly. Check the sources before relying on a detail, and update this page
when something has moved.

## Summary

| Host | Tool | Install on macOS |
| --- | --- | --- |
| GitHub | `gh` | `brew install gh` |
| Forgejo, including Codeberg | `fj` (forgejo-cli) | `brew install forgejo-cli` |
| Gitea | `gt` (gitea-cli) | `brew install gitea-cli` |

For Forgejo, `fj` is the only one of the three Forgejo candidates that's built
for Forgejo and still developed. `tea` is archived.

## Forgejo: fj, gt or tea

Forgejo began as a fork of Gitea and hard-forked in 2024. Its API still
advertises compatibility with Gitea 1.22: Forgejo versions look like
`17.0.0+gitea-1.22.0`, and its docs say that tools made for Gitea 1.22 and below
work with it ([Forgejo docs, `docs/user/api/versions.md`](https://codeberg.org/forgejo/docs)).

| | `fj` (forgejo-cli) | `gt` (gitea-cli) | `tea` |
| --- | --- | --- | --- |
| Status | active; moved to [forgejo-contrib/forgejo-cli](https://codeberg.org/forgejo-contrib/forgejo-cli) | very active; [gitea/cli](https://gitea.com/gitea/cli), first released Oct 2026 | **archived**; replaced by `gt` ([gitea/tea](https://gitea.com/gitea/tea)) |
| Latest release (at writing) | 0.7.0, 2026-10-16 | 2.1.0, 2026-11-30 | 0.16.0, 2026-09-10 |
| Built for | Forgejo | Gitea 28 and newer | Gitea |
| On Forgejo | its purpose | best effort: its stated minimum is far above Forgejo's 1.22 API, though its maintainers have fixed Forgejo bugs | worked, with reported gaps in Actions ([gitea/tea#1150](https://gitea.com/gitea/tea/issues/1150)) |
| Install | `brew install forgejo-cli`, or `cargo install --locked forgejo-cli` | `brew install gitea-cli` | `brew install tea` |
| License | Apache-2.0 or MIT | MIT | MIT |
| Listed in Forgejo's [client list](https://delightful.coding.social/delightful-forgejo/#clients) | yes | no | yes |

### Signing in, and where the token is kept

| Tool | Sign in on a self-hosted server | Token stored in |
| --- | --- | --- |
| `fj` | `fj -H <host> auth add-token` (reads the token from the prompt or stdin). `fj auth login` uses a browser, but only for hosts it knows | a plain JSON file, `keys.json`, readable only by you |
| `gt` | `gt auth login --host https://<host> --with-token < <token file>` | the operating system's keychain, or a file with `--credential-store file` |
| `tea` | `tea login add` | a plain YAML file, `$XDG_CONFIG_HOME/tea/config.yml` or `~/.tea/tea.yml` |

Create the token in Forgejo under **Settings → Applications**, with only the
access the task needs. Run the sign-in command yourself, so the token goes
straight to the tool and never through an agent.

### Creating a private repo in an organization

| Tool | Command | Can it show visibility afterwards? |
| --- | --- | --- |
| `fj` | `fj -H <host> org repo create <org> <name> --private` | no. `fj repo view` doesn't print it |
| `gt` | `gt repo create <org>/<name> --private` | yes, as a field in its output and `--json` |
| `tea` | `tea repo create --owner <org> --name <name> --private` | only through its raw `tea api` command |

`fj repo create`, without `org`, always creates the repo under your own user.

### Checking that a repo really is private

Whatever the tool, check from outside: a private repo can't be read without
signing in. Fetch it over HTTPS with no credentials:

```bash
GIT_TERMINAL_PROMPT=0 git ls-remote https://<host>/<org>/<name>.git
```

If that lists branches, the repo is public. A private one fails, either asking
for credentials (which `GIT_TERMINAL_PROMPT=0` turns into an error) or saying
it doesn't exist. To be sure a failure means "private" and not "unreachable",
run the same command against a repo you know is public on that host. The check
needs no token, and it tests what matters, rather than a field a tool reports.

### Confirmed in use (2026-12)

- `fj -H <host> org repo create <org> <name> --private` created private repos
  in an organization on a self-hosted Forgejo, with a token whose
  **repository** permission was read and write. Whether **organization: Read**
  is enough wasn't tested; the token used had read and write.
- On a server set to require signing in to view anything, the anonymous
  `git ls-remote` check above fails for public and private repos alike, and
  the API refuses anonymous calls. There, check visibility in the web page,
  or with a tool that shows it.

### Don't confuse

`forgejo forgejo-cli actions …`, in Forgejo's admin docs, is a server-side
subcommand of Forgejo itself. It has nothing to do with the `fj` client.

## GitHub: gh

`gh` is GitHub's official CLI (`brew install gh`). Sign in with `gh auth login`,
which stores the token in the keychain. Create a private repo in an
organization with `gh repo create <org>/<name> --private`; check with
`gh repo view <org>/<name> --json visibility`.

## Sources

- forgejo-cli: [repo](https://codeberg.org/forgejo-contrib/forgejo-cli),
  [releases](https://codeberg.org/api/v1/repos/forgejo-contrib/forgejo-cli/releases),
  [installation](https://codeberg.org/forgejo-contrib/forgejo-cli/wiki/Installation),
  [Homebrew](https://formulae.brew.sh/api/formula/forgejo-cli.json)
- gitea-cli (`gt`): [repo](https://gitea.com/gitea/cli),
  [migrating from tea](https://gitea.com/gitea/cli/src/branch/main/docs/migrating-from-tea.md),
  [Homebrew](https://formulae.brew.sh/api/formula/gitea-cli.json)
- tea: [repo](https://gitea.com/gitea/tea),
  [replaced by gt](https://gitea.com/gitea/tea/pulls/1155),
  [Homebrew](https://formulae.brew.sh/api/formula/tea.json)
- Forgejo: [docs](https://codeberg.org/forgejo/docs) (API versions, SDKs),
  [Delightful Forgejo clients](https://delightful.coding.social/delightful-forgejo/#clients)

The command syntax and token storage above were read from each tool's source
code at the time of writing, not run against a live server.
