# Releasing

How to cut a release of workspace-manager. Versions follow the README's
promise: before 1.0.0, anything that breaks a command, flag, exit code, config
or `--json` output needs a new minor version (0.4.0 → 0.5.0). A patch version
(0.4.0 → 0.4.1) is for fixes that break nothing.

## 1. Prepare, on a branch

**Where the version is written:**

| Place | Change it how |
| --- | --- |
| `pyproject.toml`, `version` | by hand. This is the one source |
| `uv.lock`, the `workspace-manager` entry | run `uv lock`; never by hand |
| `CHANGELOG.md` | turn `## Unreleased` into `## <version>` |
| the git tag `v<version>` and the release title | when publishing (step 3) |

**Read from those, so nothing to change:** `workspace --version` reads the
installed package's version, and the end-to-end test reads `pyproject.toml`.

**The plugin has its own version,** in
`plugins/workspace/.claude-plugin/plugin.json`. Bump it only when a skill or
plugin script changed since the plugin's last bump, and mention the new plugin
version in the changelog. Installed copies only update when it changes. The
marketplace file, `.claude-plugin/marketplace.json`, has no version.

To catch a version written anywhere else, including one an earlier release
missed, search for every version-shaped number, not just the last version, and
read each hit:

```bash
git grep -n -E '[0-9]+\.[0-9]+\.[0-9]+' -- ':!CHANGELOG.md' ':!uv.lock'
```

Expected hits, which stay as they are:
- `version` in `pyproject.toml` (the new version) and in the plugin's
  `plugin.json` (the plugin's own)
- `1.0.0` wherever the versioning promise is stated: the README, ADR-0010,
  ADR-0015, `--json` help text, and this page
- example numbers in docs, such as this page's and a `ref` in
  `docs/open-questions.md`
- the `uv_build` version range under `[build-system]` in `pyproject.toml`
- other tools' versions quoted in docs, such as `docs/git-host-tools.md`

Anything else that looks like this project's version is a place to bump, and
then a row for the table above.

**Check the config files' shape.** If anything in the release renames, removes,
moves or changes the meaning of a field in `config.json` or `config.local.json`,
raise `CONFIG_SCHEMA_VERSION` or `LOCAL_SCHEMA_VERSION` in `cli.py` and list it
as a breaking change ([ADR-0023](decisions/ADR-0023-schema-version.md)). Only
added fields that older versions can safely ignore don't need it.

**Write the changelog section** with a one-line summary, the breaking changes
and how to move over, then what's new.

## 2. Check

```bash
uv run python -m unittest tests.test_workspace -v
uv run python -m unittest tests.test_e2e -v    # the built wheel, against real git
claude plugin validate .
```

All three must pass. The end-to-end test builds and installs the wheel, so it
also checks the package.

## 3. Publish

Open a PR with the version and changelog. Each of the following changes GitHub,
so each needs the owner's yes (ADR-0009):

1. **Merge the PR.**
2. **Tag the merge commit** and push the tag:

   ```bash
   git fetch    # look before you push
   git tag -a v<version> -m "workspace-manager <version>" <merge commit>
   git push origin v<version>
   ```

3. **Publish the GitHub release** from the changelog section:

   ```bash
   gh release create v<version> --title "workspace-manager <version>" \
     --notes-file <notes> --verify-tag
   ```

   For `<notes>`, copy the version's changelog section, make its relative links
   absolute (`https://github.com/LumaWorkshop/workspace-manager/blob/v<version>/...`)
   so they work on the release page, and end with a link comparing the
   previous tag to this one.

## 4. Confirm

Install from the tag in isolation and check the version:

```bash
uvx --no-cache --from git+https://github.com/LumaWorkshop/workspace-manager.git@v<version> workspace --version
```
