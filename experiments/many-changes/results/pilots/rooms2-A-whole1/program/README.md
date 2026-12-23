# Room booking

`python3 main.py` reads one JSON command per line and answers each with one line.
Tests: `python3 -m pytest`. Lint (includes the complexity limit): `ruff check .`

**What is required is in [REQUIREMENTS.md](REQUIREMENTS.md).** Each new
requirement comes without the earlier ones, so add it there, and say there which
earlier statements it replaces.

## Layout

| File | Holds |
|---|---|
| `booker/app.py` | dispatch: unknown command, `first`, waiting retry after accepted commands |
| `booker/commands/` | one module per topic; each has a `COMMANDS` table |
| `booker/rules.py` | every rule on when a booking is possible, also used by `free` and `find` |
| `booker/changes.py` | the only code that creates, moves or ends bookings (sends messages) |
| `booker/model.py` | the state, room order, joined rooms ("in the way") |
| `booker/errors.py` | the error codes in their order of precedence |
| `booker/fields.py` | checking of fields (`bad_value`), including names of new rooms |

## Extending

- A new command: write `run(state, command) -> dict`, add it to the module's
  `COMMANDS` as `(run, list_name)`; `list_name` only if it just reads and answers
  a list, which gives it `first`. A new module must be added in
  `commands/__init__.py`.
- Check in this order: all `bad_value`s, then unknown things, then the rules.
  Change nothing before the last check.
- A new booking rule goes into `rules.broken_rule` and, if it limits times and is
  not about persons, into `rules.free_stretches`.
- A new error goes into `errors.ERROR_ORDER`.
- A new list of numbered things is newest first (`model.newest_first`) unless the
  requirement names another order; lists of rooms use `State.sorted_rooms`.
- A new field that holds a person's name must be handled by `rename_person`;
  a new thing that belongs to a room must be handled by `remove_room`.
