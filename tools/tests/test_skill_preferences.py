"""Two offline clones, one file-only remote. No profile or network access."""
from http.client import HTTPConnection
import json
import sys
import threading
from offline_lab import Lab, ROOT

sys.path.insert(0, str(ROOT / "tools/lib"))
import skill_preferences as prefs
import skill_desk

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

    def test_file_sync_and_broken_input(self):
        path = self.repo / ".local/skill-preferences.json"
        self.assertEqual(prefs.sync_file(self.transport), (False, False))
        self.assertTrue(path.exists())
        saved = prefs.edit(changes({ID: [1, True]}, {ID: [1, 2]}))
        self.assertEqual(json.loads(path.read_bytes()), saved)
        self.assertEqual(prefs.sync_file(self.transport), (True, False))
        prefs.ROOT = self.peer
        self.assertEqual(prefs.sync_file(self.transport), (False, False))
        self.assertEqual(prefs.edit(), saved)
        prefs.edit(changes({ID: [1, False]}, {ID: [1, 0]}))
        prefs.sync_file(self.transport)
        prefs.ROOT = self.repo
        prefs.sync_file(self.transport)
        self.assertFalse(prefs.edit()["stars"][ID][1])
        self.assertEqual(prefs.edit()["ranks"][ID][1], 0)
        path.write_bytes(b"{")
        with self.assertRaises(ValueError):
            prefs.sync_file(lambda *_: self.fail("network access"))
        self.assertEqual(path.read_bytes(), b"{")

    def test_edit_during_sync(self):
        def concurrent(action, *args):
            if action == "push":
                prefs.edit(changes(ranks={ID: [1, 3]}))
            return self.transport(action, *args)
        prefs.edit(changes({ID: [1, True]}))
        self.assertEqual(prefs.sync_file(concurrent), (True, True))
        self.assertEqual(prefs.edit()["ranks"][ID][1], 3)
        self.assertEqual(prefs.sync_file(self.transport), (True, False))
        self.assertEqual(prefs.sync_file(self.transport), (False, False))

    def test_local_service_restart_and_origin(self):
        page = 'const items=[{"s":"全局","n":"sharpen","v":""}], cats=[]'.encode()
        def request(server, data=None, origin=None):
            conn = HTTPConnection(server.host, timeout=5)
            headers = {"Origin": origin or "http://" + server.host, "Content-Type": "application/json"}
            conn.request("POST" if data else "GET", server.route + "preferences",
                         prefs.encode(data) if data else None, headers)
            response = conn.getresponse()
            result = response.status, json.loads(response.read())
            conn.close()
            return result
        for first in [True, False]:
            with skill_desk.Server(page) as server:
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    if first:
                        delta = changes({ID: [1, True]}, {ID: [1, 2]})
                        self.assertEqual(request(server, delta, "null")[0], 403)
                        self.assertEqual(request(server, changes({PLUGIN: [1, True]}))[0], 400)
                        self.assertEqual(request(server), (200, changes()))
                        code, saved = request(server, delta)
                        self.assertEqual(code, 200)
                        self.assertTrue(saved["stars"][ID][1])
                        self.assertEqual(saved["ranks"][ID][1], 2)
                    else:
                        self.assertEqual(request(server), (200, saved))
                finally:
                    server.shutdown()
                    thread.join()
