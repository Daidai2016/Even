"""Local-only resources must not enter staged files or outgoing history."""
import hashlib
from pathlib import Path
from offline_lab import Lab, copy_guard, put


class Resources(Lab):
    def setUp(self):
        super().setUp()
        copy_guard(self.repo)
        self.commit("guard")
        self.base = self.head()
        self.local = Path(self.env["CODEX_DESIGN_LOCAL"])
        self.data = b"synthetic asset\x00\x13"
        self.original = put(self.local / "素材/样本.bin", self.data)

    def guard(self, *args, **kw):
        return self.script("repository_guard", *args, **kw)

    def test_real_precommit_rejects_renamed_copy_and_preserves_original(self):
        self.guard("install")
        self.guard("install")
        put(self.repo / "art/new.dat", self.data)
        self.git("add", "art")
        self.git("commit", "-qm", "blocked", ok=False)
        self.assertEqual(self.head(), self.base)
        self.assertEqual(self.git("show", ":art/new.dat"), self.data)
        self.assertEqual(self.original.read_bytes(), self.data)
        put(self.repo / "art/new.dat", b"x" * len(self.data))
        self.commit("different bytes")

    def test_secondary_fixed_root_and_partial_staging(self):
        fixed = b"alternate location only"
        put(self.lab / "fixed-local/old/file", fixed)
        dest = put(self.repo / "cover.dat", fixed)
        self.git("add", "cover.dat")
        dest.write_bytes(b"benign working file")
        self.guard("index", ok=False)
        self.git("add", "cover.dat")
        dest.write_bytes(fixed)
        self.guard("index")

    def test_lfs_pointer(self):
        pointer = ("version https://git-lfs.github.com/spec/v1\n"
                   f"oid sha256:{hashlib.sha256(self.data).hexdigest()}\nsize {len(self.data)}\n")
        put(self.repo / "poster.psd", pointer)
        self.git("add", "poster.psd")
        self.guard("index", ok=False)

    def test_hidden_intermediate_commit_and_new_branch(self):
        dest = put(self.repo / "draft.dat", self.data)
        self.commit("private copy")
        dest.unlink()
        self.commit("removed")
        for old in (self.base, "0"*40):
            line = f"refs/heads/main {self.head()} refs/heads/main {old}\n"
            self.guard("push", data=line.encode(), ok=False)

    def test_forced_ignored_paths(self):
        put(self.repo / ".gitignore", "work/\n*.bak\n")
        for name in ("work/preview.txt", "nested/.env.local", "a.bak", "缓存/a.bin",
                     "folder/auth.json", "copy.zip", "desktop.lnk", "folder/.sandbox-secrets"):
            with self.subTest(name=name):
                put(self.repo / name, b"dummy")
                self.git("add", "-f", "--", name)
                self.guard("index", ok=False)
                self.git("restore", "--staged", "--", name)
        self.guard("index")

    def test_size_limit_and_link_mode(self):
        f = put(self.repo / "image.dat", b"x" * (10 * 1024 * 1024))
        self.git("add", "image.dat")
        self.guard("index")
        with f.open("ab") as out:
            out.write(b"x")
        self.git("add", "image.dat")
        self.guard("index", ok=False)
        self.git("restore", "--staged", "image.dat")
        oid = self.git("hash-object", "-w", "--stdin", data=b"original.txt").strip().decode()
        self.git("update-index", "--add", "--cacheinfo", "120000," + oid + ",link")
        self.guard("index", ok=False)

    def test_nested_or_relative_resource_root(self):
        put(self.repo / "new.txt", "new")
        self.git("add", "new.txt")
        for value in ("relative", self.repo, self.repo / "private", self.lab):
            self.guard("index", env=dict(self.env, CODEX_DESIGN_LOCAL=str(value)), ok=False)

    def test_redirected_hooks_refused(self):
        self.guard("install")
        self.guard("check-hooks")
        self.git("config", "--local", "core.hooksPath", "other-hooks")
        self.guard("check-hooks", ok=False)
        self.guard("install", ok=False)
        self.assertFalse((self.repo / "other-hooks").exists())

    def test_custom_hook_preserved(self):
        hook = put(self.repo / ".git/hooks/pre-push", "#!/bin/sh\nexit 3\n")
        self.guard("install", ok=False)
        self.assertEqual(hook.read_bytes(), b"#!/bin/sh\nexit 3\n")
        self.assertFalse((hook.parent / "pre-commit").exists())


class Backup(Lab):
    def test_offline_backup_and_manifest(self):
        script = self.copy("tools/backup_project.ps1")
        body = script.read_text("utf-8-sig")
        desktop = '[Environment]::GetFolderPath("Desktop")'
        self.assertEqual(body.count(desktop), 1)
        script.write_text(body.replace(desktop, "$env:LAB_DESKTOP"), encoding="utf-8-sig")
        desktop_dir = self.lab / "sandbox desktop"
        self.env["LAB_DESKTOP"] = str(desktop_dir)
        put(Path(self.env["CODEX_DESIGN_LOCAL"]) / "模型/private.bin", b"external asset")
        for path in ("work/a.txt", "logs/report.txt", ".env.local", "nested/auth.json",
                     "nested/.sandbox-secrets", ".codex-global-state.json", "old.bak"):
            put(self.repo / path, b"placeholder")
        self.ps("backup_project")
        manifests = list(desktop_dir.rglob("BACKUP_MANIFEST.txt"))
        self.assertEqual(len(manifests), 1)
        target = manifests[0].parent
        self.assertEqual({str(f.relative_to(target).as_posix()) for f in target.rglob("*") if f.is_file()},
                         {"original.txt", "tools/backup_project.ps1", "BACKUP_MANIFEST.txt"})
        digest = hashlib.sha256(b"start\n").hexdigest().upper()
        self.assertIn(digest + "  original.txt", manifests[0].read_text("utf-8-sig"))
