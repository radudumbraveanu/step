# generated-by: AI, model claude-sonnet-5-5
"""Tests for step_viewer.server. Run from the repo root:

    python -m unittest discover -s tests -t .
"""
import datetime
import http.client
import http.server
import pathlib
import shutil
import subprocess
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

    def test_git_endpoints_outside_a_repo_give_404(self):
        self.assertEqual(self.request("GET", "/git/log")[0], 404)
        self.assertEqual(self.request("GET", "/git/show/abcd1234")[0], 404)

    @unittest.skipUnless(shutil.which("git"), "git not installed")
    def test_git_log_and_show(self):
        def run(*a):
            subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=server.ROOT, check=True, capture_output=True)
        run("init")
        run("add", ".")
        run("commit", "-m", "first step")
        status, log = self.request("GET", "/git/log")
        self.assertEqual(status, 200)
        sha, subject, author, _date = log.strip().split("\t")
        self.assertEqual((subject, author), ("first step", "t"))
        status, diff = self.request("GET", f"/git/show/{sha}")
        self.assertEqual(status, 200)
        self.assertIn("+# inside", diff)
        (server.ROOT / "02.md").write_text("two\n", encoding="utf-8")
        run("add", ".")
        run("commit", "-m", "second step")
        self.assertEqual(len(self.request("GET", "/git/log")[1].strip().split("\n")), 2)
        self.addCleanup(setattr, server, "COMMITS", server.COMMITS)
        server.COMMITS = 1  # what `step -c 1` sets
        self.assertIn("second step", self.request("GET", "/git/log")[1])
        self.assertEqual(len(self.request("GET", "/git/log")[1].strip().split("\n")), 1)
        for q, rows in (("?n=2", 2), ("?n=0", 1), ("?n=x", 1), ("?n=-1", 1), ("?n=99999", 1)):  # page's "Last N commits" box
            with self.subTest(q=q):
                self.assertEqual(len(self.request("GET", "/git/log" + q)[1].strip().split("\n")), rows)
        # non-hex or option-like input never reaches git
        for bad in ("--help", "-p", "HEAD", "zzzz", "abc"):
            with self.subTest(sha=bad):
                self.assertEqual(self.request("GET", f"/git/show/{bad}")[0], 404)


if __name__ == "__main__":
    unittest.main()
