---
generated-by: AI, model claude-sonnet-5-5
---

# Goal

Think about a problem in wizard-like steps: view a file (or a folder of files) one step at a time, discuss each step with Claude in the terminal, and have every change saved back to the real files.

## In scope

- Browse and edit any `.md`, `.py`, `.html`, `.json`, `.txt` or `.java` file under the repo root, picked from a File list.
- One step at a time, with Prev/Next and a step list.
- Two kinds of source: a Document (a single file split into steps: a `.md` file by `## ` section, a `.java` file by method) or a Bundle (a folder, each file is a step, optionally ordered by an `index.md`). See `GLOSSARY.md`.
- `.md` steps are rendered (tables, lists, Mermaid). `.py` steps show the code plus a Run button.
- Zoom: choose how fine a step is (commit, file or hunk; `##` or `###` section).
- A third model: the git history of the served folder, each commit is a step showing its diff (read-only, needs `git`).
- The view refreshes by itself when a file changes.

## Out of scope

- A chat box inside the page (chat happens in Claude Code).
- Multi-user, auth, sandboxing, build step.
- Per-language splitting for anything but Java: `.py` and the rest stay one step. No plugin mechanism for more languages.
