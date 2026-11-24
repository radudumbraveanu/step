# generated-by: AI, model claude-sonnet-5-5
"""Tests for step_viewer.server. Run from the repo root:

    python -m unittest discover -s tests -t .
"""
import datetime
import http.client
import http.server
import json
import pathlib
import tempfile
import threading
import unittest

from step_viewer import server


class NewNoteTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.notes = pathlib.Path(tmp.name)
        self.today = datetime.date.today().isoformat()

    def test_creates_file_and_never_overwrites(self):
        name = server.new_note(self.notes, "cache idea", as_dir=False)
        self.assertEqual(name, f"{self.today}-cache-idea.md")
        note = self.notes / name
        self.assertTrue(note.read_text(encoding="utf-8").startswith("# Cache idea\n"))

        note.write_text("my own text", encoding="utf-8")
        server.new_note(self.notes, "cache idea", as_dir=False)
        self.assertEqual(note.read_text(encoding="utf-8"), "my own text")

    def test_creates_folder_with_index_and_first_step(self):
        name = server.new_note(self.notes, "Big Idea!", as_dir=True)
        self.assertEqual(name, f"{self.today}-big-idea/")
        folder = self.notes / name
        self.assertEqual((folder / "index.md").read_text(encoding="utf-8"), "- [Goal](01-goal.md)\n")
        self.assertTrue((folder / "01-goal.md").is_file())


class ServerGuardTest(unittest.TestCase):
    """The server must refuse foreign Host headers and anything outside the served folder."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        outer = pathlib.Path(tmp.name).resolve()
        (outer / "secret.txt").write_text("outside", encoding="utf-8")
        root = outer / "steps"
        root.mkdir()
        (root / "01.md").write_text("# inside\n", encoding="utf-8")
        (root / "Foo.java").write_text("class Foo {\n  void a() {}\n}\n", encoding="utf-8")
        (outer / "Secret.java").write_text("class Secret { void s() {} }\n", encoding="utf-8")

        old_root, old_hosts = server.ROOT, set(server.HOSTS)
        server.ROOT = root
        self.addCleanup(setattr, server, "ROOT", old_root)
        self.addCleanup(lambda: (server.HOSTS.clear(), server.HOSTS.update(old_hosts)))

        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
        self.port = self.srv.server_address[1]
        server.HOSTS.update({f"127.0.0.1:{self.port}", f"localhost:{self.port}"})
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)

    def request(self, method, path, host=None, body=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        self.addCleanup(conn.close)
        conn.putrequest(method, path, skip_host=True)
        conn.putheader("Host", host or f"127.0.0.1:{self.port}")
        conn.putheader("Content-Length", str(len(body or b"")))
        conn.endheaders(body)
        r = conn.getresponse()
        return r.status, r.read().decode()

    def test_reads_file_inside_folder(self):
        self.assertEqual(self.request("GET", "/files/01.md"), (200, "# inside\n"))

    def test_foreign_host_is_refused(self):
        self.assertEqual(self.request("GET", "/files/01.md", host="evil.example:80")[0], 403)
        self.assertEqual(self.request("PUT", "/files/01.md", host="evil.example:80", body=b"x")[0], 403)

    def test_path_traversal_is_refused(self):
        for path in ("/files/../secret.txt", "/files/%2e%2e/secret.txt"):
            with self.subTest(path=path):
                status, body = self.request("GET", path)
                self.assertEqual(status, 404)
                self.assertNotIn("outside", body)

    def test_put_only_overwrites_existing_files(self):
        self.assertEqual(self.request("PUT", "/files/new.md", body=b"x")[0], 404)
        self.assertEqual(self.request("PUT", "/files/../secret.txt", body=b"x")[0], 404)
        self.assertEqual(self.request("PUT", "/files/01.md", body=b"# changed\n"), (200, "saved"))
        self.assertEqual(self.request("GET", "/files/01.md"), (200, "# changed\n"))

    def test_tree_lists_java_files(self):
        status, body = self.request("GET", "/tree")
        self.assertEqual(status, 200)
        self.assertIn("Foo.java", body.split("\n"))

    def test_split_returns_method_steps_of_a_java_file(self):
        status, body = self.request("GET", "/split/Foo.java")
        self.assertEqual(status, 200)
        steps = json.loads(body)
        self.assertEqual([s["title"] for s in steps], ["Intro", "a()"])
        self.assertEqual(steps[1], {"title": "a()", "start": 14, "text": "void a() {}"})

    def test_split_refuses_other_files_hosts_and_paths(self):
        self.assertEqual(self.request("GET", "/split/01.md")[0], 404)
        self.assertEqual(self.request("GET", "/split/missing.java")[0], 404)
        self.assertEqual(self.request("GET", "/split/Foo.java", host="evil.example:80")[0], 403)
        for path in ("/split/../Secret.java", "/split/%2e%2e/Secret.java"):
            with self.subTest(path=path):
                status, body = self.request("GET", path)
                self.assertEqual(status, 404)
                self.assertNotIn("Secret", body)

    def test_split_of_a_file_that_is_not_utf8_gives_no_steps(self):
        (server.ROOT / "Bad.java").write_bytes(b"class Bad { void a() {} } \xff")
        self.assertEqual(self.request("GET", "/split/Bad.java"), (200, "[]"))


class LocateTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = pathlib.Path(tmp.name).resolve()
        (self.root / "src").mkdir()
        (self.root / "src" / "Foo.java").write_text("class Foo {}", encoding="utf-8")
        (self.root / "src" / "a.bin").write_bytes(b"\x00")

    def test_folder_is_the_served_folder(self):
        self.assertEqual(server.locate(str(self.root / "src")), (self.root / "src", ""))

    def test_file_serves_its_parent_and_opens_the_file(self):
        self.assertEqual(server.locate(str(self.root / "src" / "Foo.java")), (self.root / "src", "Foo.java"))

    def test_file_that_cannot_be_viewed_is_an_error(self):
        with self.assertRaises(ValueError):
            server.locate(str(self.root / "src" / "a.bin"))


if __name__ == "__main__":
    unittest.main()
