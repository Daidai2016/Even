"""Cross-profile deployment exercises with local transports and synthetic upstreams."""
import json
import tempfile
from pathlib import Path
from offline_lab import Lab, ROOT, put, copy_guard


def files(folder):
    return {p.relative_to(folder): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


class Deployment(Lab):
    def setUp(self):
        super().setUp()
        names = self.git("ls-files", "-z", "--", "AI_Skills", cwd=ROOT).decode().split("\0")
        for path in filter(None, names):
            self.copy(path)
        self.copy("tools/lib/windows_paths.py")
        self.copy("tools/lib/network_retry.py")
        self.copy("tools/lib/managed_skills.py")
        self.copy("tools/lib/global_skills.py")
        catalog = self.copy("tools/config/codex_capabilities.json")
        self.cfg = json.loads(catalog.read_text("utf8"))
        self.install = Path(self.env["USERPROFILE"]) / ".codex/skills"
        self.local = Path(self.env["CODEX_DESIGN_LOCAL"])
        self.commit("skill sources")

    def test_long_source_cleanup(self):
        import sys
        self.cmd(sys.executable, "-B", "-c", r'''
import sys
from pathlib import Path
sys.path.insert(0, "tools/lib")
import global_skills as skills
seen = []
def fetch(repo, items, source):
    seen.append(source)
    assert not str(source).startswith(chr(92)*2 + "?")
    root = skills.disk_path(source) / "src"
    deep = root / ("x"*110) / ("y"*110)
    deep.mkdir(parents=True)
    (root/"SKILL.md").write_text("---\nname: sample\ndescription: fixture\n---\n")
    file = deep / "example.txt"
    assert len(str(file)) > 260
    file.write_bytes(b"sample")
skills.fetch = fetch
skills.install([dict(name="sample", type="github", repository="fixture", sourcePath="src")])
assert not skills.disk_path(seen[0]).exists()
assert (skills.DEST/"sample"/("x"*110)/("y"*110)/"example.txt").read_bytes() == b"sample"
import shutil
shutil.rmtree(skills.DEST/"sample")
''')

    def test_long_plugin_atomic_replace(self):
        # The plugin copy and its temporary sibling both exceed MAX_PATH.
        import sys
        sys.path.insert(0, str(ROOT / "tools/lib"))
        self.addCleanup(sys.path.pop, 0)
        from windows_paths import disk_path
        dest = self.repo / "plugins/codex-design-visuals/skills"
        rel = "deep/" + "a" * max(1, 228 - len(str(dest / "deep"))) + "/x.md"
        rel = rel.replace("x.md", "x"*48 + ".md")
        target = dest / rel
        self.assertGreater(len(str(target)),259)
        self.git("config","core.longpaths","true")
        self.assertGreater(len(str(target.with_name("x"*32+".tmp"))), 259)
        src = put(disk_path(self.repo/"AI_Skills/Graphic_Design/skills"/rel), "original")
        self.addCleanup(src.unlink, missing_ok=True)
        self.addCleanup(disk_path(target).unlink, missing_ok=True)
        self.commit("deep file")
        self.script("managed_skills","apply")
        self.assertEqual(disk_path(target).read_bytes(), b"original")
        put(src, "changed")
        self.script("managed_skills","apply")
        self.assertEqual(disk_path(target).read_bytes(), b"changed")
        self.assertEqual([p.name for p in disk_path(target.parent).iterdir()], [target.name])

    def test_two_profiles_and_repeat(self):
        second = self.lab / "other computer"
        other = self.profile("B")
        self.git("clone", "--no-local", str(self.repo), str(second))
        snapshots = [x for x in self.cfg["skills"] if x["type"] == "snapshot"]
        self.assertEqual(len(snapshots), 8)
        for repo, env in ((self.repo, self.env), (second, other)):
            dest = Path(env["USERPROFILE"]) / ".codex/skills"
            self.script("managed_skills", "check", cwd=repo, env=env, ok=False)
            self.assertFalse(dest.exists())
            self.assertFalse((repo / "plugins").exists())
            self.script("managed_skills", "apply", cwd=repo, env=env)
            for item in snapshots:
                self.assertEqual(files(repo / item["sourcePath"]), files(dest / item["name"]))
            state = repo / ".git/design-packages.json"
            package = files(repo / "plugins")
            self.assertEqual(len(json.loads(state.read_bytes())), len(package))
            self.assertGreater(len(package), 0)
            before = files(dest.parent.parent)
            self.script("managed_skills", "check", cwd=repo, env=env)
            self.script("managed_skills", "apply", cwd=repo, env=env)
            self.assertEqual(before, files(dest.parent.parent))
            self.assertEqual(package, files(repo / "plugins"))
        self.assertEqual(files(self.install), files(Path(other["USERPROFILE"]) / ".codex/skills"))
        self.assertEqual(files(self.repo / "plugins"), files(second / "plugins"))

    def test_backup_conflict_and_manual_copy(self):
        self.script("managed_skills", "apply")
        name = "promote-creative-workflow"
        src = self.repo / "AI_Skills" / name / "SKILL.md"
        dst = self.install / name / "SKILL.md"
        note = put(dst.parent / "private.txt", "personal")
        old = dst.read_bytes()
        put(src, old + b"\nrevision 2\n")
        self.script("managed_skills", "apply")
        self.assertEqual(dst.read_bytes(), src.read_bytes())
        saved = list(self.local.glob("备份/技能同步/*/" + name + "/SKILL.md"))
        self.assertEqual([f.read_bytes() for f in saved], [old])
        put(dst, b"local edits")
        put(src, old + b"\nrevision 3\n")
        self.script("managed_skills", "apply", ok=False)
        self.assertEqual(dst.read_bytes(), b"local edits")
        self.assertEqual(note.read_bytes(), b"personal")
        package = self.repo / "plugins/codex-design-workflows/skills" / name / "SKILL.md"
        put(package, b"edited package")
        self.script("managed_skills", "package", ok=False)
        self.assertEqual(package.read_bytes(), b"edited package")

    def test_global_policy_and_missing_remote(self):
        self.script("managed_skills", "apply")
        # Existing public skills are synthetic offline fixtures; never contact an upstream.
        for item in self.cfg["skills"]:
            if item["type"] != "github":
                continue
            for sub, skill in {"": item.get("id", item["name"]), **item.get("nested", {})}.items():
                put(self.install / item["name"] / sub / "SKILL.md",
                    f"---\nname: {skill}\ndescription: offline\n---\npersonal edits\n")
        self.script("global_skills", "apply")
        self.script("global_skills", "check")
        before = files(self.install)
        self.script("global_skills", "apply")
        self.assertEqual(before, files(self.install))
        self.script("managed_skills", "check")
        skills = list(self.install.rglob("SKILL.md"))
        self.assertEqual(len(skills), 71)
        self.assertEqual(self.cfg["automaticSkills"], [])
        for path in skills:
            ui = path.parent / "agents/openai.yaml"
            manual = ui.exists() and b"allow_implicit_invocation: false" in ui.read_bytes()
            self.assertTrue(manual, path)
        public = next(x for x in self.cfg["skills"] if x["type"] == "github")
        folder = self.install / public["name"]
        self.assertIn(b"personal edits", (folder / "SKILL.md").read_bytes())
        folder.rename(self.lab / "held")
        self.cmd_missing_proxy()

    def cmd_missing_proxy(self):
        import subprocess
        import sys
        r = subprocess.run([sys.executable, "-I", "-B", "tools/lib/global_skills.py", "apply"],
                           cwd=self.repo, env=self.env, capture_output=True, timeout=30)
        self.assertEqual(r.returncode, 3, r.stderr)

    def test_legacy_first_copy_and_repeat(self):
        import sys
        legacy = self.install.parents[1] / ".agents/skills/dws"
        put(legacy / "SKILL.md", "---\nname: dws\ndescription: offline\n---\n")
        put(legacy / "references/local.md", "personal")
        before = files(legacy)
        command = "import sys; sys.path.insert(0, 'tools/lib'); import global_skills as g; g.migrate('apply')"
        self.cmd(sys.executable, "-I", "-B", "-c", command)
        self.assertFalse(legacy.exists())
        self.assertEqual(files(self.install / "dws"), before)
        self.cmd(sys.executable, "-I", "-B", "-c", command)
        backups = list((self.install.parent / "backups/skill-sync").glob("*/legacy/dws"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(files(backups[0]), before)
        self.assertEqual(files(self.install / "dws"), before)

    def test_legacy_conflict(self):
        legacy = self.install.parents[1] / ".agents/skills/dws"
        one = put(legacy / "SKILL.md", "personal legacy")
        two = put(self.install / "dws/SKILL.md", "different version")
        self.script("global_skills", "apply", ok=False)
        self.assertEqual(one.read_bytes(), b"personal legacy")
        self.assertEqual(two.read_bytes(), b"different version")


class Sync(Lab):
    def setUp(self):
        super().setUp()
        self.copy("tools/lib/git_network.ps1")
        script = self.copy("tools/git_sync.ps1")
        body = script.read_text("utf-8-sig")
        expected = r"^https://github\.com/Daidai2016/Even(?:\.git)?/?$"
        self.assertEqual(body.count(expected), 1)
        # Permit only the temporary sibling, retaining the real branch and divergence checks.
        script.write_text(body.replace(expected, r"^\.\./source$"), encoding="utf-8-sig")
        put(self.repo / "tools/lib/github_proxy_guard.ps1",
            "function Assert-GitHubProxy {param($ProjectPath) return @{Success=(!$env:LAB_DENY)}}")
        self.commit("sync")
        self.peer = self.lab / "source"
        self.git("clone", "--no-local", str(self.repo), str(self.peer))
        self.git("remote", "add", "origin", "../source")
        self.base = self.head()

    def advance(self, repo):
        put(repo / "revision.txt", repo.name)
        self.commit("advance", repo)

    def test_access_before_clone_and_unavailable_mcp(self):
        locator = self.copy("tools/lib/mcp_repository.ps1")
        remote = self.lab / "mcp-origin"
        locator.write_text(locator.read_text("utf-8-sig").replace(
            "https://github.com/Daidai2016/codex-mcp.git", remote.as_uri()), encoding="utf-8-sig")
        self.commit("access")
        env = dict(self.env, HTTPS_PROXY="offline")
        self.ps("git_sync", "-AccessOnly", env=env, ok=False)
        self.git("clone", "--bare", str(self.peer), str(remote))
        self.ps("git_sync", "-CheckOnly", "-WithMcp", env=env)
        put(self.repo/"local.txt", "keep")
        self.ps("git_sync", "-AccessOnly", env=env)
        self.ps("git_sync", "-CheckOnly", "-WithMcp", env=env, ok=False)
        self.assertFalse((self.lab/"codex-mcp").exists())
        self.assertFalse(self.git("branch", "-r"))

    def test_deep_first_sync_without_local_longpaths(self):
        import sys
        sys.path.insert(0, str(ROOT / "tools/lib"))
        self.addCleanup(sys.path.pop, 0)
        from windows_paths import disk_path
        self.advance(self.peer)
        # Extended paths let TemporaryDirectory remove read-only pack files on Windows.
        tmp = tempfile.TemporaryDirectory(dir=disk_path(self.lab), prefix="d" * (191 - len(str(self.lab))))
        self.addCleanup(tmp.cleanup)
        deep = self.lab / Path(tmp.name).name
        self.git("-c", "core.longpaths=true", "clone", "--no-local", str(self.repo), str(deep))
        self.repo = deep
        self.git("remote", "set-url", "origin", "../source")
        self.git("config", "--local", "core.longpaths", "false")
        self.ps("git_sync", "-CheckOnly")
        self.ps("git_sync")
        self.assertEqual(self.git("-c", "core.longpaths=true", "rev-parse", "HEAD").strip().decode(),
                         self.head(self.peer))
        self.assertEqual(self.git("config", "--local", "core.longpaths").strip(), b"false")

    def test_fast_forward_and_noop(self):
        self.advance(self.peer)
        self.ps("git_sync", "-CheckOnly")
        self.assertEqual(self.head(), self.base)
        self.ps("git_sync")
        self.assertEqual(self.head(), self.head(self.peer))
        self.ps("git_sync")
        self.assertFalse(self.git("status", "--porcelain"))

    def test_dirty_branch_and_denied_proxy(self):
        self.advance(self.peer)
        self.ps("git_sync", env=dict(self.env, LAB_DENY="1"), ok=False)
        self.assertFalse(self.git("branch", "-r"))
        self.git("switch", "-c", "other")
        self.ps("git_sync", ok=False)
        self.git("switch", "main")
        local = put(self.repo / "personal.txt", "unfinished")
        self.ps("git_sync", ok=False)
        self.assertEqual(local.read_bytes(), b"unfinished")
        self.assertEqual(self.head(), self.base)

    def test_ahead_and_divergence(self):
        self.advance(self.repo)
        local = self.head()
        self.ps("git_sync", ok=False)
        self.advance(self.peer)
        self.ps("git_sync", ok=False)
        self.assertEqual(self.head(), local)
        self.assertNotEqual(self.head(), self.head(self.peer))


class WorkstationEntry(Lab):
    def setUp(self):
        super().setUp()
        copy_guard(self.repo)
        self.copy("tools/configure_repository_git.ps1")
        self.copy("tools/setup_codex_design_workstation.ps1")
        self.copy("tools/config/shortcut_config.json")
        put(self.repo / "tools/lib/skill_preferences.py",
            "import os\nfrom pathlib import Path\nPath(os.environ['LAB_LOG']).with_suffix('.sync').touch()\n")
        entry = self.copy("tools/sync_codex_workstation.ps1")
        body = entry.read_text("utf-8-sig")
        desktop = "[Environment]::GetFolderPath('DesktopDirectory')"
        self.assertEqual(body.count(desktop), 1)
        entry.write_text(body.replace(desktop, "$env:LAB_DESKTOP"), encoding="utf-8-sig")
        put(self.repo / "tools/lib/workstation_restore.ps1",
            'function Initialize-WorkstationBase {}\nfunction Start-McpMigration { return $pwd.Path }')
        put(self.repo / "scripts/migration.ps1", 'if ($args[0] -ne "Finish") { exit 1 }')
        self.log = self.lab / "steps.txt"
        self.env.update(LAB_LOG=str(self.log), LAB_DESKTOP=str(self.lab / "Desktop"))
        for name in ("git_sync", "validate_repository", "sync_codex_capabilities",
                     "install_codex_design_plugin", "localize_codex_skills",
                     "environment_check_v2.5.1", "create_desktop_shortcuts"):
            stub = """
$ErrorActionPreference = 'Stop'
$name = [IO.Path]::GetFileNameWithoutExtension($PSCommandPath)
[IO.File]::AppendAllText($env:LAB_LOG, "$name $args" + [Environment]::NewLine)
if ($env:LAB_FAIL -eq $name) { exit 7 }
"""
            if name == "sync_codex_capabilities":
                stub += """
if ('-CheckOnly' -notin $args) {
    [IO.File]::WriteAllText((Join-Path $PSScriptRoot '..\\.git\\design-packages.json'), '{}')
}
"""
            if name == "create_desktop_shortcuts":
                stub += r"""
$config = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'config\shortcut_config.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$entry = $config.shortcuts | Where-Object type -eq 'codex_capability_sync'
$folder = Join-Path (Join-Path $env:LAB_DESKTOP $config.workspace.name) $entry.group
[void][IO.Directory]::CreateDirectory($folder)
$shell = New-Object -ComObject WScript.Shell
$link = $shell.CreateShortcut((Join-Path $folder ($entry.name + '.lnk')))
$link.TargetPath = Join-Path $PSHOME 'powershell.exe'
$link.WorkingDirectory = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$link.Arguments = '-File "' + (Join-Path $PSScriptRoot 'sync_codex_workstation.ps1') + '"'
$link.Save()
"""
            (self.repo / "tools" / (name + ".ps1")).write_text(stub, encoding="utf-8-sig")

    def run_entry(self, *args, **kw):
        put(self.log, "")
        self.ps("sync_codex_workstation", *args, **kw)
        return self.log.read_text("utf8").splitlines()

    def test_read_only_and_stop_on_failure(self):
        self.assertEqual(self.run_entry("-CheckOnly"), ["sync_codex_capabilities -CheckOnly -NoPause"])
        self.env["LAB_FAIL"] = "validate_repository"
        self.assertEqual(self.run_entry(ok=False), ["git_sync -NoPause", "validate_repository -NoPause"])
        self.assertFalse((self.repo / ".git/hooks/pre-commit").exists())
        self.assertFalse((self.lab / "Desktop").exists())
        self.assertFalse(self.log.with_suffix(".sync").exists())

    def test_retry_after_late_failure_and_finish(self):
        marker = self.repo / ".git/design-workstation.ready"
        for stage in ("localize_codex_skills", "environment_check_v2.5.1"):
            calls = self.run_entry(env=dict(self.env, LAB_FAIL=stage), ok=False)
            self.assertIn("create_desktop_shortcuts -ValidationMode", calls)
            self.assertTrue(calls[-1].startswith(stage))
            self.assertFalse(marker.exists())
        put(self.repo / "scripts/migration.ps1", 'if ($env:LAB_FAIL) { exit 8 }')
        self.run_entry(env=dict(self.env, LAB_FAIL="Finish"), ok=False)
        self.assertFalse(marker.exists())
        self.assertIn("environment_check_v2.5.1 -SkipRemoteCheck -NoPause", self.run_entry())
        self.assertEqual(marker.read_bytes(), b"accepted-v1")
        self.assertEqual(self.run_entry(), ["git_sync -NoPause", "sync_codex_capabilities -NoPause"])

    def test_first_setup_repeat_and_damaged_hook(self):
        self.assertTrue(any(x.startswith("create_desktop_shortcuts") for x in self.run_entry()))
        self.assertTrue(self.log.with_suffix(".sync").exists())
        self.assertEqual(self.git("config", "--local", "core.safecrlf").strip(), b"true")
        self.assertEqual(self.run_entry(), ["git_sync -NoPause", "sync_codex_capabilities -NoPause"])
        (self.repo / ".git/hooks/pre-push").unlink()
        self.assertTrue(any(x.startswith("create_desktop_shortcuts") for x in self.run_entry()))
        self.script("repository_guard", "check-hooks")
        hook = put(self.repo / ".git/hooks/pre-commit", "#!/bin/sh\n# repository_guard.py\n")
        self.run_entry(ok=False)
        self.assertEqual(hook.read_bytes(), b"#!/bin/sh\n# repository_guard.py\n")


class Acceptance(Lab):
    def test_idle_listener_and_ready(self):
        p = self.copy("tools/dev_proxy_sync/guard_proxy_v1.ps1")
        body = p.read_text("utf-8-sig")
        a, b = body.index("function Get-ProxyState"), body.index("function Show-ProxyState")
        mock = """function Get-ProxyState {
    if ($env:LAB_READY) {
        return [pscustomobject]@{Clients=@('FlClash');TCP=@(123);UDP=@();Names=@{'123'='FlClashCore'}}
    }
    [pscustomobject]@{Clients=@();TCP=@();UDP=@();Names=@{}}
}
"""
        p.write_text(body[:a]+mock+body[b:], encoding="utf-8-sig")
        state = self.copy("tools/dev_proxy_sync/proxy_state_v1.ps1")
        state.write_text("""function Get-ProxyState {
    [pscustomobject]@{Ready=([bool]$env:LAB_READY);Clients=@();NextStep=''}
}
function Show-ProxyState { return (Get-ProxyState) }
""", encoding="utf-8-sig")
        self.copy("tools/dev_proxy_sync/proxy_menu_v1.ps1")
        self.copy("tools/lib/menu_nav.ps1")
        for ready in ("", "1"):
            self.cmd("powershell.exe","-NoProfile","-ExecutionPolicy","Bypass","-File",
                     "tools/dev_proxy_sync/proxy_menu_v1.ps1","-Task",data=b"3\r\n",
                     env=dict(self.env, LAB_READY=ready),ok=bool(ready))

    def test_environment_exit_status(self):
        entry = self.copy("tools/task_menu_v1.ps1")
        self.copy("tools/lib/menu_nav.ps1")
        put(entry.parent/"validate_repository.ps1", "exit 0")
        p = self.copy("tools/environment_check_v2.5.1.ps1")
        body = p.read_text("utf-8-sig")
        # Run the actual summary, report writer and outer menu with injected counts.
        tail = body[body.index('    Add-Report "检查摘要"'):]
        stub = """param([switch]$NoPause)
$ErrorActionPreference='Stop'
$SuccessCount=10
$WarningCount=2
$FailCount=[int]$env:LAB_FAILURES
$LogFile=Join-Path $pwd 'result.txt'
$Report=New-Object 'System.Collections.Generic.List[string]'
function Add-Report($Text) { $Report.Add($Text) }
try {
"""
        p.write_text(stub+tail,encoding="utf-8-sig")
        for count in (5,0):
            self.ps("task_menu_v1",data=b"3\r\n",env=dict(self.env,LAB_FAILURES=str(count)),ok=not count)
            self.assertIn(f"失败：{count}",(self.repo/"result.txt").read_text("utf-8-sig"))
