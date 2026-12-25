"""Exercise toolbox routing with an offline sibling, never the real services."""
from offline_lab import Lab, put


class McpMenu(Lab):
    def setUp(self):
        super().setUp()
        for name in ("task_menu_v1", "lib/mcp_menu", "lib/menu_nav", "lib/mcp_repository", "lib/git_network"):
            self.copy("tools/" + name + ".ps1")
        self.other = self.lab / "codex-mcp"

    def menu(self, key, ok=True):
        return self.ps("task_menu_v1", data=b"4\r\n" + key + b"\r\n", ok=ok)

    def test_chinese_menu_from_legacy_console(self):
        out = self.cmd("powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command",
                       "[Console]::OutputEncoding=[Text.Encoding]::GetEncoding(936); & ./tools/task_menu_v1.ps1",
                       data=b"4\r\n0\r\n")
        self.assertIn("MCP 服务管理", out.decode("utf8"))

    def test_missing_and_cancel(self):
        self.menu(b"")
        self.menu(b"9", ok=False)
        self.menu(b"1", ok=False)
        self.assertFalse(self.other.exists())

    def test_origin_and_routing(self):
        self.other.mkdir()
        self.git("init", "-q", cwd=self.other)
        self.git("remote", "add", "origin", "https://github.com/example/other.git", cwd=self.other)
        for name in ("local_mcp", "desktop_mcp", "test_mcp"):
            put(self.other / "scripts" / (name + ".py"), "")
        put(self.other / "scripts/manage.ps1", 'param($Action)\n"route=$Action"\nexit 0')
        self.assertNotIn(b"route=", self.menu(b"1", ok=False))
        self.git("remote", "set-url", "origin", "https://github.com/Daidai2016/codex-mcp.git",
                 cwd=self.other)
        for index, action in enumerate(("Test", "Install", "Discover", "Tools", "Sync", "Auto", "Backup"), 1):
            self.assertIn(("route=" + action).encode(), self.menu(str(index).encode()))

    def test_back_and_after_task_choices(self):
        self.copy("tools/git_status.ps1")
        out = self.ps("task_menu_v1", data=b"4\r\n8\r\n0\r\n").decode("utf8")
        self.assertEqual(out.count("Codex Design 工具箱"), 2)
        self.assertIn("8  返回上级", out)
        out = self.ps("task_menu_v1", data=b"5\r\n4\r\n2\r\n9\r\n0\r\n").decode("utf8")
        self.assertIn("任务执行完毕。", out)
        self.assertEqual(out.count("Codex Design 工具箱 · 部署与维护"), 2)
        self.assertEqual(out.count("9  返回上级"), 2)
        out = self.ps("task_menu_v1", data=b"5\r\n4\r\n1\r\n").decode("utf8")
        self.assertIn("任务执行完毕。", out)
        self.assertEqual(out.count("Codex Design 工具箱 · 部署与维护"), 1)
