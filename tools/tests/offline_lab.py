"""Disposable Windows Git lab. All child process paths and transports are isolated."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


def put(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data if isinstance(data, bytes) else data.encode("utf8"))
    return path


def copy_guard(repo):
    # Only redirect the extra fixed drive in the disposable copy, never in production.
    put(repo / "tools/lib/windows_paths.py", (ROOT / "tools/lib/windows_paths.py").read_bytes())
    src = (ROOT / "tools/lib/repository_guard.py").read_text("utf8")
    fixed = 'Path("D:/Codex_Design_Local")'
    if src.count(fixed) != 1:
        raise RuntimeError("Review fixed resource path isolation before running tests")
    return put(repo / "tools/lib/repository_guard.py", src.replace(fixed, 'ROOT.parent / "fixed-local"'))


class Lab(unittest.TestCase):
    def setUp(self):
        work = ROOT / "work"
        work.mkdir(exist_ok=True)
        self.assertEqual(work.resolve(), work)
        tmp = tempfile.TemporaryDirectory(dir=work)
        self.addCleanup(tmp.cleanup)
        self.lab = Path(tmp.name)
        self.repo = self.lab / "电脑 A"
        self.repo.mkdir()
        self.env = self.profile("A")
        self.git("init", "-q", "-b", "main")
        put(self.repo / "original.txt", "start\n")
        self.commit("base")
        self.base = self.head()

    def profile(self, user):
        home = self.lab / ("user " + user)
        home.mkdir()
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("GIT_", "CODEX_"))}
        local, roaming = home / "AppData/Local", home / "AppData/Roaming"
        for folder in (local, roaming):
            folder.mkdir(parents=True)
        # PowerShell otherwise falls back to writing its module cache in the checkout.
        env.update(LOCALAPPDATA=str(local), APPDATA=str(roaming),
                   PSModuleAnalysisCachePath=str(local / "ModuleAnalysisCache"),
                   HOME=str(home), USERPROFILE=str(home), CODEX_DESIGN_LOCAL=str(home / "本机资源"),
                   GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_ALLOW_PROTOCOL="file",
                   GIT_TERMINAL_PROMPT="0", GIT_AUTHOR_NAME="Offline", GIT_COMMITTER_NAME="Offline",
                   GIT_AUTHOR_EMAIL="test@example.invalid", GIT_COMMITTER_EMAIL="test@example.invalid",
                   TEMP=str(home), TMP=str(home))
        return env

    def cmd(self, *args, cwd=None, env=None, ok=True, data=None):
        r = subprocess.run(args, cwd=cwd or self.repo, env=env or self.env, input=data,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
        self.assertEqual(r.returncode == 0, ok, r.stdout.decode("utf8", "replace")[-800:])
        return r.stdout

    def git(self, *args, **kw):
        return self.cmd("git.exe", *args, **kw)

    def commit(self, title, cwd=None):
        self.git("add", "--all", cwd=cwd)
        self.git("commit", "-qm", title, cwd=cwd)

    def head(self, cwd=None):
        return self.git("rev-parse", "HEAD", cwd=cwd).strip().decode()

    def script(self, name, *args, **kw):
        return self.cmd(sys.executable, "-I", "-B", "tools/lib/" + name + ".py", *args, **kw)

    def ps(self, name, *args, **kw):
        return self.cmd("powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
                        "-File", "tools/" + name + ".ps1", "-NoPause", *args, **kw)

    def copy(self, name):
        target = self.repo / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, target)
        return target
