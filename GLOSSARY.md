---
generated-by: AI, model claude-sonnet-5-5
---

# step

A viewer that shows a file or a folder one step at a time, so a reader can discuss each step and save edits back to the real files.

## Language

**Step**:
The unit of content shown on one screen. It comes from a section of a Document, a method of a Java Document, or a file of a Bundle.
_Avoid_: slide, page, chunk

**Source**:
Anything picked in the File list: a Document or a Bundle.
_Avoid_: entry, item

**Document**:
A single-file Source that is split into steps. A `.md` Document splits into sections, a `.java` Document splits into methods.
_Avoid_: single-file mode, single-file model

**Bundle**:
A folder Source where each file is one step, shown whole.
_Avoid_: folder mode, folder model
