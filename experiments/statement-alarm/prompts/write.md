The folder you are in holds the Python project {project}. Write down what other code can rely on in the functions listed below, so that a later maintainer knows what must stay true.

{functions}

For each function write up to {limit} statements, the most important first. Each statement says one thing:
- `function`: the function, as listed.
- `situation`: the call, input or state it is about.
- `outcome`: what then happens as seen from outside: what is returned, raised, changed, left alone, kept in order, or passed on.
- `check`: a complete Python file with exactly one pytest function that passes if the statement is true and fails if it is not. It runs on its own from the project's root, with the project
  importable, no network and none of the project's test configuration. Use `asyncio.run` for coroutines and temporary folders for files. Prefer public ways in; set up everything it needs itself.
  If no such file can check the statement, leave it empty.
- `why_no_check`: why not, if `check` is empty, else empty.

Rules:
- Write what holds for the code as it is now. Read the code, its callers and its tests first.
- Look also at the less usual inputs a caller may pass, at errors, at what is left behind afterwards, and at what callers of the function depend on.
- Do not repeat the function's own expressions in other words, and do not state what a type hint already says.
- You can read and search the project. You cannot run code.
