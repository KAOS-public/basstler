# Work item tracker

`python3 main.py` reads one JSON command per line and answers each on one line.
Tests: `python3 -m pytest`.

What the program must do is in `REQUIREMENTS.md`. Everything there stays in
force unless a newer requirement changes it: add new ones to that file.

## Layout

| File | Holds |
| --- | --- |
| `tracker/engine.py` | unknown command, permission, history |
| `tracker/pipeline.py` | `@command` and the order of checks for one command |
| `tracker/rules.py` | rules judged after any command (reopen, cycle, blocked, limits, ...) |
| `tracker/model.py` | items, users, sprints, lists of items, percentages |
| `tracker/history.py` | journals and inboxes |
| `tracker/values.py` | checks of single values |
| `tracker/commands/` | the commands themselves |

## Adding things

- A command: write a function with `@command(...)`. Declaring `items`, `users`
  and `sprints` gives the unknown and archived refusals. Without `reads_only` it
  works on a copy, needs permission under protection, follows the rules, is
  journalled and can be used in `bulk` if it has a field `item`.
- A field of an item: add it to `Item` and to `Item.shown()`; the journal and
  inbox then follow by themselves.
- A rule for all commands: add it to `rules.enforce`, at its place in the order
  of errors (see `tracker/errors.py`).

## Choices where the requirements leave room

- `first` shortens every list in a reading answer, also `labels` and
  `blocked_by` in `show`.
- Labels are names, so adding one (also as the new name in `rename_label`) is
  limited to 12 characters. Removing or searching a longer one is not refused.
- Blanks around a user or sprint name are dropped also where it is only
  referred to.
- A `by` naming no user is `unknown_user`, also with protection off.
- `bulk` itself needs a member under protection, also for `watch`/`unwatch`.
  An unknown `by` of `bulk` is refused without the field `item`.
- Each step of `bulk` must pass all rules; journal and notices compare before
  and after the whole `bulk`.
- An archived item assigned to a removed user keeps the name until it is
  unarchived, then has no assignee, even if the name is in use again.
- Notices about archived items are hidden while they are archived.
