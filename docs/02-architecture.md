---
generated-by: AI, model claude-sonnet-5-5
---

# Architecture

```mermaid
flowchart LR
  U[You] -->|read, Edit button| V[viewer.html]
  U -->|step, step -n name| S[server.py]
  V -->|GET /files, PUT /files, GET /run| S
  S --> F[(steps folder)]
  U -->|chat in terminal| C[Claude Code]
  C -->|edits files| F
  V -.->|polls every 2s| S
```

## Files

| File | Role |
|------|------|
| `index.md` | Ordered list of steps: `- [Title](file)` |
| `NN-name.md` | A markdown step |
| `NN-name.py` | A runnable step (code shown, Run button) |
| `step_viewer/viewer.html` | Static page: fetch, render, navigate, poll |
| `step_viewer/server.py` | The `step` command: parses arguments, creates new notes, serves the page, the file list and files, saves edits, runs `.py` files, splits `.java` files into method steps |
| `install.py` | Local, per-user install: writes one `step` launcher file (`--remove` deletes it), Linux and Windows |

## Server endpoints

| Endpoint | What it does |
|----------|--------------|
| `GET /` | the viewer page |
| `GET /tree` | list of viewable files under the served folder (the File dropdown) |
| `GET /files/<path>` | read a file under the served folder |
| `PUT /files/<path>` | overwrite an existing file (Edit, Save) |
| `GET /split/<path>` | split a `.java` file into steps: JSON `[{title, start, text}]`, an "Intro" first, then one per method or constructor. `start` counts UTF-16 units (a JavaScript string index). `[]` when there is no method or the source cannot be scanned. 404 for other file types |
| `GET /git/log` | last 200 commits (`step -c N`: last N; `?n=N`, 1 to 1000, overrides it) of the served folder's repo, one per line: short sha, subject, author, date (tab separated). 404 if not a repo |
| `GET /git/show/<sha>` | `git show --stat -p` of one commit. `<sha>` must be 4-40 hex chars, anything else gets 404. Output cut at 200k chars |
| `GET /run?file=x.py` | run a `.py` file from its own folder (10s timeout), return output |

The served folder is the current directory by default, the folder given on the command line (for a file argument, the folder of that file, opened on that file), or the notes directory with `-n` (`$STEP_NOTES`, default `~/notes`). `step -n NAME` first creates `<date>-<name>.md` (or a folder with `-d`) there if it does not exist, and opens the browser on it. Requests whose `Host` header is not `127.0.0.1:<port>` or `localhost:<port>` get 403 (DNS rebinding guard).

## Edit and interact

- **Interact:** you talk to Claude in the terminal, quoting the header, for example `2/5 · 02-architecture.md`. Claude edits the file and the viewer updates within 2 seconds.
- **Edit:** your own editor on the same files, or the Edit button (textarea, Save writes the file).

## Known limits

- `/run` executes any `.py` under the served folder, and Save overwrites any listed file there, with no sandbox. The server binds to `127.0.0.1` only. Do not expose it.
- Picking an `.md` file shows its steps (`index.md` links, or `## ` sections), not its raw text, so edit those files in your editor or ask Claude.
- Polling re-reads every step file every 2 seconds. Fine for a handful of small files.
- In a Document the Edit button edits only the current step (a `.md` section or a Java method). Save splices it back into the full file at the step's offset, and refuses (with a message) if the text at that offset no longer matches the file on disk.
- Java splitting is a hand-written brace scanner (`split_java` in `server.py`), not a parser. It skips comments, strings, chars and text blocks. Text between methods (fields declared mid-file, nested-type headers, closing braces) is not shown, and Save leaves it untouched. If the source cannot be scanned (unbalanced braces, an open literal) or has no method, the viewer shows the whole file as one step. Why it lives on the server: `docs/adr/0001-split-java-on-the-server.md`.
