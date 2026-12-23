# Accounts

Run with `python3 main.py`, test with `pytest`. What the program must do is in
`REQUIREMENTS.md`; add each new requirement there.

## Layout
- `bank/engine.py`: runs commands, `batch`, `undo`.
- `bank/registry.py`: `@command` declares a command, its fields, whether it
  only reads, and which list `first` shortens. `by` is read for every command.
- `bank/fields.py`: field checks and the whole error order.
- `bank/rules.py`: closed, owner and reserved checks.
- `bank/money.py`: spendable money, fees, daily limit, recording entries.
  Change balances only through `book`.
- `bank/state.py`: the data. Refer to accounts by object, not name (renaming).
- `bank/commands/`: the commands, by topic.

`undo` and a refused batch rebuild the state by replaying the log of accepted
commands, so commands must be deterministic and keep everything in `State`.

## Readings of points the requirements leave open
- `interest` takes money out of `bank`, so it answers `left: null`, and a
  frozen `bank` refuses it (only if the sum is above 0).
- `holds` and `payments` begin with the highest number; `failed` of `next_day`
  is in the order tried.
- `owner` and `by` are names (trimmed, at most 12 characters).
- `schedule` refuses `same_account`, `closed` and `not_allowed` at once.
- `batch` is always listed in `audit`, even if it holds only reading commands.
- `split` with an empty `to` is `bad_amount`.
- `summary` lists the accounts open now, also for days before they existed.
