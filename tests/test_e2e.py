"""End-to-end test: the built package, run as a user runs it, against real git.

Builds the wheel, installs it with `uv tool install` into temporary tool
folders, as a user installs it, and takes a throwaway
workspace through config, init, scan, move, drift and pull. Everything lives in
a temporary directory: config and state through $XDG_CONFIG_HOME and
$XDG_STATE_HOME, git's global config through $GIT_CONFIG_GLOBAL, and
`workspace_root` is an absolute temporary path. It never touches the real
workspace, config, or move log.

Slower than the unit tests and needs `uv` and `git`, so it's a separate module:

    uv run python -m unittest tests.test_e2e -v

Set E2E_WHEEL to a built wheel to test that wheel instead of building one.
"""

import glob
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
VERSION = next(line.split('"')[1] for line in (REPO / "pyproject.toml").read_text().splitlines()
               if line.startswith("version = "))


@unittest.skipUnless(shutil.which("uv") and shutil.which("git"), "needs uv and git")
class TestEndToEnd(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls.tmp = Path(cls._tmp.name)
        cls.ws_root = cls.tmp / "ws"
        cls.remotes = cls.tmp / "remotes"
        cls.config_dir = cls.tmp / "xdg" / "workspace-manager"
        gitconfig = cls.tmp / "gitconfig"
        gitconfig.write_text("[user]\n\tname = e2e\n\temail = e2e@example.com\n[init]\n\tdefaultBranch = main\n")
        cls.env = {
            **os.environ,
            "XDG_CONFIG_HOME": str(cls.tmp / "xdg"),
            "XDG_STATE_HOME": str(cls.tmp / "state"),
            "GIT_CONFIG_GLOBAL": str(gitconfig),
            "GIT_CONFIG_NOSYSTEM": "1",
            "WORKSPACE_MACHINE": "",
            "UV_TOOL_DIR": str(cls.tmp / "uv-tools"),
            "UV_TOOL_BIN_DIR": str(cls.tmp / "bin"),
        }
        cls.wheel = os.environ.get("E2E_WHEEL") or cls.build()
        subprocess.run(["uv", "tool", "install", "--quiet", cls.wheel], env=cls.env, check=True,
                       capture_output=True)
        cls.exe = str(cls.tmp / "bin" / "workspace")
        cls.ws_root.mkdir()
        cls.remotes.mkdir()
        for name in ("app", "lib", "tool"):
            cls.make_remote(name)

    @classmethod
    def tearDownClass(cls):
        cls._tmp.cleanup()

    @classmethod
    def build(cls):
        out = cls.tmp / "dist"
        subprocess.run(["uv", "build", "--wheel", "--out-dir", str(out)], cwd=REPO, check=True,
                       capture_output=True, env=cls.env)
        return glob.glob(str(out / "*.whl"))[0]

    @classmethod
    def git(cls, *args, cwd=None):
        return subprocess.run(["git", *args], cwd=cwd, env=cls.env, check=True, capture_output=True, text=True)

    @classmethod
    def make_remote(cls, name):
        bare = cls.remotes / f"{name}.git"
        cls.git("init", "-q", "--bare", str(bare))
        work = cls.tmp / f"seed-{name}"
        cls.git("init", "-q", str(work))
        (work / "README.md").write_text(f"# {name}\n")
        cls.git("add", ".", cwd=work)
        cls.git("commit", "-qm", "init", cwd=work)
        cls.git("push", "-q", str(bare), "main", cwd=work)

    def url(self, name):
        return f"file://{self.remotes / name}.git"

    def ws(self, *args):
        """Run the installed command; returns (exit code, stdout, stderr)."""
        result = subprocess.run([self.exe, *args], env=self.env, capture_output=True, text=True)
        return result.returncode, result.stdout, result.stderr

    def ok(self, *args):
        code, out, err = self.ws(*args)
        self.assertEqual(code, 0, f"workspace {' '.join(args)}\n{err}")
        return out

    def write_config(self, config):
        self.config_dir.mkdir(parents=True, exist_ok=True)
        (self.config_dir / "config.json").write_text(json.dumps(config, indent=2))

    def test_a_workspace_from_start_to_finish(self):
        """One story, in order: each step builds on the last."""
        w = self.ws_root

        with self.subTest("the installed version"):
            self.assertEqual(self.ok("--version").strip(), f"workspace {VERSION}")

        with self.subTest("config init ships a usable example"):
            self.ok("config", "init")
            example = json.loads(self.ok("config", "show"))
            self.assertIn("repos", example)
            self.assertIn("layout", example)

        self.write_config({
            "workspace_root": str(w),
            "repos": [{"url": self.url("app"), "path": "code/personal/app"},
                      {"url": self.url("lib"), "path": "external-code/lib", "mode": "read"}],
            "layout": ["studio/productions"],
            "machines": {"e2e": {"skip": ["notebooks"]}},
        })
        (self.config_dir / "config.local.json").write_text('{"machine": "e2e"}')

        with self.subTest("the machine name comes from config.local.json"):
            self.assertEqual(json.loads(self.ok("status", "--json"))["machine"], "e2e")

        with self.subTest("init clones, creates the layout, and skips what the machine skips"):
            self.ok("init")
            self.assertTrue((w / "code/personal/app/.git").is_dir())
            self.assertTrue((w / "external-code/lib/.git").is_dir())
            self.assertTrue((w / "studio/productions").is_dir())
            self.assertFalse((w / "notebooks").exists())

        with self.subTest("a read-mode repo can't push, and the guard is written"):
            push = self.git("remote", "get-url", "--push", "origin", cwd=w / "external-code/lib").stdout.strip()
            self.assertEqual(push, "DISABLED")
            self.assertTrue((w / "external-code/CLAUDE.md").is_file())

        with self.subTest("validate passes"):
            self.ok("validate")

        (w / "code/personal/app/notes.md").write_text("draft\n")
        with self.subTest("status shows work that's only on this machine, from real git"):
            code, out, err = self.ws("status", "--json")
            app = next(r for r in json.loads(out)["repos"] if r["path"] == "code/personal/app")
            self.assertEqual((app["uncommitted"], app["unpushed"], app["no_upstream"], app["stashes"], app["remote"]),
                             (1, 0, 0, 0, True))
            self.git("add", ".", cwd=w / "code/personal/app")
            self.git("commit", "-qm", "notes", cwd=w / "code/personal/app")
            self.git("switch", "-qc", "idea", cwd=w / "code/personal/app")
            self.git("commit", "-q", "--allow-empty", "-m", "idea", cwd=w / "code/personal/app")
            self.git("switch", "-q", "main", cwd=w / "code/personal/app")
            code, out, err = self.ws("status", "--json")
            app = next(r for r in json.loads(out)["repos"] if r["path"] == "code/personal/app")
            self.assertEqual((app["uncommitted"], app["unpushed"], app["no_upstream"]), (0, 2, 1))
            code, out, err = self.ws("status")
            self.assertIn("LOCAL WORK", out)
            self.git("push", "-q", "origin", "main", "idea", cwd=w / "code/personal/app")
            self.git("branch", "-q", "-u", "origin/idea", "idea", cwd=w / "code/personal/app")
            code, out, err = self.ws("status", "--json")
            app = next(r for r in json.loads(out)["repos"] if r["path"] == "code/personal/app")
            self.assertEqual((app["unpushed"], app["no_upstream"]), (0, 0))
            self.assertNotIn("LOCAL WORK", self.ws("status")[1])

        self.git("clone", "-q", self.url("tool"), str(w / "code/personal/tool"))
        with self.subTest("scan finds a repo config doesn't list, and config add records it"):
            found = [r["path"] for r in json.loads(self.ok("scan", "--json"))["repos"]]
            self.assertEqual(found, ["code/personal/tool"])
            self.ok("config", "add", self.url("tool"), "--path", "code/personal/tool")
            paths = [r["path"] for r in json.loads(self.ok("status", "--json"))["repos"]]
            self.assertIn("code/personal/tool", paths)

        (w / "code/personal/app/.venv").mkdir()
        (w / "code/personal/app/.venv/pyvenv.cfg").write_text("home = /usr/bin\n")
        with self.subTest("move refuses on a finding, and moves with --force"):
            code, _, _ = self.ws("move", "code/personal/app", "code/org-2/app")
            self.assertEqual(code, 1)
            self.assertTrue((w / "code/personal/app").is_dir())
            self.ok("move", "code/personal/app", "code/org-2/app", "--force")
            self.assertTrue((w / "code/org-2/app/.git").is_dir())
            paths = [r["path"] for r in json.loads(self.ok("status", "--json"))["repos"]]
            self.assertIn("code/org-2/app", paths)

        with self.subTest("every move is logged"):
            log = (self.tmp / "state/workspace-manager/moves.jsonl").read_text().splitlines()
            self.assertEqual([json.loads(line)["path_to"] for line in log], ["code/org-2/app"])

        with self.subTest("move never overwrites, even with --force"):
            code, _, _ = self.ws("move", "code/personal/tool", "code/org-2/app", "--force")
            self.assertEqual(code, 1)
            self.assertTrue((w / "code/personal/tool/.git").is_dir())

        os.rename(w / "code/personal/tool", w / "code/personal/tool-by-hand")
        with self.subTest("validate says where a repo moved by hand went"):
            code, out, _ = self.ws("validate", "--json")
            self.assertEqual(code, 1)
            self.assertIn("Missing repo: code/personal/tool (a clone of its URL is at code/personal/tool-by-hand)",
                          json.loads(out)["errors"])
        os.rename(w / "code/personal/tool-by-hand", w / "code/personal/tool")

        self.git("remote", "set-url", "origin", self.url("elsewhere"), cwd=w / "code/personal/tool")
        with self.subTest("validate reports a changed remote"):
            _, out, _ = self.ws("validate", "--json")
            self.assertTrue(any(e.startswith("Remote changed: code/personal/tool") for e in json.loads(out)["errors"]))
        self.git("remote", "set-url", "origin", self.url("tool"), cwd=w / "code/personal/tool")

        with self.subTest("a move is undone by moving it back"):
            self.ok("move", "code/org-2/app", "code/personal/app", "--force")
            self.ok("validate")

        with self.subTest("pull"):
            self.ok("pull")

        self.write_config({"workspace_root": str(w), "repos": [{"url": "u", "path": "code/no-org"}]})
        with self.subTest("a config it can't use exits 2, with nothing on stdout"):
            code, out, _ = self.ws("status")
            self.assertEqual((code, out), (2, ""))


    def test_a_move_reaches_another_machine(self):
        """Two machines share a config repo: a move on one is replayed on the other (ADR-0019)."""
        config_remote = self.tmp / "remotes/config.git"
        self.git("init", "-q", "--bare", str(config_remote))

        def machine(name):
            home = self.tmp / name
            env = {**self.env, "HOME": str(home), "XDG_CONFIG_HOME": str(home / ".config"),
                   "XDG_STATE_HOME": str(home / ".local/state")}
            return home, env, home / ".config/workspace-manager"

        def run(env, *args):
            result = subprocess.run([self.exe, *args], env=env, capture_output=True, text=True)
            return result.returncode, result.stdout, result.stderr

        def git_in(env, path, *args):
            return subprocess.run(["git", "-C", str(path), *args], env=env, check=True, capture_output=True, text=True)

        home_a, env_a, cfg_a = machine("machine-a")
        home_b, env_b, cfg_b = machine("machine-b")

        # Machine A writes the shared config and pushes it
        subprocess.run(["git", "clone", "-q", str(config_remote), str(cfg_a)], env=env_a, check=True, capture_output=True)
        (cfg_a / "config.json").write_text(json.dumps({
            "workspace_root": "~/Workspace",
            "repos": [{"url": self.url("app"), "path": "code/personal/app"}],
        }))
        (cfg_a / ".gitignore").write_text("config.local.json\n")
        (cfg_a / "config.local.json").write_text('{"machine": "a"}')
        git_in(env_a, cfg_a, "add", "-A")
        git_in(env_a, cfg_a, "commit", "-qm", "config")
        git_in(env_a, cfg_a, "push", "-q", "origin", "HEAD")

        # Machine B clones it and sets up, so it has the repo at the old path
        subprocess.run(["git", "clone", "-q", str(config_remote), str(cfg_b)], env=env_b, check=True, capture_output=True)
        (cfg_b / "config.local.json").write_text('{"machine": "b"}')
        self.assertEqual(run(env_a, "init")[0], 0)
        self.assertEqual(run(env_b, "init")[0], 0)
        self.assertTrue((home_b / "Workspace/code/personal/app/.git").is_dir())

        with self.subTest("a move on machine A is recorded and pushed"):
            code, _, err = run(env_a, "move", "code/personal/app", "code/org-2/app")
            self.assertEqual(code, 0, err)
            self.assertIn("Your other machines replay it once the config repo is pushed.", err)
            [migration] = [json.loads(l) for l in (cfg_a / "migrations.jsonl").read_text().splitlines()]
            code, out, _ = run(env_a, "doctor", "--json")
            flagged = {c["name"]: c["status"] for c in json.loads(out)["checks"] if c["status"] in ("warning", "problem")}
            self.assertEqual((code, flagged), (0, {"config repo": "warning"}))
            self.assertEqual((migration["path_from"], migration["machine"]), ("code/personal/app", "a"))
            git_in(env_a, cfg_a, "add", "-A")
            git_in(env_a, cfg_a, "commit", "-qm", "Move app")
            git_in(env_a, cfg_a, "push", "-q", "origin", "HEAD")
            code, _, err = run(env_a, "doctor")
            self.assertEqual(code, 0, err)

        git_in(env_b, cfg_b, "pull", "-q")
        with self.subTest("machine B is told a move is waiting, and sees it in a dry run"):
            self.assertIn("1 change from other machines is waiting", run(env_b, "pull")[2])
            code, out, _ = run(env_b, "migrate", "--dry-run", "--json")
            self.assertEqual([m["state"] for m in json.loads(out)["migrations"]], ["pending"])
            self.assertTrue((home_b / "Workspace/code/personal/app").is_dir())

        with self.subTest("machine B replays it, and matches the config"):
            code, _, err = run(env_b, "migrate")
            self.assertEqual(code, 0, err)
            self.assertTrue((home_b / "Workspace/code/org-2/app/.git").is_dir())
            self.assertFalse((home_b / "Workspace/code/personal/app").exists())
            self.assertEqual(run(env_b, "validate")[0], 0)
            local = json.loads((cfg_b / "config.local.json").read_text())
            self.assertEqual(local, {"schema_version": 1, "machine": "b", "applied_migrations": [migration["id"]]})

        renamed = self.remotes / "app-renamed.git"
        subprocess.run(["git", "clone", "-q", "--bare", str(self.remotes / "app.git"), str(renamed)],
                       env=self.env, check=True, capture_output=True)
        with self.subTest("a URL change on machine A reaches machine B's clone"):
            code, _, err = run(env_a, "config", "set-url", "code/org-2/app", f"file://{renamed}")
            self.assertEqual(code, 0, err)
            origin_a = git_in(env_a, home_a / "Workspace/code/org-2/app", "remote", "get-url", "origin").stdout.strip()
            self.assertEqual(origin_a, f"file://{renamed}")
            git_in(env_a, cfg_a, "add", "-A")
            git_in(env_a, cfg_a, "commit", "-qm", "Rename app")
            git_in(env_a, cfg_a, "push", "-q", "origin", "HEAD")
            git_in(env_b, cfg_b, "pull", "-q")
            code, _, err = run(env_b, "migrate")
            self.assertEqual(code, 0, err)
            origin_b = git_in(env_b, home_b / "Workspace/code/org-2/app", "remote", "get-url", "origin").stdout.strip()
            self.assertEqual(origin_b, f"file://{renamed}")
            self.assertEqual(run(env_b, "validate")[0], 0)
            self.assertEqual(run(env_b, "pull")[0], 0)

        with self.subTest("replaying again changes nothing, and adds no migration"):
            code, _, err = run(env_b, "migrate")
            self.assertEqual(code, 0)
            self.assertIn("caught up", err)
            self.assertEqual(len((cfg_b / "migrations.jsonl").read_text().splitlines()), 2)
            self.assertEqual(git_in(env_b, cfg_b, "status", "--porcelain").stdout, "")

if __name__ == "__main__":
    unittest.main()
