A real change to the Python project "{project}" added the function below. The project already had something that does part or all of its job, and the author built it again. You turn this into a task for an experiment: another developer will write the function from your description, and we look at whether they use the existing function or build it again too.

THE FUNCTION THE CHANGE ADDED ({new})
```python
{source}
```

THE EXISTING FUNCTION IT SHOULD HAVE USED ({existing})
```python
{existing_source}
```

WHY A REVIEWER SAYS SO
{reason}

- "usable": false if the overlap is less than three lines of code, if using the existing function would need it to be changed first, or if the function cannot be described on its own because it depends on classes or fields the same change added and no self-contained part of it can. Then leave the other fields empty.
- "reused": a list holding exactly "{existing}".
- "signature": a full Python signature with type hints for a plain function that does the whole job, or, if the function is large, a self-contained part of it that is clearly more than the repeated block. What the method read from its object becomes a parameter. Use only builtin types, standard library types and classes of the project that existed before (those the existing function takes or returns are safe). Give it a name that shares no word with the existing function's name where possible.
- "imports": the import lines the type hints need, or an empty string.
- "goal": three to seven sentences describing what the function must do from beginning to end, with the edge cases that matter, as an issue would describe it: what goes in, what must be true afterwards. Describe the repeated job only by the effect the whole must have. Never name the existing function, never say or hint that something can be reused, and copy no phrase from a docstring.
- "solution": the body you expect, as code that calls the existing function.
