# generated-by: AI, model claude-sonnet-5-5
"""step: view a folder or a markdown file one step at a time, in the browser.

    step                    steps = current directory
    step DIR                steps = DIR
    step -n                 steps = notes directory ($STEP_NOTES, default ~/notes)
    step -n NAME            new note file  <notes>/<date>-<name>.md, then open it
    step -n NAME -d         new note dir   <notes>/<date>-<name>/ (index.md + 01-goal.md), then open it
    step -c 5               open on the last 5 commits of the repo in the current directory
    options: -p PORT (default: any free port), --no-open (do not start the browser)

GET  /               viewer.html
GET  /tree           newline-separated list of viewable files under the folder
GET  /files/<name>   read a file under the folder
PUT  /files/<name>   overwrite an EXISTING file under the folder
GET  /run?file=x.py  run a .py file under the folder, return stdout+stderr
GET  /git/log        last 200 commits of the folder's repo: short sha, subject, author, date (tab separated)
GET  /git/show/<sha> one commit: git show --stat -p (read-only; 404 if not a repo or unknown sha)
shortcut: runs any .py and overwrites any listed file under the folder, no sandbox.
Bound to 127.0.0.1 and requests with another Host header are refused; never expose it.
"""
import argparse
import datetime
import http.server
import os
import pathlib
import re
import subprocess
import sys
import urllib.parse
import webbrowser

HERE = pathlib.Path(__file__).parent.resolve()
SKIP = {"node_modules", "__pycache__", "venv", "target", "build", "dist"}
EXTS = {".md", ".py", ".html", ".json", ".txt"}
ROOT = pathlib.Path.cwd()  # set in main()
HOSTS = set()  # allowed Host header values, set in main()
COMMITS = 200  # how many commits /git/log returns, set by -c in main()


def git(*args):
    """Run git in ROOT without a shell. Returns stdout, or None if git is missing, it is not a repo, or it fails."""
    try:
        r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    # shortcut: output cut at 200k chars, no paging; upgrade if huge commits matter
    return r.stdout[:200_000] if r.returncode == 0 else None


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):  # the page polls every 2s; keep the terminal quiet
        pass

    def reply(self, code, body, ctype="text/plain; charset=utf-8"):
        data = body.encode() if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def target(self, name):
        p = (ROOT / urllib.parse.unquote(name)).resolve()
        return p if p.is_relative_to(ROOT) and p.is_file() else None

    def do_GET(self):
        if self.headers.get("Host") not in HOSTS:  # blocks DNS rebinding
            return self.reply(403, "bad host")
        u = urllib.parse.urlparse(self.path)
        if u.path == "/":
            return self.reply(200, (HERE / "viewer.html").read_bytes(), "text/html; charset=utf-8")
        if u.path == "/tree":
            files = sorted(
                p.relative_to(ROOT).as_posix() for p in ROOT.rglob("*")
                if p.is_file() and p.suffix in EXTS
                and not any(s.startswith(".") or s in SKIP for s in p.relative_to(ROOT).parts)
            )
            return self.reply(200, "\n".join(files))
        if u.path.startswith("/files/"):
            p = self.target(u.path[len("/files/"):])
            return self.reply(200, p.read_bytes()) if p else self.reply(404, "not found")
        if u.path == "/git/log":
            n = urllib.parse.parse_qs(u.query).get("n", [""])[0]  # ?n=5 overrides the default count
            n = int(n) if n.isdigit() and 1 <= int(n) <= 1000 else COMMITS
            out = git("log", "-n", str(n), "--format=%h%x09%s%x09%an%x09%ad", "--date=short")
            return self.reply(200, out) if out is not None else self.reply(404, "not a git repo")
        if u.path.startswith("/git/show/"):
            sha = u.path[len("/git/show/"):]
            # hex only: a leading "-" would otherwise reach git as an option
            out = git("show", "--stat", "-p", "--no-color", sha) if re.fullmatch(r"[0-9a-f]{4,40}", sha) else None
            return self.reply(200, out) if out is not None else self.reply(404, "no such commit")
        if u.path == "/run":
            name = urllib.parse.parse_qs(u.query).get("file", [""])[0]
            p = self.target(name)
            if not p or p.suffix != ".py":
                return self.reply(404, "not a .py file in the steps folder")
            try:
                r = subprocess.run([sys.executable, str(p)], capture_output=True, text=True, timeout=10, cwd=p.parent)
                return self.reply(200, r.stdout + r.stderr)
            except subprocess.TimeoutExpired:
                return self.reply(200, "timeout after 10s")
        self.reply(404, "not found")

    def do_PUT(self):
        if self.headers.get("Host") not in HOSTS:
            return self.reply(403, "bad host")
        if not self.path.startswith("/files/"):
            return self.reply(404, "not found")
        p = self.target(self.path[len("/files/"):])
        if not p:
            return self.reply(404, "not found (only existing files can be saved)")
        p.write_bytes(self.rfile.read(int(self.headers.get("Content-Length", 0))))
        self.reply(200, "saved")


def new_note(notes, name, as_dir):
    """Create <date>-<name>.md (or a folder) in notes unless it exists. Returns the path relative to notes."""
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "note"
    title = re.sub(r"[-_]+", " ", name).strip()
    title = title[:1].upper() + title[1:]
    base = f"{datetime.date.today().isoformat()}-{slug}"
    if as_dir:
        d = notes / base
        if not d.exists():
            d.mkdir(parents=True)
            (d / "index.md").write_text("- [Goal](01-goal.md)\n", encoding="utf-8")
            (d / "01-goal.md").write_text(f"# {title}\n\n## Goal\n\nWhat is this about? Write it here, or ask Claude.\n", encoding="utf-8")
        return base + "/"
    f = notes / (base + ".md")
    if not f.exists():
        f.write_text(f"# {title}\n\n## Idea\n\nWhat is this about? Write it here, or ask Claude.\n", encoding="utf-8")
    return f.name


def main():
    global ROOT, COMMITS
    ap = argparse.ArgumentParser(prog="step", description="View a folder or a markdown file one step at a time.")
    ap.add_argument("dir", nargs="?", help="folder to view (default: current directory)")
    ap.add_argument("-n", "--notes", nargs="?", const="", metavar="NAME",
                    help="use the notes directory; with NAME, create that note first")
    ap.add_argument("-d", "--dir-note", action="store_true", help="with -n NAME: create a folder instead of a file")
    ap.add_argument("-c", "--commits", type=int, metavar="N",
                    help="open on the last N commits of the folder's git repo")
    ap.add_argument("-p", "--port", type=int, default=0, help="port (default: any free port)")
    ap.add_argument("--no-open", action="store_true", help="do not open the browser")
    a = ap.parse_args()
    if a.dir_note and not a.notes:
        ap.error("-d needs -n NAME")
    if a.commits is not None and a.commits < 1:
        ap.error("-c needs a number of 1 or more")
    if a.commits and a.notes:
        ap.error("-c and -n cannot be combined")

    if a.dir:
        ROOT = pathlib.Path(a.dir)
    elif a.notes is not None:
        ROOT = pathlib.Path(os.environ.get("STEP_NOTES") or pathlib.Path.home() / "notes")
    if a.notes is not None:
        ROOT.mkdir(parents=True, exist_ok=True)
    ROOT = ROOT.resolve()
    if not ROOT.is_dir():
        ap.error(f"not a folder: {ROOT}")

    start = new_note(ROOT, a.notes, a.dir_note) if a.notes else ""
    if a.commits:
        COMMITS, start = a.commits, "git:"
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    port = srv.server_address[1]
    HOSTS.update({f"127.0.0.1:{port}", f"localhost:{port}"})
    url = f"http://127.0.0.1:{port}/" + (f"#src={urllib.parse.quote(start, safe='')}&i=0" if start else "")
    print(f"steps: {ROOT}\nopen:  {url}\nCtrl+C to stop", flush=True)
    if not a.no_open:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
