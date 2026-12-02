# generated-by: AI, model claude-sonnet-5-5
"""step: view a folder, a markdown file or a Java file one step at a time, in the browser.

    step                    steps = current directory
    step DIR                steps = DIR
    step FILE               steps = the folder of FILE, opened on FILE (a .java file: one step per method)
    step -n                 steps = notes directory ($STEP_NOTES, default ~/notes)
    step -n NAME            new note file  <notes>/<date>-<name>.md, then open it
    step -n NAME -d         new note dir   <notes>/<date>-<name>/ (index.md + 01-goal.md), then open it
    step -c 5               open on the last 5 commits of the repo in the current directory
    options: -p PORT (default: any free port), --no-open (do not start the browser)

GET  /               viewer.html
GET  /tree           newline-separated list of viewable files under the folder
GET  /files/<name>   read a file under the folder
GET  /split/<name>   JSON steps [{title, start, text}] of a .java file: one per method, plus an "Intro"
                     ("start" counts UTF-16 units, like a JavaScript string index); [] if it cannot be split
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
import json
import os
import pathlib
import re
import subprocess
import sys
import urllib.parse
import webbrowser

HERE = pathlib.Path(__file__).parent.resolve()
SKIP = {"node_modules", "__pycache__", "venv", "target", "build", "dist"}
EXTS = {".md", ".py", ".html", ".json", ".txt", ".java"}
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

# --- Java splitting: one step per method (see docs/adr/0001-split-java-on-the-server.md) ---

_ANNOTATION = re.compile(r"@\s*[A-Za-z_$][\w$.]*")
_TYPE = re.compile(r"(?<![\w.@$])(class|interface|enum)\s+([A-Za-z_$][\w$]*)")
_RECORD = re.compile(r"(?<![\w.@$])record\s+([A-Za-z_$][\w$]*)\s*(?:<.*>)?\s*\(")


def _mask(text):
    """text with comments and string, char and text-block literals blanked (newlines kept, same length).
    None if a comment, text block or literal is not closed."""
    out = list(text)
    n, i = len(text), 0

    def blank(a, b):
        for k in range(a, b):
            if out[k] not in "\r\n":
                out[k] = " "

    while i < n:
        c = text[i]
        if text.startswith("//", i):
            j = text.find("\n", i)
            j = n if j < 0 else j
            blank(i, j)
            i = j
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            if j < 0:
                return None
            blank(i, j + 2)
            i = j + 2
        elif text.startswith('"""', i):
            j = i + 3
            while j < n and not text.startswith('"""', j):
                j += 2 if text[j] == "\\" else 1
            if j >= n:
                return None
            blank(i, j + 3)
            i = j + 3
        elif c in "\"'":
            j = i + 1
            while j < n and text[j] != c:
                if text[j] == "\n":
                    return None
                j += 2 if text[j] == "\\" else 1
            if j >= n:
                return None
            blank(i, j + 1)
            i = j + 1
        else:
            i += 1
    return "".join(out)


def _strip_annotations(h):
    """h without annotations (and their arguments); `@interface` becomes `interface`."""
    h = h.replace("@interface", "interface")
    out, i = [], 0
    while i < len(h):
        m = _ANNOTATION.match(h, i)
        if not m:
            out.append(h[i])
            i += 1
            continue
        i = k = m.end()
        while k < len(h) and h[k].isspace():
            k += 1
        if k < len(h) and h[k] == "(":
            depth = 0
            while k < len(h):
                depth += (h[k] == "(") - (h[k] == ")")
                if depth == 0:
                    break
                k += 1
            i = k + 1
        out.append(" ")
    return "".join(out)


def _strip_parens(h):
    out, depth = [], 0
    for c in h:
        if c == "(":
            depth += 1
        elif c == ")":
            depth = max(0, depth - 1)
        elif depth == 0:
            out.append(c)
    return "".join(out)


def _type_header(h):
    """(keyword, name) if the text before a `{` declares a type, else None."""
    h = _strip_annotations(h)
    m = _RECORD.search(h)
    if m:
        return "record", m.group(1)
    m = _TYPE.search(_strip_parens(h))
    return (m.group(1), m.group(2)) if m else None


def _method_header(h):
    """(header without annotations, index of its first `(`) if h declares a method or constructor, else None."""
    h = _strip_annotations(h)
    k = h.find("(")
    if k < 0:
        return None
    pre = h[:k]
    if "=" in pre or not re.search(r"[A-Za-z_$][\w$]*\s*$", pre):
        return None
    return h, k


def _split_params(s):
    parts, depth, cur = [], 0, []
    for c in s:
        if c in "<([":
            depth += 1
        elif c in ">)]":
            depth -= 1
        if c == "," and depth == 0:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(c)
    parts.append("".join(cur))
    return [p for p in parts if p.strip()]


def _param_type(p):
    p = " ".join(re.sub(r"\bfinal\b", " ", _strip_annotations(p)).split())
    m = re.match(r"(.*?)\s*([A-Za-z_$][\w$]*)((?:\s*\[\s*\])*)$", p)
    t = (m.group(1) + m.group(3).replace(" ", "")) if m and m.group(1) else p
    t = re.sub(r"\s*([<>])\s*", r"\1", t)
    return re.sub(r"\s*,\s*", ", ", t)


def _method_title(h, k, prefix):
    name = re.search(r"([A-Za-z_$][\w$]*)\s*$", h[:k]).group(1)
    depth, j = 0, k
    while j < len(h):
        depth += (h[j] == "(") - (h[j] == ")")
        if depth == 0:
            break
        j += 1
    return f"{prefix}{name}({', '.join(_param_type(p) for p in _split_params(h[k + 1:j]))})"


def _utf16(text, i):
    return len(text[:i].encode("utf-16-le")) // 2


def split_java(text):
    """Split Java source into steps: "Intro" (everything before the first method), then one step per
    method or constructor, with its leading comments and annotations. Methods of nested types are
    included, titled "Inner.name(types)". Returns [{"title", "start", "text"}], "start" in UTF-16 units.
    Returns [] if there are no methods or the source cannot be scanned (unbalanced braces, open literal)."""
    masked = _mask(text)
    if masked is None:
        return []
    n = len(masked)
    found = []  # (start, end, title) in code points, in file order

    def match(j):  # index of the `}` that closes the `{` at j
        depth = 0
        for k in range(j, n):
            depth += (masked[k] == "{") - (masked[k] == "}")
            if depth == 0:
                return k
        raise ValueError("unbalanced braces")

    def lead(b):
        """Start of the member after boundary b: its leading comments and annotations, but not a comment
        that trails the previous member on the boundary line."""
        p, newline = b + 1, False
        while p < n:
            if text[p] == "\n":
                newline = True
                p += 1
            elif text[p] in " \t\r\f":
                p += 1
            elif not newline and text.startswith("//", p):
                q = text.find("\n", p)
                p = n if q < 0 else q
            elif not newline and text.startswith("/*", p):
                q = text.find("*/", p + 2) + 2
                r = q
                while r < n and text[r] in " \t\r":
                    r += 1
                if "\n" in text[p:q] or (r < n and text[r] != "\n"):
                    break
                p = q
            else:
                break
        return p

    def body(i, kind, tname, prefix):
        """Scan a type body (or the file, kind "file") from index i; return the index of its closing `}`."""
        b, depth, j = i - 1, 0, i
        constants = kind == "enum"  # enum constants (and their bodies) run up to the first `;`
        while j < n:
            c = masked[j]
            if c == "(":
                depth += 1
            elif c == ")":
                depth -= 1
                if depth < 0:
                    raise ValueError("unbalanced parentheses")
            elif depth == 0:
                if c == ";":
                    mh = None if constants else _method_header(masked[b + 1:j])
                    if mh:
                        found.append((lead(b), j + 1, _method_title(*mh, prefix)))
                    constants = False
                    b = j
                elif c == "{":
                    h, end = masked[b + 1:j], match(j)
                    th = None if constants else _type_header(h)
                    if th:
                        body(j + 1, th[0], th[1], "" if kind == "file" else f"{prefix}{th[1]}.")
                    elif not constants:
                        mh = _method_header(h)
                        compact = kind == "record" and "(" not in h and "=" not in h \
                            and re.search(r"(?<![\w$])" + re.escape(tname) + r"\s*$", _strip_annotations(h))
                        if mh:
                            found.append((lead(b), end + 1, _method_title(*mh, prefix)))
                        elif compact:
                            found.append((lead(b), end + 1, f"{prefix}{tname}(compact)"))
                    b = j = end
                elif c == "}":
                    if kind == "file":
                        raise ValueError("unbalanced braces")
                    return j
            j += 1
        if kind != "file":
            raise ValueError("unbalanced braces")
        return n

    try:
        body(0, "file", "", "")
    except ValueError:
        return []
    if not found:
        return []
    found.sort()
    intro_end = len(text[:found[0][0]].rstrip())
    steps = [(0, intro_end, "Intro")] if intro_end else []
    steps += found
    return [{"title": t, "start": _utf16(text, a), "text": text[a:z]} for a, z, t in steps]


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
        if u.path.startswith("/split/"):
            p = self.target(u.path[len("/split/"):])
            if not p or p.suffix != ".java":
                return self.reply(404, "not a .java file in the steps folder")
            try:  # utf-8-sig: the browser's fetch().text() drops a BOM too, so offsets agree
                text = p.read_bytes().decode("utf-8-sig")
            except UnicodeDecodeError:
                return self.reply(200, "[]", "application/json")
            return self.reply(200, json.dumps(split_java(text)), "application/json")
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


def locate(arg):
    """Resolve the command-line path. Returns (folder to serve, file to open first or "")."""
    p = pathlib.Path(arg).resolve()
    if p.is_file():
        if p.suffix not in EXTS:
            raise ValueError(f"cannot view a {p.suffix or 'extensionless'} file: {p}")
        return p.parent, p.name
    return p, ""


def main():
    global ROOT
    ap = argparse.ArgumentParser(prog="step", description="View a folder, a markdown file or a Java file one step at a time.")
    ap.add_argument("dir", nargs="?", help="folder to view (default: current directory), or a file to open")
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

    first = ""
    if a.dir:
        try:
            ROOT, first = locate(a.dir)
        except ValueError as e:
            ap.error(str(e))
        if first and a.notes is not None:
            ap.error("-n cannot be combined with a file")
    elif a.notes is not None:
        ROOT = pathlib.Path(os.environ.get("STEP_NOTES") or pathlib.Path.home() / "notes")
    if a.notes is not None:
        ROOT.mkdir(parents=True, exist_ok=True)
    ROOT = ROOT.resolve()
    if not ROOT.is_dir():
        ap.error(f"not a folder: {ROOT}")

    start = new_note(ROOT, a.notes, a.dir_note) if a.notes else first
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
