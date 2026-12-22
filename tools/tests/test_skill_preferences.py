"""Two offline clones, one file-only remote. No profile or network access."""
import sys
from offline_lab import Lab, ROOT

sys.path.insert(0, str(ROOT / "tools/lib"))
import skill_preferences as prefs

ID = "全局/sharpen/"
PLUGIN = "openai-primary-runtime/pdf/pdf"


def changes(stars=None, ranks=None):
    return {"stars": stars or {}, "ranks": ranks or {}}


class Preferences(Lab):
    def setUp(self):
        super().setUp()
        self.remote = self.lab / "origin.git"
        self.peer = self.lab / "B"
        self.git("clone", "--bare", str(self.repo), str(self.remote))
        self.git("clone", str(self.remote), str(self.peer))
        self.git("remote", "add", "origin", str(self.remote))
        self.ref = "refs/heads/skill-preferences"
        self.addCleanup(setattr, prefs, "ROOT", prefs.ROOT)
        prefs.ROOT = self.repo

    def transport(self, action, *args):
        root = prefs.ROOT
        if action == "push":
            self.git("push", "--quiet", "origin", args[0] + ":" + self.ref, cwd=root)
            return True
        if not self.git("ls-remote", "origin", self.ref, cwd=root):
            return None
        self.git("fetch", "--quiet", "origin", self.ref, cwd=root)
        return self.git("rev-parse", "FETCH_HEAD", cwd=root).decode().strip()

    def test_two_machines_and_reset(self):
        self.assertEqual(prefs.sync(changes(), self.transport), (changes(), False))
        initial = changes({ID: [1, True]}, {PLUGIN: [100, 2]})
        self.assertEqual(prefs.sync(initial, self.transport), (initial, True))
        prefs.ROOT = self.peer
        result, changed = prefs.sync(changes({PLUGIN: [50, True]}, {ID: [200, 3]}), self.transport)
        self.assertTrue(changed)
        self.assertEqual(result["ranks"], {PLUGIN: [100, 2], ID: [200, 3]})
        self.assertEqual(result["stars"], {PLUGIN: [50, True], ID: [1, True]})
        cleared = changes({ID: [300, False]}, {PLUGIN: [301, 0]})
        result, _ = prefs.sync(cleared, self.transport)
        prefs.ROOT = self.repo
        self.assertEqual(prefs.sync(initial, self.transport), (result, False))
        self.assertEqual(result["stars"][ID][1], False)
        self.assertEqual(result["ranks"][PLUGIN][1], 0)
        self.assertEqual(self.head(), self.base)
        self.assertFalse(self.git("status", "--porcelain"))
        self.assertEqual(self.git("ls-tree", "--name-only", self.ref, cwd=self.remote), b"preferences.json\n")

    def test_concurrent_update_and_rejection(self):
        peer_change = changes({PLUGIN: [20, True]})
        local = changes({ID: [50, True]})
        race = [True]

        def race_once(action, *args):
            if action == "push" and race:
                race.pop()
                prefs.ROOT = self.peer
                prefs.sync(peer_change, self.transport)
                prefs.ROOT = self.repo
                return False
            return self.transport(action, *args)

        result, _ = prefs.sync(local, race_once)
        self.assertEqual(result, prefs.merge(local, peer_change))
        with self.assertRaises(ValueError):
            prefs.sync(changes({ID: [60, False]}),
                       lambda action, *args: self.transport("read") if action == "read" else False)
        self.assertEqual(prefs.read_state(self.transport("read")), result)

    def test_strict_schema_and_foreign_branch(self):
        for bad in [dict(changes(), drafts={}), changes({"local": [1, True]}),
                    changes({ID: [1, "true"]}), changes(ranks={ID: [1, 4]}),
                    changes(ranks={PLUGIN: [1, 3]})]:
            with self.assertRaises(ValueError):
                prefs.validate(bad, {ID})
        with self.assertRaises(ValueError):
            prefs.read_state(self.base)
