# Releasing

How to cut a release of workspace-manager. Versions follow the README's
promise: before 1.0.0, anything that breaks a command, flag, exit code, config
or `--json` output needs a new minor version (0.4.0 → 0.5.0). A patch version
(0.4.0 → 0.4.1) is for fixes that break nothing.

## 1. Prepare, on a branch

- **Set the version** in `pyproject.toml`, then run `uv lock`.
- **Write the changelog.** Turn `## Unreleased` in `CHANGELOG.md` into
  `## <version>`, with a one-line summary, the breaking changes and how to move
  over, then what's new.
- **Bump the plugin's version** in `plugins/workspace/.claude-plugin/plugin.json`
  if any skill or plugin script changed since the last release. Installed
  copies only update when it changes.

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
