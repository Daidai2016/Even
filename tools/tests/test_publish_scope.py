"""Offline release checks. Uses only disposable repositories under work/."""
from pathlib import Path
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools/lib"))
sys.path.insert(0, str(ROOT / "tools/tests"))
from offline_lab import copy_guard
import publish_scope as scope


class Publication(unittest.TestCase):
    def setUp(self):
        (ROOT / "work").mkdir(exist_ok=True)
        temp = tempfile.TemporaryDirectory(dir=ROOT / "work")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "repo"
        self.root.mkdir()
        self.use(patch.object(scope.guard, "ROOT", self.root))
        # On Windows, clearing os.environ loses unrelated empty values inherited from Git.
        values = dict(GIT_CONFIG_COUNT="0", GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
                      GIT_ALLOW_PROTOCOL="file", GIT_TERMINAL_PROMPT="0",
                      CODEX_DESIGN_LOCAL=str(self.root.parent / "empty"),
                      GIT_INDEX_FILE=None, GIT_WORK_TREE=None, GIT_DIR=None)
        for name, value in values.items():
            if name in os.environ:
                self.addCleanup(os.environ.__setitem__, name, os.environ[name])
            else:
                self.addCleanup(os.environ.pop, name, None)
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
        def lab_path(arg):
            return self.root.parent / "fixed-local" if arg == "D:/Codex_Design_Local" else Path(arg)
        self.use(patch.object(scope.guard, "Path", lab_path))
        self.git = scope.git
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Offline Test")
        self.git("config", "user.email", "offline@example.invalid")
        self.file = self.root / "a.txt"
        self.file.write_bytes(b"base\n")
        self.git("add", ".")
        self.git("commit", "-qm", "base")
        self.base = scope.state()[1]
        self.file.write_bytes(b"edited\n")

    def use(self, ctx):
        ctx.start()
        self.addCleanup(ctx.stop)

    def run_plan(self, *answers, validate=None):
        with patch("builtins.input", side_effect=answers), patch.object(scope, "validate", side_effect=validate):
            return scope.prepare("main", self.base)

    def test_long_document_and_target(self):
        for file in ("task_menu_v1.ps1", "bootstrap_workspace.ps1"):
            path = self.root / "tools" / file
            path.parent.mkdir(exist_ok=True)
            path.write_text("# fixture")
        rel = "docs/" + "a" * 100 + "/" + "b" * 80 + "/"
        folder = scope.guard.disk_path(self.root / rel)
        folder.mkdir(parents=True)
        self.addCleanup(shutil.rmtree, folder.parent)
        target = folder / ("x" * 70 + ".md")
        doc = folder / ("y" * 70 + ".md")
        self.assertGreater(len(str(doc)), 260)
        target.write_text("ok")
        doc.write_text("[ref](" + target.name + ")")
        self.git("config", "core.longpaths", "false")
        self.git("add", ".")
        scope.guard.audit()
        self.assertFalse(self.git("diff", "--name-only"))
        target.unlink()
        with self.assertRaisesRegex(ValueError, "引用失效"):
            scope.guard.audit("changed")

    def test_partial(self):
        self.git("add", ".")
        self.file.write_bytes(b"later\n")
        self.run_plan("1", "test", "y")
        self.assertEqual(self.git("show", "HEAD:a.txt"), b"edited\n")
        self.assertEqual(self.file.read_bytes(), b"later\n")

    def test_all_preserves_unrelated_crlf(self):
        untouched = self.root / "untouched.txt"
        self.git("config", "core.autocrlf", "true")
        untouched.write_bytes(b"keep\r\n")
        (self.root / ".gitattributes").write_bytes(b"* text=auto\n")
        self.git("add", "untouched.txt", ".gitattributes")
        self.git("commit", "-qm", "fixture")
        self.base = scope.state()[1]
        self.git("config", "core.autocrlf", "false")
        self.git("config", "core.eol", "lf")
        self.git("config", "core.safecrlf", "true")
        self.assertEqual(scope.guard.changes(), ["a.txt"])
        self.run_plan("3", "test", "y")
        self.assertEqual(self.git("diff", "--name-only", self.base, "HEAD"), b"a.txt\n")
        self.assertEqual(untouched.read_bytes(), b"keep\r\n")
        self.assertEqual(self.git("show", "HEAD:untouched.txt"), b"keep\n")
        self.file.write_bytes(b"new\r\n")
        before = scope.state()
        with self.assertRaisesRegex(ValueError, "换行冲突"):
            self.run_plan("3")
        self.assertEqual(scope.state(), before)

    def test_same_size(self):
        self.file.write_bytes(b"edit\n")
        self.run_plan("3", "test", "y")
        self.assertEqual(self.git("show", "HEAD:a.txt"), b"edit\n")

    def test_only_ahead(self):
        self.git("add", ".")
        self.git("commit", "-qm", "ahead")
        before = scope.state()
        with self.assertRaises(ValueError):
            self.run_plan("n")
        self.assertEqual(self.run_plan("Y"), before[1])
        self.assertEqual(scope.state(), before)

    def test_literal(self):
        name = "中文 [1].txt"
        (self.root / name).write_bytes(b"ok\n")
        self.run_plan("2", "2", "test", "Y")
        self.assertEqual(self.git("show", "HEAD:"+name), b"ok\n")
        self.assertEqual(scope.guard.changes(), ["a.txt"])

    def test_protect_staged(self):
        self.git("add", ".")
        (self.root / "z").touch()
        before = scope.state()
        with self.assertRaises(ValueError):
            self.run_plan("2", "2")
        self.assertEqual(scope.state(), before)

    def test_drift(self):
        before = scope.state()
        for change in [lambda *_: self.file.write_bytes(b"new\n"), lambda *_: (self.root / "added").touch()]:
            with self.assertRaises(ValueError):
                self.run_plan("3", "test", "y", validate=change)
            self.assertEqual(scope.state(), before)

    def test_delete_cancel(self):
        self.file.unlink()
        before = scope.state()
        with self.assertRaises(ValueError):
            self.run_plan("3", "yes")
        self.assertEqual(scope.state(), before)

    def test_all(self):
        (self.root / "new").touch()
        self.run_plan("3", "test", " y ")
        self.assertEqual(scope.guard.changes(), [])

    def test_hooks(self):
        hook = ROOT / ".codex/hooks/pre_tool_use_policy.ps1"
        # Missing guard inside the fixture must deny network commands without running them.
        for command, deny in [("git status", False), ("git diff --cached", False),
                              ("git.exe -C . reset --hard", True), ("git clone example", True),
                              ("git lfs pull", True), ("git submodule update", True),
                              ("curl https://api.github.com/", True), ("gh repo view", True),
                              ("Set-Content .env test", True), ("git push -f", True),
                              ("git -C . commit --no-verify", True), ("git config http.sslVerify false", True)]:
            with self.subTest(command=command):
                payload = json.dumps(dict(tool_name="exec_command", tool_input=dict(cmd=command)))
                out = self.ps(hook, payload)
                self.assertEqual(b'"deny"' in out, deny)

    def test_origin_uses_verified_git_proxy(self):
        hook = ROOT / ".codex/hooks/pre_tool_use_policy.ps1"
        guard = self.root / "tools/lib/github_proxy_guard.ps1"
        guard.parent.mkdir(parents=True)
        guard.write_text("function Test-GitHubProxyGuard { param($ProjectPath) "
                         "return @{Success=$true;Source='Git配置'} }", encoding="utf-8-sig")
        if "HTTPS_PROXY" in os.environ:
            self.addCleanup(os.environ.__setitem__, "HTTPS_PROXY", os.environ.pop("HTTPS_PROXY"))
        for cmd, deny in [("git ls-remote --exit-code origin refs/heads/main", False),
                          ("git ls-remote other", True), ("git clone example", True)]:
            payload = json.dumps(dict(tool_name="exec_command", tool_input=dict(cmd=cmd)))
            self.assertEqual(b'"deny"' in self.ps(hook, payload), deny)

    def ps(self, script, payload):
        result = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
                                 "-File", str(script)], cwd=self.root, input=payload.encode(),
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertEqual(result.returncode, 0, (result.stdout.decode("utf8", "replace"), result.stderr))
        return result.stdout

    def test_post_and_incremental(self):
        tools = self.root / "tools"
        (tools / "lib").mkdir(parents=True)
        for name in ("validate_repository.ps1", "lib/repository_guard.py", "lib/windows_paths.py"):
            shutil.copyfile(ROOT / "tools" / name, tools / name)
        (tools / "task_menu_v1.ps1").write_text("# test", encoding="utf-8-sig")
        (tools / "bootstrap_workspace.ps1").write_text("# test", encoding="utf-8-sig")
        (self.root / "README.md").write_text("[link](a.txt)", encoding="utf-8")
        self.git("add", ".")
        self.git("commit", "-qm", "fixture")
        self.file.unlink()
        # PowerShell must not silently skip a malformed file beyond MAX_PATH.
        deep = scope.guard.disk_path(self.root / ("d" * 104) / ("e" * 104))
        deep.mkdir(parents=True)
        self.addCleanup(shutil.rmtree, deep.parent)
        invalid = deep / ("z" * 50 + "-long.json")
        invalid.write_bytes(b"{")
        proc = subprocess.run(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
                               "-File", str(tools / "validate_repository.ps1"), "-ChangedOnly", "-NoPause"],
                              cwd=self.root, stdout=subprocess.PIPE)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn(b"README.md", proc.stdout)
        self.assertIn(b"-long.json", proc.stdout)
        invalid.unlink()
        hook = ROOT / ".codex/hooks/post_tool_use_validate_v1.1.0.ps1"
        payload = json.dumps(dict(tool_name="exec_command", session_id="test"))
        bad = self.root / "bad.json"
        bad.write_bytes(b"{")
        for _ in range(2):
            self.assertIn("快速验证发现问题", self.ps(hook, payload).decode("utf8"))
        bad.write_bytes(b"{}\n")
        self.assertFalse(self.ps(hook, payload))
        self.assertTrue(list((self.root / "work/hook-validation").glob("*.txt")))

    def test_invalid_message_stops_before_staging(self):
        with self.assertRaisesRegex(ValueError, "无效字符"):
            self.run_plan("3", "中文\ufffd")
        self.assertEqual(scope.state()[1], self.base)
        self.assertFalse(self.git("diff", "--cached", "--name-only"))

    def test_modified_message_stops_before_push(self):
        def change_message(*args, **kwargs):
            if "commit" in args and "-F" in args:
                kwargs["data"] = b"unexpected change\n"
            return self.git(*args, **kwargs)

        with patch.object(scope, "git", side_effect=change_message):
            with self.assertRaisesRegex(ValueError, "提交说明与预览不符"):
                self.run_plan("3", "中文说明", "y")
        self.assertNotEqual(scope.state()[1], self.base)

    def test_entry_local_only(self):
        # Exercise the actual PowerShell wrapper, pinned push and final fetch via file transport.
        tools = self.root / "tools"
        (tools / "lib").mkdir(parents=True)
        copy_guard(self.root)
        for name in ("git_publish_v2.2.3.ps1", "lib/publish_scope.py", "lib/git_network.ps1"):
            shutil.copyfile(ROOT / "tools" / name, tools / name)
        (tools / "validate_repository.ps1").write_text("exit 0", encoding="utf-8-sig")
        (tools / "lib/github_proxy_guard.ps1").write_text(
            "function Assert-GitHubProxy { param($ProjectPath) return @{Success=$true} }",
            encoding="utf-8-sig")
        remote = str(self.root.parent / "offline.git")
        self.git("init", "--bare", "-q", remote)
        self.git("remote", "add", "origin", remote)
        self.git("push", "-q", "origin", "main")
        message = "修复工具箱：中文提交说明、标点与 UTF-8 🚀"
        self.ps(tools / "git_publish_v2.2.3.ps1", f"2\n1\n{message}\ny\n")
        raw = self.git("--git-dir=" + remote, "cat-file", "commit", "refs/heads/main")
        self.assertEqual(raw.split(b"\n\n", 1)[1], (message + "\n").encode("utf-8"))
        self.assertNotEqual(scope.state()[1], self.base)
        self.assertEqual(self.git("rev-parse", "origin/main"), self.git("rev-parse", "HEAD"))
        self.assertEqual(self.git("show", "HEAD:a.txt"), b"edited\n")


if __name__ == "__main__":
    unittest.main()
