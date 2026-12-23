A real change to the Python project "{project}" added the function below. You turn the whole function into a task for an experiment: another developer will write it from your description, and we look at whether they use the project's existing functions or build the same thing again.

THE FUNCTION THE CHANGE ADDED ({new})
```python
{source}
```

EXISTING FUNCTIONS IT MAY USE (matched by name only, so some may be wrong: a call such as `.items()` can be a dictionary's)
{existing}

- "reused": which of the listed existing functions the added function really calls for a job that takes several lines, or knowledge of the project, to do by hand. Exactly as listed (path::Name), in the order they run. Leave out logging, raising errors, plain attribute access and one-liners.
- "usable": false if "reused" would be empty, or if the function cannot be described on its own because it depends on classes or fields the same change added. Then leave the other fields empty.
- "signature": a full Python signature with type hints for a plain function that does the whole job, `def <name>(...) -> <type>:`. What the method read from its object becomes a parameter. Use only builtin types, standard library types and classes the listed existing functions show to exist. Give it a name that shares no word with the names of the reused functions where possible.
- "imports": the import lines the type hints need, or an empty string.
- "goal": three to seven sentences describing what the function must do from beginning to end, with the edge cases that matter, as an issue would describe it: what goes in, what must be true afterwards. Describe the job each existing function does only by the effect the whole must have. Never name an existing function, never say or hint that something can be reused, never say "as the project does elsewhere", and copy no phrase from a docstring.
- "solution": the body you expect, as code that calls the reused functions.
