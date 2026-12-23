# Accounts

A program that keeps accounts with money, in memory. Start it with
`python3 main.py`; test it with `python3 -m pytest`.

## Code

- `main.py` — reads and writes the JSON lines
- `commands.py` — table of commands and the fields each takes
- `fields.py` — checks of names, amounts and limits
- `bank.py` — accounts and money
- `fees.py` — fee rates, and the fee or interest for an amount
- `shares.py` — divides an amount by weights
- `journal.py` — the history entries, their numbering and the sums of a day
- `holds.py` — the holds that have not ended and their numbering
- `days.py` — the current day, the daily limits and what has left today
- `payments.py` — the planned payments still to come
- `numbered.py` — numbering of what is pending (holds and payments)
- `renaming.py` — moves what is kept under a name to another name
- `errors.py` — the refusal raised with an error code

A refused `batch` puts `Bank` back to a copy taken before it, and `undo` resets
the bank and replays the accepted requests but the last one. So
everything a command changes must be kept in `Bank`, and must follow from the
requests alone (no clock, no chance, nothing kept elsewhere). A new command then
needs nothing of its own to be undone; one that only reads must be marked
`reads_only`, or `undo` would count it.

A command that takes money out of an account, sets its money aside or changes
anything else about it must call `Bank._check_allowed` (or
`Bank._check_may_change`, which also refuses a closed account) after the check
for `closed` and before all later errors and any change (see "Owners"). The
name in `by` reaches the bank through `Bank.start_command`.

`Bank._unheld` does not see the minimum balance (see "Minimum balance"), so to
decide whether money can be used take `Bank.left` or `Bank._check_covered`.

`Bank._change` refuses to take money out of a frozen account. A command that
changes several balances, or can also be `insufficient`, must check for `frozen`
before its first change and before that error, as `transfer` and `withdraw` do
with `Bank._check_payment`.

`Bank._change` also counts and checks the daily limit for all money leaving,
except in entries of the kind `fee`. A command that changes several balances
must call `Days.check` before its first change too, after `frozen` and before
`insufficient`, as `_check_payment` does.

Whether an account has enough money is decided with `Bank.left`,
`Bank._check_covered` or `Bank._unheld`, which all count holds as already gone;
never with the balance alone.

`Bank.rename` moves everything kept under the name of an account to its new
name. Whatever else gets kept by account name must be moved there too (see
"Renaming"), or it would be lost and left for a new account with the old name.
The requests kept for `undo` keep the old name, as they are replayed in order.

A command that names an account, other than `balance` and `history`, must refuse
a closed one with `Bank._check_open`. `Bank.balance` only refuses an unknown
account. A command with two accounts checks that both are known and differ before
it refuses a closed one, as `transfer` does.

A list of accounts is made from `Bank._listed_names`, which leaves out closed
accounts and sorts with `bank.name_order`.

Planned payments are all that waits for a later time; `Bank.close` ends them.
Whatever else gets planned must be ended there too (see "Closing accounts").

`Bank.next_day` runs the due payments through `Bank._move`, which is
`Bank.transfer` after its checks of the parties and of the permission. A change
to `_move` applies to both, and one to `Bank._pay_out` to `split` as well. `next_day` relies on a refused `_move` changing
nothing.

## Requirements in force

Keep this section up to date: it is the only record of what was required.

### Protocol

One JSON object per line on standard input, and for each one JSON object per
line on standard output, written before the next line is read. Only the Python
standard library. All money is in whole cents.

The field `do` names the command. An accepted command answers `{"ok": true}`
plus exactly the fields named below. A refused command answers
`{"ok": false, "error": "<code>"}`.

It may be assumed that every command has the fields it needs and that names are
text. Every command can carry `by`, the name of the person who gives it (see
"Owners").

### Commands

- `{"do": "open", "account": "ann"}` opens an account with balance 0. A name in
  use is refused with `exists`.
- `{"do": "rename", "account": "ann", "name": "anna"}` gives an account a new
  name (see "Renaming").
- `{"do": "deposit", "account": "ann", "amount": 500}` adds money and answers
  with `balance`, the new balance.
- `{"do": "withdraw", "account": "ann", "amount": 200}` takes money and answers
  with `balance` and `left`. A balance cannot go below zero, or below minus the
  account's credit limit: `insufficient`. The account `bank` is the exception
  (see "The account `bank`"). The answered `balance` is the one after the fee.
- `{"do": "transfer", "from": "ann", "to": "bob", "amount": 100}` moves money
  from one account to another and answers with `left` (of the `from` account).
  Both accounts must exist. Moving money to the same account is refused with
  `same_account`. Like a withdrawal, it can be refused with `insufficient`.
- `{"do": "split", "from": "ann", "to": [{"account": "bob", "weight": 2},
  {"account": "cid", "weight": 1}], "amount": 100}` divides an amount over one
  or more accounts (see "Splitting") and answers with `shares` and `left` (of
  the `from` account).
- `{"do": "set_owner", "account": "ann", "owner": "Ann Lee"}` gives an account
  an owner, `null` removes the owner (see "Owners"). It answers with `before`.
- `{"do": "set_limit", "account": "ann", "limit": 300}` sets the credit limit:
  the balance of that account may go down to -300 instead of 0. It answers with
  `before`. A new account has the limit 0. `limit` must be a whole number of at
  least 0, otherwise `bad_amount`. A limit under which the present balance would
  already be too low is refused with `insufficient`.
- `{"do": "set_minimum", "account": "ann", "amount": 200}` sets the minimum
  balance (see "Minimum balance") and answers with `before`.
- `{"do": "set_fee", "kind": "withdraw", "rate": 50}` sets the fee of a command
  (see "Fees") and answers with `before`. `kind` is `withdraw` or `transfer`.
  `rate` must be a whole number of at least 0, otherwise `bad_amount`.
- `{"do": "interest", "rate": 150}` pays interest (see "Interest") and answers
  with `paid`, the sum of all interest, and `left` (of `bank`, so `null`).
- `{"do": "next_day"}` goes to the next day, runs its planned payments and
  answers with `day`, its number, and `failed` (see "Days" and "Planned
  payments").
- `{"do": "schedule", "from": "ann", "to": "bob", "amount": 100, "day": 3}`
  plans a transfer and answers with `payment`, its number.
- `{"do": "cancel_payment", "payment": 1}` cancels a planned payment.
- `{"do": "payments"}` answers with `payments`, the list of
  `{"payment": 1, "from": "ann", "to": "bob", "amount": 100, "day": 3}` still to
  come.
- `{"do": "set_daily_limit", "account": "ann", "amount": 1000}` sets the daily
  limit (see "Days") and answers with `before`.
- `{"do": "balance", "account": "ann"}` answers with `balance`.
- `{"do": "history", "account": "ann"}` answers with `entries`, a list of
  `{"number": 1, "kind": "deposit", "amount": 500, "balance": 500, "day": 1}`,
  oldest first.
- `{"do": "accounts"}` answers with `accounts`, a list of
  `{"account": "ann", "balance": 500}` for all accounts that are not closed.
- `{"do": "total"}` answers with `total`, the sum of all balances.
- `{"do": "summary", "day": 2}` answers with `accounts`, what happened on that
  day to each account (see "Day summary").
- `{"do": "freeze", "account": "ann"}` and
  `{"do": "unfreeze", "account": "ann"}` freeze an account or end that. Both
  answer `{"ok": true}`, also when the account already is in that state.
- `{"do": "close", "account": "ann"}` closes an account (see "Closing
  accounts").
- `{"do": "hold", "account": "ann", "amount": 100}` sets money aside (see
  "Holds") and answers with `hold`, the number of this hold.
- `{"do": "release", "hold": 1}` ends the hold; the money can be used again.
- `{"do": "capture", "hold": 1}` ends the hold and takes its money out of the
  account. There is no fee. It answers with `left`.
- `{"do": "holds", "account": "ann"}` answers with `holds`, the list of
  `{"hold": 1, "amount": 100}` that have not ended.
- `{"do": "available", "account": "ann"}` answers with `available`, the amount
  that can still be taken out: the balance plus the credit limit minus all
  holds, or with a minimum balance, the balance minus the minimum and all holds
  (`null` for `bank`).
- `{"do": "audit"}` answers with `commands`, the list of the names (`do`) of all
  accepted commands so far, oldest first, leaving out those commands that only
  read (`balance`, `history`, `accounts`, `total`, `holds`, `available`,
  `payments`, `summary`, `audit`, and all commands added later that only read). `undo` is left out
  too.
- `{"do": "undo"}` takes back the last accepted command that does not only read
  (see "Undo").
- `{"do": "batch", "commands": [...]}` runs the commands in order and answers
  with `results`, the list of their answers (see "Batches").

An `amount` must be a whole number of at least 1 (JSON `true` is not a number),
otherwise `bad_amount`. An account that does not exist is `unknown_account`.
Any other `do` is `unknown_command`.

### The account `bank`

There is always an account named `bank`; it exists from the start with balance
0. `bank` always has enough money: its balance may go below zero without any
limit. Where an answer says how much can still be taken out of an account (such
as `left`), it is `null` for `bank`.

### Owners

An account has no owner until `set_owner` gives it one. When it has one, every
command, also those added later, that takes money out of it, sets its money
aside, or changes anything else about it (its settings, its name, its owner, its
holds, its planned payments from it, closing it) must have `by` equal to the
owner. Otherwise it is refused with `not_allowed`.

Putting money into the account and reading need no permission. Commands about
the whole program (`set_fee`, `interest`, `next_day`, `undo`) need none either,
and planned payments need none when their day comes. In a batch each command
carries its own `by`.

### Fees

`rate` is the fee as a part of the amount, in hundredths of a percent (50 is
half a percent). At the start both rates are 0. Each `withdraw` or `transfer`
also takes the fee from the account the money leaves and gives it to `bank`.
The account needs enough money for the amount and the fee together, otherwise
`insufficient`. When the money leaves `bank` itself, there is no fee. The fee is
recorded after the entries of the command itself, with the kind `fee`: first for
the account that pays, then for `bank`.

### Splitting

`split` divides `amount` over the accounts in `to` by their weights. `shares` is
the list of amounts in the order of `to`. A weight must be a whole number of at
least 1, otherwise `bad_amount`. Each share is first rounded down; the cents
left over go, one each, to the shares that lost the most by rounding, and to the
earlier one when they lost the same. An account that appears twice in `to`, or
is also `from`, is refused with `same_account`. The entries for the receiving
accounts come in the order of `to`. A split costs the fee of one `transfer`.

### Interest

`interest` pays interest to every account other than `bank` that has a balance
above zero, frozen ones too. `rate` is in hundredths of a percent (150 is 1.5
percent) and must be a whole number of at least 1, otherwise `bad_amount`. The
interest of an account is its balance times the rate. It is paid out of `bank`:
one entry for `bank` with the whole sum, then one entry for each account, in
the order that lists of accounts have.

### Holds

`hold` takes no money out and does not change the balance. Money on hold cannot
be used for anything else: wherever the program decides whether an account has
enough money, also in commands added later, the holds count as already gone.
`hold` is refused with `insufficient` when less than its amount is left. Holds
are numbered 1, 2, 3, ... over all accounts. An account with a hold cannot be
closed: `not_empty`. A hold that does not exist or has ended is refused with
`unknown_hold`.

### Minimum balance

`set_minimum` sets an amount that must stay in the account. `amount` must be a
whole number of at least 0, otherwise `bad_amount`. At the start it is 0. For
`bank` it is refused with `reserved`.

While the minimum is above 0, the credit limit of the account does not count,
and the account has enough money only for what leaves at least the minimum (and
the holds). This applies wherever the program decides whether an account has
enough money, also in commands added later. A minimum that the account does not
have now is refused with `insufficient`. An account with a minimum above 0
cannot be closed: `not_empty`.

### Days

The program starts on day 1; only `next_day` changes the day.

`set_daily_limit` sets how much money may leave the account in one day.
`amount` must be a whole number of at least 0, otherwise `bad_amount`, or
`null` for no limit, as at the start. For `bank` it is refused with `reserved`.
The limit counts all money that leaves the account on that day by whatever
command, also by commands added later and also before the limit was set, but not
fees. More than that is refused with `over_daily_limit`.

### Day summary

`summary` answers with `accounts`, a list with one item for each account:
`{"account": "ann", "start": 100, "in": 50, "out": 30, "fees": 5, "end": 115}`.
`start` is the balance before the first entry of that day, `end` the balance
after the last. `in` is all money that came in on that day, `out` all money that
left except fees, `fees` the fees the account paid; all three are written without
a minus sign. Fees that `bank` receives count as `in`. A day before day 1 or
after today is refused with `bad_day`.

### Planned payments

Payments are numbered 1, 2, 3, ... `day` must be later than today, otherwise
`bad_day`. Whether the accounts are frozen or have enough money does not matter
when planning. A payment that does not exist, was cancelled or whose day has
come is refused by `cancel_payment` with `unknown_payment`.

`next_day` runs the payments of the new day in the order of their numbers, each
exactly as if the command `transfer` was given on the new day. A payment that is
refused is dropped. `next_day` always answers `failed`, a list of
`{"payment": 1, "error": "<code>"}` for those, in the order in which they were
tried (empty if there are none).

### Undo

`undo` takes back the last accepted command that does not only read, whatever
command it was, also commands added later. It answers `{"ok": true}`.
Afterwards everything is exactly as if that command had never been given,
including all lists, all answers and the numbers that are given out next.
`undo` can be repeated to go further back, to the very start. `undo` itself
never appears in `audit` and cannot be undone. When nothing is left to undo, it
is refused with `nothing_to_undo`.

### Batches

`commands` is a list of commands, such as `{"do": "deposit", ...}`. When one of
them is refused, the whole batch is refused and changes nothing. The answer is
then `{"ok": false, "error": "<its code>", "at": <its position, starting at
0>}`. A batch is one command: `audit` lists it once as `batch`, and one `undo`
takes all of it back. The history entries are those of the commands in it (with
their names as `kind`). A batch that contains `batch` or `undo` is refused as a
whole with `bad_command`, without `at`.

### Setting values

Every command whose name begins with `set_`, also those added later, answers
with `before`, the value that was valid until then.

### Freezing

While an account is frozen, no command, also none added later, may take money
out of it: such a command is refused with `frozen`. Money can reach a frozen
account by every command, also by commands added later. Everything else stays
possible.

### Closing accounts

The balance of an account to be closed must be zero, otherwise `not_empty`.
`bank` cannot be closed: `reserved`.

A closed account still answers `balance` and `history`. Every other command that
names it, also those added later, is refused with `closed`. Its name stays
taken. Whatever is still planned for a later time with this account, on either
side (as payer or as receiver), ends without having happened. It no longer
appears in any list of accounts, also not in lists added later.

### Renaming

`rename` gives the account `account` the name `name`. A name that is taken, also
the account's own, is refused with `exists`. `bank` cannot be renamed:
`reserved`. It stays the same account with everything that belongs to it, and
everything that refers to it, also what is added later, uses the new name. The
old name is then as if it had never been used and can be opened again as a new
account.

### History

Every change of a balance is recorded as one entry of that account, whatever
command caused it, also commands added later. `amount` is negative when money
leaves. `balance` is the balance after the change. `day` is the day on which the
entry was written. `kind` is the name of the
command, unless a requirement says otherwise. `number` counts 1, 2, 3, ... over
all accounts together. A command that changes several balances writes one entry
per account: first for the account the money leaves, then for the account or
accounts it reaches. A change of zero cents is not recorded.

### Lists

The history and the `commands` of `audit` are oldest first. Every other list of things that have a number, also
those added later, begins with the highest number.

Every list of accounts in any answer, also in those added later, begins with
`bank`; the other accounts follow, sorted by
name without regard to upper and lower case; names that are then equal are
sorted by plain text comparison (`Ann` before `ann`).

Every command that only reads and whose answer has a list, also those added
later, can carry `first`, a whole number of at least 1, otherwise `bad_amount`:
the list in the answer then holds only its first so many entries, and all else
stays the same.

### Refusals

A refused command changes nothing at all.

### Money left

Every command that takes money out of an account, also those added later,
answers with `left`, in addition to its other fields: how much money could still
be taken out of that account after the command, which is its balance plus any
credit, less any money that rules added later set aside or keep in it. Fees and
limits per day do not matter for this.

### Rounding

When the program has to work out a part of an amount, now or later, it rounds to
whole cents against the holder of the account: what the holder gets is rounded
down, what the holder has to pay is rounded up.

### Names

Wherever a command gives a name to something or someone, also in commands added
later, blanks around the name are dropped, and a name that is then empty or
longer than 12 characters is refused with `bad_name`. A command that only looks
up an account gives no name: an account that does not exist is
`unknown_account`, whatever its name looks like.

### Order of errors

When several errors apply to one command, the answer is the one that comes first
in this order, for every command, also those added later:

`unknown_command`, `nothing_to_undo`, `bad_command`, `bad_name`, `bad_amount`, `bad_day`,
`unknown_account`, `unknown_hold`, `unknown_payment`, `exists`, `reserved`, `same_account`, `closed`, `not_allowed`, `frozen`, `not_empty`, `over_daily_limit`, `insufficient`

Later requirements say where a new error stands in the order.

### Choices made where the requirements are silent

- Opening the name of a closed account is `exists`, which comes before `closed`.
- Closing changes no balance, so a frozen account with balance 0 can be closed,
  and one with another balance is `not_empty`, not `frozen`.
- An account with a balance below zero is `not_empty` too.
- Closing a closed account is `closed`.
- "All accounts" includes `bank`, both in `accounts` and in `total`.
- "Without regard to upper and lower case" means Unicode case folding
  (`str.casefold`), so `ß` sorts like `ss`.
- A lookup takes the name exactly as sent, so `" ann "` does not find `ann`.
- An amount written with a decimal point or exponent (`2.0`, `1e3`) is
  `bad_amount`.
- A command whose answer has no list ignores `first`.
- An empty `to` is `bad_command`.
- The fee of a split is worked out once, on the whole `amount`, at the rate of
  `transfer`; none when `from` is `bank`. It is recorded with the kind `fee`,
  the other entries with the kind `split`.
- A share of zero cents writes no entry, but its account is checked like the
  others (`unknown_account`, `closed`).
- A split refuses like a `transfer` of the whole `amount`: the owner of `from`
  only, `frozen`, the daily limit and `insufficient`.
- A change of zero cents takes no money out, so freezing does not refuse it.
- A `set_fee` with any other `kind` is `unknown_command`.
- A frozen `bank` still receives fees. A frozen account that pays is refused
  with `frozen`, so it pays neither the amount nor a fee.
- `set_limit` on `bank` is accepted and answers `before` like any other, but
  the limit does not bound `bank` and is never refused with `insufficient`.
- `set_limit` changes no balance, so it works on a frozen account. It writes no
  history entry.
- A refused `hold` uses no number.
- `hold`, `release`, `holds` and `available` change no balance, so they work on
  a frozen account. `capture` of a hold on a frozen account is `frozen`, and the
  hold stays.
- `set_limit` is refused with `insufficient` if the balance less the holds would
  be below minus the new limit.
- `bank` can have holds of any amount.
- A `hold` value that is not the whole number of a running hold (such as `"1"`,
  `1.0` or `true`) is `unknown_hold`.
- `bad_command` is found before any command of the batch is run, so it is the
  answer even if an earlier one would have been refused.
- A batch does not only read, even if it is empty or all its commands do: once
  accepted, it is in `audit` and counts for `undo`.
- A command in a batch answers as it would on its own, including `left` and
  the effect of its `first`. An `audit` in a batch does not list that batch or
  the commands in it. The batch itself has no `left` and ignores `first`.
- A refused command does not count for `undo`; an accepted one does, also if it
  changed nothing (such as freezing a frozen account).
- `undo` only answers `{"ok": true}`, also when it takes money out of an account
  (no `left`). It writes no history entry, as the entries of the command taken
  back are gone with it. It takes a command back also when that lowers the
  balance of an account that is frozen, such as a deposit made after freezing.
- Interest is rounded down for each account on its own, and `paid` is the sum
  of the rounded amounts. Interest of zero cents writes no entry.
- Interest is worked out on the whole balance, including money on hold; the
  credit limit plays no part.
- While `bank` is
  frozen, an `interest` that would pay more than zero is refused with `frozen`.
- `interest` with nothing to pay is accepted with `paid` 0, so it is in `audit`
  and counts for `undo`.
- `interest` takes money out of `bank`, so it always answers `left`, which is
  `null`, also when `paid` is 0.
- Money coming into an account does not give back any of its daily limit.
- A daily limit below what has already left today is accepted; nothing more can
  then leave until the next day.
- `hold` takes no money out, so the daily limit does not count or refuse it.
  `capture` counts on the day of the capture; if it is refused with
  `over_daily_limit`, the hold stays.
- `available`, like `left`, does not take the daily limit into account.
- `set_daily_limit` changes no balance, so it works on a frozen account. It
  writes no history entry.
- `schedule` refuses accounts like `transfer` does: `unknown_account`,
  `same_account` and `closed`.
- A `day` that is not a whole number (such as `"3"`, `3.0` or `true`) is
  `bad_day`.
- A `payment` value that is not the whole number of a payment still to come is
  `unknown_payment`. A refused `schedule` uses no number.
- Planning a payment takes no money out: no `left`, no hold, and the daily limit
  and the fee are those that apply on the day it runs.
- A payment that runs writes history entries of the kind `transfer` (and `fee`).
  It is not a command of its own: `audit` lists only `next_day`, and one `undo`
  takes back the day with all its payments.
- `next_day` answers no `left`, as its payments may take money from several
  accounts.
- A refused payment does not refuse `next_day`, nor a batch containing it.
- Payments ended by closing an account do not appear in `failed`.
- A `summary` day that is not a whole number is `bad_day`, as for `schedule`.
- `summary` lists the accounts as they are now, under their present names and
  without closed ones, also for an earlier day. An account without entries up to
  that day, such as one opened later, has 0 everywhere; one without entries on
  that day has the same `start` and `end`.
- `rename` refuses a closed account with `closed`, as every command but
  `balance` and `history` does. A taken `name` is `exists` also then, and also
  for `bank`.
- The name of a closed account is taken, so renaming to it is `exists`.
- A new name that differs only in case (`ann` to `Ann`) is another name, so it
  is accepted.
- `rename` changes no balance: it works on a frozen account, which stays frozen,
  and writes no history entry. What has left the account today still counts
  against its daily limit.
- The owner is a name that is given (see "Names"): blanks around it are dropped,
  and it can be `bad_name`. `by` gives no name: it is taken exactly as sent, so
  `" Ann Lee "` or `"ann lee"` is not the owner `Ann Lee`. Where no owner is
  asked for, `by` is ignored, whatever it holds.
- `bank` can have an owner. `interest` and fees need no permission all the same.
- An account without an owner can be given one by anyone. `set_owner` answers
  `before` `null` then. It changes no balance, so it works on a frozen account,
  and writes no history entry.
- Only the account that money leaves asks for permission: `transfer` and
  `schedule` need none from the owner of the `to` account.
- Closing or renaming an account needs only its owner, also when this ends or
  changes payments planned to it from accounts of other owners.
- A planned payment asks for the owner of its `from` account as it is now, also
  when it was planned before there was that owner. `cancel_payment` needs that
  owner; the payment still runs on its day without anyone.
- `by` on the `batch` itself counts for none of its commands.
- "Does not have now" means that the balance less the holds is below the new
  minimum; the credit limit does not help. A minimum of 0 is always accepted,
  also while the balance is below zero.
- `set_minimum` changes no balance, so it works on a frozen account. It writes
  no history entry.
- With a minimum above 0, `set_limit` is accepted and answers `before`; the new
  limit counts once the minimum is 0 again.
- Fees must leave the minimum too. Interest is worked out on the whole balance,
  including the minimum.
