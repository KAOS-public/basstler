A real change to the Python project "{project}" added the function below. It uses functions the project already had. You turn one part of this change into a goal for an experiment that asks whether a developer finds those existing functions.

THE FUNCTION THE CHANGE ADDED ({new})
```python
{source}
```

EXISTING FUNCTIONS IT MAY USE (matched by name only, so some may be wrong: a call such as `.items()` can be a dictionary's)
{existing}

Write one goal: a small new function whose natural solution is to call one, two or three of these existing functions, the way the added function does. Keep to what the added function really needed; do not invent a need.

- "usable": false if no existing function listed is really called, or it is so generic (logging a warning, raising an error, turning into text) that nobody would search for it, or the need cannot be told apart from the rest of the change. Then leave the other fields empty.
- "reused": the existing functions the solution calls, exactly as listed (path::Name), in the order they run. Prefer two or three when the added function really chains them.
- "signature": a full Python signature with type hints, `def <name>(...) -> <type>:`. Use only builtin types, standard library types, and classes that exist in the listed files or that the listed functions already take or return. Give the function a name that shares no word with the names of the reused functions where possible.
- "imports": the import lines the type hints in the signature need, or an empty string.
- "goal": two to four sentences saying what the new function is for, what it gets and what must be true of its result, including the edge cases that matter. Write it as the developer would have put the need before knowing the existing function. Never name an existing function, never hint that one exists, and do not copy phrases from its docstring.
- "solution": the body you expect, as code that calls the reused functions.
