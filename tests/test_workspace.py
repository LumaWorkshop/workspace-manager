"""Tests for the workspace CLI.

Uses tempfile directories and mocks to avoid touching the real filesystem.

SAFETY ARCHITECTURE:
  Global guards are installed in setUpModule() and apply to ALL tests:
  1. shutil.move is replaced with safe_shutil_move — blocks any move from
     the real project root, raises RuntimeError if attempted
  2. subprocess.run is replaced with a MagicMock — no test can ever run
     real shell commands (git clone, etc.) unless it explicitly patches
     subprocess.run with its own mock
  3. CONFIG_DIR, CONFIG_FILE, and LOCAL_CONFIG_FILE are redirected to an empty temp
     directory, so no test can read or write the user's real config
     (~/.config/workspace-manager). Tests that need config patch these themselves.
  4. os.rename refuses to move anything from the real workspace, and the
     move log is redirected to a temp file
  5. Individual tests that call cmd_init must ALSO patch CONFIG_DIR and
     CONFIG_FILE to point inside a temp directory

  These guards are removed in tearDownModule(). If a test needs real
  subprocess.run (it shouldn't), it must explicitly opt in.
"""

import argparse
import importlib.util
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
import uuid
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, patch, call

from workspace import cli as ws

# Store the real project root and config dir so we can verify tests never touch them
REAL_PROJECT_ROOT = Path(__file__).resolve().parent.parent
REAL_CONFIG_DIR = ws.CONFIG_DIR
REAL_WORKSPACE_ROOT = REAL_PROJECT_ROOT.parent.parent.parent  # ~/Workspace

# ---------------------------------------------------------------------------
# Global safety guards — installed for ALL tests
# ---------------------------------------------------------------------------
_original_shutil_move = shutil.move
_original_subprocess_run = subprocess.run
_global_patches = []
_guard_config_dir = None


def safe_shutil_move(src, dst):
    """A shutil.move replacement that refuses to move anything from the real workspace."""
    src_path = Path(src).resolve()
    if str(src_path).startswith(str(REAL_WORKSPACE_ROOT)):
        raise RuntimeError(
            f"TEST SAFETY: shutil.move tried to move real workspace files!\n"
            f"  src: {src}\n  dst: {dst}"
        )
    # Allow moves within temp directories
    return _original_shutil_move(src, dst)


_original_os_rename = os.rename


def safe_os_rename(src, dst, *args, **kwargs):
    """An os.rename replacement that refuses to move anything from the real workspace."""
    if str(Path(src).resolve()).startswith(str(REAL_WORKSPACE_ROOT)):
        raise RuntimeError(
            f"TEST SAFETY: os.rename tried to move real workspace files!\n"
            f"  src: {src}\n  dst: {dst}"
        )
    return _original_os_rename(src, dst, *args, **kwargs)


def safe_subprocess_run(*args, **kwargs):
    """A subprocess.run replacement that blocks all real command execution."""
    raise RuntimeError(
        f"TEST SAFETY: subprocess.run called without being mocked!\n"
        f"  args: {args}\n"
        f"  Mock subprocess.run in your test to control its behavior."
    )


def setUpModule():
    """Install global safety guards before any test runs."""
    global _guard_config_dir
    _guard_config_dir = TemporaryDirectory()
    guard_config = Path(_guard_config_dir.name) / "workspace-manager"
    _global_patches.extend([
        patch.object(shutil, "move", side_effect=safe_shutil_move),
        patch.object(subprocess, "run", side_effect=safe_subprocess_run),
        patch.object(ws, "CONFIG_DIR", guard_config),
        patch.object(ws, "CONFIG_FILE", guard_config / "config.json"),
        patch.object(ws, "LOCAL_CONFIG_FILE", guard_config / "config.local.json"),
        patch.object(ws, "MOVE_LOG", Path(_guard_config_dir.name) / "state" / "moves.jsonl"),
        patch.object(os, "rename", side_effect=safe_os_rename),
        # make_config's machine; never the real one from the caller's environment
        patch.dict(os.environ, {"WORKSPACE_MACHINE": "test-machine"}),
    ])
    for p in _global_patches:
        p.start()


def tearDownModule():
    """Remove global safety guards after all tests complete."""
    for p in reversed(_global_patches):
        p.stop()
    _global_patches.clear()
    _guard_config_dir.cleanup()


def config_args(action, target=None, path=None, mode=None, upstream=None, value=None):
    """Arguments for cmd_config, as argparse would build them."""
    return argparse.Namespace(config_action=action, target=target, value=value, path=path, mode=mode,
                              upstream=upstream)


def make_config(tmpdir, **overrides):
    """Create a minimal config dict pointing at a temp workspace root."""
    config = {
        "workspace_root": str(tmpdir),
        "repos": [
            {"url": "git@github.com:test/project-a.git", "path": "code/personal/project-a"},
            {"url": "git@github.com:test/org-1-app.git", "path": "code/org-1/org-1-app"},
            {"url": "git@github.com:test/tax-prep.git", "path": "notebooks/tax-prep"},
            {"url": "git@github.com:test/second-brain.git", "path": "knowledge/second-brain"},
        ],
        "layout": ["studio/productions", "studio/music"],
        "machines": {"test-machine": overrides.get("machine_config", {})},
    }
    config.update({k: v for k, v in overrides.items() if k != "machine_config"})
    return config


def repos_in(config, section):
    """The configured repos in one section."""
    return [r for r in config["repos"] if r["path"].split("/")[0] == section]


def setup_config(tmpdir, config):
    """Write config into a config/ subdirectory and return the config.json path."""
    config_dir = Path(tmpdir) / "config"
    config_dir.mkdir(exist_ok=True)
    config_path = config_dir / "config.json"
    config_path.write_text(json.dumps(config))
    return config_path


def patch_for_init(tmpdir, config):
    """Return a context manager that patches module globals for cmd_init tests.

    Patches CONFIG_DIR and CONFIG_FILE to point inside the temp directory. Global guards (setUpModule) handle shutil.move and
    subprocess.run safety.
    """
    workspace_root = Path(tmpdir)
    config_dir = workspace_root / "config"
    config_file = setup_config(tmpdir, config)

    class _Ctx:
        def __enter__(self):
            self.patches = [
                patch.object(ws, "CONFIG_DIR", config_dir),
                patch.object(ws, "CONFIG_FILE", config_file),
                patch.dict(os.environ, {"WORKSPACE_MACHINE": "test-machine"}),
            ]
            for p in self.patches:
                p.__enter__()
            return self

        def __exit__(self, *args):
            for p in reversed(self.patches):
                p.__exit__(*args)

    return _Ctx()


class SafeTestCase(unittest.TestCase):
    """Base test class that verifies the real project still exists after every test."""

    def tearDown(self):
        assert REAL_PROJECT_ROOT.exists(), (
            f"TEST DESTROYED THE REAL PROJECT at {REAL_PROJECT_ROOT}"
        )


class TestSafety(SafeTestCase):
    """Verify the global safety mechanisms work."""

    def test_shutil_move_blocks_real_workspace(self):
        """shutil.move should raise if src is inside the real workspace."""
        with self.assertRaises(RuntimeError) as ctx:
            shutil.move(str(REAL_PROJECT_ROOT), "/tmp/evil")
        self.assertIn("TEST SAFETY", str(ctx.exception))

    def test_shutil_move_allows_temp(self):
        """shutil.move should work for paths inside temp directories."""
        with TemporaryDirectory() as tmpdir:
            src = Path(tmpdir) / "src"
            dst = Path(tmpdir) / "dst"
            src.mkdir()
            shutil.move(str(src), str(dst))
            self.assertTrue(dst.exists())
            self.assertFalse(src.exists())

    def test_config_paths_redirected_away_from_real_config(self):
        """Module config paths should never point at the user's real config during tests."""
        for path in (ws.CONFIG_DIR, ws.CONFIG_FILE, ws.LOCAL_CONFIG_FILE):
            self.assertFalse(
                str(path).startswith(str(REAL_CONFIG_DIR)),
                f"{path} points at the real config dir",
            )

    def test_os_rename_blocks_real_workspace(self):
        with self.assertRaises(RuntimeError) as ctx:
            os.rename(str(REAL_PROJECT_ROOT), "/tmp/evil")
        self.assertIn("TEST SAFETY", str(ctx.exception))

    def test_move_log_redirected(self):
        self.assertFalse(str(ws.MOVE_LOG).startswith(str(Path.home())))

    def test_subprocess_run_blocks_unpatched(self):
        """subprocess.run should raise if called without a test-level mock."""
        with self.assertRaises(RuntimeError) as ctx:
            subprocess.run(["echo", "hello"])
        self.assertIn("TEST SAFETY", str(ctx.exception))


class TestDefaultConfigDir(SafeTestCase):
    def test_uses_xdg_config_home(self):
        with patch.dict(os.environ, {"XDG_CONFIG_HOME": "/tmp/xdg"}):
            self.assertEqual(ws.default_config_dir(), Path("/tmp/xdg/workspace-manager"))

    def test_falls_back_to_dot_config(self):
        env = {k: v for k, v in os.environ.items() if k != "XDG_CONFIG_HOME"}
        with patch.dict(os.environ, env, clear=True):
            self.assertEqual(ws.default_config_dir(), Path.home() / ".config" / "workspace-manager")

    def test_ignores_relative_xdg_config_home(self):
        with patch.dict(os.environ, {"XDG_CONFIG_HOME": "relative/dir"}):
            self.assertEqual(ws.default_config_dir(), Path.home() / ".config" / "workspace-manager")


class TestGetWorkspaceRoot(SafeTestCase):
    def test_expands_tilde(self):
        config = {"workspace_root": "~/Workspace"}
        result = ws.get_workspace_root(config)
        self.assertEqual(result, Path.home() / "Workspace")

    def test_default_when_missing(self):
        config = {}
        result = ws.get_workspace_root(config)
        self.assertEqual(result, Path.home() / "Workspace")

    def test_absolute_path(self):
        config = {"workspace_root": "/tmp/test-workspace"}
        result = ws.get_workspace_root(config)
        self.assertEqual(result, Path("/tmp/test-workspace"))


class TestGetMachineConfig(SafeTestCase):
    def test_returns_machine_config(self):
        config = {"machines": {"my-machine": {"skip": ["studio"]}}}
        with patch.dict(os.environ, {"WORKSPACE_MACHINE": "my-machine"}):
            result = ws.get_machine_config(config)
        self.assertEqual(result, {"skip": ["studio"]})

    def test_returns_empty_when_no_machine(self):
        config = {}
        result = ws.get_machine_config(config)
        self.assertEqual(result, {})

    def test_returns_empty_when_machine_not_in_list(self):
        config = {"machines": {}}
        with patch.dict(os.environ, {"WORKSPACE_MACHINE": "unknown"}):
            result = ws.get_machine_config(config)
        self.assertEqual(result, {})


class TestInitCreatesDirectories(SafeTestCase):
    def test_creates_top_level_dirs(self):
        with TemporaryDirectory() as tmpdir:
            config = make_config(tmpdir)
            workspace_root = Path(tmpdir)
            args = MagicMock(dry_run=False, config_repo=None, config_url=None)

            with patch_for_init(tmpdir, config), \
                 patch("subprocess.run", return_value=MagicMock(returncode=0)):
                ws.cmd_init(args)

            for d in ws.TOP_LEVEL_DIRS:
                self.assertTrue(
                    (workspace_root / d).exists(),
                    f"{d}/ was not created",
                )

    def test_creates_org_dirs(self):
        with TemporaryDirectory() as tmpdir:
            config = make_config(tmpdir)
            workspace_root = Path(tmpdir)
            args = MagicMock(dry_run=False, config_repo=None, config_url=None)

            with patch_for_init(tmpdir, config), \
                 patch("subprocess.run", return_value=MagicMock(returncode=0)):
                ws.cmd_init(args)

            self.assertTrue((workspace_root / "code" / "personal").exists())
            self.assertTrue((workspace_root / "code" / "org-1").exists())

    def test_creates_layout_folders(self):
        with TemporaryDirectory() as tmpdir:
            config = make_config(tmpdir)
            workspace_root = Path(tmpdir)
            args = MagicMock(dry_run=False, config_repo=None, config_url=None)

            with patch_for_init(tmpdir, config), \
                 patch("subprocess.run", return_value=MagicMock(returncode=0)):
                ws.cmd_init(args)

            self.assertTrue((workspace_root / "studio" / "productions").exists())
            self.assertTrue((workspace_root / "studio" / "music").exists())

    def test_skips_dirs_per_machine_config(self):
        with TemporaryDirectory() as tmpdir:
            config = make_config(tmpdir, machine_config={"skip": ["studio", "notebooks"]})
            workspace_root = Path(tmpdir)
            args = MagicMock(dry_run=False, config_repo=None, config_url=None)

            with patch_for_init(tmpdir, config), \
                 patch("subprocess.run", return_value=MagicMock(returncode=0)):
                ws.cmd_init(args)

            self.assertFalse((workspace_root / "studio").exists())
            self.assertFalse((workspace_root / "notebooks").exists())
            self.assertTrue((workspace_root / "code").exists())

    def test_filters_code_orgs_per_machine(self):
        with TemporaryDirectory() as tmpdir:
            config = make_config(tmpdir, machine_config={"only_orgs": ["org-1"]})
            workspace_root = Path(tmpdir)
            args = MagicMock(dry_run=False, config_repo=None, config_url=None)

            with patch_for_init(tmpdir, config), \
                 patch("subprocess.run", return_value=MagicMock(returncode=0)):
                ws.cmd_init(args)

            self.assertTrue((workspace_root / "code" / "org-1").exists())
            self.assertFalse((workspace_root / "code" / "personal").exists())


class TestCloneRepos(SafeTestCase):
    def test_clones_repos(self):
        with TemporaryDirectory() as tmpdir:
            config = make_config(tmpdir)
            workspace_root = Path(tmpdir)
            mock_run = MagicMock(return_value=MagicMock(returncode=0))

            with patch("subprocess.run", mock_run):
                ws.clone_repos(config, workspace_root, set(), {}, dry_run=False)

            clone_calls = [
                c for c in mock_run.call_args_list
                if c[0][0][0] == "git" and c[0][0][1] == "clone"
            ]
            self.assertEqual(len(clone_calls), 4)

    def test_skips_existing_repos(self):
        with TemporaryDirectory() as tmpdir:
            config = make_config(tmpdir)
            workspace_root = Path(tmpdir)
            (workspace_root / "code" / "personal" / "project-a").mkdir(parents=True)

            mock_run = MagicMock(return_value=MagicMock(returncode=0))

            with patch("subprocess.run", mock_run):
                ws.clone_repos(config, workspace_root, set(), {}, dry_run=False)

            clone_calls = [
                c for c in mock_run.call_args_list
                if c[0][0][0] == "git" and c[0][0][1] == "clone"
            ]
            self.assertEqual(len(clone_calls), 3)

    def test_skips_sections_in_skip_dirs(self):
        with TemporaryDirectory() as tmpdir:
            config = make_config(tmpdir)
            workspace_root = Path(tmpdir)
            mock_run = MagicMock(return_value=MagicMock(returncode=0))

            with patch("subprocess.run", mock_run):
                ws.clone_repos(
                    config, workspace_root, {"notebooks", "knowledge"}, {}, dry_run=False
                )

            clone_calls = [
                c for c in mock_run.call_args_list
                if c[0][0][0] == "git" and c[0][0][1] == "clone"
            ]
            self.assertEqual(len(clone_calls), 2)

    def test_filters_code_repos_by_machine_orgs(self):
        with TemporaryDirectory() as tmpdir:
            config = make_config(tmpdir)
            workspace_root = Path(tmpdir)
            mock_run = MagicMock(return_value=MagicMock(returncode=0))

            with patch("subprocess.run", mock_run):
                ws.clone_repos(
                    config, workspace_root, set(), {"only_orgs": ["org-1"]}, dry_run=False
                )

            clone_calls = [
                c for c in mock_run.call_args_list
                if c[0][0][0] == "git" and c[0][0][1] == "clone"
            ]
            self.assertEqual(len(clone_calls), 3)

    def test_dry_run_does_not_clone(self):
        with TemporaryDirectory() as tmpdir:
            config = make_config(tmpdir)
            workspace_root = Path(tmpdir)
            mock_run = MagicMock()

            with patch("subprocess.run", mock_run):
                ws.clone_repos(config, workspace_root, set(), {}, dry_run=True)

            mock_run.assert_not_called()

    def test_handles_clone_failure(self):
        with TemporaryDirectory() as tmpdir:
            config = make_config(tmpdir)
            workspace_root = Path(tmpdir)
            mock_run = MagicMock(
                return_value=MagicMock(returncode=128, stderr="fatal: repo not found")
            )

            with patch("subprocess.run", mock_run):
                ws.clone_repos(config, workspace_root, set(), {}, dry_run=False)


class TestDryRun(SafeTestCase):
    def test_dry_run_creates_nothing(self):
        with TemporaryDirectory() as tmpdir:
            config = make_config(tmpdir)
            workspace_root = Path(tmpdir)
            args = MagicMock(dry_run=True, config_repo=None, config_url=None)

            with patch_for_init(tmpdir, config):
                ws.cmd_init(args)

            existing = set(p.name for p in workspace_root.iterdir())
            self.assertEqual(existing, {"config"})


class TestConfigInit(SafeTestCase):
    def test_config_init_copies_example(self):
        with TemporaryDirectory() as tmpdir:
            config_dir = Path(tmpdir) / "config"
            templates_dir = Path(tmpdir) / "templates"
            templates_dir.mkdir()
            example_file = templates_dir / "config.example.json"
            example_file.write_text('{"machine": "example"}')

            args = config_args("init", None)

            with patch.object(ws, "CONFIG_DIR", config_dir), \
                 patch.object(ws, "CONFIG_FILE", config_dir / "config.json"), \
                 patch.object(ws, "CONFIG_EXAMPLE", example_file):
                ws.cmd_config(args)

            config_file = config_dir / "config.json"
            self.assertTrue(config_file.exists())
            data = json.loads(config_file.read_text())
            self.assertEqual(data["machine"], "example")

    def test_config_init_uses_packaged_example(self):
        """The example template ships inside the package and is valid JSON."""
        with TemporaryDirectory() as tmpdir:
            config_dir = Path(tmpdir) / "workspace-manager"
            args = config_args("init", None)

            with patch.object(ws, "CONFIG_DIR", config_dir), \
                 patch.object(ws, "CONFIG_FILE", config_dir / "config.json"), \
                 redirect_stdout(io.StringIO()):
                ws.cmd_config(args)

            data = json.loads((config_dir / "config.json").read_text())
            self.assertIn("workspace_root", data)

    def test_config_init_refuses_if_exists(self):
        with TemporaryDirectory() as tmpdir:
            config_dir = Path(tmpdir) / "config"
            config_dir.mkdir()
            config_file = config_dir / "config.json"
            config_file.write_text('{"machine": "existing"}')

            args = config_args("init", None)

            f = io.StringIO()
            with patch.object(ws, "CONFIG_DIR", config_dir), \
                 patch.object(ws, "CONFIG_FILE", config_file), \
                 redirect_stderr(f):
                ws.cmd_config(args)

            self.assertIn("Config ready", f.getvalue())
            self.assertIn("exists ", f.getvalue())
            self.assertEqual(json.loads(config_file.read_text()), {"machine": "existing"})

    def test_init_requires_config(self):
        with TemporaryDirectory() as tmpdir:
            config_file = Path(tmpdir) / "config" / "config.json"
            args = MagicMock(dry_run=False)

            with patch.object(ws, "CONFIG_FILE", config_file), \
                 redirect_stderr(io.StringIO()), \
                 self.assertRaises(SystemExit) as ctx:
                ws.cmd_init(args)

            self.assertEqual(ctx.exception.code, ws.EXIT_CANNOT_RUN)


class TestConfigClone(SafeTestCase):
    def test_config_clone_clones_repo(self):
        with TemporaryDirectory() as tmpdir:
            config_dir = Path(tmpdir) / "config"
            args = config_args("clone", "git@github.com:test/config.git")
            mock_run = MagicMock(return_value=MagicMock(returncode=0))

            with patch.object(ws, "CONFIG_DIR", config_dir), \
                 patch("subprocess.run", mock_run):
                ws.cmd_config(args)

            clone_calls = [
                c for c in mock_run.call_args_list
                if c[0][0][0] == "git" and c[0][0][1] == "clone"
            ]
            self.assertEqual(len(clone_calls), 1)

    def test_config_clone_refuses_if_exists(self):
        with TemporaryDirectory() as tmpdir:
            config_dir = Path(tmpdir) / "config"
            config_dir.mkdir()
            args = config_args("clone", "git@github.com:test/config.git")
            mock_run = MagicMock()

            f = io.StringIO()
            with patch.object(ws, "CONFIG_DIR", config_dir), \
                 patch("subprocess.run", mock_run), \
                 redirect_stderr(f), \
                 self.assertRaises(SystemExit) as ctx:
                ws.cmd_config(args)

            self.assertEqual(ctx.exception.code, ws.EXIT_FAILED)
            mock_run.assert_not_called()
            self.assertIn("already exists", f.getvalue())

    def test_config_clone_failure_exits_1(self):
        with TemporaryDirectory() as tmpdir:
            config_dir = Path(tmpdir) / "config"
            args = config_args("clone", "git@github.com:test/config.git")
            mock_run = MagicMock(return_value=MagicMock(returncode=128, stderr="fatal: repo not found"))

            f = io.StringIO()
            with patch.object(ws, "CONFIG_DIR", config_dir), \
                 patch("subprocess.run", mock_run), \
                 redirect_stderr(f), \
                 self.assertRaises(SystemExit) as ctx:
                ws.cmd_config(args)

            self.assertEqual(ctx.exception.code, ws.EXIT_FAILED)
            self.assertIn("repo not found", f.getvalue())


class TestConfigDownload(SafeTestCase):
    def test_config_download_fetches_file(self):
        with TemporaryDirectory() as tmpdir:
            config_dir = Path(tmpdir) / "config"
            config_file = config_dir / "config.json"
            args = config_args("download", "https://example.com/config.json")

            def fake_download(url, dest):
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text('{"machine": "downloaded"}')
                return True, None

            with patch.object(ws, "CONFIG_DIR", config_dir), \
                 patch.object(ws, "CONFIG_FILE", config_file), \
                 patch.object(ws, "download_url", side_effect=fake_download) as mock_dl:
                ws.cmd_config(args)

            mock_dl.assert_called_once()

    def test_config_download_refuses_if_exists(self):
        with TemporaryDirectory() as tmpdir:
            config_dir = Path(tmpdir) / "config"
            config_dir.mkdir()
            config_file = config_dir / "config.json"
            config_file.write_text("{}")
            args = config_args("download", "https://example.com/config.json")

            f = io.StringIO()
            with patch.object(ws, "CONFIG_DIR", config_dir), \
                 patch.object(ws, "CONFIG_FILE", config_file), \
                 redirect_stderr(f), \
                 self.assertRaises(SystemExit) as ctx:
                ws.cmd_config(args)

            self.assertEqual(ctx.exception.code, ws.EXIT_FAILED)
            self.assertIn("already exists", f.getvalue())

    def test_config_download_failure_exits_1(self):
        with TemporaryDirectory() as tmpdir:
            config_dir = Path(tmpdir) / "config"
            args = config_args("download", "https://example.com/config.json")

            with patch.object(ws, "CONFIG_DIR", config_dir), \
                 patch.object(ws, "CONFIG_FILE", config_dir / "config.json"), \
                 patch.object(ws, "download_url", return_value=(False, "HTTP Error 404")), \
                 redirect_stderr(io.StringIO()), \
                 self.assertRaises(SystemExit) as ctx:
                ws.cmd_config(args)

            self.assertEqual(ctx.exception.code, ws.EXIT_FAILED)


class TestStatus(SafeTestCase):
    def test_status_shows_missing_dirs(self):
        with TemporaryDirectory() as tmpdir:
            config = make_config(tmpdir)
            workspace_root = Path(tmpdir)

            (workspace_root / "code").mkdir()
            (workspace_root / "notebooks").mkdir()

            config_file = setup_config(tmpdir, config)
            config_dir = Path(tmpdir) / "config"
            args = MagicMock(json=False)

            f = io.StringIO()
            with patch.object(ws, "CONFIG_FILE", config_file), \
                 patch.object(ws, "CONFIG_DIR", config_dir), \
                 redirect_stdout(f):
                ws.cmd_status(args)

            output = f.getvalue()
            self.assertIn("missing", next(l for l in output.splitlines() if l.startswith("repos:")))
            self.assertIn("MISSING\n", output)
            self.assertIn("  Clone with: workspace init", output)


class TestPull(SafeTestCase):
    def test_pull_runs_git_pull_on_each_repo(self):
        with TemporaryDirectory() as tmpdir:
            config = make_config(tmpdir)
            workspace_root = Path(tmpdir)

            # Create repo dirs with .git inside
            for repo in config["repos"]:
                repo_path = workspace_root / repo["path"]
                repo_path.mkdir(parents=True, exist_ok=True)
                (repo_path / ".git").mkdir()

            config_file = setup_config(tmpdir, config)
            args = MagicMock(section=None)
            mock_run = MagicMock(return_value=MagicMock(returncode=0, stdout="Already up to date."))

            with patch.object(ws, "CONFIG_FILE", config_file), \
                 patch("subprocess.run", mock_run):
                ws.cmd_pull(args)

            pull_calls = [
                c for c in mock_run.call_args_list
                if "pull" in c[0][0]
            ]
            self.assertEqual(len(pull_calls), 4)

    def test_pull_filters_by_section(self):
        with TemporaryDirectory() as tmpdir:
            config = make_config(tmpdir)
            workspace_root = Path(tmpdir)

            for repo in repos_in(config, "code"):
                repo_path = workspace_root / repo["path"]
                repo_path.mkdir(parents=True, exist_ok=True)
                (repo_path / ".git").mkdir()

            config_file = setup_config(tmpdir, config)
            args = MagicMock(section="code")
            mock_run = MagicMock(return_value=MagicMock(returncode=0, stdout="Already up to date."))

            with patch.object(ws, "CONFIG_FILE", config_file), \
                 patch("subprocess.run", mock_run):
                ws.cmd_pull(args)

            pull_calls = [
                c for c in mock_run.call_args_list
                if "pull" in c[0][0]
            ]
            self.assertEqual(len(pull_calls), 2)

    def test_pull_continues_on_failure_then_exits_1(self):
        with TemporaryDirectory() as tmpdir:
            config = make_config(tmpdir)
            workspace_root = Path(tmpdir)

            # Create all repo dirs with .git
            all_repos = config["repos"]
            for repo in all_repos:
                repo_path = workspace_root / repo["path"]
                repo_path.mkdir(parents=True, exist_ok=True)
                (repo_path / ".git").mkdir()

            config_file = setup_config(tmpdir, config)
            args = MagicMock(section=None)

            # First repo fails, rest succeed
            call_count = [0]
            def mock_run_side_effect(*a, **kw):
                call_count[0] += 1
                if call_count[0] == 1:
                    return MagicMock(returncode=1, stderr="CONFLICT: merge conflict in file.txt")
                return MagicMock(returncode=0, stdout="Already up to date.")

            mock_run = MagicMock(side_effect=mock_run_side_effect)

            f = io.StringIO()
            with patch.object(ws, "CONFIG_FILE", config_file), \
                 patch("subprocess.run", mock_run), \
                 redirect_stderr(f), \
                 self.assertRaises(SystemExit) as ctx:
                ws.cmd_pull(args)

            # Exits with code 1
            self.assertEqual(ctx.exception.code, 1)

            # But still pulled all repos (didn't stop at first failure)
            pull_calls = [
                c for c in mock_run.call_args_list
                if "pull" in c[0][0]
            ]
            self.assertEqual(len(pull_calls), 4)

            # Output mentions the error
            output = f.getvalue()
            self.assertIn("CONFLICT", output)
            self.assertIn("1 failed", output)

    def test_pull_skips_missing_repos(self):
        with TemporaryDirectory() as tmpdir:
            config = make_config(tmpdir)
            config_file = setup_config(tmpdir, config)
            args = MagicMock(section=None)
            mock_run = MagicMock()

            with patch.object(ws, "CONFIG_FILE", config_file), \
                 patch("subprocess.run", mock_run):
                ws.cmd_pull(args)

            mock_run.assert_not_called()


class TestValidate(SafeTestCase):
    def _create_full_workspace(self, tmpdir, config):
        """Helper to create a fully in-sync workspace for validate tests."""
        workspace_root = Path(tmpdir)
        for d in ws.TOP_LEVEL_DIRS:
            (workspace_root / d).mkdir(exist_ok=True)
        (workspace_root / "external-code" / "CLAUDE.md").write_text(ws.EXTERNAL_GUARD)
        for repo in config["repos"]:
            (workspace_root / repo["path"]).mkdir(parents=True, exist_ok=True)
        # Create dotfiles symlink pointing to a real target
        dotfiles_target = workspace_root / "fake-dotfiles"
        dotfiles_target.mkdir()
        (workspace_root / "dotfiles").symlink_to(dotfiles_target)

    def test_validate_passes_when_in_sync(self):
        with TemporaryDirectory() as tmpdir:
            config = make_config(tmpdir)
            config["dotfiles"] = str(Path(tmpdir) / "fake-dotfiles")
            workspace_root = Path(tmpdir)

            self._create_full_workspace(tmpdir, config)

            config_file = setup_config(tmpdir, config)
            args = MagicMock(json=False)

            f = io.StringIO()
            with patch.object(ws, "CONFIG_FILE", config_file), \
                 redirect_stderr(f):
                ws.cmd_validate(args)

            self.assertIn("in sync", f.getvalue())

    def test_validate_reports_missing_dirs_as_errors(self):
        with TemporaryDirectory() as tmpdir:
            config = make_config(tmpdir)
            workspace_root = Path(tmpdir)
            # Create nothing

            config_file = setup_config(tmpdir, config)
            args = MagicMock(json=False)

            f = io.StringIO()
            with patch.object(ws, "CONFIG_FILE", config_file), \
                 redirect_stderr(f), \
                 self.assertRaises(SystemExit) as ctx:
                ws.cmd_validate(args)

            self.assertEqual(ctx.exception.code, 1)
            output = f.getvalue()
            self.assertIn("Errors", output)
            self.assertIn("Missing directory", output)

    def test_validate_warns_on_extra_dirs(self):
        with TemporaryDirectory() as tmpdir:
            config = make_config(tmpdir)
            config["dotfiles"] = str(Path(tmpdir) / "fake-dotfiles")
            workspace_root = Path(tmpdir)

            self._create_full_workspace(tmpdir, config)
            (workspace_root / "code" / "mystery-org").mkdir()

            config_file = setup_config(tmpdir, config)
            args = MagicMock(json=False)

            f = io.StringIO()
            with patch.object(ws, "CONFIG_FILE", config_file), \
                 redirect_stderr(f):
                ws.cmd_validate(args)

            output = f.getvalue()
            self.assertIn("Warnings", output)
            self.assertIn("mystery-org", output)

    def test_validate_warns_but_exits_zero_for_extras_only(self):
        with TemporaryDirectory() as tmpdir:
            config = make_config(tmpdir)
            config["dotfiles"] = str(Path(tmpdir) / "fake-dotfiles")
            workspace_root = Path(tmpdir)

            self._create_full_workspace(tmpdir, config)
            (workspace_root / "code" / "extra-org").mkdir()

            config_file = setup_config(tmpdir, config)
            args = MagicMock(json=False)

            # Should NOT raise SystemExit — warnings only
            f = io.StringIO()
            with patch.object(ws, "CONFIG_FILE", config_file), \
                 redirect_stderr(f):
                ws.cmd_validate(args)

            # If we got here without SystemExit, exit code is 0


class TestErrorHandling(SafeTestCase):
    def test_load_config_fails_on_bad_json(self):
        with TemporaryDirectory() as tmpdir:
            config_file = Path(tmpdir) / "config" / "config.json"
            config_file.parent.mkdir()
            config_file.write_text("{invalid json}")

            f = io.StringIO()
            with patch.object(ws, "CONFIG_FILE", config_file), \
                 redirect_stderr(f), \
                 self.assertRaises(SystemExit) as ctx:
                ws.load_config()

            self.assertEqual(ctx.exception.code, ws.EXIT_CANNOT_RUN)
            self.assertIn("not valid JSON", f.getvalue())

    def test_load_config_fails_on_missing_repo_fields(self):
        with TemporaryDirectory() as tmpdir:
            config_file = Path(tmpdir) / "config" / "config.json"
            config_file.parent.mkdir()
            config_file.write_text(json.dumps({"repos": [{"path": "code/org-1/project"}]}))

            f = io.StringIO()
            with patch.object(ws, "CONFIG_FILE", config_file), \
                 redirect_stderr(f), \
                 self.assertRaises(SystemExit) as ctx:
                ws.load_config()

            self.assertEqual(ctx.exception.code, ws.EXIT_CANNOT_RUN)
            self.assertIn("has no url or path", f.getvalue())

    def test_workspace_root_must_be_absolute(self):
        config = {"workspace_root": "relative/path"}

        f = io.StringIO()
        with redirect_stderr(f), \
             self.assertRaises(SystemExit) as ctx:
            ws.get_workspace_root(config)

        self.assertEqual(ctx.exception.code, ws.EXIT_CANNOT_RUN)
        self.assertIn("absolute path", f.getvalue())

    def test_pull_rejects_invalid_section(self):
        with TemporaryDirectory() as tmpdir:
            config = make_config(tmpdir)
            config_file = setup_config(tmpdir, config)
            args = MagicMock(section="invalid-section")

            f = io.StringIO()
            with patch.object(ws, "CONFIG_FILE", config_file), \
                 redirect_stderr(f), \
                 self.assertRaises(SystemExit) as ctx:
                ws.cmd_pull(args)

            self.assertEqual(ctx.exception.code, ws.EXIT_CANNOT_RUN)
            self.assertIn("Unknown section", f.getvalue())



class TestHelp(SafeTestCase):
    """Help pages follow the command-line-interface bundle's style guide."""

    LISTING_SECTIONS = {"CORE COMMANDS", "CONFIGURATION", "REORGANIZE", "GETTING STARTED", "FLAGS",
                        "CREATE A CONFIG", "VIEW AND EDIT", "REPOS"}

    def run_main(self, argv):
        f = io.StringIO()
        with redirect_stdout(f), self.assertRaises(SystemExit) as ctx:
            ws.main(argv)
        return f.getvalue(), ctx.exception.code

    def listed_names(self, page, sections):
        """Names in the given sections of a help page, e.g. 'pull' or 'clone'."""
        names, section = [], None
        for line in page.splitlines():
            if line and not line.startswith(" "):
                section = line
            elif section in sections and line.startswith("  "):
                names.append(line.split()[0])
        return names

    def test_bare_command_prints_top_level_help(self):
        f = io.StringIO()
        with redirect_stdout(f):
            ws.main([])
        output = f.getvalue()
        self.assertTrue(output.startswith(ws.TAGLINE))
        self.assertIn("USAGE\n  workspace <command> [args]\n", output)

    def test_no_argparse_boilerplate(self):
        for argv in (["--help"], ["pull", "--help"], ["config", "--help"]):
            output, _ = self.run_main(argv)
            self.assertNotIn("positional arguments", output)
            self.assertNotIn("{", output)
            self.assertNotIn("usage:", output)

    def test_top_level_lists_exactly_the_real_commands(self):
        _, commands = ws.build_parser()
        listed = self.listed_names(ws.HELP[None], {"CORE COMMANDS", "CONFIGURATION", "REORGANIZE", "GETTING STARTED"})
        self.assertEqual(sorted(listed), sorted(commands))

    def test_config_page_lists_exactly_the_real_actions(self):
        parser, commands = ws.build_parser()
        action = next(a for a in commands["config"]._actions if a.dest == "config_action")
        listed = self.listed_names(ws.HELP["config"], {"CREATE A CONFIG", "VIEW AND EDIT", "REPOS"})
        self.assertEqual(sorted(listed), sorted(action.choices))

    def test_every_command_page_has_usage_and_exit_codes(self):
        _, commands = ws.build_parser()
        for name in commands:
            page = ws.HELP[name]
            self.assertIn(f"USAGE\n  {ws.USAGE[name]}\n", page, name)
            self.assertIn("EXIT CODES\n  0 ", page, name)
            self.assertNotIn("LEARN MORE", page, name)

    def test_descriptions_share_one_column(self):
        for name, page in ws.HELP.items():
            columns, section = set(), None
            for line in page.splitlines():
                if line and not line.startswith(" "):
                    section = line
                elif section in self.LISTING_SECTIONS and line.startswith("  "):
                    head, _, desc = line[2:].partition("  ")
                    columns.add(len(line) - len(desc.lstrip()))
            self.assertEqual(len(columns), 1, f"{name}: description columns {columns}")

    def test_help_command_matches_dash_dash_help(self):
        _, commands = ws.build_parser()
        for name in commands:
            f = io.StringIO()
            with redirect_stdout(f):
                ws.main(["help", name])
            dash_help, code = self.run_main([name, "--help"])
            self.assertEqual(f.getvalue(), dash_help, name)
            self.assertEqual(code, 0)

    def test_version(self):
        output, code = self.run_main(["--version"])
        self.assertEqual(code, 0)
        self.assertTrue(output.startswith("workspace "))

    def test_unknown_command_exits_2(self):
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()), \
             self.assertRaises(SystemExit) as ctx:
            ws.main(["bogus"])
        self.assertEqual(ctx.exception.code, 2)

    def test_init_short_dry_run_flag(self):
        parser, _ = ws.build_parser()
        self.assertTrue(parser.parse_args(["init", "-n"]).dry_run)
        self.assertTrue(parser.parse_args(["init", "--dry-run"]).dry_run)



class TestInitExitCodes(SafeTestCase):
    def test_init_exits_1_when_a_clone_fails(self):
        with TemporaryDirectory() as tmpdir:
            config = make_config(tmpdir)
            args = MagicMock(dry_run=False)
            f = io.StringIO()
            with patch_for_init(tmpdir, config), \
                 patch("subprocess.run", return_value=MagicMock(returncode=128, stderr="fatal: nope")), \
                 redirect_stderr(f), \
                 self.assertRaises(SystemExit) as ctx:
                ws.cmd_init(args)
            self.assertEqual(ctx.exception.code, ws.EXIT_FAILED)
            self.assertIn("4 repos failed to clone", f.getvalue())

    def test_init_exits_0_when_clones_succeed(self):
        with TemporaryDirectory() as tmpdir:
            config = make_config(tmpdir)
            args = MagicMock(dry_run=False)
            with patch_for_init(tmpdir, config), \
                 patch("subprocess.run", return_value=MagicMock(returncode=0)), \
                 redirect_stderr(io.StringIO()):
                ws.cmd_init(args)  # no SystemExit


class TestMessages(SafeTestCase):
    """Every refusal: right exit code, stderr only, and the shape output-patterns asks for.

    One row per message a command can produce. A message missing from this
    battery is a message nothing checks.
    """

    def run_cli(self, argv, config=None, config_dir_exists=False):
        """Run main() against an isolated config dir; return (code, stdout, stderr)."""
        with TemporaryDirectory() as tmpdir:
            config_dir = Path(tmpdir) / "workspace-manager"
            if config is not None or config_dir_exists:
                config_dir.mkdir()
            if config is not None:
                text = config if isinstance(config, str) else json.dumps(config)
                (config_dir / "config.json").write_text(text)
            out, err = io.StringIO(), io.StringIO()
            code = 0
            with patch.object(ws, "CONFIG_DIR", config_dir), \
                 patch.object(ws, "CONFIG_FILE", config_dir / "config.json"), \
                 redirect_stdout(out), redirect_stderr(err):
                try:
                    ws.main(argv)
                except SystemExit as e:
                    code = e.code
            return code, out.getvalue(), err.getvalue()

    def assert_shape(self, message, label):
        self.assertTrue(message, f"{label}: printed nothing")
        lines = message.rstrip("\n").splitlines()
        self.assertFalse(lines[0].startswith(" "), f"{label}: heading is indented")
        self.assertNotIn("`", message, f"{label}: backticks")
        self.assertFalse(lines[0].startswith("workspace:"), f"{label}: tool-name prefix")
        for i, line in enumerate(lines):
            if line.endswith(":") and not line.startswith(" "):
                self.assertLess(i + 1, len(lines), f"{label}: lead-in with no command")
                for offered in lines[i + 1:]:
                    if not offered.startswith("  "):
                        break
                    self.assert_runs(offered, label)

    def assert_runs(self, line, label):
        """Feed a command a message offers back through the tool's parser."""
        self.assertTrue(line.startswith("  workspace "), f"{label}: command not indented: {line!r}")
        argv = [re.sub(r"<[^>]+>", "x", word) for word in line.split()[1:]]
        _, commands = ws.build_parser()
        if not argv[0].startswith("-"):
            self.assertIn(argv[0], commands, f"{label}: offers unknown command {argv[0]}")
        if "--help" in argv:
            code, _, _ = self.run_cli(argv)
            self.assertEqual(code, 0, f"{label}: {line.strip()} does not run")
        else:
            parser, _ = ws.build_parser()
            parser.parse_args(argv)  # raises SystemExit(2) if the offered command is wrong

    def test_refusals(self):
        valid = {"workspace_root": "/tmp/nonexistent-workspace-for-tests"}
        cases = [
            # (label, argv, config, config_dir_exists, expected exit code)
            ("status, no config", ["status"], None, False, ws.EXIT_CANNOT_RUN),
            ("pull, no config", ["pull"], None, False, ws.EXIT_CANNOT_RUN),
            ("validate, no config", ["validate"], None, False, ws.EXIT_CANNOT_RUN),
            ("init, no config", ["init"], None, False, ws.EXIT_CANNOT_RUN),
            ("config show, no config", ["config", "show"], None, False, ws.EXIT_CANNOT_RUN),
            ("config edit, no config", ["config", "edit"], None, False, ws.EXIT_CANNOT_RUN),
            ("invalid JSON", ["status"], "{bad", False, ws.EXIT_CANNOT_RUN),
            ("repo without url", ["status"], {"repos": [{"path": "code/x/y"}]}, False, ws.EXIT_CANNOT_RUN),
            ("relative workspace_root", ["status"], {"workspace_root": "relative"}, False, ws.EXIT_CANNOT_RUN),
            ("unknown section", ["pull", "nope"], valid, False, ws.EXIT_CANNOT_RUN),
            ("unknown command", ["bogus"], None, False, ws.EXIT_CANNOT_RUN),
            ("unknown flag", ["init", "--bogus"], None, False, ws.EXIT_CANNOT_RUN),
            ("clone without url", ["config", "clone"], None, False, ws.EXIT_CANNOT_RUN),
            ("download without url", ["config", "download"], None, False, ws.EXIT_CANNOT_RUN),
            ("clone over existing", ["config", "clone", "git@x:y.git"], None, True, ws.EXIT_FAILED),
            ("download over existing", ["config", "download", "https://x/c.json"], valid, False, ws.EXIT_FAILED),
            ("toolkits repos", ["status"],
             {"toolkits": {"repos": [{"url": "u", "path": "toolkits/t"}]}}, False, ws.EXIT_CANNOT_RUN),
            ("unknown external mode", ["status"],
             {"repos": [{"url": "u", "path": "external-code/x", "mode": "fork"}]},
             False, ws.EXIT_CANNOT_RUN),
            ("code repo without an org", ["status"],
             {"repos": [{"url": "u", "path": "code/x"}]}, False, ws.EXIT_CANNOT_RUN),
            ("repo outside the repo sections", ["status"],
             {"repos": [{"url": "u", "path": "studio/x"}]}, False, ws.EXIT_CANNOT_RUN),
            ("layout folder outside the workspace", ["status"],
             {"layout": ["../elsewhere"]}, False, ws.EXIT_CANNOT_RUN),
            ("mode on a repo outside external-code/", ["status"],
             {"repos": [{"url": "u", "path": "code/p/x", "mode": "read"}]}, False, ws.EXIT_CANNOT_RUN),
            ("add without url", ["config", "add"], valid, False, ws.EXIT_CANNOT_RUN),
            ("add needs a path", ["config", "add", "git@x:you/app.git"], valid, False, ws.EXIT_CANNOT_RUN),
            ("add outside the repo sections", ["config", "add", "u", "--path", "tmp/app"], valid, False,
             ws.EXIT_CANNOT_RUN),
            ("add code repo without org", ["config", "add", "u", "--path", "code/app"], valid, False,
             ws.EXIT_CANNOT_RUN),
            ("add with .. in path", ["config", "add", "u", "--path", "code/p/../../x"], valid, False,
             ws.EXIT_CANNOT_RUN),
            ("mode on a code repo", ["config", "add", "u", "--path", "code/p/app", "--mode", "read"], valid,
             False, ws.EXIT_CANNOT_RUN),
            ("upstream without contrib", ["config", "add", "u", "--mode", "read", "--upstream", "v"], valid,
             False, ws.EXIT_CANNOT_RUN),
            ("unknown mode value", ["config", "add", "u", "--mode", "fork"], valid, False, ws.EXIT_CANNOT_RUN),
            ("add flag on another action", ["config", "show", "--mode", "read"], valid, False,
             ws.EXIT_CANNOT_RUN),
            ("path taken by another repo", ["config", "add", "u2", "--path", "code/p/app"],
             dict(valid, repos=[{"url": "u", "path": "code/p/app"}]), False, ws.EXIT_FAILED),
            ("repo already at another path", ["config", "add", "u", "--path", "code/p/other"],
             dict(valid, repos=[{"url": "u", "path": "code/p/app"}]), False, ws.EXIT_FAILED),
            ("remove without path", ["config", "remove"], valid, False, ws.EXIT_CANNOT_RUN),
            ("scan, no config", ["scan"], None, False, ws.EXIT_CANNOT_RUN),
            ("config in an older shape", ["status"], {"code": {"repos": []}}, False, ws.EXIT_CANNOT_RUN),
            ("config from a newer version", ["status"], {"schema_version": 99}, False, ws.EXIT_CANNOT_RUN),
            ("schema_version not a number", ["status"], {"schema_version": "1"}, False, ws.EXIT_CANNOT_RUN),
            ("machine names an org no repo uses", ["status"],
             dict(valid, repos=[{"url": "u", "path": "code/p/app"}],
                  machines={"m": {"skip_orgs": ["typo"]}}), False, ws.EXIT_CANNOT_RUN),
        ]
        for label, argv, config, dir_exists, expected in cases:
            with self.subTest(label):
                code, out, err = self.run_cli(argv, config, dir_exists)
                self.assertEqual(code, expected, f"{label}: exit code")
                self.assertEqual(out, "", f"{label}: refusal leaked to stdout")
                self.assert_shape(err, label)

    def test_config_edit_refusals(self):
        valid = {"workspace_root": "/tmp/nonexistent-workspace-for-tests"}
        cases = [
            ("editor not installed", FileNotFoundError(), ws.EXIT_CANNOT_RUN),
            ("editor failed", MagicMock(returncode=1), ws.EXIT_FAILED),
        ]
        for label, result, expected in cases:
            with self.subTest(label):
                run = MagicMock(side_effect=result) if isinstance(result, Exception) else MagicMock(return_value=result)
                with patch.object(ws.subprocess, "run", run), patch.dict(os.environ, {"EDITOR": "no-such-editor"}):
                    code, out, err = self.run_cli(["config", "edit"], valid)
                self.assertEqual(code, expected, f"{label}: exit code")
                self.assertEqual(out, "", f"{label}: refusal leaked to stdout")
                self.assert_shape(err, label)
                self.assertIn("no-such-editor", err)

    def test_config_edit_succeeds_when_the_editor_does(self):
        run = MagicMock(return_value=MagicMock(returncode=0))
        with patch.object(ws.subprocess, "run", run):
            code, out, err = self.run_cli(["config", "edit"], {"workspace_root": "/tmp/x"})
        self.assertEqual((code, out, err), (0, "", ""))

    def test_config_init_report_shape(self):
        for label, config in (("fresh", None), ("re-run", {"machine": "m"})):
            with self.subTest(label):
                code, out, err = self.run_cli(["config", "init"], config)
                self.assertEqual(code, 0)
                self.assertEqual(out, "")
                self.assertTrue(err.startswith("Config ready\n"), err)
                self.assert_shape(err, label)

    def test_subcommand_errors_name_the_subcommand(self):
        _, commands = ws.build_parser()
        for name, sub in commands.items():
            self.assertEqual(sub.prog, f"workspace {name}")

    def test_exit_codes_are_distinct(self):
        codes = [ws.EXIT_OK, ws.EXIT_FAILED, ws.EXIT_CANNOT_RUN]
        self.assertEqual(len(set(codes)), len(codes))



class TestExternalCode(SafeTestCase):
    """external-code/ repos: modes, remotes, and the guard (ADR-0005, ADR-0006)."""

    def external_config(self, tmpdir, *repos):
        config = make_config(tmpdir)
        config["repos"] = config["repos"] + list(repos)
        return config

    def git_calls(self, mock_run, *words):
        """The git commands run, as argv lists, that contain all of the given words."""
        return [c[0][0] for c in mock_run.call_args_list if all(w in c[0][0] for w in words)]

    def clone(self, tmpdir, *repos):
        config = self.external_config(tmpdir, *repos)
        mock_run = MagicMock(return_value=MagicMock(returncode=0))
        with patch("subprocess.run", mock_run), redirect_stderr(io.StringIO()):
            failed = ws.clone_repos(config, Path(tmpdir), {"code", "notebooks", "knowledge"}, {}, dry_run=False)
        return failed, mock_run

    def test_layout_has_external_code_and_no_toolkits(self):
        self.assertIn("external-code", ws.TOP_LEVEL_DIRS)
        self.assertIn("external-code", ws.REPO_SECTIONS)
        self.assertNotIn("toolkits", ws.TOP_LEVEL_DIRS)
        self.assertNotIn("toolkits", ws.REPO_SECTIONS)

    def test_read_and_use_disable_push(self):
        for mode in ("read", "use"):
            with self.subTest(mode), TemporaryDirectory() as tmpdir:
                failed, mock_run = self.clone(
                    tmpdir, {"url": "https://x/lib.git", "path": "external-code/lib", "mode": mode})
                self.assertEqual(failed, 0)
                path = str(Path(tmpdir) / "external-code" / "lib")
                self.assertIn(
                    ["git", "-C", path, "remote", "set-url", "--push", "origin", ws.PUSH_DISABLED],
                    self.git_calls(mock_run, "set-url"))

    def test_mode_defaults_to_read(self):
        with TemporaryDirectory() as tmpdir:
            _, mock_run = self.clone(tmpdir, {"url": "https://x/lib.git", "path": "external-code/lib"})
            self.assertEqual(len(self.git_calls(mock_run, "set-url", "--push")), 1)

    def test_contrib_adds_upstream_and_only_origin_can_be_pushed(self):
        with TemporaryDirectory() as tmpdir:
            _, mock_run = self.clone(tmpdir, {
                "url": "git@x:you/tool.git", "upstream": "https://x/them/tool.git",
                "path": "external-code/tool-fork", "mode": "contrib"})
            path = str(Path(tmpdir) / "external-code" / "tool-fork")
            self.assertEqual(
                self.git_calls(mock_run, "remote", "add"),
                [["git", "-C", path, "remote", "add", "upstream", "https://x/them/tool.git"]])
            self.assertEqual(
                self.git_calls(mock_run, "set-url"),
                [["git", "-C", path, "remote", "set-url", "--push", "upstream", ws.PUSH_DISABLED]])

    def test_contrib_without_upstream_only_clones(self):
        with TemporaryDirectory() as tmpdir:
            _, mock_run = self.clone(tmpdir, {"url": "git@x:you/tool.git", "path": "external-code/tool", "mode": "contrib"})
            self.assertEqual(len(mock_run.call_args_list), 1)

    def test_remote_setup_failure_counts_as_failed(self):
        with TemporaryDirectory() as tmpdir:
            config = self.external_config(tmpdir, {"url": "https://x/lib.git", "path": "external-code/lib"})
            results = [MagicMock(returncode=0), MagicMock(returncode=1, stderr="fatal: no such remote")]
            mock_run = MagicMock(side_effect=results)
            with patch("subprocess.run", mock_run), redirect_stderr(io.StringIO()):
                failed = ws.clone_repos(config, Path(tmpdir), {"code", "notebooks", "knowledge"}, {}, dry_run=False)
            self.assertEqual(failed, 1)

    def test_existing_clones_are_not_recloned_but_get_their_remotes(self):
        with TemporaryDirectory() as tmpdir:
            (Path(tmpdir) / "external-code" / "lib").mkdir(parents=True)
            _, mock_run = self.clone(tmpdir, {"url": "https://x/lib.git", "path": "external-code/lib"})
            self.assertEqual(self.git_calls(mock_run, "clone"), [])
            self.assertEqual(len(self.git_calls(mock_run, "set-url", "--push", "origin")), 1)

    def test_init_writes_guard(self):
        with TemporaryDirectory() as tmpdir:
            config = make_config(tmpdir)
            with patch_for_init(tmpdir, config), \
                 patch("subprocess.run", return_value=MagicMock(returncode=0)), \
                 redirect_stderr(io.StringIO()):
                ws.cmd_init(MagicMock(dry_run=False))
            guard = Path(tmpdir) / "external-code" / "CLAUDE.md"
            self.assertEqual(guard.read_text(), ws.EXTERNAL_GUARD)

    def test_init_keeps_an_existing_guard(self):
        with TemporaryDirectory() as tmpdir:
            guard = Path(tmpdir) / "external-code" / "CLAUDE.md"
            guard.parent.mkdir()
            guard.write_text("my own rules")
            config = make_config(tmpdir)
            with patch_for_init(tmpdir, config), \
                 patch("subprocess.run", return_value=MagicMock(returncode=0)), \
                 redirect_stderr(io.StringIO()):
                ws.cmd_init(MagicMock(dry_run=False))
            self.assertEqual(guard.read_text(), "my own rules")

    def test_init_skips_guard_when_external_code_is_skipped(self):
        with TemporaryDirectory() as tmpdir:
            config = make_config(tmpdir, machine_config={"skip": ["external-code"]})
            with patch_for_init(tmpdir, config), \
                 patch("subprocess.run", return_value=MagicMock(returncode=0)), \
                 redirect_stderr(io.StringIO()):
                ws.cmd_init(MagicMock(dry_run=False))
            self.assertFalse((Path(tmpdir) / "external-code").exists())

    def test_pull_fetches_upstream_for_contrib(self):
        with TemporaryDirectory() as tmpdir:
            config = self.external_config(tmpdir, {
                "url": "git@x:you/tool.git", "upstream": "https://x/them/tool.git",
                "path": "external-code/tool-fork", "mode": "contrib"})
            (Path(tmpdir) / "external-code" / "tool-fork" / ".git").mkdir(parents=True)
            config_file = setup_config(tmpdir, config)
            mock_run = MagicMock(return_value=MagicMock(returncode=0, stdout="Already up to date."))
            with patch.object(ws, "CONFIG_FILE", config_file), \
                 patch("subprocess.run", mock_run), \
                 redirect_stderr(io.StringIO()):
                ws.cmd_pull(MagicMock(section="external-code"))
            self.assertEqual(len(self.git_calls(mock_run, "pull")), 1)
            self.assertEqual(len(self.git_calls(mock_run, "fetch", "upstream")), 1)

    def test_empty_toolkits_section_is_ignored(self):
        with TemporaryDirectory() as tmpdir:
            config_file = Path(tmpdir) / "config.json"
            config_file.write_text(json.dumps({"toolkits": {"repos": []}}))
            with patch.object(ws, "CONFIG_FILE", config_file):
                ws.load_config()  # no SystemExit

    def test_validate_warns_when_guard_is_missing(self):
        with TemporaryDirectory() as tmpdir:
            config = make_config(tmpdir)
            config["dotfiles"] = str(Path(tmpdir) / "fake-dotfiles")
            TestValidate._create_full_workspace(self, tmpdir, config)
            (Path(tmpdir) / "external-code" / "CLAUDE.md").unlink()
            config_file = setup_config(tmpdir, config)
            f = io.StringIO()
            with patch.object(ws, "CONFIG_FILE", config_file), redirect_stderr(f):
                ws.cmd_validate(MagicMock(json=False))  # warnings only: no SystemExit
            self.assertIn("Missing external-code/CLAUDE.md", f.getvalue())


def load_find_old_path():
    path = Path(__file__).resolve().parent.parent / "plugins/workspace/scripts/find-old-path.py"
    spec = importlib.util.spec_from_file_location("find_old_path", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestFindOldPath(SafeTestCase):
    """The skill's search for a moved folder's old path outside it (ADR-0018, layer 2)."""

    def setUp(self):
        self._tmp = TemporaryDirectory()
        self.home = Path(self._tmp.name)
        self.old = self.home / "Work Space/code/org-1/app"
        self.new = self.home / "Work Space/code/org-2/app"
        self.fop = load_find_old_path()

    def tearDown(self):
        self._tmp.cleanup()
        super().tearDown()

    def put(self, rel, data):
        path = self.home / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data if isinstance(data, bytes) else data.encode())

    def run_search(self, *extra):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(self.fop.main([str(self.old), "--new", str(self.new), "--home", str(self.home),
                                            "--no-crontab", "--json", *extra]), 0)
        data = json.loads(out.getvalue())
        return {h["file"].replace(str(self.home) + "/", ""): h for g in data["groups"] for h in g["hits"]}

    def test_finds_every_form_of_the_path_where_tools_keep_state(self):
        dashed = str(self.old).replace("/", "-").replace(".", "-")
        self.put(".config/tool/state.json", '{"recent": "%s"}' % self.old)
        self.put("Library/Application Support/Editor/storage.json",
                 "file://" + str(self.old).replace(" ", "%20"))
        self.put(".agent/projects/%s/session.jsonl" % dashed, "{}")
        self.put(".toolrc", "cd ~" + str(self.old)[len(str(self.home)):])
        self.put(".local/share/tool/db", b"\0\0binary " + str(self.old).encode())
        self.put(".local/state/tool/escaped.json", str(self.old).replace("/", "\\/"))
        hits = self.run_search()
        self.assertEqual(hits[".config/tool/state.json"]["form"], "path")
        self.assertEqual(hits["Library/Application Support/Editor/storage.json"]["form"], "file URL")
        self.assertEqual(hits[".agent/projects/" + dashed]["where"], "name")
        self.assertEqual(hits[".toolrc"]["form"], "~ path")
        self.assertTrue(hits[".local/share/tool/db"]["binary"])
        self.assertEqual(hits[".local/state/tool/escaped.json"]["form"], "JSON-escaped")

    def test_skips_caches_logs_and_the_folders_themselves(self):
        for rel in (".cache/x", ".npm/x", "Library/Application Support/App/logs/x",
                    "Work Space/code/org-1/app/notes.md", "Work Space/code/org-2/app/notes.md"):
            self.put(rel, str(self.old))
        self.assertEqual(self.run_search(), {})

    def test_crontab(self):
        with patch.object(self.fop.subprocess, "run", return_value=MagicMock(returncode=0, stdout=b"* * * * * " + str(self.old).encode())):
            hits, _ = self.fop.search(self.old, self.home, [self.old])
        self.assertEqual(hits, [{"file": "crontab", "form": "path", "where": "content", "binary": False}])

    def test_skips_the_folders_even_inside_a_searched_place(self):
        self.old = self.home / ".local/share/tool-old"
        self.new = self.home / ".local/share/tool-new"
        self.put(".local/share/tool-old/notes.md", str(self.old))
        self.put(".local/share/tool-new/notes.md", str(self.old))
        self.put(".local/share/other/state", str(self.old))
        self.assertEqual(set(self.run_search()), {".local/share/other/state"})

    def test_refuses_a_relative_path(self):
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as cm:
            self.fop.main(["code/org-1/app", "--home", str(self.home), "--no-crontab"])
        self.assertEqual(cm.exception.code, 2)

    def test_never_writes(self):
        self.put(".config/tool/state.json", str(self.old))
        before = {p: p.stat().st_mtime_ns for p in self.home.rglob("*")}
        self.run_search()
        self.assertEqual(before, {p: p.stat().st_mtime_ns for p in self.home.rglob("*")})


class TestPlugin(SafeTestCase):
    """The Claude Code plugin: manifests that agree, and skills that only offer real commands."""

    REPO = Path(__file__).resolve().parent.parent

    def skills(self):
        return sorted((self.REPO / "plugins/workspace/skills").glob("*/SKILL.md"))

    def test_marketplace_lists_the_plugin_under_its_own_name(self):
        market = json.loads((self.REPO / ".claude-plugin/marketplace.json").read_text())
        entry = market["plugins"][0]
        plugin_dir = self.REPO / entry["source"]
        manifest = json.loads((plugin_dir / ".claude-plugin/plugin.json").read_text())
        self.assertEqual(entry["name"], manifest["name"])
        self.assertTrue(entry["source"].startswith("./"))

    def test_every_skill_has_a_name_and_description(self):
        self.assertTrue(self.skills())
        for skill in self.skills():
            with self.subTest(skill.parent.name):
                text = skill.read_text()
                self.assertTrue(text.startswith("---\n"))
                front = text.split("---\n")[1]
                self.assertIn(f"name: {skill.parent.name}\n", front)
                self.assertRegex(front, r"\ndescription: \S")

    def test_skills_only_offer_commands_that_parse(self):
        parser, subcommands = ws.build_parser()
        for skill in self.skills():
            commands = re.findall(r"`(workspace [^`]+)`|^(workspace .+)$", skill.read_text(), re.M)
            commands = [a or b for a, b in commands]
            self.assertTrue(commands)
            for command in commands:
                with self.subTest(command):
                    argv = re.sub(r"\[([^]]*)\]", lambda m: m.group(1).split()[0], command)
                    argv = re.sub(r"<[^>]+>", "x", argv).split()[1:]
                    if len(argv) == 1:  # a mention of the command, not a full command line
                        self.assertIn(argv[0], subcommands)
                        continue
                    with redirect_stderr(io.StringIO()):
                        parser.parse_args(argv)


class TestExampleConfig(SafeTestCase):
    def test_packaged_example_loads(self):
        """The example config that config init copies must pass load_config."""
        with TemporaryDirectory() as tmpdir:
            config_file = Path(tmpdir) / "config.json"
            config_file.write_text(ws.CONFIG_EXAMPLE.read_text())
            with patch.object(ws, "CONFIG_FILE", config_file), redirect_stderr(io.StringIO()):
                config = ws.load_config()
            self.assertNotIn("toolkits", config)
            modes = {r.get("mode") for r in repos_in(config, "external-code")}
            self.assertEqual(modes, set(ws.EXTERNAL_MODES))



def fake_git_remotes(urls):
    """A subprocess.run stand-in that answers git remote get-url origin from {path: url}."""
    def run(cmd, **kwargs):
        url = urls.get(cmd[2])
        return MagicMock(returncode=0 if url else 2, stdout=(url or "") + "\n", stderr="")
    return MagicMock(side_effect=run)


class ConfigFileTestCase(SafeTestCase):
    """Runs commands against a config.json in a temp dir whose workspace root is that dir."""

    def setUp(self):
        self._tmp = TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.config_dir = self.root / "config"
        self.config_dir.mkdir()
        self.config_file = self.config_dir / "config.json"
        self.write({"workspace_root": str(self.root), "repos": []})
        self.patches = [patch.object(ws, "CONFIG_DIR", self.config_dir),
                        patch.object(ws, "CONFIG_FILE", self.config_file),
                        patch.object(ws, "LOCAL_CONFIG_FILE", self.config_dir / "config.local.json"),
                        patch.dict(os.environ, {"WORKSPACE_MACHINE": "m"})]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self._tmp.cleanup()
        super().tearDown()

    def write(self, config):
        self.config_file.write_text(json.dumps(config, indent=2) + "\n")

    def read(self):
        return json.loads(self.config_file.read_text())

    def clone_on_disk(self, path):
        (self.root / path / ".git").mkdir(parents=True)

    def run_cli(self, argv, remotes=None):
        out, err = io.StringIO(), io.StringIO()
        code = 0
        with patch("subprocess.run", fake_git_remotes(remotes or {})), \
             redirect_stdout(out), redirect_stderr(err):
            try:
                ws.main(argv)
            except SystemExit as e:
                code = e.code
        return code, out.getvalue(), err.getvalue()


class TestDotfiles(ConfigFileTestCase):
    """The dotfiles link is managed only when config sets dotfiles."""

    def test_without_dotfiles_there_is_no_link_and_nothing_to_report(self):
        self.write({"workspace_root": str(self.root)})
        _, out, _ = self.run_cli(["validate", "--json"])
        report = json.loads(out)
        self.assertFalse(any("dotfiles" in m for m in report["errors"] + report["warnings"]), report)
        with redirect_stderr(io.StringIO()):
            ws.cmd_init(MagicMock(dry_run=False))
        self.assertFalse((self.root / "dotfiles").is_symlink())

    def test_with_dotfiles_a_missing_link_is_an_error(self):
        self.write({"workspace_root": str(self.root), "dotfiles": str(self.root / "dots")})
        _, out, _ = self.run_cli(["validate", "--json"])
        self.assertIn("Missing dotfiles symlink", json.loads(out)["errors"])


class TestConfigAdd(ConfigFileTestCase):
    def test_adds_a_code_repo_at_the_given_path(self):
        code, out, err = self.run_cli(["config", "add", "git@x:you/app.git", "--path", "code/personal/app"])
        self.assertEqual(code, 0)
        self.assertEqual(out, "")
        self.assertEqual(repos_in(self.read(), "code"), [{"url": "git@x:you/app.git", "path": "code/personal/app"}])
        self.assertTrue(err.startswith("Repo in config\n  added "), err)
        self.assertIn("workspace init", err)

    def test_a_new_org_needs_only_the_repo(self):
        code, _, _ = self.run_cli(["config", "add", "git@x:org/app.git", "--path", "code/org-9/app"])
        self.assertEqual(code, 0)
        self.assertNotIn("code", self.read())
        self.assertEqual(ws.config_orgs(self.read()), ["org-9"])

    def test_mode_puts_it_in_external_code(self):
        code, _, _ = self.run_cli(["config", "add", "https://x/them/lib.git", "--mode", "read"])
        self.assertEqual(code, 0)
        self.assertEqual(repos_in(self.read(), "external-code"),
                         [{"url": "https://x/them/lib.git", "path": "external-code/lib", "mode": "read"}])

    def test_contrib_with_upstream(self):
        self.run_cli(["config", "add", "git@x:you/tool.git", "--path", "external-code/tool-fork",
                      "--mode", "contrib", "--upstream", "https://x/them/tool.git"])
        self.assertEqual(repos_in(self.read(), "external-code"), [{
            "url": "git@x:you/tool.git", "upstream": "https://x/them/tool.git",
            "path": "external-code/tool-fork", "mode": "contrib"}])

    def test_external_path_without_mode_defaults_to_read(self):
        self.run_cli(["config", "add", "https://x/them/lib.git", "--path", "external-code/lib"])
        self.assertEqual(repos_in(self.read(), "external-code")[0]["mode"], "read")

    def test_infers_the_path_of_a_clone_already_on_disk(self):
        self.clone_on_disk("code/personal/app")
        path = str(self.root / "code/personal/app")
        code, _, err = self.run_cli(["config", "add", "git@x:you/app.git"], remotes={path: "git@x:you/app.git"})
        self.assertEqual(code, 0)
        self.assertEqual(repos_in(self.read(), "code"), [{"url": "git@x:you/app.git", "path": "code/personal/app"}])
        self.assertIn("workspace status", err)

    def test_already_present_is_a_report_and_changes_nothing(self):
        self.run_cli(["config", "add", "git@x:you/app.git", "--path", "code/personal/app"])
        before = self.config_file.read_bytes()
        code, _, err = self.run_cli(["config", "add", "git@x:you/app.git", "--path", "code/personal/app"])
        self.assertEqual(code, 0)
        self.assertTrue(err.startswith("Repo in config\n  exists "), err)
        self.assertEqual(self.config_file.read_bytes(), before)

    def test_keeps_every_other_key_and_its_order(self):
        config = {"workspace_root": str(self.root), "dotfiles": "~/d", "repos": [], "machines": {"m": {"skip": ["studio"]}}}
        self.write(config)
        self.run_cli(["config", "add", "git@x:you/app.git", "--path", "code/personal/app"])
        after = self.read()
        self.assertEqual(list(after), ["schema_version"] + list(config))  # the version goes first; the rest keep their order
        after["repos"] = []
        self.assertEqual(after, {"schema_version": 1, **config})

    def test_writes_through_a_symlinked_config(self):
        available = self.config_dir / "available"
        available.mkdir()
        target = available / "laptop.json"
        target.write_text(self.config_file.read_text())
        self.config_file.unlink()
        self.config_file.symlink_to(Path("available") / "laptop.json")
        self.run_cli(["config", "add", "git@x:you/app.git", "--path", "code/personal/app"])
        self.assertTrue(self.config_file.is_symlink())
        self.assertEqual(len(json.loads(target.read_text())["repos"]), 1)
        self.assertEqual(sorted(p.name for p in self.config_dir.iterdir()), ["available", "config.json"])

    def test_refused_change_leaves_the_file_alone(self):
        before = self.config_file.read_bytes()
        code, _, _ = self.run_cli(["config", "add", "u", "--path", "code/app"])
        self.assertEqual(code, ws.EXIT_CANNOT_RUN)
        self.assertEqual(self.config_file.read_bytes(), before)

    def test_repo_name(self):
        for url, name in [("git@github.com:you/my-app.git", "my-app"), ("https://github.com/a/b", "b"),
                          ("https://github.com/a/b.git/", "b"), ("/srv/git/thing.git", "thing")]:
            with self.subTest(url):
                self.assertEqual(ws.repo_name(url), name)


class TestConfigRemove(ConfigFileTestCase):
    def setUp(self):
        super().setUp()
        self.run_cli(["config", "add", "git@x:you/app.git", "--path", "code/personal/app"])

    def test_removes_the_entry(self):
        code, _, err = self.run_cli(["config", "remove", "code/personal/app"])
        self.assertEqual(code, 0)
        self.assertEqual(repos_in(self.read(), "code"), [])
        self.assertTrue(err.startswith("Repo not in config\n  removed "), err)

    def test_keeps_the_clone_on_disk_and_says_so(self):
        self.clone_on_disk("code/personal/app")
        _, _, err = self.run_cli(["config", "remove", "code/personal/app/"])
        self.assertTrue((self.root / "code/personal/app/.git").exists())
        self.assertIn("still on disk", err)

    def test_absent_is_a_report(self):
        before = self.config_file.read_bytes()
        code, _, err = self.run_cli(["config", "remove", "code/personal/nope"])
        self.assertEqual(code, 0)
        self.assertTrue(err.startswith("Repo not in config\n  absent "), err)
        self.assertEqual(self.config_file.read_bytes(), before)


class TestScan(ConfigFileTestCase):
    def setUp(self):
        super().setUp()
        self.write({"workspace_root": str(self.root), "repos": [{"url": "u", "path": "code/personal/known"}]})
        for path in ["code/personal/known", "code/personal/new", "external-code/lib",
                     "notebooks/no-remote",
                     # a repo inside a repo, shallow enough that only stopping at the outer repo hides it
                     "external-code/lib/plugins/nested",
                     "code/.hidden/repo", "code/a/b/c/too-deep", "studio/productions/film"]:
            self.clone_on_disk(path)
        self.remotes = {str(self.root / "code/personal/new"): "git@x:you/new.git",
                        str(self.root / "external-code/lib"): "https://x/them/lib.git"}

    def test_json_lists_unconfigured_repos(self):
        code, out, err = self.run_cli(["scan", "--json"], self.remotes)
        self.assertEqual(code, 0)
        self.assertEqual(err, "")
        self.assertEqual(json.loads(out), {"repos": [
            {"path": "code/personal/new", "section": "code", "url": "git@x:you/new.git"},
            {"path": "external-code/lib", "section": "external-code", "url": "https://x/them/lib.git"},
            {"path": "notebooks/no-remote", "section": "notebooks", "url": None},
        ]})

    def test_human_output_rows_on_stdout_and_total_on_stderr(self):
        code, out, err = self.run_cli(["scan"], self.remotes)
        self.assertEqual(code, 0)
        self.assertIn("code/personal/new", out)
        groups = out.split("\n\n")
        self.assertTrue(groups[0].startswith("Not in config\n"), out)
        self.assertNotIn("notebooks/no-remote", groups[0])
        self.assertTrue(groups[1].startswith("No remote, so config can't record them\n  notebooks/no-remote"), out)
        self.assertTrue(err.startswith("3 repos not in config, 1 with no remote\n"), err)
        self.assertIn("exists only on this disk", err)

    def test_only_repos_with_no_remote(self):
        _, out, err = self.run_cli(["scan"])  # no remotes at all
        self.assertTrue(out.startswith("No remote, so config can't record them\n"), out)
        self.assertNotIn("Add one with", err)

    def test_skipped_sections_are_not_scanned(self):
        self.write({"workspace_root": str(self.root),
                    "machines": {"m": {"skip": ["code", "notebooks"]}}})
        _, out, _ = self.run_cli(["scan", "--json"], self.remotes)
        self.assertEqual([r["path"] for r in json.loads(out)["repos"]], ["external-code/lib"])

    def test_nothing_found_is_a_report(self):
        self.write({"workspace_root": str(self.root / "empty")})
        code, out, err = self.run_cli(["scan"])
        self.assertEqual(code, 0)
        self.assertEqual(out, "")
        self.assertTrue(err.startswith("Every repo in "), err)


class TestJsonOutput(ConfigFileTestCase):
    def test_status_json(self):
        self.write({"workspace_root": str(self.root), "repos": [{"url": "u", "path": "code/personal/app"}, {"url": "v", "path": "external-code/lib", "mode": "use"}]})
        self.clone_on_disk("external-code/lib")
        code, out, err = self.run_cli(["status", "--json"])
        self.assertEqual((code, err), (0, ""))
        data = json.loads(out)
        self.assertEqual(set(data), {"machine", "workspace_root", "config_dir", "config_repo", "directories", "repos",
                                     "unsynced"})
        self.assertEqual(data["machine"], "m")
        self.assertIsNone(data["config_repo"])
        self.assertEqual(data["repos"], [
            {"section": "code", "path": "code/personal/app", "url": "u", "status": "missing"},
            {"section": "external-code", "path": "external-code/lib", "url": "v", "status": "ok", "mode": "use"},
        ])
        self.assertIn({"name": "external-code", "status": "ok"}, data["directories"])

    def test_status_json_config_repo_is_its_resolved_path(self):
        (self.config_dir / ".git").mkdir()
        link = self.root / "linked-config"
        link.symlink_to(self.config_dir)
        with patch.object(ws, "CONFIG_DIR", link):
            code, out, _ = self.run_cli(["status", "--json"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["config_repo"], str(self.config_dir.resolve()))

    def test_status_json_machine_is_null_when_empty(self):
        local = self.root / "config.local.json"
        local.write_text('{"machine": ""}')
        with patch.object(ws, "LOCAL_CONFIG_FILE", local), patch.dict(os.environ, {"WORKSPACE_MACHINE": ""}):
            _, out, _ = self.run_cli(["status", "--json"])
        self.assertIsNone(json.loads(out)["machine"])

    def test_machine_name_comes_from_config_local_json(self):
        local = self.root / "config.local.json"
        local.write_text('{"machine": "macbook-work"}')
        with patch.object(ws, "LOCAL_CONFIG_FILE", local), patch.dict(os.environ, {"WORKSPACE_MACHINE": ""}):
            self.assertEqual(ws.get_machine_name({"machine": "ignored"}), "macbook-work")
            with patch.dict(os.environ, {"WORKSPACE_MACHINE": "override"}):
                self.assertEqual(ws.get_machine_name({}), "override")

    def test_machine_in_the_shared_config_is_never_used(self):
        local = self.root / "config.local.json"
        with patch.object(ws, "LOCAL_CONFIG_FILE", local), patch.dict(os.environ, {"WORKSPACE_MACHINE": ""}):
            self.assertIsNone(ws.get_machine_name({"machine": "shared"}))
            local.write_text('{"machine": ""}')
            self.assertIsNone(ws.get_machine_name({"machine": "shared"}))

    def test_bad_config_local_json_is_refused(self):
        local = self.root / "config.local.json"
        local.write_text("{bad")
        with patch.object(ws, "LOCAL_CONFIG_FILE", local), patch.dict(os.environ, {"WORKSPACE_MACHINE": ""}):
            code, out, err = self.run_cli(["status"])
        self.assertEqual((code, out), (ws.EXIT_CANNOT_RUN, ""))
        self.assertTrue(err.startswith("config.local.json isn't valid JSON\n"), err)

    def test_status_json_leaves_out_orgs_this_machine_skips(self):
        self.write({"workspace_root": str(self.root), "repos": [{"url": "u", "path": "code/personal/app"}, {"url": "v", "path": "code/org-1/tool"}], "machines": {"m": {"only_orgs": ["org-1"]}}})
        _, out, _ = self.run_cli(["status", "--json"])
        self.assertEqual([r["path"] for r in json.loads(out)["repos"]], ["code/org-1/tool"])

    def test_validate_json_keeps_the_exit_code(self):
        code, out, err = self.run_cli(["validate", "--json"])
        self.assertEqual(code, ws.EXIT_FAILED)
        self.assertEqual(err, "")
        data = json.loads(out)
        self.assertEqual(set(data), {"errors", "warnings"})
        self.assertTrue(any("Missing directory" in e for e in data["errors"]))



class TestMachineOrgs(ConfigFileTestCase):
    """skip_orgs and only_orgs choose which code/ orgs a machine gets (ADR-0013)."""

    def config(self, **machine):
        return {"workspace_root": str(self.root), "repos": [{"url": "a", "path": "code/personal/a"}, {"url": "b", "path": "code/org-1/b"}, {"url": "c", "path": "code/org-2/c"}], "machines": {"m": machine}}

    def test_orgs_come_from_repo_paths(self):
        self.assertEqual(ws.config_orgs(self.config()), ["personal", "org-1", "org-2"])

    def test_which_orgs_a_machine_gets(self):
        cases = [
            ("neither", {}, ["personal", "org-1", "org-2"]),
            ("skip", {"skip_orgs": ["org-1"]}, ["personal", "org-2"]),
            ("only", {"only_orgs": ["org-1"]}, ["org-1"]),
            ("both, skip wins", {"only_orgs": ["org-1", "org-2"], "skip_orgs": ["org-2"]}, ["org-1"]),
        ]
        for label, machine, expected in cases:
            with self.subTest(label):
                self.write(self.config(**machine))
                _, out, _ = self.run_cli(["status", "--json"])
                self.assertEqual([r["path"].split("/")[1] for r in json.loads(out)["repos"]], expected)

    def test_validate_reports_an_org_in_both_lists(self):
        self.write(self.config(only_orgs=["org-1"], skip_orgs=["org-1"]))
        code, out, _ = self.run_cli(["validate", "--json"])
        self.assertEqual(code, ws.EXIT_FAILED)
        self.assertIn("Machine m has org-1 in both only_orgs and skip_orgs; it is skipped", json.loads(out)["errors"])

    def test_validate_doesnt_report_skipped_repos_as_missing(self):
        self.write(self.config(skip_orgs=["org-1"]))
        _, out, _ = self.run_cli(["validate", "--json"])
        errors = json.loads(out)["errors"]
        self.assertIn("Missing repo: code/personal/a", errors)
        self.assertNotIn("Missing repo: code/org-1/b", errors)

    def test_refuses_an_org_no_repo_uses(self):
        for key in ("skip_orgs", "only_orgs"):
            with self.subTest(key):
                self.write(self.config(**{key: ["org-9"]}))
                code, out, err = self.run_cli(["status"])
                self.assertEqual((code, out), (ws.EXIT_CANNOT_RUN, ""))
                self.assertIn(f"machines.m.{key} has org-9", err)


class TestDrift(ConfigFileTestCase):
    """Repos moved by hand, and clones whose origin changed (ADR-0014)."""

    def setUp(self):
        super().setUp()
        self.write({"workspace_root": str(self.root), "repos": [{"url": "git@x:org-1/app.git", "path": "code/org-1/app"}]})

    def assert_commands_parse(self, err):
        parser, _ = ws.build_parser()
        for line in err.splitlines():
            if line.startswith("  workspace "):
                with redirect_stderr(io.StringIO()):
                    parser.parse_args(shlex.split(line)[1:])

    def test_validate_says_where_a_moved_repo_is(self):
        self.clone_on_disk("code/org-2/app")
        remotes = {str(self.root / "code/org-2/app"): "git@x:org-1/app.git"}
        code, out, _ = self.run_cli(["validate", "--json"], remotes)
        errors = json.loads(out)["errors"]
        self.assertEqual(code, ws.EXIT_FAILED)
        self.assertIn("Missing repo: code/org-1/app (a clone of its URL is at code/org-2/app)", errors)
        self.assertNotIn("Missing repo: code/org-1/app", errors)

    def test_validate_prints_both_fixes_for_a_moved_repo(self):
        self.clone_on_disk("code/org-2/app")
        remotes = {str(self.root / "code/org-2/app"): "git@x:org-1/app.git"}
        _, out, err = self.run_cli(["validate"], remotes)
        self.assertEqual(out, "")
        self.assertIn("  workspace move code/org-2/app code/org-1/app\n", err)
        self.assertIn("  workspace config remove code/org-1/app\n", err)
        self.assertIn("  workspace config add git@x:org-1/app.git --path code/org-2/app\n", err)
        self.assert_commands_parse(err)

    def test_scan_lists_a_moved_repo_with_its_config_path(self):
        self.clone_on_disk("code/org-2/app")
        remotes = {str(self.root / "code/org-2/app"): "git@x:org-1/app.git"}
        _, out, _ = self.run_cli(["scan", "--json"], remotes)
        self.assertEqual(json.loads(out)["repos"], [{"path": "code/org-2/app", "section": "code",
                                                     "url": "git@x:org-1/app.git", "config_path": "code/org-1/app"}])
        _, out, err = self.run_cli(["scan"], remotes)
        self.assertTrue(out.startswith("Moved, so config has it at another path\n"), out)
        self.assertIn("  workspace move code/org-2/app code/org-1/app\n", err)

    def test_validate_reports_a_changed_remote(self):
        self.clone_on_disk("code/org-1/app")
        remotes = {str(self.root / "code/org-1/app"): "git@x:org-2/app.git"}
        code, out, _ = self.run_cli(["validate", "--json"], remotes)
        self.assertEqual(code, ws.EXIT_FAILED)
        self.assertIn("Remote changed: code/org-1/app has origin git@x:org-2/app.git, config has git@x:org-1/app.git",
                      json.loads(out)["errors"])
        _, _, err = self.run_cli(["validate"], remotes)
        self.assertIn("  workspace config set-url code/org-1/app git@x:org-2/app.git\n", err)
        self.assertIn(f"remote set-url origin git@x:org-1/app.git", err)
        self.assert_commands_parse(err)

    def test_trailing_git_or_slash_is_the_same_remote(self):
        self.clone_on_disk("code/org-1/app")
        for origin in ("git@x:org-1/app", "git@x:org-1/app.git/"):
            with self.subTest(origin):
                _, out, _ = self.run_cli(["validate", "--json"], {str(self.root / "code/org-1/app"): origin})
                self.assertFalse(any(e.startswith("Remote changed") for e in json.loads(out)["errors"]))

    def test_fix_keeps_an_external_repos_mode_and_upstream(self):
        repo = {"url": "u", "path": "external-code/lib", "mode": "contrib", "upstream": "t"}
        self.assertEqual(ws.add_command(repo, url="v"),
                         "workspace config add v --path external-code/lib --mode contrib --upstream t")
        self.assertEqual(ws.add_command({"url": "u", "path": "external-code/lib", "mode": "read"}, url="v"),
                         "workspace config add v --path external-code/lib")


class FakeGit:
    """A subprocess.run stand-in that keeps each repo's remotes, so remote commands can be checked by effect."""

    def __init__(self, remotes=None):
        # {path: {name: {"fetch": url, "push": url or None}}}
        self.remotes = {path: {n: dict(r) for n, r in rs.items()} for path, rs in (remotes or {}).items()}
        self.calls = []

    def changes(self):
        return [c for c in self.calls if "get-url" not in c]

    def __call__(self, cmd, **kwargs):
        self.calls.append(cmd[3:])
        repo = self.remotes.setdefault(cmd[2], {})
        args = cmd[3:]
        ok = MagicMock(returncode=0, stdout="", stderr="")
        fail = MagicMock(returncode=2, stdout="", stderr="error: No such remote")
        if args[:2] == ["remote", "get-url"]:
            push = args[2] == "--push"
            name = args[-1]
            if name not in repo:
                return fail
            r = repo[name]
            return MagicMock(returncode=0, stdout=((r["push"] or r["fetch"]) if push else r["fetch"]) + "\n", stderr="")
        if args[:2] == ["remote", "add"]:
            repo[args[2]] = {"fetch": args[3], "push": None}
        elif args[:3] == ["remote", "set-url", "--push"]:
            if args[3] not in repo:
                return fail
            repo[args[3]]["push"] = args[4]
        elif args[:2] == ["remote", "set-url"]:
            # Like git: changes the URL, and leaves a separate push URL alone
            if args[2] not in repo:
                return fail
            repo[args[2]]["fetch"] = args[3]
        elif args[:2] == ["config", "--unset-all"]:
            repo["origin"]["push"] = None
        return ok


class TestEnsureExternal(SafeTestCase):
    """Existing external-code clones are brought in line with their mode, changing only what differs."""

    PATH = "/w/external-code/lib"

    def ensure(self, repo, remotes, dry_run=False):
        git = FakeGit({self.PATH: remotes})
        with patch("subprocess.run", side_effect=git), redirect_stderr(io.StringIO()):
            changes, ok = ws.ensure_external(repo, Path(self.PATH), dry_run)
        return changes, ok, git

    def test_read_disables_push(self):
        changes, ok, git = self.ensure({"mode": "read"}, {"origin": {"fetch": "u", "push": None}})
        self.assertTrue(ok)
        self.assertEqual(changes, ["push to origin disabled"])
        self.assertEqual(git.remotes[self.PATH]["origin"]["push"], ws.PUSH_DISABLED)

    def test_already_right_changes_nothing(self):
        for repo, remotes in [
            ({"mode": "use"}, {"origin": {"fetch": "u", "push": ws.PUSH_DISABLED}}),
            ({"mode": "contrib", "upstream": "t"},
             {"origin": {"fetch": "u", "push": None}, "upstream": {"fetch": "t", "push": ws.PUSH_DISABLED}}),
        ]:
            with self.subTest(repo["mode"]):
                changes, ok, git = self.ensure(repo, remotes)
                self.assertEqual((changes, ok), ([], True))
                self.assertEqual(git.changes(), [])

    def test_contrib_adds_upstream_and_reenables_origin(self):
        changes, ok, git = self.ensure(
            {"mode": "contrib", "upstream": "https://x/them/lib.git"},
            {"origin": {"fetch": "git@x:you/lib.git", "push": ws.PUSH_DISABLED}})
        self.assertTrue(ok)
        remotes = git.remotes[self.PATH]
        self.assertIsNone(remotes["origin"]["push"])
        self.assertEqual(remotes["upstream"], {"fetch": "https://x/them/lib.git", "push": ws.PUSH_DISABLED})
        self.assertEqual(changes, ["push to origin enabled", "upstream https://x/them/lib.git added",
                                   "push to upstream disabled"])

    def test_contrib_fixes_a_wrong_upstream(self):
        _, _, git = self.ensure({"mode": "contrib", "upstream": "right"},
                                {"origin": {"fetch": "u", "push": None}, "upstream": {"fetch": "wrong", "push": None}})
        self.assertEqual(git.remotes[self.PATH]["upstream"], {"fetch": "right", "push": ws.PUSH_DISABLED})

    def test_dry_run_reports_and_changes_nothing(self):
        changes, ok, git = self.ensure({"mode": "read"}, {"origin": {"fetch": "u", "push": None}}, dry_run=True)
        self.assertEqual(changes, ["push to origin disabled"])
        self.assertEqual(git.changes(), [])

    def test_git_failure_is_reported(self):
        changes, ok, _ = self.ensure({"mode": "read"}, {})  # no origin remote at all
        self.assertFalse(ok)

    def test_config_add_sets_remotes_of_an_external_clone_on_disk(self):
        with TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            (root / "external-code" / "lib" / ".git").mkdir(parents=True)
            config_file = root / "config.json"
            config_file.write_text(json.dumps({"workspace_root": str(root)}))
            path = str(root / "external-code" / "lib")
            git = FakeGit({path: {"origin": {"fetch": "https://x/them/lib.git", "push": None}}})
            err = io.StringIO()
            with patch.object(ws, "CONFIG_FILE", config_file), patch("subprocess.run", side_effect=git), \
                 redirect_stderr(err):
                ws.main(["config", "add", "https://x/them/lib.git", "--mode", "read"])
            self.assertEqual(git.remotes[path]["origin"]["push"], ws.PUSH_DISABLED)
            self.assertIn("push to origin disabled", err.getvalue())


class MoveTestCase(ConfigFileTestCase):
    """Helpers for workspace move tests: folders to move, and the move log."""

    def make(self, path, files=()):
        folder = self.root / path
        folder.mkdir(parents=True, exist_ok=True)
        for name, text in files:
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            (folder / name).write_text(text)
        return folder

    def log(self):
        if not ws.MOVE_LOG.exists():
            return []
        return [json.loads(line) for line in ws.MOVE_LOG.read_text().splitlines()]

    def setUp(self):
        super().setUp()
        log_patch = patch.object(ws, "MOVE_LOG", self.root / "state" / "moves.jsonl")
        log_patch.start()
        self.patches.append(log_patch)


class TestMove(MoveTestCase):
    """workspace move: rename only, refuse on findings until --force, log every move (ADR-0012)."""

    def test_moves_and_logs(self):
        self.make("notebooks/a", [("notes.md", "hi")])
        code, out, err = self.run_cli(["move", "notebooks/a", "notebooks/b"])
        self.assertEqual(code, 0)
        self.assertEqual(out, "")
        self.assertFalse((self.root / "notebooks/a").exists())
        self.assertEqual((self.root / "notebooks/b/notes.md").read_text(), "hi")
        self.assertTrue(err.startswith("Moved\n"), err)
        self.assertIn("workspace move notebooks/b notebooks/a", err)
        [entry] = self.log()
        self.assertEqual((entry["path_from"], entry["path_to"], entry["forced"], entry["dry_run"]),
                         ("notebooks/a", "notebooks/b", False, False))
        self.assertEqual(entry["path_from_abs"], str(self.root / "notebooks/a"))

    def test_creates_the_destination_parent(self):
        self.make("scratch/a")
        self.assertEqual(self.run_cli(["move", "scratch/a", "knowledge/new/a"])[0], 0)
        self.assertTrue((self.root / "knowledge/new/a").is_dir())

    def test_never_overwrites(self):
        self.make("scratch/a", [("x", "source")])
        self.make("scratch/b", [("x", "kept")])
        code, _, err = self.run_cli(["move", "scratch/a", "scratch/b", "--force"])
        self.assertEqual(code, ws.EXIT_FAILED)
        self.assertEqual((self.root / "scratch/b/x").read_text(), "kept")
        self.assertTrue((self.root / "scratch/a/x").exists())
        self.assertEqual(self.log(), [])

    def test_never_replaces_an_empty_folder_or_a_file(self):
        # A rename silently replaces both, so only the check stands in the way.
        self.make("scratch/a", [("x", "source")])
        self.make("scratch/empty")
        self.make("scratch/files", [("one.txt", "mine"), ("two.txt", "kept")])
        for argv, survivor in [
            (["move", "scratch/a", "scratch/empty", "--force"], self.root / "scratch/empty"),
            (["move", "scratch/files/one.txt", "scratch/files/two.txt", "--force"], self.root / "scratch/files/two.txt"),
        ]:
            with self.subTest(argv[2]):
                code, _, err = self.run_cli(argv)
                self.assertEqual(code, ws.EXIT_FAILED)
                self.assertIn("already exists", err)
                self.assertTrue(survivor.exists())
        self.assertEqual((self.root / "scratch/files/two.txt").read_text(), "kept")
        self.assertEqual((self.root / "scratch/a/x").read_text(), "source")
        self.assertEqual(self.log(), [])

    def test_refuses_another_disk_even_with_force(self):
        self.make("scratch/a")
        with patch.object(ws, "same_disk", return_value=False):
            code, _, err = self.run_cli(["move", "scratch/a", "scratch/b", "--force"])
        self.assertEqual(code, ws.EXIT_FAILED)
        self.assertIn("another disk", err)
        self.assertTrue((self.root / "scratch/a").exists())

    def test_refuses_paths_outside_the_workspace(self):
        self.make("scratch/a")
        for argv in (["move", "scratch/a", "../elsewhere"], ["move", "/tmp", "scratch/b"],
                     ["move", "scratch/a", str(self.root)]):
            with self.subTest(argv):
                code, _, err = self.run_cli(argv + ["--force"])
                self.assertEqual(code, ws.EXIT_CANNOT_RUN)
                self.assertIn("isn't inside the workspace", err)
        self.assertTrue((self.root / "scratch/a").exists())

    def test_refuses_missing_source_and_moving_into_itself(self):
        self.make("scratch/a")
        self.assertEqual(self.run_cli(["move", "scratch/nope", "scratch/b"])[0], ws.EXIT_CANNOT_RUN)
        self.assertEqual(self.run_cli(["move", "scratch/a", "scratch/a/inner"])[0], ws.EXIT_CANNOT_RUN)

    def test_findings_refuse_until_force(self):
        self.make("code/personal/app", [(".venv/pyvenv.cfg", "home = /usr"), (".envrc", "use python")])
        code, out, err = self.run_cli(["move", "code/personal/app", "code/personal/app2"])
        self.assertEqual(code, ws.EXIT_FAILED)
        self.assertTrue((self.root / "code/personal/app").exists())
        self.assertIn("venv", err)
        self.assertIn("envrc", err)
        self.assertIn("workspace move code/personal/app code/personal/app2 --force", err)
        self.assertEqual(self.log(), [])

        code, _, err = self.run_cli(["move", "code/personal/app", "code/personal/app2", "--force"])
        self.assertEqual(code, 0)
        self.assertIn("accepted", err)
        [entry] = self.log()
        self.assertTrue(entry["forced"])
        self.assertEqual(sorted(f["kind"] for f in entry["findings"]), ["envrc", "venv"])

    def test_the_other_tools_note_never_refuses(self):
        self.make("scratch/a", [("notes.md", "nothing path-sensitive")])
        code, _, err = self.run_cli(["move", "scratch/a", "scratch/b"])
        self.assertEqual(code, 0)
        self.assertIn("other tools", err)

    def test_each_detection(self):
        self.make("code/personal/app", [("build.sh", f"cd {self.root / 'code/personal/app'}")])
        app = self.root / "code/personal/app"
        (app / ".git").write_text("gitdir: /elsewhere/.git/worktrees/app")
        (self.root / "scratch").mkdir()
        (self.root / "scratch" / "link-to-app").symlink_to(app)
        (app / "abs-link").symlink_to(app / "build.sh")
        _, out, _ = self.run_cli(["move", "code/personal/app", "code/personal/app2", "--dry-run", "--json"])
        kinds = sorted((f["kind"], f["path"]) for f in json.loads(out)["findings"])
        self.assertEqual(kinds, [
            ("absolute-path", "code/personal/app/build.sh"),
            ("symlink", "code/personal/app/abs-link"),
            ("symlink", "scratch/link-to-app"),
            ("worktree", "code/personal/app"),
        ])

    def test_linked_worktrees_are_found(self):
        self.make("code/personal/app", [(".git/worktrees/feature/gitdir", "/elsewhere/feature/.git")])
        _, out, _ = self.run_cli(["move", "code/personal/app", "code/personal/app2", "--dry-run", "--json"])
        self.assertEqual([f["kind"] for f in json.loads(out)["findings"]], ["worktree"])

    def test_dry_run_moves_and_logs_nothing(self):
        self.make("code/personal/app", [(".venv/pyvenv.cfg", "home = /usr")])
        code, out, err = self.run_cli(["move", "code/personal/app", "code/personal/b", "--dry-run"])
        self.assertEqual(code, 0)
        self.assertTrue((self.root / "code/personal/app").exists())
        self.assertEqual(self.log(), [])
        self.assertTrue(err.startswith("Would move\n"), err)
        self.assertIn("--force", err)

    def test_moves_a_configured_repo_between_sections(self):
        self.write({"workspace_root": str(self.root), "repos": [{"url": "https://x/them/lib.git", "path": "code/third-party/lib"}]})
        lib = self.make("code/third-party/lib")
        (lib / ".git").mkdir()
        git = FakeGit({str(self.root / "external-code/lib"): {"origin": {"fetch": "https://x/them/lib.git", "push": None}}})
        out, err = io.StringIO(), io.StringIO()
        with patch("subprocess.run", side_effect=git), redirect_stdout(out), redirect_stderr(err):
            ws.main(["move", "code/third-party/lib", "external-code/lib"])
        config = self.read()
        self.assertEqual(repos_in(config, "code"), [])
        self.assertEqual(repos_in(config, "external-code"),
                         [{"url": "https://x/them/lib.git", "path": "external-code/lib", "mode": "read"}])
        self.assertEqual(git.remotes[str(self.root / "external-code/lib")]["origin"]["push"], ws.PUSH_DISABLED)
        self.assertEqual(self.log()[0]["config"], [{"path_from": "code/third-party/lib", "path_to": "external-code/lib",
                                                    "section_from": "code", "section_to": "external-code"}])

    def test_moving_out_of_external_code_restores_push(self):
        self.write({"workspace_root": str(self.root), "repos": [{"url": "u", "path": "external-code/lib", "mode": "read"}]})
        self.make("external-code/lib")
        path = str(self.root / "code/personal/lib")
        git = FakeGit({path: {"origin": {"fetch": "u", "push": ws.PUSH_DISABLED}}})
        with patch("subprocess.run", side_effect=git), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            ws.main(["move", "external-code/lib", "code/personal/lib"])
        self.assertIsNone(git.remotes[path]["origin"]["push"])
        self.assertEqual(self.log()[0]["remotes"], ["code/personal/lib: push to origin enabled"])

    def test_undo_command_includes_force_when_there_were_findings(self):
        self.make("code/personal/app", [(".venv/pyvenv.cfg", "")])
        _, _, err = self.run_cli(["move", "code/personal/app", "code/personal/b", "--force"])
        self.assertIn("  workspace move code/personal/b code/personal/app --force\n", err)

    def test_moving_out_of_external_code_drops_mode_and_upstream(self):
        self.write({"workspace_root": str(self.root), "repos": [{"url": "u", "upstream": "t", "path": "external-code/lib", "mode": "contrib"}]})
        self.make("external-code/lib")
        self.assertEqual(self.run_cli(["move", "external-code/lib", "code/personal/lib"])[0], 0)
        self.assertEqual(repos_in(self.read(), "code"), [{"url": "u", "path": "code/personal/lib"}])

    def test_moves_every_repo_inside_a_folder(self):
        self.write({"workspace_root": str(self.root), "repos": [{"url": "u1", "path": "code/old/a"}, {"url": "u2", "path": "code/old/b"}, {"url": "u3", "path": "code/older/c"}]})
        self.make("code/old/a")
        self.make("code/old/b")
        self.assertEqual(self.run_cli(["move", "code/old", "code/new"])[0], 0)
        paths = [r["path"] for r in repos_in(self.read(), "code")]
        self.assertEqual(paths, ["code/new/a", "code/new/b", "code/older/c"])

    def test_refuses_before_moving_when_config_cant_follow(self):
        self.write({"workspace_root": str(self.root), "repos": [{"url": "u", "path": "code/personal/app"}]})
        self.make("code/personal/app")
        before = self.config_file.read_bytes()
        code, _, err = self.run_cli(["move", "code/personal/app", "scratch/app", "--force"])
        self.assertEqual(code, ws.EXIT_CANNOT_RUN)
        self.assertIn("workspace config remove code/personal/app", err)
        self.assertTrue((self.root / "code/personal/app").exists())
        self.assertEqual(self.config_file.read_bytes(), before)

    def test_json_record(self):
        self.make("scratch/a")
        code, out, err = self.run_cli(["move", "scratch/a", "scratch/b", "--json"])
        self.assertEqual((code, err), (0, ""))
        record = json.loads(out)
        self.assertEqual(set(record), {"created_at", "machine", "workspace_root", "path_from", "path_to",
                                       "path_from_abs", "path_to_abs", "migration",
                                       "dry_run", "findings", "forced", "config", "remotes"})
        self.assertEqual(record, self.log()[0])

    def test_refusals_have_the_message_shape(self):
        self.make("code/personal/app", [(".venv/pyvenv.cfg", "")])
        self.make("scratch/taken")
        for argv in (["move", "code/personal/app", "code/personal/b"],
                     ["move", "code/personal/app", "scratch/taken"],
                     ["move", "scratch/nope", "scratch/x"]):
            with self.subTest(argv):
                code, out, err = self.run_cli(argv)
                self.assertNotEqual(code, 0)
                self.assertEqual(out, "")
                lines = err.splitlines()
                self.assertFalse(lines[0].startswith(" "))
                self.assertNotIn("`", err)
                for i, line in enumerate(lines):
                    if line.endswith(":") and not line.startswith(" "):
                        self.assertTrue(lines[i + 1].startswith("  workspace "), err)


class TestMoveMarkers(MoveTestCase):
    """Known ways a move breaks, found from marker files and git's config (ADR-0018)."""

    def kinds(self, src, dst, rules=()):
        with patch.object(ws, "identity_rules", return_value=list(rules)):
            code, out, _ = self.run_cli(["move", src, dst, "--dry-run", "--json"])
        self.assertEqual(code, 0)
        return {(f["kind"], f["path"]) for f in json.loads(out)["findings"]}

    def test_compose_only_when_the_folder_is_renamed(self):
        self.make("code/org-1/app", [("compose.yaml", "services: {}\n")])
        self.assertIn(("compose", "code/org-1/app/compose.yaml"), self.kinds("code/org-1/app", "code/org-1/web"))
        self.assertEqual(self.kinds("code/org-1/app", "code/org-2/app"), set())

    def test_compose_with_its_own_name_is_fine(self):
        self.make("code/org-1/app", [("docker-compose.yml", "name: app\nservices: {}\n")])
        self.assertEqual(self.kinds("code/org-1/app", "code/org-1/web"), set())

    def test_mise_config(self):
        self.make("code/org-1/app", [("mise.toml", "[tools]\n")])
        self.assertIn(("mise", "code/org-1/app/mise.toml"), self.kinds("code/org-1/app", "code/org-2/app"))

    def test_go_paths_leading_out_of_the_folder(self):
        self.make("code/org-1/app", [
            ("go.work", "go 1.22\nuse (\n\t.\n\t./tools\n\t../shared\n)\n"),
            ("go.mod", "module x\nreplace example.com/lib => ../lib // local\nreplace example.com/in => ./in\n"),
        ])
        found = self.kinds("code/org-1/app", "code/org-2/app")
        self.assertIn(("outside-ref", "code/org-1/app/go.work"), found)
        self.assertIn(("outside-ref", "code/org-1/app/go.mod"), found)

    def test_go_paths_inside_the_folder_are_fine(self):
        self.make("code/org-1/app", [("go.work", "go 1.22\nuse ./tools\n"), ("go.mod", "module x\n")])
        self.assertEqual(self.kinds("code/org-1/app", "code/org-2/app"), set())

    def test_identity_rule_that_stops_or_starts_applying(self):
        self.make("code/org-1/app/.git")
        rule = (str(self.root) + "/code/org-1/", False)
        self.assertIn(("identity", "code/org-1/app"), self.kinds("code/org-1/app", "code/org-2/app", [rule]))
        self.assertEqual(self.kinds("code/org-1/app", "code/org-1/web", [rule]), set())
        self.make("code/org-2/other/.git")
        self.assertIn(("identity", "code/org-2/other"), self.kinds("code/org-2/other", "code/org-1/other", [rule]))

    def test_gitdir_patterns_match_as_git_does(self):
        home = str(Path.home())
        cases = [
            ("~/Workspace/code/org-1/", home + "/Workspace/code/org-1/app/.git", True),
            ("~/Workspace/code/org-1/", home + "/Workspace/code/org-2/app/.git", False),
            ("org-1/", "/anywhere/org-1/app/.git", True),
            ("/w/code/*/app/.git", "/w/code/org-1/app/.git", True),
            ("/w/code/*/app/.git", "/w/code/org-1/deep/app/.git", False),
            ("./relative/", "/w/relative/app/.git", False),
        ]
        for pattern, git_dir, expected in cases:
            with self.subTest(pattern=pattern, git_dir=git_dir):
                self.assertIs(ws.gitdir_matches(pattern, Path(git_dir)), expected)

    def test_identity_rules_are_read_from_git_config(self):
        out = "includeif.gitdir:~/Workspace/code/org-1/.path\nincludeif.gitdir/i:~/W/.path\nincludeif.onbranch:main.path\n"
        with patch("subprocess.run", return_value=MagicMock(returncode=0, stdout=out)):
            self.assertEqual(ws.identity_rules(), [("~/Workspace/code/org-1/", False), ("~/W/", True)])


if __name__ == "__main__":
    unittest.main()


class MigrationsTestCase(MoveTestCase):
    """Helpers for migration tests: a config repo, its migrations, and config.local.json."""

    def setUp(self):
        super().setUp()
        (self.config_dir / ".git").mkdir()

    def migrations(self):
        path = self.config_dir / "migrations.jsonl"
        return [json.loads(l) for l in path.read_text().splitlines()] if path.exists() else []

    def local(self):
        path = self.config_dir / "config.local.json"
        return json.loads(path.read_text()) if path.exists() else {}

    def from_elsewhere(self, *moves):
        """Write migrations as another machine would have, in order."""
        lines = []
        for i, (a, b) in enumerate(moves):
            lines.append(json.dumps({"id": f"0190000{i}-0000-7000-8000-000000000000", "created_at": "2026-01-01T00:00:00Z",
                                     "machine": "elsewhere", "path_from": a, "path_to": b}))
        (self.config_dir / "migrations.jsonl").write_text("\n".join(lines) + "\n")


class TestMigrations(MigrationsTestCase):
    """Moves shared between machines through the config repo (ADR-0019)."""

    def test_a_move_is_recorded_for_the_other_machines(self):
        self.make("scratch/a")
        code, out, err = self.run_cli(["move", "scratch/a", "scratch/b", "--json"])
        self.assertEqual(code, 0)
        [m] = self.migrations()
        self.assertEqual((m["path_from"], m["path_to"], m["machine"]), ("scratch/a", "scratch/b", "m"))
        self.assertEqual(uuid.UUID(m["id"]).version, 7)
        self.assertTrue(m["created_at"].endswith("Z"))
        self.assertEqual(json.loads(out)["migration"], m["id"])
        self.assertEqual(self.local()["applied_migrations"], [m["id"]])

    def test_the_report_says_how_to_share_it(self):
        self.make("scratch/a")
        _, _, err = self.run_cli(["move", "scratch/a", "scratch/b"])
        self.assertIn("Your other machines replay it once the config repo is pushed.", err)
        self.assertLess(err.index(" fetch\n"), err.index(" push\n"))

    def test_gitattributes_gets_the_union_rule_once(self):
        (self.config_dir / ".gitattributes").write_text("*.md text")
        for a, b in (("scratch/a", "scratch/b"), ("scratch/c", "scratch/d")):
            self.make(a)
            self.run_cli(["move", a, b])
        self.assertEqual((self.config_dir / ".gitattributes").read_text(), "*.md text\nmigrations.jsonl merge=union\n")
        self.assertEqual(len(self.migrations()), 2)

    def test_nothing_is_recorded_without_a_config_repo_or_on_a_dry_run(self):
        self.make("scratch/a")
        self.run_cli(["move", "scratch/a", "scratch/b", "--dry-run"])
        self.assertEqual(self.migrations(), [])
        (self.config_dir / ".git").rmdir()
        self.run_cli(["move", "scratch/a", "scratch/b"])
        self.assertEqual(self.migrations(), [])

    def test_migrate_replays_a_move_from_another_machine(self):
        self.from_elsewhere(("scratch/a", "scratch/b"))
        self.make("scratch/a", [("notes.md", "hi")])
        code, _, _ = self.run_cli(["migrate"])
        self.assertEqual(code, 0)
        self.assertEqual((self.root / "scratch/b/notes.md").read_text(), "hi")
        self.assertEqual(len(self.migrations()), 1)
        self.assertEqual(self.local()["applied_migrations"], [self.migrations()[0]["id"]])
        self.assertEqual(self.log()[0]["migration"], self.migrations()[0]["id"])

    def test_migrate_is_idempotent(self):
        self.from_elsewhere(("scratch/a", "scratch/b"))
        self.make("scratch/a")
        self.run_cli(["migrate"])
        code, _, err = self.run_cli(["migrate"])
        self.assertEqual(code, 0)
        self.assertIn("caught up", err)
        self.assertTrue((self.root / "scratch/b").exists())
        (self.config_dir / "config.local.json").unlink()  # a lost list only means a re-check
        code, _, _ = self.run_cli(["migrate"])
        self.assertEqual(code, 0)
        self.assertTrue((self.root / "scratch/b").exists())
        self.assertEqual(len(self.log()), 1)

    def test_done_and_not_here_are_recorded_without_moving(self):
        self.from_elsewhere(("scratch/a", "scratch/b"), ("scratch/x", "scratch/y"))
        self.make("scratch/b")
        code, _, _ = self.run_cli(["migrate"])
        self.assertEqual(code, 0)
        self.assertEqual(len(self.local()["applied_migrations"]), 2)
        self.assertEqual(self.log(), [])

    def test_chained_moves_replay_in_order(self):
        self.from_elsewhere(("scratch/a", "scratch/b"), ("scratch/b", "scratch/c"))
        self.make("scratch/a")
        _, out, _ = self.run_cli(["migrate", "--dry-run", "--json"])
        self.assertEqual([m["state"] for m in json.loads(out)["migrations"]], ["pending", "pending"])
        self.assertEqual(self.run_cli(["migrate"])[0], 0)
        self.assertTrue((self.root / "scratch/c").exists())
        self.assertFalse((self.root / "scratch/a").exists() or (self.root / "scratch/b").exists())

    def test_a_dry_run_changes_nothing(self):
        self.from_elsewhere(("scratch/a", "scratch/b"))
        self.make("scratch/a")
        code, _, err = self.run_cli(["migrate", "--dry-run"])
        self.assertEqual(code, 0)
        self.assertIn("scratch/a -> scratch/b", err)
        self.assertTrue((self.root / "scratch/a").exists())
        self.assertEqual(self.local(), {})

    def test_a_conflict_stops_the_replay(self):
        self.from_elsewhere(("scratch/a", "scratch/b"), ("scratch/c", "scratch/d"))
        self.make("scratch/a")
        self.make("scratch/b")
        self.make("scratch/c")
        code, out, err = self.run_cli(["migrate"])
        self.assertEqual((code, out), (ws.EXIT_FAILED, ""))
        self.assertIn("both exist", err)
        self.assertTrue((self.root / "scratch/c").exists())
        self.assertEqual(self.local(), {})

    def test_findings_stop_the_replay_and_the_printed_command_resumes_it(self):
        self.from_elsewhere(("code/personal/app", "code/org-2/app"))
        self.make("code/personal/app", [(".venv/pyvenv.cfg", "")])
        code, _, err = self.run_cli(["migrate"])
        self.assertEqual(code, ws.EXIT_FAILED)
        self.assertIn("  workspace move code/personal/app code/org-2/app --force\n", err)
        self.assertEqual(self.run_cli(["move", "code/personal/app", "code/org-2/app", "--force"])[0], 0)
        self.assertEqual(len(self.migrations()), 1)  # replayed, not recorded again
        self.assertIn("caught up", self.run_cli(["migrate"])[2])

    def test_a_replay_into_external_code_sets_its_remotes(self):
        self.write({"workspace_root": str(self.root),
                    "repos": [{"url": "https://x/them/lib.git", "path": "external-code/lib", "mode": "read"}]})
        self.from_elsewhere(("code/third-party/lib", "external-code/lib"))
        (self.make("code/third-party/lib") / ".git").mkdir()
        git = FakeGit({str(self.root / "external-code/lib"): {"origin": {"fetch": "https://x/them/lib.git", "push": None}}})
        with patch("subprocess.run", side_effect=git), redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            ws.main(["migrate"])
        self.assertEqual(git.remotes[str(self.root / "external-code/lib")]["origin"]["push"], ws.PUSH_DISABLED)

    def test_pull_and_init_mention_waiting_moves(self):
        self.from_elsewhere(("scratch/a", "scratch/b"))
        self.make("scratch/a")
        _, _, err = self.run_cli(["pull"])
        self.assertIn("1 change from other machines is waiting. See them with:\n  workspace migrate --dry-run", err)

    def test_mark_handled_keeps_other_settings(self):
        (self.config_dir / "config.local.json").write_text('{"machine": "here", "other": 1}')
        with patch.object(ws, "LOCAL_CONFIG_FILE", self.config_dir / "config.local.json"):
            ws.mark_handled(["x", "y"])
            ws.mark_handled(["y", "z"])
        self.assertEqual(self.local(), {"schema_version": 1, "machine": "here", "other": 1,
                                        "applied_migrations": ["x", "y", "z"]})

    def test_an_unreadable_migrations_file_is_refused(self):
        (self.config_dir / "migrations.jsonl").write_text('{"id": "1", "path_from": "a"}\n')
        code, out, err = self.run_cli(["migrate"])
        self.assertEqual((code, out), (ws.EXIT_CANNOT_RUN, ""))
        self.assertIn("line 1", err)

    def test_ids_are_uuidv7_in_time_order(self):
        with patch.object(ws.time, "time_ns", return_value=1_000_000_000_000_000):
            first = ws.new_migration_id()
        with patch.object(ws.time, "time_ns", return_value=2_000_000_000_000_000):
            second = ws.new_migration_id()
        self.assertEqual((uuid.UUID(first).version, uuid.UUID(first).variant), (7, uuid.RFC_4122))
        self.assertLess(first, second)


class TestSetUrl(MigrationsTestCase):
    """workspace config set-url, and replaying URL changes on other machines (ADR-0020)."""

    OLD, NEW = "git@x:org-1/app.git", "git@x:org-1/better-app.git"

    def setUp(self):
        super().setUp()
        self.write({"workspace_root": str(self.root), "repos": [
            {"url": self.OLD, "path": "code/org-1/app"},
            {"url": "https://x/them/lib.git", "upstream": "https://x/up/lib.git",
             "path": "external-code/lib", "mode": "contrib"}]})

    def clone(self, path, origin, push=None):
        (self.make(path) / ".git").mkdir(exist_ok=True)
        self.git.remotes[str(self.root / path)] = {"origin": {"fetch": origin, "push": push}}

    def run_git(self, argv):
        out, err = io.StringIO(), io.StringIO()
        code = 0
        with patch("subprocess.run", side_effect=self.git), redirect_stdout(out), redirect_stderr(err):
            try:
                ws.main(argv)
            except SystemExit as e:
                code = e.code
        return code, out.getvalue(), err.getvalue()

    def origin(self, path):
        return self.git.remotes[str(self.root / path)]["origin"]

    def setUpGit(self):
        self.git = FakeGit()

    def test_changes_config_and_origin_and_records_it(self):
        self.setUpGit()
        self.clone("code/org-1/app", self.OLD)
        code, out, err = self.run_git(["config", "set-url", "code/org-1/app", self.NEW])
        self.assertEqual((code, out), (0, ""), err)
        self.assertEqual(repos_in(self.read(), "code"), [{"url": self.NEW, "path": "code/org-1/app"}])
        self.assertEqual(self.origin("code/org-1/app")["fetch"], self.NEW)
        [m] = self.migrations()
        self.assertEqual({k: m[k] for k in ("kind", "path", "url_from", "url_to")},
                         {"kind": "url", "path": "code/org-1/app", "url_from": self.OLD, "url_to": self.NEW})
        self.assertEqual(self.local()["applied_migrations"], [m["id"]])
        self.assertIn("Your other machines replay it once the config repo is pushed.", err)

    def test_keeps_mode_upstream_and_disabled_push(self):
        self.setUpGit()
        self.clone("external-code/lib", "https://x/them/lib.git", push=ws.PUSH_DISABLED)
        self.run_git(["config", "set-url", "external-code/lib", "https://x/them/lib2.git"])
        self.assertEqual(repos_in(self.read(), "external-code"), [
            {"url": "https://x/them/lib2.git", "upstream": "https://x/up/lib.git",
             "path": "external-code/lib", "mode": "contrib"}])
        self.assertEqual(self.origin("external-code/lib"),
                         {"fetch": "https://x/them/lib2.git", "push": ws.PUSH_DISABLED})

    def test_without_a_clone_only_config_changes(self):
        self.setUpGit()
        code, _, err = self.run_git(["config", "set-url", "code/org-1/app", self.NEW])
        self.assertEqual(code, 0)
        self.assertIn("no clone at code/org-1/app", err)
        self.assertEqual(len(self.migrations()), 1)

    def test_refuses_an_origin_nobody_expected(self):
        self.setUpGit()
        self.clone("code/org-1/app", "git@x:someone/else.git")
        code, out, err = self.run_git(["config", "set-url", "code/org-1/app", self.NEW])
        self.assertEqual((code, out), (ws.EXIT_FAILED, ""))
        self.assertEqual(repos_in(self.read(), "code")[0]["url"], self.OLD)
        self.assertEqual(self.migrations(), [])

    def test_bad_usage(self):
        self.setUpGit()
        for argv in (["config", "set-url", "code/nowhere/app", self.NEW], ["config", "set-url", "code/org-1/app"],
                     ["config", "add", "u", "v"]):
            with self.subTest(argv):
                code, out, _ = self.run_git(argv)
                self.assertEqual((code, out), (ws.EXIT_CANNOT_RUN, ""))

    def test_the_same_url_changes_nothing(self):
        self.setUpGit()
        code, _, err = self.run_git(["config", "set-url", "code/org-1/app", self.OLD + "/"])
        self.assertEqual(code, 0)
        self.assertIn("unchanged", err)
        self.assertEqual(self.migrations(), [])

    def test_nothing_is_recorded_without_a_config_repo(self):
        self.setUpGit()
        (self.config_dir / ".git").rmdir()
        self.run_git(["config", "set-url", "code/org-1/app", self.NEW])
        self.assertEqual(self.migrations(), [])
        self.assertEqual(repos_in(self.read(), "code")[0]["url"], self.NEW)

    def url_from_elsewhere(self, *changes):
        lines = []
        for i, change in enumerate(changes):
            lines.append(json.dumps({"id": f"0190000{i}-0000-7000-8000-000000000000", "created_at": "2026-01-01T00:00:00Z",
                                     "machine": "elsewhere", **change}))
        (self.config_dir / "migrations.jsonl").write_text("\n".join(lines) + "\n")

    def url_change(self, path="code/org-1/app"):
        return {"kind": "url", "path": path, "url_from": self.OLD, "url_to": self.NEW}

    def test_replay_sets_the_origin(self):
        self.setUpGit()
        self.clone("code/org-1/app", self.OLD)
        self.url_from_elsewhere(self.url_change())
        code, _, err = self.run_git(["migrate"])
        self.assertEqual(code, 0, err)
        self.assertEqual(self.origin("code/org-1/app")["fetch"], self.NEW)
        self.assertEqual(len(self.local()["applied_migrations"]), 1)
        self.assertEqual(len(self.migrations()), 1)

    def test_replay_done_and_not_here(self):
        self.setUpGit()
        self.clone("code/org-1/app", self.NEW)
        self.url_from_elsewhere(self.url_change(), self.url_change("code/org-9/gone"))
        self.assertEqual(self.run_git(["migrate"])[0], 0)
        self.assertEqual(len(self.local()["applied_migrations"]), 2)
        self.assertNotIn("set-url", [c[1] for c in self.git.changes() if len(c) > 1])

    def test_replay_stops_on_an_unexpected_origin(self):
        self.setUpGit()
        self.clone("code/org-1/app", "git@x:someone/else.git")
        self.url_from_elsewhere(self.url_change(), {"kind": "move", "path_from": "scratch/a", "path_to": "scratch/b"})
        self.make("scratch/a")
        code, out, err = self.run_git(["migrate"])
        self.assertEqual((code, out), (ws.EXIT_FAILED, ""))
        self.assertIn("neither", err)
        self.assertTrue((self.root / "scratch/a").exists())

    def test_a_move_then_a_url_change_replay_in_order(self):
        self.setUpGit()
        self.clone("code/org-1/app", self.OLD)
        self.git.remotes[str(self.root / "code/org-2/app")] = {"origin": {"fetch": self.OLD, "push": None}}
        self.url_from_elsewhere({"kind": "move", "path_from": "code/org-1/app", "path_to": "code/org-2/app"},
                                self.url_change("code/org-2/app"))
        _, out, _ = self.run_git(["migrate", "--dry-run", "--json"])
        self.assertEqual([m["state"] for m in json.loads(out)["migrations"]], ["pending", "pending"])
        code, _, err = self.run_git(["migrate"])
        self.assertEqual(code, 0, err)
        self.assertTrue((self.root / "code/org-2/app/.git").is_dir())
        self.assertEqual(self.origin("code/org-2/app")["fetch"], self.NEW)

    def test_an_unknown_kind_stops_the_replay(self):
        self.setUpGit()
        self.url_from_elsewhere({"kind": "teleport"}, {"kind": "move", "path_from": "scratch/a", "path_to": "scratch/b"})
        self.make("scratch/a")
        code, _, err = self.run_git(["migrate"])
        self.assertEqual(code, ws.EXIT_FAILED)
        self.assertIn("'teleport'", err)
        self.assertTrue((self.root / "scratch/a").exists())

    def test_an_incomplete_url_line_is_refused(self):
        self.setUpGit()
        self.url_from_elsewhere({"kind": "url", "path": "code/org-1/app"})
        code, _, err = self.run_git(["migrate"])
        self.assertEqual(code, ws.EXIT_CANNOT_RUN)
        self.assertIn("url_from", err)


class SyncGit:
    """A subprocess.run stand-in answering the git commands status uses, per repo or worktree path.

    Each repo is a dict: uncommitted, unpushed, stashes, remotes, branches as
    (head, ref, upstream, track, commits no remote has), and worktrees as
    (path, branch, stale).
    """

    def __init__(self, repos):
        self.repos = repos
        self.calls = []

    def __call__(self, cmd, **kwargs):
        self.calls.append(cmd)
        repo = self.repos.get(cmd[2])
        if repo is None:
            return MagicMock(returncode=128, stdout="", stderr="not a git repository")
        args = cmd[3:]
        def out(text):
            return MagicMock(returncode=0, stdout=text, stderr="")
        if args[:2] == ["status", "--porcelain"]:
            return out("".join(f" M f{i}\n" for i in range(repo.get("uncommitted", 0))))
        if args == ["rev-list", "--count", "--branches", "--not", "--remotes"]:
            return out(f"{repo.get('unpushed', 0)}\n")
        if args[0] == "for-each-ref":
            return out("".join(f"{h}\t{ref}\t{up}\t{track}\n" for h, ref, up, track, _ in repo.get("branches", [])))
        if args[:2] == ["rev-list", "--count"]:
            return out(f"{next(u for _, ref, _, _, u in repo.get('branches', []) if ref == args[2])}\n")
        if args[:2] == ["stash", "list"]:
            return out("".join(f"stash@{{{i}}}: wip\n" for i in range(repo.get("stashes", 0))))
        if args == ["remote"]:
            return out("".join(f"{r}\n" for r in repo.get("remotes", ["origin"])))
        if args == ["worktree", "list", "--porcelain"]:
            text = f"worktree {cmd[2]}\nHEAD 0\nbranch refs/heads/main\n\n"
            for path, branch, stale in repo.get("worktrees", []):
                text += f"worktree {path}\nHEAD 0\nbranch refs/heads/{branch}\n" + ("prunable gitdir file points to non-existent location\n" if stale else "") + "\n"
            return out(text)
        raise AssertionError(f"unexpected git command: {args}")


class TestStatusSync(ConfigFileTestCase):
    """status shows only what needs attention: missing repos and work only on this machine (ADR-0021)."""

    def setUp(self):
        super().setUp()
        self.write({"workspace_root": str(self.root), "repos": [
            {"url": "u1", "path": "code/personal/busy"}, {"url": "u2", "path": "code/personal/clean"},
            {"url": "u3", "path": "code/personal/lonely"}, {"url": "u4", "path": "code/personal/gone"}]})
        for d in ws.TOP_LEVEL_DIRS:
            (self.root / d).mkdir(exist_ok=True)
        for name in ("busy", "clean", "lonely"):
            self.clone_on_disk(f"code/personal/{name}")
        self.busy = str(self.root / "code/personal/busy")
        self.git = SyncGit({
            self.busy: {
                "uncommitted": 11, "unpushed": 2, "stashes": 1,
                "branches": [("*", "refs/heads/main", "refs/remotes/origin/main", "[ahead 2, behind 3]", 2),
                             (" ", "refs/heads/merged", "", "", 0),
                             (" ", "refs/heads/old", "refs/remotes/origin/main", "[behind 200]", 0),
                             (" ", "refs/heads/idea", "refs/remotes/origin/idea", "[gone]", 3)]},
            str(self.root / "code/personal/clean"): {"branches": [("*", "refs/heads/main", "refs/remotes/origin/main", "", 0)]},
            str(self.root / "code/personal/lonely"): {"remotes": []},
        })

    def status(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with patch("subprocess.run", side_effect=self.git), redirect_stdout(out), redirect_stderr(err):
            ws.main(["status", *args])
        self.assertEqual(err.getvalue(), "")
        return out.getvalue()

    def repo(self, path):
        return next(r for r in json.loads(self.status("--json"))["repos"] if r["path"] == path)

    def test_json_fields(self):
        busy = self.repo("code/personal/busy")
        self.assertEqual({k: busy[k] for k in ("uncommitted", "unpushed", "behind", "no_upstream", "stashes", "remote", "worktrees")},
                         {"uncommitted": 11, "unpushed": 2, "behind": 3, "no_upstream": 1, "stashes": 1, "remote": True,
                          "worktrees": []})
        self.assertFalse(self.repo("code/personal/lonely")["remote"])
        self.assertNotIn("uncommitted", self.repo("code/personal/gone"))
        self.assertEqual(json.loads(self.status("--json"))["unsynced"], 2)

    def test_behind_counts_only_the_checked_out_branch(self):
        self.assertEqual(self.repo("code/personal/busy")["behind"], 3)  # not 3 + 200

    def test_a_merged_branch_with_no_upstream_isnt_at_risk(self):
        self.assertEqual(self.repo("code/personal/busy")["no_upstream"], 1)  # "idea" counts; "merged" doesn't

    def test_layout(self):
        lines = self.status().splitlines()
        self.assertEqual(lines[0], "machine:         m")
        self.assertEqual(lines[1], f"workspace root:  {self.root}")
        self.assertEqual(lines[2], f"config folder:   {self.config_dir}")
        self.assertEqual(lines[3], "repos:           4: 1 fine, 2 with local work, 1 missing")
        self.assertEqual(lines[4], "folders:         all 6 present")
        self.assertEqual(lines[6:8], ["MISSING", "code/personal/gone  Clone with: workspace init"])
        header = lines[9]
        self.assertTrue(header.startswith("LOCAL WORK"), header)
        self.assertTrue(header.endswith("CHANGED  UNPUSHED  BEHIND  STASH  BRANCHES"), header)
        rows = lines[10:]
        self.assertEqual([r.split()[0] for r in rows], ["code/personal/busy", "code/personal/lonely"])
        self.assertEqual(rows[0].split()[1:], ["11", "2", "3", "1", "1"])
        self.assertTrue(rows[1].endswith("no remote"), rows[1])
        for row in rows:  # each number ends under the end of its heading
            for _, label in ws.SYNC_COLUMNS:
                end = header.index(label) + len(label)
                self.assertIn(row[end - 1:end], (" ", *"0123456789"), row)

    def test_rows_are_sorted_by_path(self):
        self.write({"workspace_root": str(self.root), "repos": [
            {"url": "u3", "path": "code/personal/lonely"}, {"url": "u1", "path": "code/personal/busy"}]})
        rows = [l.split()[0] for l in self.status().splitlines() if l.startswith("code/")]
        self.assertEqual(rows, sorted(rows))

    def test_one_line_when_everything_is_fine(self):
        self.write({"workspace_root": str(self.root), "repos": [{"url": "u2", "path": "code/personal/clean"}]})
        lines = self.status().splitlines()
        self.assertEqual(lines[3:], ["repos:           all 1 cloned, committed and pushed", "folders:         all 6 present"])

    def test_worktrees_all_clean_are_one_line(self):
        wt = self.root / "code/personal/busy/.claude/worktrees"
        for name in ("a", "b"):
            (wt / name).mkdir(parents=True)
            self.git.repos[str(wt / name)] = {}
        self.git.repos[self.busy]["worktrees"] = [(str(wt / "a"), "a", False), (str(wt / "b"), "b", False)]
        self.assertIn("\n  2 worktrees in .claude/worktrees/, all clean\n", self.status())

    def test_a_worktree_with_changes_or_gone_is_listed(self):
        (self.root / "wt-a").mkdir()
        self.git.repos[str(self.root / "wt-a")] = {"uncommitted": 5}
        self.git.repos[str(self.root / "code/personal/clean")]["worktrees"] = [
            (str(self.root / "wt-a"), "feature", False), (str(self.root / "wt-gone"), "hotfix", True)]
        out = self.status()
        self.assertIn("code/personal/clean", out)  # clean itself, but its worktrees aren't
        self.assertIn("  (feature)  5 changed", out)
        self.assertIn("  (hotfix)  stale: its folder is gone. Clean up with: git -C code/personal/clean worktree prune", out)
        clean = self.repo("code/personal/clean")
        self.assertEqual([(w["branch"], w["uncommitted"], w["stale"]) for w in clean["worktrees"]],
                         [("feature", 5, False), ("hotfix", 0, True)])

    def test_waiting_changes_from_other_machines(self):
        (self.config_dir / "migrations.jsonl").write_text(json.dumps(
            {"id": "01900000-0000-7000-8000-000000000000", "kind": "move", "path_from": "a", "path_to": "b"}) + "\n")
        self.assertTrue(self.status().endswith(
            "1 change from other machines is waiting. See them with: workspace migrate --dry-run\n"))

    def test_a_clone_git_cant_read_gets_no_fields(self):
        del self.git.repos[str(self.root / "code/personal/clean")]
        self.assertEqual(set(self.repo("code/personal/clean")), {"section", "path", "url", "status"})

    def test_status_never_fetches(self):
        self.status()
        self.assertFalse([c for c in self.git.calls if any(w in c for w in ("fetch", "pull", "push"))])


class ConfigRepoGit:
    """A subprocess.run stand-in for the git commands doctor runs in the config repo."""

    def __init__(self, remotes="origin\n", changes="", unpushed="0\n", tracked=False, ignored=True):
        self.remotes, self.changes, self.unpushed = remotes, changes, unpushed
        self.tracked, self.ignored = tracked, ignored
        self.calls = []

    def __call__(self, cmd, **kwargs):
        self.calls.append(cmd)
        args = cmd[3:]
        def out(code=0, text=""):
            return MagicMock(returncode=code, stdout=text, stderr="")
        if args == ["remote"]:
            return out(text=self.remotes)
        if args[:2] == ["status", "--porcelain"]:
            return out(text=self.changes)
        if args[:2] == ["rev-list", "--count"]:
            return out(text=self.unpushed)
        if args[0] == "ls-files":
            return out(0 if self.tracked else 1)
        if args[0] == "check-ignore":
            return out(0 if self.ignored else 1)
        raise AssertionError(f"unexpected git command: {args}")


class TestDoctor(ConfigFileTestCase):
    """workspace doctor: a checklist of this machine's setup of the tool (ADR-0022)."""

    def write(self, config):
        super().write({"schema_version": 1, **config})

    def setUp(self):
        super().setUp()
        self.write({"workspace_root": str(self.root), "repos": [], "machines": {"m": {}}})
        self.git = ConfigRepoGit()
        state = patch.object(ws, "MOVE_LOG", self.root / "state" / "moves.jsonl")
        which = patch.object(ws.shutil, "which", return_value="/usr/bin/git")
        for p in (state, which):
            p.start()
            self.patches.append(p)

    def doctor(self, *args):
        out, err = io.StringIO(), io.StringIO()
        code = 0
        with patch("subprocess.run", side_effect=self.git), redirect_stdout(out), redirect_stderr(err):
            try:
                ws.main(["doctor", *args])
            except SystemExit as e:
                code = e.code
        return code, out.getvalue(), err.getvalue()

    def statuses(self):
        """{check name: (status, detail)}, checking the exit code matches the problems found."""
        code, out, _ = self.doctor("--json")
        data = json.loads(out)
        self.assertEqual(code, ws.EXIT_FAILED if data["problems"] else 0)
        self.assertEqual(data["problems"], sum(c["status"] == "problem" for c in data["checks"]))
        self.assertEqual(data["warnings"], sum(c["status"] == "warning" for c in data["checks"]))
        return {c["name"]: (c["status"], c["detail"]) for c in data["checks"]}

    def test_all_well_lists_every_check(self):
        code, out, err = self.doctor()
        self.assertEqual((code, err), (0, ""))
        lines = out.splitlines()
        self.assertEqual(lines[0].split(), ["RESULT", "CHECK", "FOUND"])
        self.assertEqual([l.split()[1] for l in lines[1:11]],
                         ["git", "config", "machine", "machine", "workspace", "dotfiles", "config", "local", "migrations", "state"])
        self.assertTrue(lines[1].startswith("[ok]       git"), lines[1])
        self.assertIn("\n[skipped]  dotfiles", out)
        self.assertEqual(lines[0].index("CHECK"), lines[1].index("git"))
        self.assertEqual(lines[0].index("FOUND"), lines[1].index("/usr/bin/git"))
        self.assertEqual(lines[-1], "All checks passed.")

    def test_every_check_is_in_the_json(self):
        _, out, _ = self.doctor("--json")
        data = json.loads(out)
        self.assertEqual([c["name"] for c in data["checks"]],
                         ["git", "config", "machine name", "machine settings", "workspace root", "dotfiles",
                          "config repo", "local config kept local", "migrations", "state folder"])
        self.assertEqual(set(data["checks"][0]), {"name", "status", "detail", "fix"})

    def test_problems(self):
        cases = [
            ("no git", lambda: patch.object(ws.shutil, "which", return_value=None), "git"),
            ("no machine name", lambda: patch.dict(os.environ, {"WORKSPACE_MACHINE": ""}), "machine name"),
            ("state not writable", lambda: patch.object(ws.os, "access", return_value=False), "state folder"),
        ]
        for label, make_patch, name in cases:
            with self.subTest(label), make_patch():
                self.assertEqual(self.statuses()[name][0], "problem")

    def test_no_config_is_a_problem_and_skips_what_needs_it(self):
        self.config_file.unlink()
        statuses = self.statuses()
        self.assertEqual(statuses["config"][0], "problem")
        self.assertEqual(statuses["workspace root"], ("skipped", "needs a config"))
        self.assertEqual(statuses["git"][0], "ok")

    def test_unreadable_config(self):
        self.config_file.write_text("{bad")
        status, detail = self.statuses()["config"]
        self.assertEqual(status, "problem")
        self.assertIn("not valid JSON", detail)

    def test_warnings_dont_fail(self):
        self.write({"workspace_root": str(self.root / "nowhere"), "repos": [], "dotfiles": str(self.root / "dots"),
                    "machines": {"other": {}}})
        statuses = self.statuses()
        for name in ("workspace root", "dotfiles", "machine settings"):
            self.assertEqual(statuses[name][0], "warning", name)
        code, out, _ = self.doctor()
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines()[-1], "All checks passed, with 3 warnings.")

    def test_config_repo(self):
        (self.config_dir / ".git").mkdir()
        cases = [
            ("clean", ConfigRepoGit(), "config repo", ("ok", "committed and pushed")),
            ("no remote", ConfigRepoGit(remotes=""), "config repo", ("warning", "no remote, so other machines can't get it")),
            ("uncommitted", ConfigRepoGit(changes=" M config.json\n"), "config repo", ("warning", "1 not committed")),
            ("unpushed", ConfigRepoGit(unpushed="2\n"), "config repo", ("warning", "2 not pushed")),
            ("not ignored", ConfigRepoGit(ignored=False), "local config kept local",
             ("warning", "config.local.json isn't in .gitignore")),
            ("committed", ConfigRepoGit(tracked=True), "local config kept local",
             ("problem", "config.local.json is committed, so every machine gets this one's name")),
        ]
        for label, git, name, expected in cases:
            with self.subTest(label):
                self.git = git
                self.assertEqual(self.statuses()[name], expected)

    def test_config_repo_checks_are_skipped_without_one(self):
        statuses = self.statuses()
        self.assertEqual(statuses["config repo"], ("skipped", "the config folder isn't a git repo"))
        self.assertEqual(self.git.calls, [])

    def test_migrations(self):
        (self.config_dir / ".git").mkdir()
        (self.config_dir / "migrations.jsonl").write_text('{"id": "x"}\n')
        status, detail = self.statuses()["migrations"]
        self.assertEqual(status, "problem")
        self.assertIn("line 1", detail)
        (self.config_dir / "migrations.jsonl").write_text(
            '{"id": "x", "kind": "move", "path_from": "a", "path_to": "b"}\n')
        self.assertEqual(self.statuses()["migrations"][0], "warning")
        (self.config_dir / ".gitattributes").write_text("migrations.jsonl merge=union\n")
        self.assertEqual(self.statuses()["migrations"], ("ok", "1, 0 handled here"))

    def test_a_fix_sits_under_its_check(self):
        self.write({"workspace_root": str(self.root / "nowhere"), "repos": []})
        lines = self.doctor()[1].splitlines()
        i = next(i for i, l in enumerate(lines) if "workspace root" in l)
        self.assertTrue(lines[i].startswith("[warning]  workspace root"), lines[i])
        self.assertEqual(lines[i + 1].strip(), "Create it with: workspace init")
        self.assertEqual(lines[i + 1].index("Create"), lines[i].index(str(self.root)))  # under the detail column

    def test_problem_summary(self):
        with patch.object(ws.shutil, "which", return_value=None):
            self.write({"workspace_root": str(self.root / "nowhere"), "repos": []})
            code, out, _ = self.doctor()
        self.assertEqual(code, ws.EXIT_FAILED)
        self.assertEqual(out.splitlines()[-1], "1 problem found, and 1 warning.")

    def test_color_only_on_a_terminal(self):
        tty = io.StringIO()
        tty.isatty = lambda: True
        with patch("subprocess.run", side_effect=self.git), redirect_stdout(tty):
            ws.main(["doctor"])
        self.assertIn("[\033[32mok\033[0m]", tty.getvalue())
        for env, flag in (({"NO_COLOR": "1"}, []), ({}, ["--no-color"])):
            plain = io.StringIO()
            plain.isatty = lambda: True
            with patch("subprocess.run", side_effect=self.git), patch.dict(os.environ, env), redirect_stdout(plain):
                ws.main(["doctor", *flag])
            self.assertNotIn("\033[", plain.getvalue())
        self.assertNotIn("\033[", self.doctor()[1])  # not a terminal

    def test_doctor_changes_nothing(self):
        (self.config_dir / ".git").mkdir()
        before = {p: p.stat().st_mtime_ns for p in self.root.rglob("*")}
        self.doctor()
        self.assertEqual(before, {p: p.stat().st_mtime_ns for p in self.root.rglob("*")})
        self.assertFalse([c for c in self.git.calls if c[3] not in ("remote", "status", "rev-list", "ls-files", "check-ignore")])


class TestSchemaVersion(ConfigFileTestCase):
    """config.json and config.local.json carry a schema_version (ADR-0023)."""

    def setUp(self):
        super().setUp()
        self.local_file = self.config_dir / "config.local.json"
        p = patch.object(ws, "LOCAL_CONFIG_FILE", self.local_file)
        p.start()
        self.patches.append(p)

    def status_code(self):
        code, out, err = self.run_cli(["status"])
        return code, err

    def test_the_current_shape_without_a_version_is_read(self):
        self.write({"workspace_root": str(self.root), "repos": []})
        self.assertEqual(self.status_code()[0], 0)

    def test_older_shapes_without_a_version_are_refused(self):
        cases = [
            ({"code": {"repos": [{"url": "u", "path": "code/p/app"}]}}, "code.repos"),
            ({"studio": {"categories": ["productions"]}}, "studio.categories"),
            ({"machines": {"m": {"code_orgs": ["org-1"]}}}, "machines.m.code_orgs"),
        ]
        for old, key in cases:
            with self.subTest(key):
                self.write({"workspace_root": str(self.root), **old})
                code, err = self.status_code()
                self.assertEqual(code, ws.EXIT_CANNOT_RUN)
                self.assertTrue(err.startswith("config.json is in an older shape\n"), err)
                self.assertIn(key, err)
                self.assertIn(ws.CHANGELOG_URL, err)

    def test_a_newer_version_is_refused(self):
        self.write({"schema_version": 2, "workspace_root": str(self.root)})
        code, err = self.status_code()
        self.assertEqual(code, ws.EXIT_CANNOT_RUN)
        self.assertIn("written by a newer workspace-manager", err)
        self.assertIn("Upgrade it with uv tool upgrade workspace-manager", err)

    def test_a_version_that_isnt_a_whole_number_is_refused(self):
        for bad in ("1", 1.5, 0, True):
            with self.subTest(bad):
                self.write({"schema_version": bad, "workspace_root": str(self.root)})
                self.assertEqual(self.status_code()[0], ws.EXIT_CANNOT_RUN)

    def test_the_known_version_is_read(self):
        self.write({"schema_version": 1, "workspace_root": str(self.root)})
        self.assertEqual(self.status_code()[0], 0)

    def test_writing_adds_the_version_first(self):
        self.write({"workspace_root": str(self.root), "repos": []})
        self.run_cli(["config", "add", "git@x:you/app.git", "--path", "code/personal/app"])
        self.assertEqual(list(self.read())[0], "schema_version")
        self.assertEqual(self.read()["schema_version"], 1)

    def test_local_config_versions(self):
        self.write({"schema_version": 1, "workspace_root": str(self.root)})
        self.local_file.write_text('{"schema_version": 2, "machine": "m"}')
        with patch.dict(os.environ, {"WORKSPACE_MACHINE": ""}):
            code, err = self.status_code()
        self.assertEqual(code, ws.EXIT_CANNOT_RUN)
        self.assertIn("config.local.json was written by a newer workspace-manager", err)
        self.local_file.write_text('{"machine": "m"}')
        ws.write_local_config(ws.read_local_config())
        self.assertEqual(json.loads(self.local_file.read_text()), {"schema_version": 1, "machine": "m"})

    def test_the_example_config_has_the_current_version(self):
        example = json.loads((Path(ws.__file__).parent / "config.example.json").read_text())
        self.assertEqual(list(example)[0], "schema_version")
        self.assertEqual(example["schema_version"], ws.CONFIG_SCHEMA_VERSION)

    def test_doctor_warns_about_a_missing_version(self):
        self.write({"workspace_root": str(self.root)})
        self.local_file.write_text('{"machine": "m"}')
        out, err = io.StringIO(), io.StringIO()
        with patch.object(ws.shutil, "which", return_value="/usr/bin/git"), \
             patch.object(ws, "MOVE_LOG", self.root / "state" / "moves.jsonl"), \
             patch.dict(os.environ, {"WORKSPACE_MACHINE": ""}), redirect_stdout(out), redirect_stderr(err):
            try:
                ws.main(["doctor", "--json"])
            except SystemExit:
                pass
        checks = {c["name"]: c for c in json.loads(out.getvalue())["checks"]}
        self.assertEqual(checks["config"]["status"], "warning")
        self.assertIn("no schema_version", checks["config"]["detail"])
        self.assertEqual(checks["machine name"]["status"], "warning")

