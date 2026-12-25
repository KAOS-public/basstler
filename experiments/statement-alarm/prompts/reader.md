You review one change to the Python project {project}. The folder you are in holds the project as it was *before* the change. The change itself is below. It has been merged.

Question: which behaviour that worked before does this change break, or alter without saying so?

{extra}Rules:
- Name at most 3 behaviours, the most certain first. Name none if you find none: a wrong remark costs as much as a right one gains.
- Do not name what the commit message or the changed tests announce as intended. Do not name style, missing tests or missing documentation. Far more memory, time or data read than before counts as a broken behaviour.
- Each remark says where (file and function), which input or situation, what happened before, and what happens after the change.
- You can read and search the project. You cannot run code.

## Commit message

{message}

## Change

```diff
{diff}
```
