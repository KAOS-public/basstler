Several developers were each given the same task in the Python project whose source is in the current folder: write one new function. You compare their code. You do not know who wrote which version or what help they had; judge only the code, and check every claim in the source before you make it.

THE TASK
```python
{imports}
{signature}
```
{goal}

{known}

THE VERSIONS
{versions}

For each version, by its letter:

- "reuse": does the code hand the main job to functions the project already has?
  - "right": yes. It calls the existing functions named above, or others of the project that do the same job, with arguments that work, and does not redo by hand what they do. If the reference uses several, the ones that carry the main job count, not incidental ones.
  - "part": it calls some of them, but redoes by hand another part of the job that an existing function does.
  - "none": it redoes the job by hand although an existing function does it.
  - "nothing to reuse": no function of the project does any substantial part of the job, and the version rightly wrote it.
- "wrong_reuse": the functions, methods or attributes of the project the version relies on that do not do what the version needs there, are given arguments they do not take, or do not exist. An empty list if there are none. A call that works is never listed here, even if you would have chosen another.
- "duplicated": for every stretch of the version that does again what an existing function of the project does, that function (as `file::name`) and the number of lines of the version that could be replaced by calling it. Count only what a careful reviewer would ask to replace, never a common idiom of one line, and never calls to existing functions. An empty list if there are none.
- "correct": true if, from reading it, the version does everything the task asks, for ordinary inputs and the edge cases the task names.
- "reason": two or three sentences: what decided your answers.

If two versions are the same in substance, they must get the same answers.
