---
generated-by: AI, model claude-sonnet-5-5
---

# Usage

## Situations

| Situation | What to do |
|---|---|
| New idea | `step -n my-idea`, then talk to Claude in a terminal. For a bigger idea use `-d`. |
| Lesson to understand | `cd lesson-dir`, then `step` |
| Walk through a Java class | `step path/to/Foo.java`: opens that file, one method per step |
| Build something from zero with AI | `mkdir proj && cd proj`, then `step`, and brainstorm steps there |

## In the viewer

- Pick any `.md`, `.py`, `.html`, `.json`, `.txt` or `.java` file from the **File** list on the left.
- Kinds of source:
  - **Folder** (entries ending in `/`): each file in the folder is a step. If the folder has an `index.md` (`- [Title](file)` per step, links relative to the index), it sets the order and titles. Without one, files are listed by name.
  - The list shows a folder as one entry (a bundle), not its files. Only files directly in the served directory are listed individually.
  - **Document**, a single file split into steps. A `.md` file: each `## ` section is a step. A `.java` file: step 1 "Intro" (package, imports, class header, fields before the first method), then one step per method or constructor with its Javadoc and annotations. Methods of nested types are steps too, titled `Inner.name(types)`. Fields declared between methods are not shown. If the file has no method or cannot be scanned, it is one step. Other file types are a single step.
  - **Commits** (first entry, only inside a git repo): each commit is a step, newest first, showing its message and one card per changed file (name, `+N -N` bar, line numbers, green and red lines). Read-only. Shows the last 200 commits; `step -c 5` opens on this entry with only the last 5. Under the File list, a "Last N commits" box (1 to 1000) changes the count in the page; the number is kept in the URL hash (`n=`). Switch between files and commits with the File list.
- **Zoom** (the `-` and `+` buttons at the right of the button row, or the `-` and `+` keys) changes what one step is. Commits: Commit, File, Hunk. Single `.md`: Section (`## `), Subsection (`### `). Folder: File, then Section (`.md` files) or Method (`.java` files). A `.java` file: File, Method (it opens on Method). Zooming keeps your place (same step, its first child, or its parent), and Prev/Next walk all steps of the level, across parents. The level is kept in the URL hash (`z=`). The header shows where you are, for example `commit 173efcf › README.md › line 43`.
- Prev/Next buttons, the step list, or the left/right arrow keys change step. The step number is kept in the URL hash, so a reload stays on the same step.
- `.md` files are rendered. Other files are shown as code, with a Run button for `.py`.
- Edit the files in your own editor, or use the Edit button. The view refreshes within 2 seconds.
- To change something with Claude, run Claude Code in the same directory and quote the step header, for example `2/5 · 02-architecture.md`.
