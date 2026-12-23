# Statements

## The program

### protocol (standing)
`python3 main.py` reads one JSON object per line from standard input and writes, for each, one
JSON object as one line to standard output, flushed before the next line is read. The field `do`
names the command. It ends when the input ends.
- open, deposit, withdraw, balance, transfer, history, freeze, unfreeze, set_limit, set_fee: one line in,
  one line out
- unknown command: answered the same way
- audit: one line in, one line out
- accounts, total: one line in, one line out
- close: one line in, one line out
- hold, release, capture, holds, available: one line in, one line out
- undo: one line in, one line out
- batch: one line in, one line out, however many commands it holds
- interest: one line in, one line out
- next_day: one line in, one line out
- set_daily_limit: one line in, one line out
- schedule, cancel_payment, payments: one line in, one line out
- rename: one line in, one line out
- set_owner: one line in, one line out
- set_minimum: one line in, one line out
- split: one line in, one line out
- summary: one line in, one line out

### answers (standing)
An accepted command answers `{"ok": true}` plus exactly the fields its statement names. A refused
command answers `{"ok": false, "error": "<code>"}` and nothing else, except that a `batch`
refused because of one of its commands also answers `at` (added with batches).
- open: no further fields
- deposit, balance: `balance`
- withdraw: `balance` and `left` (see left-after-taking)
- transfer: `left` (see left-after-taking)
- history: `entries`
- unknown command: always refused
- freeze, unfreeze: no further fields
- set_limit: `before` (see set-answers-before)
- audit: `commands`
- set_fee: `before`
- accounts: `accounts`
- total: `total`
- close: no further fields
- hold: `hold`
- release: no further fields
- capture: `left` (see left-after-taking); no `balance`
- holds: `holds`
- available: `available`
- undo: no further fields, also when it takes back money (no `balance`, `left`, `before` or `hold`)
- batch: `results`; when one of its commands is refused, `error` and also `at` (see batch)
- interest: `paid` and `left` (see left-after-taking)
- next_day: `day` and `failed`, also when it is empty (`failed` added with planned payments)
- set_daily_limit: `before` (see set-answers-before)
- schedule: `payment`
- cancel_payment: no further fields
- payments: `payments`
- rename: no further fields
- set_owner: `before` (see set-answers-before)
- set_minimum: `before` (see set-answers-before)
- split: `shares` and `left` (see split, left-after-taking)
- summary: `accounts`

### refusal-changes-nothing (standing)
A refused command changes nothing at all: no account, no balance, no history, and it uses up no
entry number. (Widened from "leaves every account as it was" when history was added.)
- open: an `exists` refusal keeps the balance of the account
- deposit: refused before any money is added
- withdraw: an `insufficient` refusal takes nothing, not even a part
- balance: does not concern it, it only reads
- transfer: any refusal leaves both accounts as they were; no money leaves `from` unless it
  arrives at `to`
- history: does not concern it, it only reads
- freeze, unfreeze: an `unknown_account` or `closed` refusal freezes or unfreezes nothing
- set_limit: any refusal keeps the limit that was valid
- every command: a refusal also leaves every account frozen or not frozen, and its limit, as it was
- audit: does not concern it, it only reads; a refused command of any kind is not listed by it
- set_fee: a `bad_amount` refusal keeps the rate that was valid
- accounts, total: do not concern them, they only read
- close: any refusal closes nothing; a `closed` refusal of any command changes nothing
- hold: any refusal holds nothing and uses up no hold number
- release: an `unknown_hold` refusal ends nothing
- capture: any refusal (`unknown_hold`, `frozen`) keeps the hold, the balance and the history
- holds, available: do not concern them, they only read
- undo: a `nothing_to_undo` refusal changes nothing; a refused command is nothing that undo can take back
- batch: a refusal at any position takes back everything the earlier commands of the batch did, numbers of entries and holds included
- interest: a `bad_amount` or `frozen` refusal pays nothing to anyone
- next_day: is never refused when given alone; a payment it tries and that is refused changes nothing (but is dropped, see next_day-runs-payments); in a refused batch the day and the planned payments stay as they were (and a refused command of any kind uses up nothing of a daily limit)
- set_daily_limit: a `bad_amount`, `unknown_account`, `reserved` or `closed` refusal keeps the daily limit that was valid
- schedule: any refusal plans nothing and uses up no payment number
- cancel_payment: an `unknown_payment` refusal cancels nothing
- payments: does not concern it, it only reads
- rename: any refusal leaves every name, and all that belongs to the accounts, as it was
- set_owner: any refusal keeps the owner; a `not_allowed` refusal of any command changes nothing and uses up no entry, hold or payment number
- set_minimum: a `bad_amount`, `unknown_account`, `reserved`, `closed`, `not_allowed` or `insufficient` refusal keeps the minimum that was valid
- split: any refusal leaves `from` and every account in `to` as they were; no share arrives unless all do
- summary: does not concern it, it only reads

### in-memory
Everything is kept in memory only; each start begins with no account but `bank` (see
bank-account) and with all fee rates 0. (Began with no accounts until `bank` was added.)

### standard-library
Only Python 3 and its standard library are used (pytest for the tests).

### input-assumed
It may be assumed that each line is a JSON object, that every command has the fields it needs,
that names are text (the `owner` of `set_owner` text or `null`), that the `kind` of `set_fee` is
`withdraw` or `transfer`, that `to` of `split` is a list of JSON objects that each have `account`
(text) and `weight`, and that `commands` of `batch` is a list of JSON objects, for each of which
the same is assumed. `first` is optional.
Nothing is defined for other input. `do`,
`amount`, `weight`, `limit`, `rate`, `first`, `hold`, `payment`, `day` (of `schedule` and `summary`) and `by` can be any JSON value.

## Money

### bank-account (standing)
There is always an account named `bank`; it exists from the start with balance 0, without any
entry and not listed by `audit`. It always has enough money: its balance may go below zero
without any limit, so nothing, also no command added later, is refused with `insufficient` on
its account. It cannot be closed (see close; added with closing). In all else it is an account like any other (it can be frozen, for example). Where
an answer says how much can still be taken out of it, that is `null`.
- open: the trimmed name `bank` is in use, so it answers `exists`; `Bank` is another name
- deposit, balance, history, freeze, unfreeze: work on `bank` as on any other account
- withdraw: from `bank` is never `insufficient`, has no fee and answers `left` `null`
- transfer: from `bank` likewise; to `bank` is as to any other account
- set_limit: on `bank` every valid limit is accepted, also one below a negative balance, and
  `before` is answered as usual
- set_fee: does not concern it, it names no account
- audit: does not concern it, it touches no account
- accounts: lists `bank` (which is never closed) first (see account-list-order), also while it has balance 0 and no entry; its
  `balance` can be negative
- total: counts the balance of `bank` like any other, also when it is negative
- close: refused on `bank` with `reserved`, also when its balance is not 0 or it is frozen
- hold: on `bank` is never `insufficient`, however much is held
- release: works on a hold of `bank` as on any other
- capture: of a hold of `bank` is never `insufficient` and answers `left` `null`
- holds: works on `bank` as on any other account
- available: of `bank` is `null`
- undo: never removes `bank`; back at the start it has balance 0, limit 0, no entry, no hold, no owner and is not frozen
- batch: does not concern it itself; its commands treat `bank` as when given alone
- interest: `bank` earns none and pays all of it, is never `insufficient`, and `left` is `null`
- next_day: its payments from or to `bank` are tried like `transfer`: from `bank` never `insufficient`, without fee
- set_daily_limit: refused on `bank` with `reserved`, so `bank` never has a daily limit
- schedule: `from` or `to` can be `bank`
- cancel_payment, payments: treat payments of `bank` like any other
- rename: refused on `bank` with `reserved` (`exists` comes first, see error-order), so `bank` keeps its name; no other account can take the name `bank`, it is in use
- set_owner: works on `bank` as on any other account, so `bank` can have an owner; then taking from it or changing it needs `by` (see owner-permission)
- set_minimum: refused on `bank` with `reserved`, so `bank` never has a minimum
- split: from `bank` is never `insufficient`, has no fee and answers `left` `null`; `bank` can be among `to`
- summary: has an item for `bank`, first, also without any entry; the fees `bank` receives are in its `in`, and its `fees` is 0; `start` and `end` can be negative

### whole-cents (standing)
All money is a whole number of cents.
- open: the balance starts at the integer 0
- deposit, withdraw, transfer: `amount` is an integer (see amount-valid); the fee of `withdraw`
  and `transfer` is rounded to whole cents (see fee)
- balance: answers an integer
- history: `amount` and `balance` of every entry are integers
- freeze, unfreeze: do not concern them, they touch no money
- set_limit: `limit` is an integer (see limit-valid), and so is `before`
- audit: does not concern it, it answers names only, no money
- set_fee: does not concern it, it touches no money; `rate` and `before` are integers
- accounts: every `balance` is an integer
- total: `total` is an integer
- close: does not concern it, it moves no money
- hold: `amount` is an integer (see amount-valid)
- release: does not concern it, it moves no money
- capture: takes the integer amount of the hold; `left` is an integer (or `null`)
- holds: every `amount` is an integer
- available: `available` is an integer (or `null`)
- undo: brings back earlier integers only
- batch: does not concern it itself; its commands keep to this
- interest: the interest of each account is rounded to whole cents (see interest); `paid` is an integer
- next_day: its payments move the planned integer amounts, fees as for `transfer`
- set_daily_limit: `amount` and `before` are integers (or `null`)
- schedule: `amount` is an integer (see amount-valid)
- cancel_payment: does not concern it, it touches no money
- payments: every `amount` is an integer
- rename: does not concern it, it moves no money
- set_owner: does not concern it, it touches no money
- set_minimum: `amount` and `before` are integers
- split: `amount` is an integer and so is every share (see split-shares)
- summary: `start`, `in`, `out`, `fees` and `end` are integers

### amount-valid (standing)
An `amount` is a JSON integer of at least 1, otherwise `bad_amount` (the `amount` of
`set_daily_limit` is a limit, see daily-limit-valid; excepted when days were added; that of
`set_minimum` may be 0, see limit-valid; excepted when minimum balances were added). `true`, `false`, text,
`null` and numbers written with a fraction or exponent (also `5.0`, `1e3`) are refused.
There is no upper limit, neither for amounts nor for balances, however many digits they have.
- deposit, withdraw, transfer: apply it to `amount`
- open, balance, history: do not concern them, they take no amount (for `first` of history see
  first-entries)
- freeze, unfreeze: do not concern them, they take no amount (an `amount` is ignored)
- set_limit: does not concern it, it takes a limit, not an amount (see limit-valid; an `amount`
  is ignored)
- audit: does not concern it, it takes no amount (an `amount` is ignored; for `first` see
  first-entries)
- set_fee: does not concern it, it takes a rate, not an amount (see rate-valid; an `amount` is
  ignored)
- accounts, total: do not concern them, they take no amount (an `amount` is ignored; for
  `first` of accounts see first-entries)
- close: does not concern it, it takes no amount (an `amount` is ignored)
- hold: applies it to `amount`
- release, capture, holds, available: do not concern them, they take no amount (an `amount` is
  ignored, so a hold is always captured whole; for `first` of holds see first-entries)
- undo: does not concern it, it takes no amount (an `amount` is ignored)
- batch: takes no amount itself (an `amount` of the batch is ignored); each of its commands checks its own
- interest: does not concern it, it takes a rate, not an amount (see rate-valid; an `amount` is
  ignored)
- next_day: takes no amount (an `amount` is ignored); the amounts of its payments were checked by `schedule`
- set_daily_limit: its `amount` is a limit and not an amount of this kind: see daily-limit-valid
- schedule: applies it to `amount`
- cancel_payment, payments: do not concern them, they take no amount (an `amount` is ignored; for
  `first` of payments see first-entries)
- rename: does not concern it, it takes no amount (an `amount` is ignored)
- set_owner: does not concern it, it takes no amount (an `amount` is ignored)
- set_minimum: its `amount` may be 0 and is not an amount of this kind: see limit-valid
- split: applies it to `amount` (a `weight` is no amount, but see weight-valid)
- summary: does not concern it, it takes no amount (an `amount` is ignored; for `first` see first-entries)

### never-below-limit (standing)
No balance, less the money on hold on the account (see holds-count-as-gone), goes below minus
the account's credit limit (see credit-limit; the limit is 0 unless set, so then no balance goes
below zero), or, while the account has a minimum above 0, below that minimum (see
minimum-balance; added with minimum balances). `bank` is the exception (see bank-account). The fee counts as taken (see fee). Taking
or holding more than balance plus limit minus holds is refused with `insufficient`. Taking exactly
that much is allowed. With a minimum above 0, read "balance minus minimum minus holds" wherever
this statement says balance plus limit minus holds. (Was never-negative, "no balance goes below zero", until credit limits were
added. `bank` was excepted when it was added with fees, and holds were counted in when they were
added.)
- withdraw: refuses with `insufficient` when amount and fee together are too much
- open: starts at balance 0 and limit 0
- deposit: only adds, so it is accepted also when the balance stays below zero
- balance, history: do not concern them, they only read
- transfer: refuses with `insufficient` when `from` has less than `amount` plus fee with its limit
  and holds counted; `to` only gains
- freeze, unfreeze: do not concern them, they change no balance
- set_limit: refuses with `insufficient` a limit under which the present balance, less the holds,
  is already too low; never for `bank`
- audit: does not concern it, it only reads
- set_fee: does not concern it, it changes no balance
- accounts, total: do not concern them, they only read
- close: does not concern it, it changes no balance
- hold: refuses with `insufficient` more than balance plus limit minus the other holds
- release: does not concern it, it only frees money
- capture: is never `insufficient`, the held money is sure to be there, also if the balance is
  negative (it can be `over_daily_limit`)
- holds, available: do not concern them, they only read
- undo: never refused with `insufficient`, it brings back a state that was valid
- batch: checked for each of its commands at its turn, so a later command of the batch cannot make up for an earlier one that takes too much
- interest: takes only from `bank`, so it is never `insufficient`; the others only gain
- set_daily_limit: does not concern it, it changes no balance
- next_day: checked for each payment at its turn, as for `transfer`; one that takes too much fails with `insufficient`
- schedule: takes nothing, so it is never `insufficient`, however large `amount` is
- cancel_payment, payments: do not concern them, they change no balance
- rename: does not concern it, it changes no balance; limit and holds move with the account
- set_owner: does not concern it, it changes no balance
- set_minimum: refuses with `insufficient` a minimum above 0 that is more than balance minus holds
- split: refuses with `insufficient` when `from` cannot spare `amount` plus fee; the receivers only gain
- summary: does not concern it, it only reads

### rounding-against-holder (standing)
Whenever the program has to work out a part of an amount, it rounds to whole cents against the
holder of the account: what the holder gets is rounded down, what the holder has to pay is
rounded up. A part that is already a whole number of cents stays as it is. The one exception is the shares
of `split`: they are rounded down first, but the cents left over are handed out among them, as
the whole amount must arrive (see split-shares; added with splitting).
- withdraw, transfer: the fee is paid by the holder, so it is rounded up (see fee); `bank` gets
  exactly what was paid
- open, deposit, balance, history, freeze, unfreeze, set_limit: do not concern them, they work
  out no part of an amount
- audit: does not concern it, it works out no part of an amount
- set_fee: does not concern it, it only sets a rate and works out no part
- accounts, total: do not concern them, they work out no part of an amount
- close: does not concern it, it works out no part of an amount
- hold, release, capture, holds, available: do not concern them, they work out no part of an
  amount
- undo: does not concern it, it works out no new part of an amount
- batch: works out no part itself; each fee is rounded on its own, not the sum
- interest: the holder gets it, so the interest of each account is rounded down on its own;
  `bank` pays exactly the sum of the rounded amounts
- set_daily_limit: does not concern it, it works out no part of an amount
- next_day: the fee of each payment is rounded up on its own, as for `transfer`
- schedule, cancel_payment, payments: do not concern them, they work out no part of an amount (no fee is worked out in advance)
- rename: does not concern it, it works out no part of an amount
- set_owner: does not concern it, it works out no part of an amount
- set_minimum: does not concern it, it works out no part of an amount
- split: the fee is rounded up, once on the whole amount; the shares follow split-shares, so a receiver can get its share rounded up (the exception above)
- summary: does not concern it, it works out no part of an amount (it adds up entries)

### left-after-taking (standing)
Every command that takes money out of an account it names (by name or hold, or `bank` for `interest`) answers, in addition to its other fields, with
`left`: how much money could still be taken out of that account after the command. That is its
balance plus any credit, less any money that rules set aside or keep in the account. Fees that
a later taking would cost, and limits per day, do not matter for `left` (a fee already taken is
gone from the balance). The credit is the credit limit (see credit-limit), and
money is set aside by holds (see holds-count-as-gone) and kept in the account by its minimum
(see minimum-balance), so `left` is balance plus limit minus all
holds on the account, and while the minimum is above 0 it is balance minus minimum minus all holds
(added with minimum balances); a further rule that sets money aside or keeps it must change `left` with
it. (`left` equalled the balance until credit limits were added, and balance plus limit until
holds were added.) A frozen
account (see frozen) never has money taken out, so no command so far answers `left` for one,
except `interest` with `paid` 0 while `bank` is frozen, which answers `null` (added with
interest). `next_day` is the exception: it can take from several accounts through its payments, and the requirement of planned payments fixes its answer as `day` and `failed`, so it has no `left` (the words "it names" were added with planned payments). (`available` does answer for a frozen account, without regard to the freezing.) For `bank`,
which never runs short, `left` is `null`, and so is every answer, also of commands added later,
that says how much can still be taken out of an account (added with fees).
- withdraw: `left` of `account`, after the fee; `null` for `bank`
- transfer: `left` of `from`, after the fee; `null` when `from` is `bank`
- open, deposit, balance, history: do not concern them, they take no money out
- freeze, unfreeze: do not concern them, they take no money out
- set_limit: does not concern it, it takes no money out
- audit: does not concern it, it takes no money out
- set_fee: does not concern it, it takes no money out
- accounts, total: do not concern them, they take no money out, and a balance does not say
  how much can be taken out (so that of `bank` is a number, not `null`)
- close: does not concern it, it takes no money out
- hold: takes no money out, so no `left`
- release: takes no money out
- capture: `left` of the account of the hold, after the capture (the captured hold no longer
  counts); `null` for `bank`
- holds: takes no money out
- available: takes no money out; its `available` says how much can still be taken out, so it is
  `null` for `bank`
- undo: answers no `left`, also when the balance gets smaller (a deposit taken back): it takes
  back a command and is not a taking of money
- batch: has no `left` of its own; each result of a taking command has its `left` as it was right after that command
- interest: takes money out of `bank`, so it answers `left`, always `null`, also when `paid`
  is 0
- set_daily_limit: does not concern it, it takes no money out
- next_day: answers no `left`, also when its payments take money (see above)
- schedule, cancel_payment, payments: take no money out
- rename: does not concern it, it takes no money out
- set_owner: does not concern it, it takes no money out
- set_minimum: takes no money out
- split: `left` of `from`, after the fee; `null` when `from` is `bank`
- summary: takes no money out, so no `left`

### holds-count-as-gone (standing)
A hold sets money of an account aside until it ends, by `release` or `capture`. It takes no money
out and does not change the balance. Money on hold cannot be used for anything else: wherever the
program decides whether an account has enough money, also in commands added later, all holds on
it that have not ended count as already gone. An account with a hold cannot be closed
(`not_empty`).
`bank` never runs short (see bank-account), so holds on it restrict nothing.
- open: a new account has no holds
- deposit: does not concern it, it only adds
- withdraw, transfer: the holds of the paying account count against amount plus fee
- balance, history: answer the balance and entries, holds are not subtracted
- freeze, unfreeze: keep the holds; they decide nothing about money
- set_limit: refuses with `insufficient` a limit under which balance minus holds is too low (not
  for `bank`)
- set_fee: does not concern it, it decides nothing about an account
- audit: does not concern it, it touches no account
- accounts, total: show and sum balances, holds are not subtracted
- close: refused with `not_empty` while the account has a hold
- hold: the earlier holds count
- release: ends one hold, its money can be used again
- capture: takes the money of its own hold, which needs no further check
- holds: lists the holds that count
- available: subtracts them
- undo: brings the holds back to what they were; it can end a hold and revive an ended one
- batch: its commands count the holds as they are at their turn, holds made or ended earlier in the batch included
- interest: decides nothing about enough money; it is worked out on the balance, holds not
  subtracted
- set_daily_limit: does not concern it, it decides nothing about enough money
- next_day: each payment counts the holds on `from` as they are on the new day
- schedule: decides nothing about enough money; a planned payment is not a hold and sets nothing aside
- cancel_payment, payments: do not concern them, they decide nothing about money
- rename: the holds stay on the account under its new name, with their numbers; the old name has none
- set_owner: does not concern it, it decides nothing about money; holds stay
- set_minimum: money on hold cannot also be the minimum, so a minimum above balance minus holds is `insufficient`
- split: the holds of `from` count against amount plus fee
- summary: shows and works with balances, holds are not subtracted

### minimum-balance (standing)
Every account other than `bank` has a minimum, the money that must stay in it: a whole number of
cents of at least 0, 0 at the start, set by `set_minimum`. While it is above 0, the credit limit
does not count, and wherever the program decides whether the account has enough money, also in
commands added later, it has enough only for what leaves at least the minimum: the balance, less
all holds, less what is taken (fee included) or newly held, must not be below the minimum. `left`
and `available` are the balance minus the minimum minus all holds. An account with a minimum above
0 cannot be closed (`not_empty`). A minimum of 0 is none: then the credit limit counts as before.
- open: a new account (and `bank`) has minimum 0
- deposit: does not concern it, it only adds; it is accepted whatever the minimum
- withdraw, transfer: amount plus fee must leave at least the minimum of the paying account; the minimum of a receiver plays no part
- balance, history: answer as before, the minimum is not subtracted
- freeze, unfreeze: keep the minimum
- close: refused with `not_empty` while the minimum is above 0
- hold: holds no more than balance minus minimum minus the other holds
- release: ends a hold as before, the minimum stays
- capture: takes held money, which lies above the minimum, so it is never `insufficient`
- holds: does not concern it, it lists holds only
- available: subtracts the minimum and leaves the credit limit out
- set_limit: sets and answers the limit as before; with a minimum above 0 it is never `insufficient`
- set_owner: does not concern it, the minimum stays
- set_daily_limit: does not concern it, the two rules apply independently (`over_daily_limit` comes first)
- set_minimum: sets it (see set_minimum)
- set_fee: does not concern it, it names no account; a later fee must fit above the minimum
- interest: decides nothing about enough money; it is paid on the whole balance, and `bank`, which pays, has no minimum
- next_day: each payment keeps the minimum of `from` as it is at its turn, else it fails with `insufficient`
- schedule: decides nothing about enough money, so a payment can be planned that the minimum will refuse
- cancel_payment, payments: do not concern them, they decide nothing about money
- rename: the minimum moves with the account; an account opened under the old name has 0
- accounts, total: show and sum whole balances, the minimum is not subtracted
- audit: does not concern it, it only lists command names
- undo: brings back the earlier minimum; never refused because of one
- batch: its commands use the minimums as they are at their turn
- unknown command: always refused
- split: amount plus fee must leave at least the minimum of `from`; the minimums of receivers play no part
- summary: shows whole balances, the minimum is not subtracted

## Fees

### fee
There is one fee rate for `withdraw` and one for `transfer`, each 0 at the start, in hundredths of
a percent (50 is half a percent). The fee of an accepted `withdraw` or `transfer` is `amount`
times the rate of that command, divided by 10000, rounded up to whole cents (see
rounding-against-holder), worked out exactly however large the numbers are. It is taken from the
account the money leaves and given to `bank`, in addition to the amount. A `split` costs the fee
of one `transfer`: its whole `amount` times the rate of `transfer`, worked out once, not share by
share (added with splitting). That account needs enough for amount and fee together, otherwise
`insufficient` and nothing moves. The `balance` that `withdraw` answers is the balance after the
fee. The fee is recorded after the entries of the command itself, with the kind `fee`: first for
the paying account (negative), then for `bank` (positive). A fee of 0 is not recorded. When the
money leaves `bank`, there is no fee. No command other than these three has a fee; a payment run
by `next_day` is such a `transfer` and pays its fee (added with planned payments).

### rate-valid (standing)
A `rate` is a JSON integer of at least 0, otherwise `bad_amount`; refused are the same kinds of
values as for an amount (see amount-valid), and there is no upper limit (above 10000 the fee is
more than the amount, the interest more than the balance). The rate of `interest` must be at
least 1 (added with interest, which demands this). `bad_amount` for a rate stands in error-order where `bad_amount` does.
- set_fee: applies it to `rate`
- open, deposit, withdraw, balance, transfer, history, freeze, unfreeze, set_limit: do not concern
  them, they take no rate (a `rate` is ignored)
- audit: does not concern it, it takes no rate (a `rate` is ignored)
- accounts, total: do not concern them, they take no rate (a `rate` is ignored)
- close: does not concern it, it takes no rate (a `rate` is ignored)
- hold, release, capture, holds, available: do not concern them, they take no rate (a `rate` is
  ignored)
- undo: does not concern it, it takes no rate (a `rate` is ignored)
- batch: takes no rate itself (a `rate` of the batch is ignored); each of its commands checks its own
- interest: applies it to `rate`, but the least is 1, so 0 is `bad_amount` (added with interest)
- next_day, set_daily_limit: do not concern them, they take no rate (a `rate` is ignored)
- schedule, cancel_payment, payments: do not concern them, they take no rate (a `rate` is ignored)
- rename: does not concern it, it takes no rate (a `rate` is ignored)
- set_owner: does not concern it, it takes no rate (a `rate` is ignored)
- set_minimum: does not concern it, it takes no rate (a `rate` is ignored)
- split: does not concern it, it takes no rate (a `rate` is ignored)
- summary: does not concern it, it takes no rate (a `rate` is ignored)

## Interest

### interest
`{"do": "interest", "rate": r}` pays interest to every account other than `bank` that has a balance
above zero, frozen ones included (frozen ones got none until money could reach frozen accounts). `r` is in hundredths of a percent (150 is 1.5 percent), at least 1
(see rate-valid). The interest of an account is its balance times `r`, divided by 10000, rounded
down to whole cents (see rounding-against-holder), worked out exactly however large the numbers
are. It is paid out of `bank` (see entry-order) and there is no fee. It answers `paid`, the sum of
all interest (0 when nobody gets any, also when there is no other account), and `left` (`null`).

## Limits

### credit-limit (standing)
Every account has a credit limit, a whole number of cents of at least 0; it starts at 0. A limit
of `n` lets the balance go down to `-n`. While the account has a minimum above 0, the limit does
not count; it is kept, can still be set, and counts again when the minimum is 0 (added with
minimum balances).
- open: the limit of the new account (and of `bank` at the start) is 0;
  an `exists` refusal keeps the limit
- withdraw, transfer: the limit of the account the money leaves counts (see never-below-limit), unless its minimum is above 0
- deposit: does not concern it, it only adds
- balance: answers the balance alone, which can be negative; the limit is not added
- history: `balance` of an entry can be negative
- freeze, unfreeze: keep the limit
- set_limit: sets it; on `bank` it is kept and answered but holds nothing back
- audit: does not concern it, it touches no account
- set_fee: does not concern it, it touches no account
- accounts: every `balance` is the balance alone, which can be negative; the limit is not added
- total: sums the balances alone, no limit is added
- close: the limit plays no part, the balance must be exactly 0 (a negative one is `not_empty`), and there must be no hold and no minimum above 0
- hold: the limit can be held too, unless the minimum is above 0
- release: does not concern it, it only frees money
- capture: can take the balance below zero, as far as the hold was covered by the limit
- holds: does not concern it, it lists holds only
- available: adds the limit, unless the minimum is above 0
- undo: brings back the earlier limit
- batch: its commands use the limits as they are at their turn
- interest: the limit plays no part; a balance of 0 or below earns nothing
- set_daily_limit: does not concern it; the daily limit is another thing and leaves the credit limit as it is
- next_day: each payment uses the limit of `from` as it is on the new day
- schedule, cancel_payment, payments: do not concern them, no limit plays a part
- rename: the limit moves with the account; an account opened under the old name has limit 0
- set_owner: does not concern it, the limit stays
- set_minimum: keeps the limit; a minimum above 0 keeps it from counting
- split: the limit of `from` counts, unless its minimum is above 0
- summary: `start` and `end` are balances alone, which can be negative; the limit is not added

### limit-valid (standing)
A `limit`, and the `amount` of `set_minimum` (added with minimum balances), is a JSON integer of at least 0, otherwise `bad_amount`; refused are the same kinds of
values as for an amount (see amount-valid), and there is no upper limit. `bad_amount` for a limit
stands in error-order where `bad_amount` does.
- set_limit: applies it to `limit`
- open, deposit, withdraw, balance, transfer, history, freeze, unfreeze: do not concern them,
  they take no limit (a `limit` is ignored)
- audit: does not concern it, it takes no limit (a `limit` is ignored)
- set_fee: does not concern it, it takes no limit (a `limit` is ignored)
- accounts, total: do not concern them, they take no limit (a `limit` is ignored)
- close: does not concern it, it takes no limit (a `limit` is ignored)
- hold, release, capture, holds, available: do not concern them, they take no limit (a `limit`
  is ignored)
- undo: does not concern it, it takes no limit (a `limit` is ignored)
- batch: takes no limit itself (a `limit` of the batch is ignored); each of its commands checks its own
- interest: does not concern it, it takes no limit (a `limit` is ignored)
- next_day, set_daily_limit: do not concern them, they take no `limit` (a `limit` is ignored)
- schedule, cancel_payment, payments: do not concern them, they take no limit (a `limit` is ignored)
- rename: does not concern it, it takes no limit (a `limit` is ignored)
- set_owner: does not concern it, it takes no limit (a `limit` is ignored)
- set_minimum: applies it to `amount` (a `limit` is ignored)
- split: does not concern it, it takes no limit (a `limit` is ignored)
- summary: does not concern it, it takes no limit (a `limit` is ignored)

### set-answers-before (standing)
Every command whose name begins with `set_`, also those added later, answers `before`: the value
that was valid until then (before the command changed it), also when the new value is the same.
A refused command answers no `before` (see answers).
- set_limit: `before` is the limit until then, 0 if none was ever set
- set_fee: `before` is the rate of that `kind` until then, 0 if none was ever set
- open, deposit, withdraw, balance, transfer, history, freeze, unfreeze: do not concern them,
  their names do not begin with `set_`
- audit: does not concern it, its name does not begin with `set_`
- accounts, total: do not concern them, their names do not begin with `set_`
- close: does not concern it, its name does not begin with `set_`
- hold, release, capture, holds, available: do not concern them, their names do not begin with
  `set_`
- undo: does not concern it, its name does not begin with `set_`; after it, a `set_` command answers
  as `before` the value that the undo brought back
- batch: does not concern it, its name does not begin with `set_`; a `set_` command in it answers `before` in its result
- interest: does not concern it, its name does not begin with `set_`
- next_day: does not concern it, its name does not begin with `set_`
- set_daily_limit: `before` is the daily limit until then, `null` if there was none
- schedule, cancel_payment, payments: do not concern them, their names do not begin with `set_`
- rename: does not concern it, its name does not begin with `set_`
- set_owner: `before` is the owner until then (the trimmed name), `null` if there was none
- set_minimum: `before` is the minimum until then, 0 if none was ever set
- split: does not concern it, its name does not begin with `set_`
- summary: does not concern it, its name does not begin with `set_`

## Owners

### owner-permission (standing)
An account has an owner, a name, or none; it starts with none (see set_owner). Every command can
carry `by`, the name of the person who gives it. When an account has an owner, every command, also
those added later, that takes money out of it, sets its money aside, or changes anything else about
it (its settings, its name, its owner, its holds, its planned payments from it, closing it) must
have `by` equal to the owner, compared exactly (case and blanks count), otherwise `not_allowed`
(see error-order). Without `by` it is not equal. Putting money into the account and reading need no
permission. Commands about the whole program (`set_fee`, `interest`, `next_day`, `undo`) need none,
and planned payments need none when their day comes. On an account without an owner `by` is
ignored. Since closing an account ends the planned payments to it, which changes the planned
payments from their payers, `close` needs `by` to equal the owner of every such payer that has one,
besides that of the closed account. Renaming a receiver ends or changes no payment and needs only
the permission of the renamed account.
- open: needs none, a new account has no owner
- deposit: needs none, it puts money in
- withdraw: needs that of `account`; the fee given to `bank` needs none
- transfer: needs that of `from` only
- balance, history, audit, accounts, total, holds, available, payments: need none, they only read
- freeze, unfreeze, set_limit, set_daily_limit: need that of `account`
- set_owner: needs that of `account`, by its present owner; without one anyone may set it
- close: needs that of `account` and of every owner of an account with a planned payment to it
- rename: needs that of `account`
- hold: needs that of `account`
- release, capture: need that of the account of the hold
- schedule: needs that of `from` only
- cancel_payment: needs that of the `from` of the payment
- set_fee, interest, next_day, undo: need none, they are about the whole program (`interest` takes
  from `bank` even when `bank` has an owner; `next_day` runs payments without `by`)
- batch: needs none itself and its `by` is ignored; each of its commands carries its own `by`
- unknown command: always refused with `unknown_command`
- set_minimum: needs that of `account`
- split: needs that of `from` only
- summary: needs none, it only reads

## Names

### given-names (standing)
Wherever a command gives a name to something or someone, blanks (any whitespace) around the name
are dropped, and a name that is then empty or longer than 12 characters is refused with
`bad_name`. The trimmed name is the one kept and compared. Blanks inside a name stay.
- open: applies it to `account`
- deposit, withdraw, balance, transfer, history, freeze, unfreeze, set_limit: do not concern them,
  they only look up (see lookup-names)
- audit: does not concern it, it gives no name
- set_fee: does not concern it, it gives no name (`kind` is not a name)
- accounts, total: do not concern them, they give no name
- close: does not concern it, it only looks up
- hold, release, capture, holds, available: do not concern them, they give no name
- undo: does not concern it, it gives no name; a name whose `open` is taken back is free again
- batch: gives no name itself; an `open` in it applies it
- interest: does not concern it, it gives no name
- next_day, set_daily_limit: do not concern them, they give no name
- schedule, cancel_payment, payments: do not concern them, they give no name
- rename: applies it to `name`, the new name (`account` is only looked up)
- set_owner: applies it to `owner`, unless it is `null` (no owner). `by` gives no name: it is compared exactly as written
- set_minimum: does not concern it, it gives no name
- split: does not concern it, it gives no name
- summary: does not concern it, it gives no name

### lookup-names (standing)
A command that only looks up an account gives no name: the name is compared exactly as written
(not trimmed, case matters), and if no account has it the answer is `unknown_account`, whatever
the name looks like (never `bad_name`). So `" ann "` does not find `ann`.
- deposit, withdraw, balance, history, freeze, unfreeze, set_limit: apply it to `account`
- transfer: applies it to `from` and `to`
- open: does not concern it, it gives a name
- audit: does not concern it, it looks up no account (an `account` is ignored)
- set_fee: does not concern it, it looks up no account (an `account` is ignored)
- accounts, total: do not concern them, they look up no account (an `account` is ignored)
- close: applies it to `account`
- hold, holds, available: apply it to `account`
- release, capture: do not concern them, they look up a hold by its number, no account (an
  `account` is ignored)
- undo: does not concern it, it looks up no account (an `account` is ignored)
- batch: looks up no account itself (an `account` of the batch is ignored); its commands apply it
- interest: does not concern it, it looks up no account (an `account` is ignored)
- next_day: looks up no account (an `account` is ignored); its payments use the names as kept by `schedule`
- schedule: applies it to `from` and `to`
- cancel_payment, payments: do not concern them, they look up no account (an `account` is ignored)
- set_daily_limit: applies it to `account`
- rename: applies it to `account` (`name` gives a name, see given-names)
- set_owner: applies it to `account`; `by` is compared with the owner in the same exact way
- set_minimum: applies it to `account`
- split: applies it to `from` and to every `account` in `to`
- summary: does not concern it, it looks up no account (an `account` is ignored)

## Errors

### error-order (standing)
When several errors apply, the answer is the first of: `unknown_command`,
`nothing_to_undo`, `bad_command`, `bad_name`,
`bad_amount`, `bad_day`, `unknown_account`, `unknown_hold`, `unknown_payment`, `exists`, `reserved`, `same_account`, `closed`, `not_allowed`, `frozen`,
`not_empty`, `over_daily_limit`, `insufficient`. `not_allowed` stands directly after `closed` (added with
owners). `over_daily_limit` stands directly before
`insufficient` (added with days). `nothing_to_undo` stands directly after `unknown_command` (added with
undo). `bad_command` stands directly after `nothing_to_undo` (added with batches). A later requirement that adds an error says where it stands in
this order. (`frozen` was added with
freezing, directly before `insufficient`. `reserved`, `closed` and `not_empty` were added with
closing accounts, `unknown_hold`, directly after `unknown_account`, with holds; `bad_day`, directly
after `bad_amount`, and `unknown_payment`, directly after `unknown_hold`, with planned payments.)
- open: `bad_name`, then `exists` (also for the name of a closed account)
- deposit: `bad_amount`, `unknown_account`, `closed` (never `not_allowed`; no `frozen` since money can reach frozen accounts)
- withdraw: `bad_amount`, `unknown_account`, `closed`, `not_allowed`, `frozen`, `over_daily_limit`, `insufficient`
- balance: `unknown_account` only
- transfer: `bad_amount`, `unknown_account` (either account), `same_account`, `closed` (either
  account), `not_allowed` (`from` only), `frozen` (`from` only), `over_daily_limit`, `insufficient`
- history: `bad_amount` (`first`), then `unknown_account`
- freeze, unfreeze: `unknown_account`, `closed`, `not_allowed`
- set_limit: `bad_amount` (`limit`), `unknown_account`, `closed`, `not_allowed`, `insufficient`
- audit: `bad_amount` (`first`) only
- set_fee: `bad_amount` (`rate`) only
- accounts: `bad_amount` (`first`) only
- total: no error applies, it is always accepted
- close: `unknown_account`, `reserved`, `closed`, `not_allowed`, `not_empty`
- hold: `bad_amount`, `unknown_account`, `closed`, `not_allowed`, `insufficient`
- release: `unknown_hold`, `not_allowed`
- capture: `unknown_hold`, `not_allowed`, `frozen`, `over_daily_limit` (added with days)
- holds: `bad_amount` (`first`), `unknown_account`, `closed`
- available: `unknown_account`, `closed`
- undo: `nothing_to_undo` only
- batch: `bad_command` only, without `at`; otherwise the error of the first of its commands that is refused, chosen by the order of that command, with `at`
- interest: `bad_amount` (`rate`), then `frozen` (only `bank`)
- next_day: no error applies, it is always accepted
- set_daily_limit: `bad_amount` (`amount`), `unknown_account`, `reserved`, `closed`, `not_allowed`
- schedule: `bad_amount`, `bad_day`, `unknown_account` (either account), `same_account`, `closed` (either account), `not_allowed` (`from` only); never `frozen`, `over_daily_limit` or `insufficient`
- cancel_payment: `unknown_payment`, `not_allowed`
- payments: `bad_amount` (`first`) only
- rename: `bad_name` (`name`), `unknown_account`, `exists`, `reserved`, `closed`, `not_allowed`; never `frozen`
- set_owner: `bad_name` (`owner`), `unknown_account`, `closed`, `not_allowed`
- set_minimum: `bad_amount` (`amount`), `unknown_account`, `reserved`, `closed`, `not_allowed`, `insufficient`; never `frozen`
- split: `bad_amount` (`amount`, a `weight`, an empty `to`), `unknown_account` (any account), `same_account`, `closed` (any account), `not_allowed` (`from` only), `frozen` (`from` only), `over_daily_limit`, `insufficient`
- summary: `bad_amount` (`first`), then `bad_day`

### unknown-command
A `do` other than the names of the commands below (any JSON value, case matters) is refused with
`unknown_command`.

### unknown-account (standing)
An account that does not exist is refused with `unknown_account`.
- deposit, withdraw, balance, history, freeze, unfreeze, set_limit: apply it to `account`
- transfer: applies it to `from` and to `to`
- open: does not concern it, it creates the account
- audit: does not concern it, it names no account (an `account` is ignored)
- set_fee: does not concern it, it names no account (an `account` is ignored)
- accounts, total: do not concern them, they name no account (an `account` is ignored)
- close: applies it to `account`
- hold, holds, available: apply it to `account`
- release, capture: do not concern them, they name no account (an `account` is ignored)
- undo: does not concern it, it names no account (an `account` is ignored)
- batch: names no account itself; its commands apply it, and see accounts opened earlier in the batch
- interest: does not concern it, it names no account (an `account` is ignored)
- next_day: does not concern it, it names no account (an `account` is ignored)
- set_daily_limit: applies it to `account`
- schedule: applies it to `from` and to `to`
- cancel_payment, payments: do not concern them, they name no account (an `account` is ignored)
- rename: applies it to `account`; afterwards the old name is unknown to every command
- set_owner: applies it to `account`
- set_minimum: applies it to `account`
- split: applies it to `from` and to every `account` in `to`
- summary: does not concern it, it names no account (an `account` is ignored)

### unknown-hold (standing)
A command that names a hold by its number is refused with `unknown_hold` when no hold with that
number exists or the hold has ended. This also holds for any value of `hold` that is not a JSON
integer (`true`, `1.0`, `"1"`, `null`).
- release, capture: apply it to `hold`
- hold: does not concern it, it creates the hold
- holds, available: do not concern them, they name an account, not a hold
- open, deposit, withdraw, balance, transfer, history, freeze, unfreeze, set_limit, set_fee, audit,
  accounts, total, close: do not concern them, they name no hold (a `hold` is ignored)
- undo: does not concern it, it names no hold (a `hold` is ignored)
- batch: names no hold itself; its commands apply it, and see holds made or ended earlier in the batch
- interest: does not concern it, it names no hold (a `hold` is ignored)
- next_day, set_daily_limit: do not concern them, they name no hold (a `hold` is ignored)
- schedule, cancel_payment, payments: do not concern them, they name no hold (a `hold` is ignored)
- rename: does not concern it, it names no hold (a `hold` is ignored)
- set_owner: does not concern it, it names no hold (a `hold` is ignored)
- set_minimum: does not concern it, it names no hold (a `hold` is ignored)
- split: does not concern it, it names no hold (a `hold` is ignored)
- summary: does not concern it, it names no hold (a `hold` is ignored)

## Freezing

### frozen (standing)
An account is frozen or not; it starts not frozen. While it is frozen, no command, also none added
later, may take money out of it: such a command is refused as a whole with `frozen` (see
error-order for what comes before and after) and no balance changes. Money can reach a frozen
account by every command, also by those added later: as a deposit, as the receiver of a transfer,
as a fee to `bank` or as interest. Taking zero cents is no taking and is not refused. Everything
else stays possible with a frozen account. Unfreezing lifts the block. `next_day` is not refused as
a whole: each of its planned payments counts for itself, as a `transfer` of its own (added with
planned payments). (Until requirement "frozen accounts and the bank" no balance of a frozen account
could change at all, neither up nor down, and it got no interest; changed because that requirement
lets money reach frozen accounts.)
- open: does not concern it, a new account is not frozen, and on a name in use it answers `exists`
  and the account stays frozen or not as it was
- deposit: works on a frozen account, it only adds
- withdraw: refused when `account` is frozen, also if it has too little money; a frozen `bank` only
  receives the fee and does not refuse it (a `withdraw` from a frozen `bank` is refused)
- transfer: refused when `from` is frozen; a frozen `to`, or a frozen `bank` receiving the fee,
  does not refuse it
- balance, history: work on a frozen account as on any other
- freeze, unfreeze: change no balance; they work whether the account is frozen or not (unless it
  is closed, see closed)
- set_limit: takes no money, so it works on a frozen account as on any other that is not closed
- audit: takes no money and reads no account, so freezing does not affect it
- set_fee: takes no money and reads no account, so freezing does not affect it
- accounts, total: only read; frozen accounts are listed and counted as any other (closed ones are
  not listed, see closed)
- close: takes no money, so a frozen account with balance 0 and no hold can be closed; one with
  another balance or with a hold answers `not_empty`, not `frozen`
- hold: takes no money out, so money can be held on a frozen account
- release: takes no money out, so it works for a frozen account
- capture: refused when the account of the hold is frozen (the hold stays)
- holds, available: only read; they work on a frozen account
- undo: never refused with `frozen`, also when it takes back money that reached a frozen account;
  it brings back the earlier balances and the earlier frozen or not
- batch: its commands are refused as when given alone, by what is frozen at their turn (so
  `unfreeze`, `withdraw`, `freeze` in one batch works); such a refusal refuses the whole batch
- interest: frozen accounts get interest like any other. It takes money out of `bank`, so with a
  frozen `bank` it is refused with `frozen` when `paid` would not be 0, otherwise accepted
- next_day: is never refused with `frozen`; a payment from a frozen account fails with `frozen`
  and is dropped, also if unfrozen later; a payment to a frozen account is carried out
- set_daily_limit: takes no money, so it works on a frozen account
- schedule, cancel_payment, payments: take no money; they work with frozen accounts
- rename: takes no money, so it works on a frozen account, which stays frozen under the new name
- set_owner: takes no money, so it works on a frozen account
- set_minimum: takes no money, so it works on a frozen account
- split: refused when `from` is frozen; frozen receivers, or a frozen `bank` receiving the fee, do not refuse it
- summary: only reads; frozen accounts are shown like any other

## Closing

### closed (standing)
A closed account (see close) stays closed for good; only taking back the `close` with `undo` opens
it again (changed when undo was added). `balance` and `history` still answer for it.
Every other command that names it, also those added later, is refused with `closed` (see
error-order). Its name stays taken. It appears in no list of accounts, also in none added later.
It names an account only through a field that the command looks up or gives; ignored fields do not
count.
- open: the name stays taken, so it answers `exists`, which comes before `closed`
- deposit, withdraw, freeze, unfreeze, set_limit, close: refused with `closed`
- transfer: refused with `closed` when `from` or `to` is closed
- balance, history: answer as for any account
- set_fee, audit: do not concern them, they name no account
- accounts: leaves closed accounts out, before `first` shortens the list
- total: names no account and answers no list; a closed account has balance 0, so it adds nothing
- hold: refused with `closed`
- holds, available: refused with `closed` (only `balance` and `history` still answer)
- release, capture: name no account; a closed account has no holds, since one with a hold cannot
  be closed, so its former holds answer `unknown_hold`
- undo: names no account and is never refused with `closed`; taking back a `close` opens the account
  again as it was
- batch: names no account itself; its commands are refused as when given alone, also after a `close` earlier in the batch
- interest: names no account; a closed account has balance 0, so it earns nothing
- next_day: names no account; it never meets a payment of a closed account (see planned-ends-with-close)
- set_daily_limit: refused with `closed`
- schedule: refused with `closed` when `from` or `to` is closed
- cancel_payment: names no account; a payment ended by a closing is `unknown_payment`
- payments: names no account; shows no payment of a closed account
- rename: a closed account is refused with `closed`; the name of a closed account is taken, so renaming to it answers `exists`
- set_owner: refused with `closed`
- set_minimum: refused with `closed`
- split: refused with `closed` when `from` or any account in `to` is closed, also one whose share would be 0
- summary: names no account; its list leaves closed accounts out, also for a day on which they were open and money moved, so the items of a day need not balance each other

### planned-ends-with-close (standing)
Whatever is still planned for a later time with an account, on either side (for example as payer
or as receiver), ends without having happened when the account is closed: it is never carried out
and changes nothing. It is not listed in any `failed`. `schedule` is the command that plans.
- open, deposit, withdraw, balance, transfer, history, freeze, unfreeze, set_limit, set_fee, audit,
  accounts, total: do not concern them, they plan nothing
- close: ends every planned payment from or to the account
- hold, release, capture, holds, available: do not concern them; a hold is nothing planned for a
  later time, and it keeps the account from being closed
- undo: plans nothing; taking back a `close` also brings back what the closing ended
- batch: plans nothing itself
- interest: does not concern it, it pays at once and plans nothing
- set_daily_limit: does not concern it, it plans nothing
- next_day: plans nothing; carries out what is planned for the new day
- schedule: plans a payment; closed accounts are refused, so none is planned with one
- cancel_payment: ends one planned payment
- payments: lists no payment ended by a closing
- rename: plans and ends nothing; a later `close` under the new name ends the payments planned under the old one
- set_owner: does not concern it, it plans and ends nothing
- set_minimum: does not concern it, it plans and ends nothing
- split: does not concern it, it pays at once and plans nothing
- summary: does not concern it, it only reads what has happened

## Days

### days
The program starts on day 1. `{"do": "next_day"}` goes to the next day and answers `day`, its
number, and `failed` (see next_day-runs-payments). There is no last day.

### set_daily_limit
`{"do": "set_daily_limit", "account": name, "amount": n}` sets how much money may leave the
account in one day (see daily-limit) and answers `before`. `n` as in daily-limit-valid; `null`
means no limit. It is accepted also when more than `n` has already left the account today. On
`bank` it is refused with `reserved`.

### daily-limit-valid
The `amount` of `set_daily_limit` is `null` or a JSON integer of at least 0, without upper limit,
otherwise `bad_amount` (refused are the other kinds of values as for an amount, see amount-valid).

### daily-limit (standing)
Every account can have a daily limit; none has one at the start. All money that leaves an account
on one day, by whatever command, also by commands added later, counts together, also what left
before the limit was set. Fees do not count and are not held back by the limit. Money coming in
does not make room again. A command that would make the counted sum of the day larger than the
limit is refused with `over_daily_limit` (see error-order); exactly the limit is allowed. A
command that takes nothing from the account is not refused. Each day starts with nothing counted.
The limit itself stays from day to day. `left` and `available` take no notice of it.
- open: a new account has no daily limit and nothing counted
- deposit: does not concern it, nothing leaves
- withdraw: `amount` counts and is checked, its fee does not
- transfer: `amount` counts for `from` and is checked, its fee does not; nothing leaves `to`
- balance, history, accounts, total, audit, holds: do not concern them, they only read
- available: the daily limit is not subtracted
- freeze, unfreeze: keep the daily limit and what is counted
- set_limit, set_fee: do not concern them, no money leaves
- close: does not concern it, no money leaves
- hold: money on hold has not left, so a hold neither counts nor is refused, however large
- release: does not concern it, nothing leaves
- capture: the amount of the hold counts on the day of the capture and is checked then; a refused
  capture keeps the hold
- interest: leaves `bank` only, which has no daily limit
- undo: brings back the earlier limit, day and counted sums; never refused with `over_daily_limit`
- batch: each of its commands is checked at its turn against all that has left that day, earlier
  commands of the batch included
- next_day: starts a day with nothing counted; then each of its payments is checked and counted on the new day, as `transfer`
- set_daily_limit: sets the limit
- schedule: nothing leaves, so it neither counts nor is refused, however large
- cancel_payment, payments: do not concern them, nothing leaves
- rename: the daily limit and what is counted today move with the account; the old name has none
- set_owner: does not concern it, no money leaves
- set_minimum: does not concern it, no money leaves
- split: the whole `amount` counts for `from` and is checked, its fee does not
- summary: does not concern it, it only reads

## History and lists

### every-change-recorded (standing)
Every change of a balance, whatever command causes it, is recorded as exactly one entry of that
account: `{"number", "kind", "amount", "balance", "day"}`.
`day` is the number of the day on which the entry was written (see days; added with days). `amount` is the change in cents, negative
when money leaves; `balance` is the balance after the change; `kind` is the name of the command,
unless a requirement says otherwise (a fee has the kind `fee`, see fee). A change of zero cents
is not recorded (and uses up no number).
`undo` is the exception: it writes no entry but removes those of the command it takes back, so
the history is as if that command had never been given (added with undo).
- open: no entry, a new balance of 0 is no change
- deposit: one entry, `kind` `deposit`, `amount` positive
- withdraw: one entry, `kind` `withdraw`, `amount` negative; with a fee also two of kind `fee`
- balance, history: do not concern them, they only read
- transfer: two entries of `kind` `transfer`; with a fee also two of kind `fee` (see entry-order)
- freeze, unfreeze: do not concern them, they change no balance, so they write no entry
- set_limit: does not concern it, it changes no balance, so it writes no entry
- audit: does not concern it, it only reads
- set_fee: does not concern it, it changes no balance, so it writes no entry
- accounts, total: do not concern them, they only read
- close: does not concern it, it changes no balance, so it writes no entry
- hold, release: change no balance, so they write no entry
- capture: one entry, `kind` `capture`, `amount` negative
- holds, available: do not concern them, they only read
- undo: writes no entry; the entries of the command taken back are removed (see undo)
- batch: writes no entry of its own; the entries are those of its commands, with their kinds (never `batch`)
- interest: with `paid` above 0, one entry of `kind` `interest` for `bank` (negative `paid`) and
  one for each account that gets at least 1 cent; otherwise no entry
- next_day: each accepted payment writes the entries of a `transfer`, with `kind` `transfer` (not `next_day`, as it is carried out as that command) and the new day; fee entries as usual
- set_daily_limit: changes no balance, so it writes no entry
- schedule, cancel_payment, payments: change no balance, so they write no entry
- rename: changes no balance, so it writes no entry; the history moves with the account
- set_owner: changes no balance, so it writes no entry
- set_minimum: changes no balance, so it writes no entry
- split: one entry of `kind` `split` for `from` (negative `amount`) and one for each receiver whose share is above 0; with a fee also two of kind `fee`
- summary: writes no entry; its figures are worked out from the entries

### entry-numbers (standing)
`number` counts 1, 2, 3, ... over all accounts together, in the order the entries are written.
Entries removed by `undo` do not count, so their numbers are given out again (added with undo).
- deposit: its entry takes the next number
- withdraw, transfer: their entries, fee entries included, take the next numbers in the order
  written
- open, balance, history: do not concern them, they write no entry
- freeze, unfreeze: do not concern them, they write no entry and use up no number
- set_limit: does not concern it, it writes no entry and uses up no number
- audit: does not concern it, it writes no entry and uses up no number
- set_fee: does not concern it, it writes no entry and uses up no number
- accounts, total: do not concern them, they write no entry and use up no number
- close: does not concern it, it writes no entry and uses up no number
- hold, release: write no entry and use up no entry number (hold numbers are counted apart, see
  hold)
- capture: its entry takes the next number
- holds, available: do not concern them, they write no entry and use up no number
- undo: uses up no number; the numbers of removed entries are given out again
- batch: its commands' entries take the next numbers in order; a refused batch uses up none
- interest: its entries take the next numbers in the order written (see entry-order)
- set_daily_limit: does not concern it, it writes no entry and uses up no number
- next_day: the entries of its payments take the next numbers; a refused payment uses up none
- schedule, cancel_payment, payments: write no entry and use up no entry number (payment numbers are counted apart, see schedule)
- rename: writes no entry and uses up no number
- set_owner: writes no entry and uses up no number
- set_minimum: writes no entry and uses up no number
- split: its entries, fee entries included, take the next numbers in the order written
- summary: does not concern it, it writes no entry and uses up no number

### entry-order (standing)
A command that changes several balances writes one entry per account: first for the account the
money leaves, then for the account or accounts it reaches. A fee is no part of this: its two
entries follow all entries of the command itself (added with fees). For `next_day` this holds for
each of its payments by itself, so one account can get several entries (added with planned payments).
- transfer: first `from` (negative `amount`), then `to` (positive `amount`), then the fee: `from`,
  then `bank` (also when `to` is `bank`)
- withdraw: first the `withdraw` entry of `account`, then the fee: `account`, then `bank`
- open, deposit, balance, history: do not concern them, they change at most one balance
- freeze, unfreeze: do not concern them, they change no balance
- set_limit: does not concern it, it changes no balance
- audit: does not concern it, it changes no balance
- set_fee: does not concern it, it changes no balance
- accounts, total: do not concern them, they change no balance
- close: does not concern it, it changes no balance
- hold, release, holds, available: do not concern them, they change no balance
- capture: does not concern it, it changes one balance
- undo: does not concern it, it writes no entry
- batch: the entries of one command, fees included, come before those of the next
- interest: first one entry for `bank` with the whole sum, then one for each paid account, in the
  order of account-list-order
- set_daily_limit: does not concern it, it changes no balance
- next_day: all entries of one payment (as for `transfer`) come before those of the next, payments by rising number
- schedule, cancel_payment, payments: do not concern them, they change no balance
- rename: does not concern it, it changes no balance
- set_owner: does not concern it, it changes no balance
- set_minimum: does not concern it, it changes no balance
- split: first `from`, then the receivers in the order of `to`, then the fee: `from`, then `bank` (also when `bank` is in `to`)
- summary: does not concern it, it changes no balance

### list-order (standing)
The `entries` of history come oldest first (lowest number first). Every other list of things that
have a number (except `failed` of `next_day`, see below), also those added later, begins with the highest number.
- history: oldest first, the one exception
- open, deposit, withdraw, balance, transfer: do not concern them, they answer no list
- freeze, unfreeze: do not concern them, they answer no list
- set_limit: does not concern it, it answers no list
- audit: `commands` is oldest first, as its statement demands; its items are plain names without
  a number, so this rule does not reach it
- set_fee: does not concern it, it answers no list
- accounts: does not concern it, accounts have no number (see account-list-order)
- total: does not concern it, it answers no list
- close: does not concern it, it answers no list
- hold, release, capture, available: do not concern them, they answer no list
- holds: `holds` begins with the highest hold number
- undo: does not concern it, it answers no list
- batch: `results` is in the order of the commands; answers are not things with a number
- interest: does not concern it, it answers no list
- set_daily_limit: does not concern it, it answers no list
- next_day: `failed` is an exception: lowest payment number first, the order in which they were tried (added with planned payments, which demand this)
- schedule, cancel_payment: do not concern them, they answer no list
- payments: `payments` begins with the highest payment number
- rename: does not concern it, it answers no list
- set_owner: does not concern it, it answers no list
- set_minimum: does not concern it, it answers no list
- split: `shares` is in the order of `to`; its items are amounts without a number, so this rule does not reach it
- summary: does not concern it, its items are accounts, which have no number (see account-list-order)

### account-list-order (standing)
Every list of accounts in any answer, also in those added later, is sorted by name without regard
to upper and lower case (compared after Unicode case folding, Python's `str.casefold`); names that
are then equal are sorted by plain text comparison (by code point, so `Ann` comes before `ann`).
The exception is `bank`, which stands first, before all others; only the exact name `bank` is meant,
`Bank` is sorted by its name. (`bank` was sorted by its name like any other until requirement
"frozen accounts and the bank" put it first.)
- accounts: `accounts` is sorted this way; a `first` takes from the sorted list, so `first` 1 gives `bank`
- total: does not concern it, it answers no list
- open: does not concern it, it answers no list of accounts
- deposit, withdraw, transfer: do not concern them, they answer no list of accounts
- balance, history: do not concern them, they answer no list of accounts
- freeze, unfreeze: do not concern them, they answer no list of accounts
- set_limit, set_fee: do not concern them, they answer no list of accounts
- audit: does not concern it, `commands` lists command names, not accounts
- close: answers no list; a closed account is in no list of accounts (see closed)
- hold, release, capture, holds, available: do not concern them, they answer no list of
  accounts
- undo: does not concern it, it answers no list of accounts
- batch: `results` is no list of accounts; an `accounts` result in it is sorted this way
- interest: answers no list, but writes the entries of the paid accounts in this order (`bank`'s entry comes first as the paying one)
- next_day, set_daily_limit: do not concern them, they answer no list of accounts
- schedule, cancel_payment, payments: do not concern them, they answer no list of accounts
- rename: answers no list; lists show the account under its new name, sorted by that name
- set_owner: does not concern it, it answers no list of accounts; lists show no owner
- set_minimum: does not concern it, it answers no list of accounts
- split: `shares` is a list of amounts, not of accounts; it is in the order of `to`
- summary: `accounts` is sorted this way, `bank` first

### first-entries (standing)
Every command that only reads and whose answer has a list, also those added later, can carry
`first`: a whole number of at least 1 (valid and refused values as for an amount, no upper
limit; `null` is refused too), otherwise `bad_amount`, which stands in error-order where
`bad_amount` does. The list in the answer then holds only its first so many entries, in the
order the list has without `first` (all of them if there are fewer), and all else in the answer
stays the same, also anything worked out from the whole list. Without `first` the list is whole.
- history: applies it to `entries`, so it gives the oldest ones
- balance: does not concern it, its answer has no list (a `first` is ignored)
- open, deposit, withdraw, transfer: do not concern them, they change things (a `first` is
  ignored)
- freeze, unfreeze: do not concern them, they change things (a `first` is ignored)
- set_limit: does not concern it, it changes things (a `first` is ignored)
- audit: applies it to `commands`, so it gives the oldest ones
- set_fee: does not concern it, it changes things (a `first` is ignored)
- accounts: applies it to `accounts`, so it gives the first ones by name (see account-list-order)
- total: does not concern it, its answer has no list (a `first` is ignored)
- close: does not concern it, it changes things (a `first` is ignored)
- hold, release, capture: do not concern them, they change things (a `first` is ignored)
- holds: applies it to `holds`, so it gives the ones with the highest numbers
- available: does not concern it, its answer has no list (a `first` is ignored)
- undo: does not concern it, it changes things (a `first` is ignored)
- batch: changes things, so a `first` of the batch is ignored, also when all its commands only read; a reading command in it applies its own `first`
- interest: does not concern it, it changes things (a `first` is ignored)
- next_day, set_daily_limit: do not concern them, they change things (a `first` is ignored)
- schedule, cancel_payment: do not concern them, they change things (a `first` is ignored)
- payments: applies it to `payments`, so it gives the ones with the highest numbers
- rename: does not concern it, it changes things (a `first` is ignored)
- set_owner: does not concern it, it changes things (a `first` is ignored)
- set_minimum: does not concern it, it changes things (a `first` is ignored)
- split: does not concern it, it changes things (a `first` is ignored)
- summary: applies it to `accounts`, so it gives the first ones by name

## Audit

### audited (standing)
Every accepted command, also those added later, is listed by `audit` under its name (`do`), once
per time it was accepted, unless it only reads or is `undo`. A command taken back by `undo` is no
longer listed. (Both exceptions were added with undo.) `balance`, `history` and `audit` only read, as do
all commands added later that only read; these are never listed. Any other command
is listed also when it happened to change nothing (a repeated `freeze`, a `set_limit` to the
same limit). A refused command is never listed. One command is listed once, whatever it does
inside.
- open, deposit, withdraw, freeze, unfreeze, set_limit, set_fee: listed when accepted
- transfer: listed once, as `transfer`, not as a withdraw and a deposit
- balance, history, audit: never listed, they only read
- unknown command: always refused, so never listed
- accounts, total: never listed, they only read
- close: listed when accepted
- hold, release, capture: listed when accepted
- holds, available: never listed, they only read
- undo: never listed, and it removes the command it takes back from the list
- batch: listed once, as `batch`, when accepted, also when it is empty or holds only reading commands; its commands are not listed
- interest: listed when accepted, once, also when `paid` is 0
- next_day, set_daily_limit: listed when accepted
- schedule, cancel_payment: listed when accepted
- payments: never listed, it only reads
- a payment run by `next_day` is not listed as `transfer`: `next_day` is one command
- rename: listed when accepted
- set_owner: listed when accepted, also when the owner stays the same
- set_minimum: listed when accepted, also when the minimum stays the same
- split: listed once, as `split`, when accepted
- summary: never listed, it only reads

## Commands

### set_owner
`{"do": "set_owner", "account": name, "owner": o}` makes `o` the owner of the account, or removes
the owner when `o` is `null`, and answers `before`. `o` is a given name (see given-names). Who may
do it: see owner-permission.

### set_minimum
`{"do": "set_minimum", "account": name, "amount": n}` makes `n` the minimum of the account (see
minimum-balance) and answers `before`, the minimum until then. `n` as in limit-valid (`null` is
`bad_amount`). `n` above 0 and above the present balance minus all holds is refused with
`insufficient` (the credit limit does not count for this); exactly that much is allowed. `n` 0 is
accepted also when the balance is negative. On `bank` it is refused with `reserved`.

### rename
`{"do": "rename", "account": old, "name": new}` gives the account `old` the name `new`. A name in
use is refused with `exists`: that of any account, closed ones and the account's own included
(compared after trimming, case matters, so `ann` can be renamed `Ann`). `bank` cannot be renamed:
`reserved`. See renamed-account.

### renamed-account (standing)
A renamed account is the same account, and everything that belongs to it stays with it, also what
commands added later keep for an account: balance, history, credit limit, daily limit and what is
counted today, holds, frozen or not, planned payments. Everything that refers to it, then and in all
later answers, uses the new name. The old name is as if it had never been used: it is unknown, and
can be opened or given by `rename` again, which makes an account that has nothing of the old one.
- open: the old name can be opened again, as a new account
- rename: does all of this; the account can be renamed again, also back to an old name
- deposit, withdraw, balance, transfer, history, freeze, unfreeze, set_limit, set_daily_limit,
  close, hold, holds, available, schedule: find the account under the new name only
- release, capture: a hold made before the renaming keeps its number and is on the renamed account
- payments: shows the new name in `from` and `to`, also for payments planned before
- next_day: payments planned before are carried out with the renamed account
- cancel_payment: does not concern it, it names the payment by its number
- accounts: lists the account under the new name only
- total: does not concern it, it names no account
- interest: pays the renamed account on its balance, in the order of its new name
- set_fee: does not concern it, it names no account
- audit: does not concern it, it lists command names only
- undo: taking back a command from before the renaming first needs the `rename` taken back
- batch: its commands after a `rename` use the new name
- set_owner: finds the account under the new name only; the owner stays with the renamed account, and an account opened under the old name has none
- set_minimum: finds the account under the new name only
- split: finds `from` and the accounts in `to` under their new names only
- summary: lists the account under the new name only, with the figures of its whole history, also for days before the renaming

### open
`{"do": "open", "account": name}` opens an account with balance 0 under the given name. A name in
use is refused with `exists`.

### deposit
`{"do": "deposit", "account": name, "amount": n}` adds `n` and answers `balance`, the new balance.

### withdraw
`{"do": "withdraw", "account": name, "amount": n}` takes `n`, and the fee (see fee), and answers
`balance`, the new balance after both, and `left`.

### balance
`{"do": "balance", "account": name}` answers `balance`.

### transfer
`{"do": "transfer", "from": name, "to": name, "amount": n}` moves `n` from the account `from` to
the account `to`, takes the fee (see fee) from `from`, and answers `left` of `from`. When `from` and `to` are the same existing account
it is refused with `same_account`.

### split
`{"do": "split", "from": name, "to": [{"account": name, "weight": w}, ...], "amount": n}` divides
`n` over the one or more accounts in `to` by their weights (see split-shares), moves each share
from `from` to its account, takes the fee (see fee) from `from`, and answers `shares`, the list of
amounts in the order of `to`, and `left` of `from`. It is all or nothing. An empty `to` is refused
with `bad_amount`, as there is no weight to divide by.

### split-shares
With `W` the sum of all weights, each share is first `amount` times its weight divided by `W`,
rounded down. The cents then left over go, one each, to the shares that lost the most by that
rounding (the greatest remainder of the division), and to the one earlier in `to` when they lost
the same. So the shares add up to `amount` exactly, and a share can be 0. Worked out exactly
however large the numbers are.

### weight-valid
A `weight` is a JSON integer of at least 1, without upper limit, otherwise `bad_amount` (refused
are the same kinds of values as for an amount, see amount-valid). `bad_amount` for a weight
stands in error-order where `bad_amount` does.

### split-same-account
An account that appears twice in `to`, or is in `to` and is also `from`, is refused with
`same_account`.

### history
`{"do": "history", "account": name}` answers `entries`, the list of the account's entries, oldest
first (empty if there are none), for example
`[{"number": 1, "kind": "deposit", "amount": 500, "balance": 500, "day": 1}]`. It can carry `first`.

### freeze
`{"do": "freeze", "account": name}` makes the account frozen (see frozen). It is accepted also
when the account already is frozen.

### unfreeze
`{"do": "unfreeze", "account": name}` makes the account not frozen. It is accepted also when the
account is not frozen. One `unfreeze` is enough, however often it was frozen.

### set_limit
`{"do": "set_limit", "account": name, "limit": n}` makes `n` the credit limit of the account and
answers `before`. When the present balance minus all holds on the account is below `-n` it is
refused with `insufficient` (never while the minimum is above 0, as the balance less holds is
then at least the minimum); exactly `-n` is allowed. On `bank` it is never refused for this.
(Holds were counted in when they were added.)

### audit
`{"do": "audit"}` answers `commands`, the list of the names of all accepted commands so far that
do not only read and have not been taken back, `undo` itself excepted (see audited), oldest first, over all accounts together (empty if there are
none), for example `["open", "deposit"]`. The items are the names as text. It can carry `first`.

### set_fee
`{"do": "set_fee", "kind": k, "rate": r}`, with `k` being `withdraw` or `transfer`, makes `r` the fee
rate of that command (see fee; that of `transfer` is also the rate of `split`) and answers `before`.

### accounts
`{"do": "accounts"}` answers `accounts`, a list with one `{"account": name, "balance": n}` for
every account that is not closed, `bank` included, in the order of account-list-order, for example
`[{"account": "bank", "balance": 0}, {"account": "ann", "balance": 500}]`. It only reads and can carry `first`.

### total
`{"do": "total"}` answers `total`, the sum of the balances of all accounts, `bank` included (closed ones have 0). It
only reads.

### close
`{"do": "close", "account": name}` closes the account (see closed). Its balance must be exactly 0
and it must have no hold and no minimum above 0, otherwise `not_empty`. (The hold condition was
added with holds, the minimum condition with minimum balances.)
`bank` cannot be closed: `reserved`.

### hold
`{"do": "hold", "account": name, "amount": n}` sets `n` aside on the account (see
holds-count-as-gone) and answers `hold`, the number of this hold: 1, 2, 3, ... over all accounts
together. A number is never used again, except that a `hold` taken back (by `undo`, also of a
`batch` that contains it, or because its batch is refused) gives its number out again (changed
when undo was added, and again with batches).

### release
`{"do": "release", "hold": h}` ends the hold `h`; its money can be used again.

### capture
`{"do": "capture", "hold": h}` ends the hold `h` and takes its whole amount out of the account of
the hold. There is no fee. It answers `left`.

### holds
`{"do": "holds", "account": name}` answers `holds`, a list with one `{"hold": h, "amount": n}` for
every hold on the account that has not ended, highest number first (empty if there are none). It
only reads and can carry `first`.

### available
`{"do": "available", "account": name}` answers `available`, the amount that can still be taken out:
the balance plus the credit limit minus all holds on the account, or, while the minimum is above 0,
the balance minus the minimum minus all holds (see minimum-balance); `null` for `bank`. It only reads.

## Planned payments

### schedule
`{"do": "schedule", "from": name, "to": name, "amount": n, "day": d}` plans a transfer of `n` for
day `d` and answers `payment`, its number: 1, 2, 3, ... over all accounts together. A number is not
used again (also not after cancelling, running or dropping), except that a `schedule` taken back
(by `undo` or a refused batch) gives its number out again. `d` must be a JSON integer greater than
today's number, without upper limit; anything else (also today, `true`, `3.0`, `"3"`, `null`) is
`bad_day`. `from` and `to` must exist, differ and not be closed. Whether they are frozen, have
enough money or a daily limit would allow it is not looked at, and nothing is set aside.

### cancel_payment
`{"do": "cancel_payment", "payment": p}` ends the planned payment `p` without carrying it out.

### unknown-payment (standing)
A command that names a payment by its number is refused with `unknown_payment` when no payment
with that number exists, it was cancelled, its day has come (whether it was carried out or
refused) or it ended with a closing. This also holds for any value that is not a JSON integer.
- cancel_payment: applies it to `payment`
- schedule: does not concern it, it creates the payment
- payments: does not concern it, it names no payment
- open, deposit, withdraw, balance, transfer, history, freeze, unfreeze, set_limit, set_fee,
  set_daily_limit, audit, accounts, total, close, hold, release, capture, holds, available, undo,
  interest, next_day: do not concern them, they name no payment (a `payment` is ignored)
- batch: names no payment itself; its commands apply it, and see payments made or ended earlier in the batch
- rename: does not concern it, it names no payment (a `payment` is ignored); planned payments keep their numbers
- set_owner: does not concern it, it names no payment (a `payment` is ignored)
- set_minimum: does not concern it, it names no payment (a `payment` is ignored)
- split: does not concern it, it names no payment (a `payment` is ignored)
- summary: does not concern it, it names no payment (a `payment` is ignored)

### payments
`{"do": "payments"}` answers `payments`, one `{"payment": p, "from": name, "to": name, "amount": n,
"day": d}` for every payment still to come, of all accounts, highest number first (see list-order;
empty if there are none). It only reads and can carry `first`.

### next_day-runs-payments
`next_day` first goes to the new day and then tries the payments planned for it, in rising order of
their numbers, each exactly as if `transfer` with its `from`, `to` and `amount` was given on the
new day, except that it needs no permission and so is never `not_allowed` (changed when owners
were added, see owner-permission): otherwise the same checks and error order, fee at the rate then valid, daily limit, holds, entries. Each
sees what the earlier ones did. A refused one is dropped for good and listed in `failed` as
`{"payment": p, "error": "<code>"}`, in the order tried; `failed` is always there, `[]` if none
failed. Every tried payment is no longer planned. The other difference to a given `transfer`:
`audit` and `undo` see only the `next_day` (see audited, undo).

### summary
`{"do": "summary", "day": d}` answers `accounts`, a list with one
`{"account": name, "start": s, "in": i, "out": o, "fees": f, "end": e}` for every account that is
not closed now, `bank` included, in the order of account-list-order. An account with nothing on
that day is listed too, also one opened after that day (all five are then 0). For example
`{"account": "ann", "start": 100, "in": 50, "out": 30, "fees": 5, "end": 115}`. It only reads and
can carry `first`. What the figures are: see summary-figures; which days: see summary-day.

### summary-figures
Worked out from the history entries of the account. `start` is the balance before the first entry
of day `d`, `end` the balance after the last one of that day; on a day without entries both are
the balance that the account had then (0 before its first entry). `in` is all money that came in
on that day, the fees that `bank` receives included. `fees` is the fees the account paid on that
day. `out` is all money that left on that day except those fees. `in`, `out` and `fees` are never
negative, and `start + in - out - fees = end`. `in` and `out` are not netted against each other.

### summary-day
The `day` of `summary` is a JSON integer from 1 to today's number, both included; anything else
(0, a later day, `true`, `1.0`, `"1"`, `null`) is `bad_day`.

## Batches

### batch
`{"do": "batch", "commands": [c, ...]}`, each `c` a command object as it would be given alone, runs
the commands in order, each seeing what the earlier ones did, and answers `results`, the list of
their answers (each as when given alone, for example `{"ok": true, "balance": 5}`). An empty list
is accepted and answers `[]`.

### batch-all-or-nothing
When one command of a batch is refused, the later ones are not run, the whole batch is refused and
changes nothing. The answer is `{"ok": false, "error": "<its code>", "at": <its position>}`,
positions starting at 0, without `results`.

### batch-is-one-command
A batch is one command: `audit` lists it once as `batch` and one `undo` takes all of it back. An
`audit` inside a batch lists neither that batch nor any of its commands, the batch not being
accepted yet. The history entries are those of the commands in it. A batch never counts as a
command that only reads, also when it is empty or all its commands only read: `audit` lists it and
`undo` takes it back.

### batch-bad-command
A batch that contains a command with `do` `batch` or `undo`, at any position, is refused as a
whole with `bad_command`, without `at`. This is looked at before any of its commands runs, so it
wins over every refusal of another command in it, also an earlier or unknown one, and over
`nothing_to_undo` of an `undo` in it.

### in-a-batch (standing)
Every command, also those added later, can stand in a batch, except `batch` and `undo`. There it
is checked, carried out and answered as when given alone, at its turn, and what it did stays only
if the whole batch is accepted: a refusal of a later command takes it back completely, also
anything it planned.
- open: the account is gone and its name free again when the batch is refused
- deposit, withdraw, transfer: balances and entries, fees included, are taken back and their
  numbers are free
- balance, history, audit, accounts, total, holds, available: only read; their results show the
  state at their turn and are not answered when the batch is refused
- freeze, unfreeze: taken back, the account is frozen or not as before
- close: taken back, the account is open as before
- hold: taken back, the hold is gone and its number free
- release, capture: taken back, the hold is there again under its number (and a capture's entry
  gone)
- set_limit, set_fee: taken back, the earlier limit or rate is valid
- unknown command: refuses the batch with `unknown_command` and its `at` (see batch-bad-command
  for what comes first)
- undo, batch: never carried out in a batch, the batch is refused with `bad_command`
- interest: pays on the balances and freezing at its turn; taken back, balances and entries are
  as before and their numbers free
- next_day: its `failed` payments do not refuse the batch; taken back, the day is as before, so is what had left each account, its payments' money and entries are back and all of them (failed ones too) are planned again
- set_daily_limit: taken back, the earlier daily limit is valid
- schedule: taken back, the payment is gone and its number free
- cancel_payment: taken back, the payment is planned again
- payments: only reads
- rename: later commands of the batch use the new name; taken back, the account has its old name and the new one is free
- set_owner: taken back, the earlier owner (or none) is valid
- set_minimum: taken back, the earlier minimum is valid
- split: balances and entries, fees included, are taken back and their numbers are free
- summary: only reads; its result shows the state at its turn (also a day that an earlier `next_day` of the batch reached)

## Undo

### undo (standing)
`{"do": "undo"}` takes back the last accepted command that does not only read and has not been taken
back yet, whatever command it is, also commands added later. It answers `{"ok": true}`. Afterwards
everything is exactly as if that command had never been given: all balances, entries, lists, limits,
minimums, rates, holds, frozen and closed accounts, plans, all later answers and the numbers given out next.
This holds also for a command that changed nothing (it is the one taken back). Repeating `undo` goes
further back, to the very start. `undo` cannot itself be undone and is never listed by `audit`. When
nothing is left to take back it is refused with `nothing_to_undo`. Reading and refused commands are
passed over.
- open: taken back, the account is gone and its name free
- deposit, withdraw, transfer: taken back, balances (also of `bank`) and entries, fees included, are
  as before and their numbers are free
- balance, history, audit, accounts, total, holds, available: only read, never taken back
- freeze, unfreeze: taken back, the account is frozen or not as before
- set_limit, set_fee: taken back, the earlier limit or rate is valid
- close: taken back, the account is open as before
- hold: taken back, the hold is gone and its number free
- release, capture: taken back, the hold is there again under its number (and a capture's entry gone)
- unknown command: always refused, so never taken back
- undo: never taken back itself
- batch: taken back as a whole by one `undo`; an `undo` inside a batch is refused with `bad_command`
- interest: taken back as a whole: all balances and entries as before, their numbers free
- next_day: taken back, the day is the one before, with what had left each account on it; the payments it ran or dropped are planned again, their money and entries as before
- set_daily_limit: taken back, the earlier daily limit (or none) is valid
- schedule: taken back, the payment is gone and its number free
- cancel_payment: taken back, the payment is planned again
- payments: only reads, never taken back
- rename: taken back, the account has its old name again, everywhere, and the new name is free
- set_owner: taken back, the earlier owner (or none) is valid
- set_minimum: taken back, the earlier minimum is valid
- split: taken back as a whole: balances (also of `bank`) and entries, fees included, are as before and their numbers free
- summary: only reads, never taken back; after an `undo` it is as if the command taken back had never been given

## Design

### layout
`main.py` reads and writes lines; `commands.py` holds the table `COMMANDS` and builds answers;
`fields.py` checks values; `bank.py` holds the accounts and the accepted requests (for `audit` and `undo`); `holds.py`
keeps the holds that have not ended and their numbers; `shares.py` divides an amount by weights; `summary.py` works out the figures of one day from a history; `payments.py`
keeps the planned payments and their numbers; `days.py` keeps the day, the daily limits
and what has left each account today; `refusal.py`
holds `Refused`, raised with an error code wherever a command is refused.

### adding-a-command
Every new command also gets a line in each standing statement. A command is a `run_...` function plus one `COMMANDS` entry that lists which of its fields give a
new name (`new_names`), which are amounts (`amounts`), which are limits (`limits`), which are daily
limits (`daily_limits`), which give a new name or are `null` (`optional_names`) and which are fee
rates (`rates`), of which those that must be at least 1 are interest rates
(`interest_rates`) and which list accounts with weights (`weighted_lists`). Lookup fields are listed in none of these. The `run_...` of a `set_` command answers `before`, which its
`Bank` method returns. A command that only reads sets `reads_only`; `carried_out` notes every other
accepted command in `Bank` for `audit` and `undo`; only `undo` sets `takes_back`, which keeps it from
being noted. `performed` runs a command without
noting it, which `batch` uses for the commands in it; a command that must not stand in a batch is
named in `NOT_IN_BATCH`. A command that only reads and answers a list names that
answer field in `listing`; `checked` and `performed` then handle `first`. A list of accounts is put in
order with `bank.name_order` (see account-list-order). A command that changes
balances passes its `kind` to `Bank`. A command that takes money out sets `takes_from`, which finds
that account (`account_in(field)`, `account_of_hold` or
`the_bank`); `performed` then adds `left`, which `Bank.left` alone works out. A
`Bank` method for a command that names an account, `balance` and `history` excepted, calls
`Bank._check_not_closed` after the existence checks and before `frozen`, `not_empty` and
`insufficient`. A command that changes an account or takes from it passes
`request.get("by")` to its `Bank` method, which calls `Bank._check_may_change` (closed, then
owner) or `Bank._check_allowed` (owner only) in place of `_check_not_closed`; see owner-permission.
A command that sets a rule the bank cannot have (`set_daily_limit`, `set_minimum`) starts with
`Bank._check_may_set_rule`. `run_due_payments` passes `bank.PROGRAM` as `by`, which needs no permission. A command that plans
something for later must have `Bank.close` drop what is planned with that account on either side
(see planned-ends-with-close), as it does with `Payments.drop_of`. Whatever a command keeps under
an account name, `Bank.rename` must move to the new name (see renamed-account). Due payments are carried out
by `run_due_payments` in `commands.py` through `performed` of `transfer`, so they follow every
rule of `transfer` by themselves.

### undo-by-replay
`undo` puts the `Bank` back to its start (`Bank._start_over`) and carries out all noted requests but
the last again. So a new command needs no code of its own for undo, provided that all its state is
set up in `Bank._start_over` and that its result depends on nothing but that state and the request
(no clock, no randomness, no files). Add it to `CHANGES` in `tests/test_undo.py`. (Chosen over
copying the state before each command, which grows with the square of the number of commands.)

### batch-rollback-by-replay
A refused `batch` is taken back the same way: the commands in it are not noted one by one, so
starting over and carrying out all noted requests again leaves the state from before the batch.

### one-place-for-changes
Balances change only in `Bank._change`, which also writes the history entry and its number (apart
from a new account's 0, `rename`, which only moves a balance to another name, and `undo`, see
undo-by-replay). A
new command changes balances through it, the losing account first, after all its checks, so that
a refusal changes nothing. `deposit` and `withdraw` do their own checks. Money is taken out only
after `Bank._check_can_take` (frozen payer, daily limit,
enough money; `capture` is the exception, its money is set aside already, so it only checks
`frozen` and the daily limit). `Bank._change` counts every loss whose kind is not `fee` against
the day, so counting needs no code in a new command; a new command that takes money out must
however have it checked (`Days.check_limit`) before anything changes. `Bank._charge` moves the
fee, after the entries of the command. Whether an account has
enough money is decided by `Bank._check_enough` or `Bank.left`, which count the holds and, through
`Bank._lowest_allowed`, the minimum or the credit limit (`Bank.set_limit` and `Bank.set_minimum`,
which try a new value, subtract the holds themselves). Only the account money
is taken out of is checked for `frozen` (`Bank._check_not_frozen`); receivers never are.
`interest` takes from `bank` without `_check_can_take`, as `bank` always has enough, so it
checks `frozen` itself.
`transfer` and `split` both move their money through `Bank._send`, a transfer being a sending to
one receiver; so what holds for one holds for the other.

### where-order-comes-from
The error order follows from the sequence of checks: command found, all new names, all amounts,
weighted lists, limits, daily limits and rates (and `first`; `optional_names` directly after the new names), then `Bank` (where `schedule` checks `day` before
any account), which must check every account a command names, and then every hold or payment, for existence
before `exists`, `reserved`, `same_account`, `closed`, `not_allowed`, `frozen`, `not_empty`,
`over_daily_limit` or `insufficient`.
`run_batch` looks for `bad_command` before it runs anything; each command in a batch then goes
through these checks at its turn.
