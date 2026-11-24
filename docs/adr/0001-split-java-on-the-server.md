---
generated-by: AI, model claude-sonnet-5-5
---

# Split `.java` files on the server, not in the viewer

A `.java` Document is split into method steps by a Python function in `server.py` and served as `GET /split/<path>`. A `.md` Document is still split in `viewer.html`. We chose this because a brace scanner for Java has many edge cases (text blocks, `'{'` char literals, annotation arguments, array initializers) that need automated tests, and `unittest` cannot run the JavaScript in `viewer.html`, which has never been opened in a browser. The cost is that splitting lives in two places, so do not "tidy" `.md` into the server, or `.java` into the viewer, without weighing that.

## Considered options

- Scanner in `viewer.html`, next to the `.md` splitter: one place for all splitting, but untestable with the repo's stdlib-only test setup.
- Real Java parser: accurate, but needs a dependency or a build step, which `docs/03-stack.md` rules out.
