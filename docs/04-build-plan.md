---
generated-by: AI, model claude-sonnet-5-5
---

# Build plan

## Built

1. `step_viewer/server.py`: serve, save, run, plus the `step` command (current directory, `-n` notes directory, `-n NAME [-d]` new note, free port, opens the browser, Host check).
2. `step_viewer/viewer.html`: index and single-file section parsing, front matter stripping, Mermaid, poll, edit.
3. `install.py`: local, per-user install of the `step` command (no pip).
4. This proposal as the first test content, plus `06-demo.py`.
5. `tests/test_server.py`: stdlib `unittest`, no dependencies. Covers `new_note` (creates a file or folder, never overwrites) and the server guards (foreign `Host` gets 403, path traversal gets 404, `PUT` only overwrites existing files). Run from the repo root: `python -m unittest discover -s tests -t .`
6. `.java` Documents: `split_java` and `GET /split/<path>` in `server.py`, `step FILE` (`locate`), `.java` in the file list, and the offset-checked Save shared with `.md` in `viewer.html`. `tests/test_split_java.py` covers the scanner (nested types, enums, records, annotations, literals, UTF-16 offsets, CRLF, broken source); `tests/test_server.py` covers the endpoint guards and `locate`.

## Use

See `README.md` for the commands and `05-usage.md` for the viewer.

## Directory browsing

`server.py` serves the chosen directory and lists viewable files at `GET /tree` (hidden folders, `node_modules` and `__pycache__` skipped). The viewer's File list is built from it. To edit an `.md` file itself, use your editor or ask Claude, because picking it shows its steps rather than its text.

## Step sources

- **Folder mode:** pick an entry ending in `/` in the File list. Each file in the folder is one step, shown whole. If the folder has an `index.md`, its `- [Title](file)` links set the order and titles. Otherwise the files are listed by name. `index.md` itself is not listed as a file.
- **Document, `.md`:** any other `.md` file is split on `## ` and each section is a step. Text before the first `## ` (usually the `# ` title) is step 1. The Edit button edits only the current section and splices it back into the file on Save.
- **Front matter:** the `generated-by` block at the top of each `.md` file is stripped before rendering, so it never shows in the view.

## Commits as steps

`git log` and `git show` are run by `server.py` (no shell). The viewer parses the `git show` text into files and hunks and draws a card per file (header, `+N -N` bar, line numbers, green and red lines). No commit, checkout or other write from the page.

## Zoom

Every source is a tree of nodes, and the zoom level (the `-` and `+` buttons or keys, `z=` in the URL hash) is the depth whose nodes are the steps. A node with no children stays a step at deeper levels. Next and Prev walk all steps of the level, across parents. Zooming keeps the place: the same step, its first child, or its parent (matched by node id).

| Source | Levels |
|---|---|
| Commits | Commit, File, Hunk (files and hunks come from `git show`, fetched when first needed, cached by sha) |
| Single `.md` | Section (`## `), Subsection (`### `) |
| Folder | File, Section (`## ` of `.md` files) |
| Other file | File |

The levels are fixed per source, not configurable. Edit works on `.md` sections and files; commit, file and hunk steps are read-only.

## Requirements

- Python 3.9+.
- Internet access for the `marked` and Mermaid CDN scripts. It does not work offline.

## Not checked

- The Commits view and the zoom in `viewer.html` were not opened in a browser (the tree, parsing and zoom position logic were run in node against this repo's commits and `docs/02-architecture.md`).
- Zooming to Hunk fetches every listed commit's diff at once (up to the commit count); keep the count small on big repos.
- A `###` or `##` line inside a fenced code block splits a section.
- The `/git/*` endpoints have unit tests.
- On Windows, `test_reads_file_inside_folder` fails (the test writes `\r\n`, expects `\n`). It failed before the Commits change.

- `viewer.html` was never opened in a browser. Rendering, Mermaid, polling and the Edit button are untested. Only `server.py` was tested, with curl and the unit tests in `tests/` (the `/run` endpoint, `/tree` and the CLI argument parsing have no unit tests): install into a venv, `step -n` file and `-d` folder creation, `/tree`, `/files`, Host check (403), `-d` without `-n` (error). The browser start (`webbrowser.open`) and Windows were not tested.
- `step` collides with the KDE `step` package (physics simulator) and the smallstep CLI `step` if either is installed.
- Behaviour with very large files or many steps.
