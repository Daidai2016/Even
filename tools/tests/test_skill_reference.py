"""Offline regression checks for the workstation's generated Skill reference."""
from pathlib import Path
import json
from offline_lab import Lab, put


class SkillReference(Lab):
    def setUp(self):
        super().setUp()
        for name in (
            "tools/lib/skill_reference.py", "tools/lib/skill_reference.ps1", "tools/lib/menu_nav.ps1",
            "tools/config/skill_reference.json", "tools/templates/skill_reference.html",
            "tools/config/shortcut_config.json", "tools/config/codex_skills_zh-CN.json",
            "docs/SKILL_QUICK_REFERENCE_ZH.md",
        ):
            self.copy(name)
        self.home = Path(self.env["USERPROFILE"]) / ".codex"
        self.page = self.repo / "docs/SKILL_QUICK_REFERENCE_ZH.html"
        self.desktop = self.lab / "Desktop"
        self.skill = self.home / "skills/sharpen"
        put(self.skill / "SKILL.md", "---\nname: sharpen\n---\nprivate body\n")

    def test_menu_opens_same_page(self):
        menu = self.copy("tools/task_menu_v1.ps1")
        self.assertIn("'6' = @('Skill 中文速查表','lib\\skill_reference.ps1')",
                      menu.read_text("utf-8-sig"))
        launcher = self.repo / "tools/lib/skill_reference.ps1"
        body = launcher.read_text("utf-8-sig")
        self.assertIn("skill_desk.py", body)
        start = body.index("    Start-Process")
        launcher.write_text(body[:start] + "    [IO.File]::WriteAllText($env:LAB_OPEN, $desk)\n}",
                            encoding="utf-8-sig")
        opened = self.lab / "target.txt"
        self.env["LAB_OPEN"] = str(opened)
        self.ps(menu.stem, data=b"6\r\n")
        self.assertTrue(self.page.is_file())
        self.assertEqual(Path(opened.read_text("utf8")), self.repo / "tools/lib/skill_desk.py")

    def test_repeat_new_plugin_and_failure(self):
        self.script("skill_reference")
        first = self.page.stat().st_mtime_ns
        self.script("skill_reference")
        self.assertEqual(self.page.stat().st_mtime_ns, first)
        new = self.home / "plugins/cache/local/demo/2.0/skills/card"
        put(new / "SKILL.md", "---\nname: card\n---\n")
        put(new / "agents/openai.yaml", 'interface:\n  display_name: "卡片</script>"\n')
        self.script("skill_reference")
        html = self.page.read_text("utf8")
        entries = json.loads(html.split("const items=", 1)[1].split(", cats=", 1)[0])
        self.assertEqual([x["n"] for x in entries], ["sharpen", "card"])
        self.assertEqual(entries[1]["m"], "local")
        self.assertNotIn("卡片</script>", html)
        self.assertNotIn("private body", html)
        self.assertIn("cd-skill-desk-v1", html)
        self.assertNotIn("localStorage", html)
        (self.repo / "tools/templates/skill_reference.html").rename(self.lab / "held")
        self.script("skill_reference", ok=False)
        self.assertEqual(self.page.read_text("utf8"), html)

    def test_capability_sync(self):
        # Keep the actual dispatch and reference code. Stub out network and installers.
        self.copy("tools/config/codex_capabilities.json")
        put(self.repo / "tools/lib/codex_cli.ps1", "")
        put(self.repo / "tools/lib/managed_skills.py", "")
        put(self.repo / "tools/lib/local_mcp.py", "")
        put(self.repo / "tools/lib/desktop_mcp.py", "")
        ps = self.copy("tools/sync_codex_capabilities.ps1")
        body = ps.read_text("utf-8-sig")
        start = body.index("function Get-WindowsPowerShell")
        end = body.index("try {\n    $script:PowerShellExe")
        body = body[:start] + """
function Get-WindowsPowerShell {}
function Sync-GlobalSkills {}
function Invoke-ChildScript {}
function Sync-SkillCommands {}
function Sync-Plugins { if ($env:LAB_FAIL) { throw 'offline failure' } }
""" + body[end:]
        desktop = "[Environment]::GetFolderPath('DesktopDirectory')"
        self.assertEqual(body.count(desktop), 1)
        self.env["LAB_DESKTOP"] = str(self.desktop)
        ps.write_text(body.replace(desktop, "$env:LAB_DESKTOP"), encoding="utf-8-sig")
        self.ps(ps.stem, "-CheckOnly")
        self.assertFalse(self.page.exists())
        self.env["LAB_FAIL"] = "1"
        self.ps(ps.stem, ok=False)
        self.assertFalse(self.page.exists())
        del self.env["LAB_FAIL"]
        self.ps(ps.stem, "-SkipDesktopShortcuts")
        self.assertTrue(self.page.exists())
        self.assertFalse(self.desktop.exists())
        put(self.home / "skills/extra/SKILL.md", "---\nname: extra\n---\n")
        self.ps(ps.stem)
        self.assertIn('"n":"extra"', self.page.read_text("utf8"))
        link, = self.desktop.rglob("*.lnk")
        mtime = link.stat().st_mtime_ns
        self.ps(ps.stem)
        self.assertEqual(link.stat().st_mtime_ns, mtime)
