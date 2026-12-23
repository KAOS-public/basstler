# Accounts

Keeps accounts with money. `python3 main.py` reads one JSON object per line from
standard input and writes the answer, one JSON object per line, to standard
output before it reads the next line. Everything is kept in memory. Python
standard library only. Tests: `python3 -m pytest`.

This file holds the requirements in force. Update it with every new one.

## Requirements

All money is in whole cents. The field `do` names the command. An accepted
command answers `{"ok": true}` plus exactly the fields named here. A refused
command answers `{"ok": false, "error": "<code>"}`.

| Command | Effect | Answer fields |
|---|---|---|
| `{"do": "open", "account": "ann"}` | opens an account with balance 0; a name in use is `exists` | none |
| `{"do": "close", "account": "ann"}` | closes an account for good (see below); the balance must be zero, no hold running and the minimum balance 0, otherwise `not_empty`; `bank` cannot be closed: `reserved` | none |
| `{"do": "rename", "account": "ann", "name": "anna"}` | gives an account a new name (see renaming below); a name that is taken, also the account's own, is `exists`; `bank` cannot be renamed: `reserved` | none |
| `{"do": "set_owner", "account": "ann", "owner": "Ann Lee"}` | gives an account an owner; `null` removes the owner (see owners below) | `before` (the owner until then, `null` for none) |
| `{"do": "deposit", "account": "ann", "amount": 500}` | adds money | `balance` (new) |
| `{"do": "withdraw", "account": "ann", "amount": 200}` | takes money; more than is available (see holds below) is `insufficient` | `balance` (new), `left` |
| `{"do": "balance", "account": "ann"}` | none | `balance` |
| `{"do": "transfer", "from": "ann", "to": "bob", "amount": 100}` | moves money from `from` to `to`; the same account twice is `same_account`; more than is available is `insufficient` | `left` (of `from`) |
| `{"do": "split", "from": "ann", "to": [{"account": "bob", "weight": 2}, {"account": "cid", "weight": 1}], "amount": 100}` | divides an amount from `from` over one or more accounts by weight (see splitting below); more than is available is `insufficient` | `shares` (the list of amounts in the order of `to`), `left` (of `from`) |
| `{"do": "interest", "rate": 150}` | pays interest out of `bank` (see interest below); `rate` is in hundredths of a percent (150 is 1.5 percent), a whole number of at least 1, otherwise `bad_amount` | `paid` (the sum of all interest), `left` (of `bank`, so `null`) |
| `{"do": "history", "account": "ann"}` | none | `entries`: the account's history, oldest first |
| `{"do": "freeze", "account": "ann"}` | freezes the account; also accepted if it is frozen already | none |
| `{"do": "unfreeze", "account": "ann"}` | ends the freeze; also accepted if it is not frozen | none |
| `{"do": "set_limit", "account": "ann", "limit": 300}` | sets the credit limit: the balance may go down to -300 (a new account has limit 0); `limit` is a whole number of at least 0, otherwise `bad_amount`; a limit under which the present balance, less all holds, would already be too low is `insufficient` | `before` (the limit until then) |
| `{"do": "set_minimum", "account": "ann", "amount": 200}` | sets the minimum balance (see minimum balance below; a new account has 0); `amount` is a whole number of at least 0, otherwise `bad_amount`; above 0, a minimum that the account does not have now is `insufficient`; for `bank` it is `reserved` | `before` (the minimum until then) |
| `{"do": "next_day"}` | goes to the next day (see days below) | `day`: its number, `failed`: the payments of that day that were refused (see planned payments below) |
| `{"do": "set_daily_limit", "account": "ann", "amount": 1000}` | sets how much money may leave the account in one day (see days below); `amount` is a whole number of at least 0, otherwise `bad_amount`, or `null` for no limit (as at the start); for `bank` it is `reserved` | `before` (the limit until then, `null` for none) |
| `{"do": "set_fee", "kind": "withdraw", "rate": 50}` | sets the fee of a command as a part of the amount; `kind` is `withdraw` or `transfer`; `rate` is in hundredths of a percent (50 is half a percent), a whole number of at least 0, otherwise `bad_amount` (at the start both rates are 0) | `before` (the rate until then) |
| `{"do": "hold", "account": "ann", "amount": 100}` | sets money aside (see holds below); more than is available is `insufficient` | `hold`: the number of this hold |
| `{"do": "release", "hold": 1}` | ends the hold; the money can be used again | none |
| `{"do": "capture", "hold": 1}` | ends the hold and takes its money out of the account, without a fee | `left` |
| `{"do": "holds", "account": "ann"}` | none | `holds`: the holds of the account that have not ended, each as `{"hold": 1, "amount": 100}`, highest number first |
| `{"do": "available", "account": "ann"}` | none | `available`: the balance plus the credit limit minus all holds; with a minimum above 0, the balance minus the minimum and all holds (`null` for `bank`) |
| `{"do": "schedule", "from": "ann", "to": "bob", "amount": 100, "day": 3}` | plans a transfer (see planned payments below); `day` is a whole number later than today, otherwise `bad_day` | `payment`: the number of this payment |
| `{"do": "cancel_payment", "payment": 1}` | cancels a payment that is still to come | none |
| `{"do": "payments"}` | none | `payments`: the payments still to come, each as `{"payment": 1, "from": "ann", "to": "bob", "amount": 100, "day": 3}`, highest number first |
| `{"do": "undo"}` | takes back the last accepted command that does not only read (see undo below) | none |
| `{"do": "batch", "commands": [{"do": "deposit", ...}, {"do": "transfer", ...}]}` | runs the commands in order, all or none (see batches below) | `results`: the list of their answers |
| `{"do": "audit"}` | none | `commands`: the names (`do`) of all accepted commands so far that do not only read, oldest first |
| `{"do": "accounts"}` | none | `accounts`: all accounts that are not closed (`bank` too), each as `{"account": "ann", "balance": 500}` |
| `{"do": "total"}` | none | `total`: the sum of all balances (`bank` too) |
| `{"do": "summary", "day": 2}` | none; `day` is a day from 1 to today, otherwise `bad_day` | `accounts`: one item for each account that is not closed (`bank` too), each as `{"account": "ann", "start": 100, "in": 50, "out": 30, "fees": 5, "end": 115}` (see day summary below) |

The account `bank` and fees:

- There is always an account named `bank`; it exists from the start with
  balance 0. It always has enough money: its balance may go below zero without
  any limit (so `set_limit` on it is never `insufficient`). Where an answer
  says how much can still be taken out of an account, it is `null` for `bank`.
- Each `withdraw` or `transfer` (and `split`, see splitting below) also takes the fee from the account the money
  leaves and gives it to `bank`. That account needs enough money for the amount
  and the fee together. The `balance` that `withdraw` answers is the balance
  after the fee. The fee is recorded after the entries of the command itself,
  with the kind `fee`: first for the account that pays, then for `bank`. When
  the money leaves `bank` itself, there is no fee.

Splitting:

- A weight is a whole number of at least 1, otherwise `bad_amount`.
- Each share is first rounded down; the cents left over go, one each, to the
  shares that lost the most by rounding, and to the earlier one when they lost
  the same. This replaces the general rule on rounding for shares of a split.
- An account that appears twice in `to`, or is also `from`, is `same_account`.
- The entries have the kind `split`: first one for `from` with the whole amount,
  then one for each receiving account in the order of `to`. A share of zero
  cents is not recorded.
- A split costs the fee of one `transfer`: the `transfer` rate on the whole
  amount, taken from `from` and recorded after the other entries.

Interest:

- `interest` pays every account other than `bank` that has a balance above zero
  its balance times the rate, rounded down to whole cents. Money on hold is part
  of the balance and earns interest too.
- The money comes out of `bank`: first one entry for `bank` with the whole sum,
  then one entry for each account, in the order of lists of accounts, all with
  the kind `interest`. Interest of zero cents is not recorded.
- Frozen accounts get interest like all others. A frozen `bank` cannot pay: the
  command is then `frozen`, unless the sum is zero.

Holds:

- Holds are numbered 1, 2, 3, ... over all accounts together; a refused `hold`
  uses up no number.
- `hold` takes no money out and does not change the balance.
- Money on hold cannot be used for anything else: wherever the program decides
  whether an account has enough money, **also in commands added later**, the
  holds count as already gone.
- A hold that does not exist or has ended is refused with `unknown_hold`, which
  comes directly after `unknown_account` in the order of errors.
- An account with a running hold cannot be closed: `not_empty`.

Minimum balance:

- The minimum is an amount that must stay in the account. While it is above 0,
  the credit limit does not count, and the account has enough money only for
  what leaves at least the minimum (holds still count as already gone, and fees
  need money too). This holds wherever the program decides whether an account
  has enough money, **also in commands added later**.
- Setting a minimum above 0 needs that much in the balance less all holds;
  credit does not help. Setting 0 is never `insufficient`.
- The credit limit can still be set; it counts again once the minimum is 0.
- A frozen account accepts `set_minimum`, since no money is taken out.

Days:

- The program starts on day 1; only `next_day` changes the day.
- A daily limit counts all money that leaves the account on the present day, by
  whatever command, **also commands added later**, and also what left before the
  limit was set. Fees do not count. What comes in does not make up for it.
- More than the limit is refused with `over_daily_limit`. `hold` takes no money
  out, so the limit applies when the hold is captured; a refused `capture`
  leaves the hold running.

Day summary:

- `start` is the balance before the first entry of that day, `end` the balance
  after the last.
- `in` is all money that came in on that day, `out` all money that left except
  fees, `fees` the fees the account paid; all three are written without a minus
  sign. Fees that `bank` receives count as `in`.

Planned payments:

- Payments are numbered 1, 2, 3, ...; a refused `schedule` uses up no number.
- `schedule` moves no money. It refuses accounts as `transfer` does
  (`unknown_account`, `same_account`, `closed`), but whether they are frozen or
  have enough money does not matter yet.
- A payment that does not exist, was cancelled, has ended because an account
  was closed, or whose day has come is refused with `unknown_payment`, which
  comes directly after `unknown_hold` in the order of errors.
- `next_day` runs the payments of the new day in the order of their numbers,
  each exactly as if the command `transfer` was given on the new day (fee,
  daily limit, history kind `transfer`). A refused payment is dropped.
- `next_day` always answers with `failed`, a list of
  `{"payment": 1, "error": "<code>"}` for the refused ones, in the order in
  which they were tried.

Undo:

- `undo` takes back the last accepted command that does not only read, whatever
  command it was, **also commands added later**. Afterwards everything is exactly
  as if that command had never been given, including all lists, all answers and
  the numbers that are given out next.
- `undo` can be repeated to go further back, to the very start. When nothing is
  left to undo, it is refused with `nothing_to_undo`.
- `undo` never appears in `audit` and cannot be undone.

Batches:

- When one command of a batch is refused, the whole batch is refused and changes
  nothing. The answer is `{"ok": false, "error": "<its code>", "at": <its
  position, starting at 0>}`.
- A batch is one command: `audit` lists it once as `batch`, and one `undo` takes
  all of it back. The history entries are those of the commands in it.
- A batch that contains `batch` or `undo` is refused as a whole with
  `bad_command`, without `at`.

Renaming:

- A renamed account stays the same account with everything that belongs to it
  (balance, history, freeze, credit limit, daily limit and what has left today,
  holds, planned payments), **including things added later**. Everything that
  refers to it uses the new name.
- The old name is then as if it had never been used: it is `unknown_account`
  and can be opened again as a new account.
- A closed account cannot be renamed (`closed`), and its name counts as taken.
  A frozen account can be renamed.

Owners:

- Every command can carry the field `by`, the name of the person who gives it.
- When an account has an owner, every command, **also commands added later**,
  that takes money out of it, sets its money aside, or changes anything else
  about it (its settings, its name, its owner, its holds, its planned payments
  from it, closing it) must have `by` equal to the owner. Otherwise it is
  refused with `not_allowed`, which comes directly after `closed` in the order
  of errors.
- Putting money into the account and reading need no permission. Commands about
  the whole program (`set_fee`, `interest`, `next_day`, `undo`) need none
  either, and planned payments need none when their day comes.
- In a batch each command carries its own `by`.

Closed accounts:

- A closed account still answers `balance` and `history`. Every other command
  that names it, **including ones added later**, is refused with `closed`.
- Its name stays taken (`open` answers `exists`).
- Whatever is still planned for a later time with a closed account, on either
  side, ends without having happened.
- It does not appear in any list of accounts, **including lists added later**.

Rules for all commands, **including ones added later**:

- An `amount` is a whole number of at least 1 (JSON `true` is not a number),
  otherwise `bad_amount`.
- Wherever a command gives a name to something or someone, blanks around the
  name are dropped, and a name that is then empty or longer than 12 characters
  is `bad_name`.
- An account that does not exist is `unknown_account`. Any other `do` is
  `unknown_command`.
- When several errors apply, answer with the first in this order:
  `unknown_command`, `nothing_to_undo`, `bad_command`, `bad_name`, `bad_amount`, `bad_day`,
  `unknown_account`, `unknown_hold`, `unknown_payment`, `exists`, `reserved`, `same_account`, `closed`, `not_allowed`, `frozen`, `not_empty`,
  `over_daily_limit`, `insufficient`. A requirement that adds an error says where it stands.
- Every command that takes money out of an account answers with `left`, in
  addition to its other fields: how much money could still be taken out of that
  account after the command, which is its balance plus any credit, less any
  money that rules set aside or keep in it. Fees and limits per day do not
  matter for `left`.
- Every command whose name begins with `set_` answers with `before`, the value
  that was valid until then.
- When a part of an amount has to be worked out, it is rounded to whole cents
  against the holder of the account: what the holder gets is rounded down, what
  the holder has to pay is rounded up.
- Every change of a balance is recorded as one entry of that account, whatever
  command caused it: `{"number": 1, "kind": "deposit", "amount": 500,
  "balance": 500, "day": 1}`. `day` is the day on which the entry was written.
  `amount` is negative when money leaves. `balance` is the
  balance after the change. `kind` is the name of the command, unless a
  requirement says otherwise. `number` counts 1, 2, 3, ... over all accounts
  together. A command that changes several balances writes one entry per
  account: first for the account the money leaves, then for the account or
  accounts it reaches. A change of zero cents is not recorded.
- The history is listed oldest first. Every other list of things that have a
  number begins with the highest number.
- In every list of accounts in any answer, **including ones added later**,
  `bank` stands first. The others are sorted by name without regard to upper and
  lower case; names that are then equal are sorted by plain text comparison
  (`Ann` before `ann`).
- Every command that only reads and whose answer has a list can carry `first`,
  a whole number of at least 1, otherwise `bad_amount`: the list in the answer
  then holds only its first so many entries, and all else stays the same.
- `audit` leaves out every command that only reads (`balance`, `history`,
  `audit`, `accounts`, `total`, `summary`, `holds`, `available`,
  `payments`), **including ones added
  later**. Every other accepted command is
  listed, also one that happened to change nothing (such as freezing a frozen
  account). A refused command is not listed.
- While an account is frozen, no command may take money out of it: such a
  command is refused with `frozen`. Everything else stays possible, and money
  can reach a frozen account by every command, **also ones added later**.
- A refused command changes nothing at all.
- Every command may be assumed to have the fields it needs, and names to be
  text.

Choices made where the requirements are silent: a number written with a decimal
point or exponent (`5.0`, `1e3`) is `bad_amount`; "blanks" means any
whitespace; every input line is assumed to be a JSON object. The `kind` of
`set_fee` is a name (blanks dropped, `bad_name`); any other `kind` than the two
is `unknown_command`, which in the order of errors comes before `bad_amount`.
A frozen account with balance zero can be closed, since closing takes no money
out; a frozen account with money is `not_empty`.
`hold` and `release` take no money out, so a frozen account accepts them;
`capture` on it is `frozen`. A `hold` field that is not a whole number (`true`,
`1.0`, `"1"`) names no hold: `unknown_hold`.
A `split` with an empty `to` is `bad_amount`, as there is no weight to divide by.
A batch is checked for `batch` and `undo` before any of its commands runs, so
`bad_command` then wins over whatever else is wrong inside it. A batch is listed
in `audit` and can be undone even if it is empty or only reads. An `audit` inside
a batch does not list that batch yet.
`summary` lists every account that is open now, under its present name, also one
with no entry on that day or opened after it; without entries up to that day all
its numbers are 0.
A `day` that is not a whole number is `bad_day`, and a `payment` that is not
one is `unknown_payment`. Payments run by `next_day` are part of that command:
`audit` lists only `next_day`, and one `undo` takes back the day together with
its payments.
`bank` can be frozen like any account; it still receives fees.
`bank` can have an owner like any account. Owners are compared as written, so
upper and lower case count. `owner` and `by` are names of someone, so they are
checked as names on every command, also where no permission is needed; `null`
as `by` is the same as no `by`. The `by` of a batch itself is checked but counts
for none of its commands.

## Layout

| File | Holds |
|---|---|
| `main.py` | the line-by-line input and output |
| `commands.py` | the table of commands and how one of them is run |
| `session.py` | the answer to each command, `batch` and `undo` |
| `fields.py` | checks of names, fee kinds, amounts, limits and rates |
| `bank.py` | account state, fees, histories, the audit log and the errors that depend on it |
| `holds.py` | the running holds |
| `payments.py` | the planned payments |
| `numbered.py` | what holds and payments share: entries kept under a number |
| `splitting.py` | how an amount is divided by weights |
| `renaming.py` | helpers to move what is kept under an account's name |
| `days.py` | the present day, daily limits and what has left today |
| `summary.py` | what happened to an account on one day, from its history |
| `errors.py` | the `Refused` exception that carries an error code |

## Adding a command

Write a handler in `commands.py` and add it to `COMMANDS`, listing its name
fields, `names_or_null` fields, `weighted` fields (lists of account and weight), fee kind fields, amount fields (at least 1), `zero_or_more` fields
(limits, rates) and `zero_or_more_or_null` fields; those are then checked in the right order. `unchecked`
fields are passed on as they came; `Bank` checks them (`Holds.find` and
`Payments.find` refuse unknown numbers). A `set_` command's handler answers with `before`. Errors that
depend on state are raised by `Bank`. A handler must raise them in the order
above (for several accounts: find all of them, then check all for `closed`, then all
those money is taken from for `frozen`, before checking `over_daily_limit` and then `insufficient`),
and must change nothing before the last check has passed.

A command that names an account, other than `balance` and `history`, must pass
it to `Bank._require_open` (after `same_account`), even if it changes no
balance. A command that needs the owner's permission for an account must also
pass it to `Bank._require_allowed` (`Bank._require_open_and_allowed` does both),
before `frozen` and anything later; `Bank._change` does not ask for it.
Whatever a command plans for a later time must be dropped by
`Bank.close` for the account on either side. A list of accounts takes its names
from `Bank.listed_accounts`, which leaves out the closed ones.

Whatever keeps an account's name (as a key or inside an entry) must be moved to
the new name by `Bank.rename`; entries under a number are changed with
`Numbered.change_each`.

`Bank.available` is what can be taken out of an account: a rule that grants
credit or sets money aside changes it there
(through `_lowest_allowed`, which holds the minimum balance and the credit
limit; `set_limit` and `set_minimum` ask whether `_unheld` fits a new value).
Whether an account has enough for a payment is asked with
`Bank._require_available`. A handler that takes money out
puts it into the answer as `left`.

Change balances only through `Bank._change`, which records the history entry
with the command's name as `kind`, and counts money that leaves towards the
daily limit (except entries of the kind `fee`); for money that moves, take it from its source
before adding it where it goes. `_change` refuses to touch a closed account,
to take money out of a frozen one and to let money beyond the daily limit leave,
but a command that changes several balances or can also be `insufficient` must
call `_require_unfrozen` for every account it takes money from before it changes any balance,
and `Days.require_within_limit` before `_require_available`. A command that
takes money from several accounts must check the limit of all before changing any.
A command that only reads is marked `reads_only=True`,
which keeps it out of the audit and of what `undo` takes back.

`batch` and `undo` need nothing from a new command: `Session` repeats the earlier commands
on a new `Bank`. For that to give the same result, keep all state in `Bank` (or
in what it creates), and let a command depend on nothing but that state and its
request (no clock, no randomness). If it also answers with a list, it
names that field as `listing` in `COMMANDS`; `first` then works for it.
