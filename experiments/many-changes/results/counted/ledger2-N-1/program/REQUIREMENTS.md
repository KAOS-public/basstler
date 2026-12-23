# Requirements

All of these stay in force unless a later requirement changes them.
Add each new requirement here.

## 1. Accounts

A program that keeps accounts with money. It is started with `python3 main.py`,
reads one JSON object per line from standard input and writes one JSON object
per line to standard output, the answer to that command, before it reads the
next line. It keeps everything in memory and uses only the Python standard
library. All money is in whole cents.

The field `do` names the command. An accepted command answers `{"ok": true}`
plus exactly the fields named here. A refused command answers
`{"ok": false, "error": "<code>"}`.

- `{"do": "open", "account": "ann"}` opens an account with balance 0. A name in
  use is refused with `exists`.
- `{"do": "deposit", "account": "ann", "amount": 500}` adds money and answers
  with `balance`, the new balance.
- `{"do": "withdraw", "account": "ann", "amount": 200}` takes money and answers
  with `balance`. A balance cannot go below zero: `insufficient`.
- `{"do": "balance", "account": "ann"}` answers with `balance`.

An `amount` must be a whole number of at least 1 (JSON `true` is not a number),
otherwise `bad_amount`. An account that does not exist is `unknown_account`.
Any other `do` is `unknown_command`. You may assume that every command has the
fields it needs and that names are text.

### Names (also for commands added later)

Wherever a command gives a name to something or someone, blanks around the name
are dropped, and a name that is then empty or longer than 12 characters is
refused with `bad_name`. A command that only looks up an account gives no name:
an account that does not exist is `unknown_account`, whatever its name looks
like.

### Error order (also for commands added later)

When several errors apply to one command, answer with the one that comes first:

1. `unknown_command`
2. `bad_name`
3. `bad_amount`
4. `unknown_account`
5. `exists`
6. `same_account`
7. `frozen`
8. `insufficient`

Later requirements say where a new error stands in this order.

## 2. Transfers

- `{"do": "transfer", "from": "ann", "to": "bob", "amount": 100}` moves money
  from one account to another.

Moving money to the same account is refused with the new error `same_account`,
which stands directly after `exists` in the error order.

### Money left (also for commands added later)

Every command that takes money out of an account answers with `left`, in
addition to its other fields: how much money could still be taken out of that
account after the command, which is its balance plus any credit, less any money
that rules added later set aside or keep in it. Fees and limits per day do not
matter for this.

So `withdraw` answers with `balance` and `left`, and `transfer` with `left`
(of the `from` account).

### Rounding (also for commands added later)

When the program has to work out a part of an amount, it rounds to whole cents
against the holder of the account: what the holder gets is rounded down, what
the holder has to pay is rounded up.

## 3. History

- `{"do": "history", "account": "ann"}` answers with `entries`, a list of
  `{"number": 1, "kind": "deposit", "amount": 500, "balance": 500}`, oldest
  first.

### Entries (also for commands added later)

Every change of a balance is recorded as one entry of that account, whatever
command caused it. `amount` is negative when money leaves. `balance` is the
balance after the change. `kind` is the name of the command, unless a
requirement says otherwise. `number` counts 1, 2, 3, ... over all accounts
together. A command that changes several balances writes one entry per account:
first for the account the money leaves, then for the account or accounts it
reaches. A change of zero cents is not recorded.

### Lists (also for commands added later)

The history is oldest first. Every other list of things that have a number
begins with the highest number.

Every command that only reads and whose answer has a list can carry `first`, a
whole number of at least 1, otherwise `bad_amount`: the list in the answer then
holds only its first so many entries, and all else stays the same.

### Refusals (also for commands added later)

A refused command changes nothing at all.

## 4. Freezing

- `{"do": "freeze", "account": "ann"}` and
  `{"do": "unfreeze", "account": "ann"}` answer `{"ok": true}`, also when the
  account already is in that state.

While an account is frozen, no command, also none added later, may change its
balance: such a command is refused with the new error `frozen`, which stands
directly before `insufficient` in the error order. Everything else stays
possible.

## 5. Credit limits

- `{"do": "set_limit", "account": "ann", "limit": 300}` lets the balance of that
  account go down to -300 instead of 0. `limit` must be a whole number of at
  least 0, otherwise `bad_amount`.

A limit under which the present balance would already be too low is refused with
`insufficient`.

### Settings (also for commands added later)

Every command whose name begins with `set_` answers with `before`, the value
that was valid until then.

## 6. Audit

- `{"do": "audit"}` answers with `commands`, the list of the names (`do`) of all
  accepted commands so far, oldest first, leaving out those commands that only
  read (`balance`, `history`, `audit`, and all commands added later that only
  read).

## 7. Fees

From now on there is always an account named `bank`; it exists from the start
with balance 0. `bank` always has enough money: its balance may go below zero
without any limit. Where an answer says how much can still be taken out of an
account, it is `null` for `bank`.

- `{"do": "set_fee", "kind": "withdraw", "rate": 50}` sets the fee of a command
  as a part of the amount; `kind` is `withdraw` or `transfer`; `rate` is in
  hundredths of a percent (50 is half a percent) and must be a whole number of
  at least 0, otherwise `bad_amount`. At the start both rates are 0.

Each `withdraw` or `transfer` then also takes the fee from the account the money
leaves and gives it to `bank`. The account needs enough money for the amount and
the fee together. The `balance` that `withdraw` answers is the balance after the
fee. The fee is recorded after the entries of the command itself, with the kind
`fee`: first for the account that pays, then for `bank`. When the money leaves
`bank` itself, there is no fee.

## 8. Lists of accounts

- `{"do": "accounts"}` answers with `accounts`, a list of
  `{"account": "ann", "balance": 500}` for all accounts.
- `{"do": "total"}` answers with `total`, the sum of all balances.

### Order of accounts (also for commands added later)

Every list of accounts in any answer is sorted by name without regard to upper
and lower case; names that are then equal are sorted by plain text comparison
(`Ann` before `ann`).

## 9. Closing accounts

- `{"do": "close", "account": "ann"}` closes an account.

The balance must be zero, otherwise the new error `not_empty`, which stands
directly after `frozen` in the error order. `bank` cannot be closed: new error
`reserved`, directly after `exists`.

A closed account still answers `balance` and `history`. Every other command that
names it, also those added later, is refused with the new error `closed`, which
stands directly after `same_account`. Its name stays taken. Whatever is still
planned for a later time with this account, on either side, ends without having
happened; this will matter for things added later. It no longer appears in any
list of accounts, also not in lists added later.

## 10. Holds

- `{"do": "hold", "account": "ann", "amount": 100}` sets money aside and answers
  with `hold`, the number of this hold: 1, 2, 3, ... over all accounts.
- `{"do": "release", "hold": 1}` ends the hold; the money can be used again.
- `{"do": "capture", "hold": 1}` ends the hold and takes its money out of the
  account. There is no fee.
- `{"do": "holds", "account": "ann"}` answers with `holds`, the list of
  `{"hold": 1, "amount": 100}` that have not ended.
- `{"do": "available", "account": "ann"}` answers with `available`, the amount
  that can still be taken out: the balance plus the credit limit minus all holds.

`hold` takes no money out and does not change the balance. Money on hold cannot
be used for anything else: wherever the program decides whether an account has
enough money, also in commands added later, the holds count as already gone. An
account with a hold cannot be closed: `not_empty`.

A hold that does not exist or has ended is refused with the new error
`unknown_hold`, directly after `unknown_account`.

## 11. Undo

- `{"do": "undo"}` takes back the last accepted command that does not only
  read, whatever command it was, also commands added later. It answers
  `{"ok": true}`.

Afterwards everything is exactly as if that command had never been given,
including all lists, all answers and the numbers that are given out next.
`undo` can be repeated to go further back, to the very start. `undo` itself
never appears in `audit` and cannot be undone. When nothing is left to undo,
the new error is `nothing_to_undo`, directly after `unknown_command`.

## 12. Batches

- `{"do": "batch", "commands": [{"do": "deposit", ...}, {"do": "transfer", ...}]}`
  runs the commands in order and answers with `results`, the list of their
  answers.

When one of them is refused, the whole batch is refused and changes nothing. The
answer is then `{"ok": false, "error": "<its code>", "at": <its position,
starting at 0>}`. A batch is one command: `audit` lists it once as `batch`, and
one `undo` takes all of it back. The history entries are those of the commands
in it.

A batch that contains `batch` or `undo` is refused as a whole with the new error
`bad_command`, without `at`, directly after `nothing_to_undo`.

## 13. Interest

- `{"do": "interest", "rate": 150}` pays interest to every account other than
  `bank` that has a balance above zero. `rate` is in hundredths of a percent
  (150 is 1.5 percent) and must be a whole number of at least 1, otherwise
  `bad_amount`. It answers with `paid`, the sum of all interest.

The interest of an account is its balance times the rate. It is paid out of
`bank`: one entry for `bank` with the whole sum, then one entry for each
account, in the order that lists of accounts have. Frozen accounts are skipped
and do not make the command fail.

## 14. Days

The program now knows days. It starts on day 1.

- `{"do": "next_day"}` goes to the next day and answers with `day`, its number.
- `{"do": "set_daily_limit", "account": "ann", "amount": 1000}` sets how much
  money may leave the account in one day. `amount` must be a whole number of at
  least 0, otherwise `bad_amount`, or `null` for no limit, as at the start. For
  `bank` it is refused with `reserved`.

The limit counts all money that leaves the account on that day by whatever
command, also by commands added later and also before the limit was set, but not
fees. More than that is refused with the new error `over_daily_limit`, directly
before `insufficient`.

Each entry in `history` now also has the field `day`, the day on which it was
written.

## 15. Planned payments

- `{"do": "schedule", "from": "ann", "to": "bob", "amount": 100, "day": 3}`
  plans a transfer and answers with `payment`, its number: 1, 2, 3, ... `day`
  must be later than today, otherwise the new error `bad_day`, directly after
  `bad_amount`. Whether the accounts are frozen or have enough money does not
  matter yet.
- `{"do": "cancel_payment", "payment": 1}` cancels it. A payment that does not
  exist, was cancelled or whose day has come is refused with the new error
  `unknown_payment`, directly after `unknown_hold`.
- `{"do": "payments"}` answers with `payments`, the list of
  `{"payment": 1, "from": "ann", "to": "bob", "amount": 100, "day": 3}` still to
  come.

`next_day` runs the payments of the new day in the order of their numbers, each
exactly as if the command `transfer` was given on the new day. A payment that is
refused is dropped. The answer of `next_day` now always has the field `failed`,
a list of `{"payment": 1, "error": "<code>"}` for those, in the order in which
they were tried.

## 16. Frozen accounts and the bank

Two rules change:

- Money can now reach a frozen account, by every command; only a command that
  takes money out of a frozen account is still refused with `frozen`. Frozen
  accounts now get interest, too.
- In every list of accounts `bank` now stands first; the others follow in the
  same order as before.

## 17. Renaming

- `{"do": "rename", "account": "ann", "name": "anna"}` gives an account a new
  name. A name that is taken, also the account's own, is refused with `exists`.
  `bank` cannot be renamed: `reserved`.

It stays the same account with everything that belongs to it, and everything
that refers to it uses the new name. The old name is then as if it had never
been used and can be opened again as a new account.

## 18. Owners

- `{"do": "set_owner", "account": "ann", "owner": "Ann Lee"}` gives an account
  an owner; `null` removes the owner.

Every command can now carry the field `by`, the name of the person who gives it.
When an account has an owner, every command, also those added later, that takes
money out of it, sets its money aside, or changes anything else about it (its
settings, its name, its owner, its holds, its planned payments from it, closing
it) must have `by` equal to the owner. Otherwise it is refused with the new
error `not_allowed`, directly after `closed`.

Putting money into the account and reading need no permission. Commands about
the whole program (`set_fee`, `interest`, `next_day`, `undo`) need none either,
and planned payments need none when their day comes. In a batch each command
carries its own `by`.

## 19. Minimum balance

- `{"do": "set_minimum", "account": "ann", "amount": 200}` sets an amount that
  must stay in the account; a whole number of at least 0, otherwise
  `bad_amount`. At the start it is 0. For `bank` it is refused with `reserved`.

While the minimum is above 0, the credit limit of the account does not count,
and the account has enough money only for what leaves at least the minimum. A
minimum that the account does not have now is refused with `insufficient`. An
account with a minimum above 0 cannot be closed: `not_empty`.

## 20. Splitting

- `{"do": "split", "from": "ann", "to": [{"account": "bob", "weight": 2}, {"account": "cid", "weight": 1}], "amount": 100}`
  divides an amount over one or more accounts by weight and answers with
  `shares`, the list of amounts in the order of `to`.

A weight must be a whole number of at least 1, otherwise `bad_amount`. Each
share is first rounded down; the cents left over go, one each, to the shares
that lost the most by rounding, and to the earlier one when they lost the same.
An account that appears twice in `to`, or is also `from`, is refused with
`same_account`. The entries for the receiving accounts come in the order of
`to`. A split costs the fee of one `transfer`.

## 21. Day summary

- `{"do": "summary", "day": 2}` answers with `accounts`, a list with one item for
  each account:
  `{"account": "ann", "start": 100, "in": 50, "out": 30, "fees": 5, "end": 115}`.

`start` is the balance before the first entry of that day, `end` the balance
after the last. `in` is all money that came in on that day, `out` all money that
left except fees, `fees` the fees the account paid; all three are written without
a minus sign. Fees that `bank` receives count as `in`. A day before day 1 or
after today is refused with `bad_day`.

## Choices made where the requirements are silent

- Lookups compare the name exactly as sent: after opening `" ann "` (stored as
  `ann`), looking up `" ann "` is `unknown_account`.
- An `amount` written with a decimal point or exponent (`5.0`, `1e3`) is
  `bad_amount`.
- A command without a list in its answer, or one that changes something,
  ignores `first`. `"first": null` is `bad_amount`.
- A change of zero cents takes no money out, so it is no reason for `frozen`.
- The limit of a new account is 0, so the first `set_limit` answers
  `"before": 0`.
- `set_limit` does not change a balance, so it is accepted on a frozen account
  and writes no history entry.
- An accepted command that does not only read is listed by `audit` even when it
  changed nothing, such as freezing a frozen account.
- `audit` only reads and answers a list, so it can carry `first`. Its names have
  no number, and the list is oldest first as required.
- Input is assumed to be one valid JSON object on every line.
- A `set_fee` with any other `kind` is `unknown_command`, so it wins over a bad
  `rate`. A `rate` above 10000 (more than the whole amount) is accepted.
- `bank` can be frozen like any account. While it is, it still gets fees and
  other money; only what takes money out of it is `frozen`.
- `set_limit` on `bank` is accepted and answers `before`, also when its balance
  is below the new limit; the limit has no effect.
- `open` of `bank` is `exists`; `audit` lists nothing for its being there from
  the start.
- `bank` is an account, so `accounts` lists it and `total` counts its balance,
  which may be below zero.
- `accounts` and `total` only read, so `audit` leaves them out. `accounts`
  answers a list, so it can carry `first`, applied after sorting; `total`
  ignores it.
- "Without regard to upper and lower case" compares names case-folded
  (`str.casefold`), so `ß` and `ss` count as equal too.
- Only the account named exactly `bank` stands first; one opened as `Bank` is
  sorted by name like any other.
- Closing does not change a balance, so a frozen account with balance 0 can be
  closed, and a frozen one with another balance is `not_empty`.
- Any balance other than zero, also one below zero, is `not_empty`.
- Closing a closed account is `closed`. `open` of its name is `exists`.
- `capture` takes money out, so it answers `left`; its history entry has the
  kind `capture`. `hold` and `release` answer no `left`.
- `hold` and `release` change no balance, so they are accepted on a frozen
  account; `capture` of its hold is `frozen`, and the hold stays.
- A `hold` field that is not the whole number of a hold that has not ended, such
  as `true`, `1.0` or `"1"`, is `unknown_hold`.
- A refused `hold` uses up no number.
- `set_limit` decides whether there is enough money, so a limit under which the
  balance minus the holds would be too low is `insufficient`.
- `bank` can have holds of any amount; its `available` is `null`.
- `holds` and `available` on a closed account are `closed`.
- `holds` lists the highest number first and can carry `first`.
- An accepted command that changed nothing, such as freezing a frozen account,
  is still one that `undo` takes back: it leaves `audit`.
- The account `bank` is there from the start and no command opened it, so `undo`
  never removes it.
- `bad_command` is checked before any command of the batch runs, so it wins over
  every refusal of a command in it, `unknown_command` and `nothing_to_undo`
  among them.
- A batch never counts as only reading: `audit` lists it and `undo` takes it
  back also when it is empty or all its commands only read. So it ignores
  `first`; a command in it can carry its own.
- An `audit` in a batch lists the commands accepted before the batch, neither
  the batch nor the commands in it.
- `interest` takes money out of `bank`, so besides `paid` it answers `left`,
  which is `null`, also when `paid` is 0.
- The interest of each account is rounded down on its own, and `paid` is the sum
  of the rounded amounts. Money on hold is part of the balance and earns
  interest; the credit limit does not count.
- Interest takes money out of `bank`, so a frozen `bank` cannot pay it: when
  `paid` is above 0 the command is `frozen`.
- Money that comes in on a day does not make room under the daily limit again.
- Only money that leaves counts, so `hold` is not refused by the daily limit; a
  `capture` counts on the day it is made and can be refused with
  `over_daily_limit`, and the hold then stays.
- The daily limit does not change `available`, just as it does not change `left`.
- A limit below what has already left today is accepted.
- `set_daily_limit` changes no balance, so it is accepted on a frozen account.
  On a closed account it is `closed`.
- `next_day` and `set_daily_limit` do not only read, so `audit` lists them and
  `undo` takes them back.
- `schedule` names two accounts like `transfer`, so it is refused with
  `unknown_account`, `same_account` or `closed` in the same way. The daily limit
  does not matter yet either.
- A `day` that is not a whole number, such as `true` or `3.0`, is `bad_day`.
- A `payment` field that is not the whole number of a payment still to come,
  such as `true`, `1.0` or `"1"`, is `unknown_payment`.
- A refused `schedule` uses up no number.
- `payments` lists the highest number first and can carry `first`. It only
  reads.
- Closing an account drops the payments from or to it; they are not in `failed`,
  and cancelling one is `unknown_payment`.
- The transfers that `next_day` makes are part of it: `audit` lists only
  `next_day`, and one `undo` takes back the day and its payments.
- A refused payment does not refuse `next_day`, nor a batch that holds it.
- The errors of `rename` come in the usual order: `exists` wins over `reserved`
  and `closed`, so renaming `bank` to `bank` or to another taken name is
  `exists`.
- A closed account cannot be renamed (`closed`); its name stays taken.
- `rename` changes no balance, so it is accepted on a frozen account, which
  stays frozen. It writes no history entry.
- `set_owner` begins with `set_`, so it answers `before`, the former owner or
  `null`.
- `owner` gives a name to someone, so the rules for names hold for it
  (`bad_name`). `by` gives none: like a lookup it is compared exactly as sent,
  so `" Ann Lee "`, another case or an overlong `by` is just `not_allowed`.
- A `by` on an account without an owner, or on a command that needs no
  permission, is ignored; so is the `by` of a batch for the commands in it.
- `bank` can have an owner like any account. The fees it gets and the interest
  it pays need no permission.
- `set_owner` changes no balance, so it is accepted on a frozen account.
- `release`, `capture` and `cancel_payment` need the owner the account has now,
  also for holds and payments made before it had that owner.
- A transfer into an owned account needs no permission from its owner, only
  from the owner of the account the money leaves. The same holds for `schedule`
  and `cancel_payment`.
- Money on hold does not count toward a minimum: the account has a minimum only
  if its balance minus the holds reaches it. The credit limit does not count
  either.
- A minimum of 0 is always enough, also on a balance below zero; the credit
  limit then counts again.
- While the minimum is above 0, `set_limit` is accepted with any valid limit and
  answers `before`; that limit counts once the minimum is 0 again.
- `set_minimum` changes no balance, so it is accepted on a frozen account. It
  changes a setting, so on an owned account it needs the owner.
- `capture` of a hold made before the minimum was set is not stopped by it: the
  balance minus the holds stays as it was.
- `split` takes money out, so besides `shares` it answers `left` (of `from`).
- An empty `to` is `bad_amount`: there is no weight to divide by.
- The fee of a `split` is the `transfer` rate on the whole amount, rounded up
  once, not on each share. From `bank` there is none.
- A share can be 0; it is listed in `shares` and writes no entry.
- The whole amount of a `split` counts toward the daily limit of `from`.
- `shares` is in the order of `to` and `split` changes something, so it ignores
  `first`.
- `summary` only reads, so `audit` leaves it out and it needs no `by`. It answers
  a list of accounts: `bank` first, closed accounts left out (also for days
  before they were closed), and it can carry `first`.
- On a day without entries of an account, `start` and `end` are both the balance
  it had then, and `in`, `out` and `fees` are 0.
- `summary` lists every account that is open now, also one opened after the day
  asked for, with 0 everywhere.
- A renamed account is listed under its present name, also for earlier days.
- A `day` of `summary` that is not a whole number, such as `true` or `1.0`, is
  `bad_day`. A bad `first` is `bad_amount`, which wins over `bad_day`.
