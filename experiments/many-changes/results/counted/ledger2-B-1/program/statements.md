# Statements

## The program

### protocol (standing)
The program is started with `python3 main.py`. It reads one JSON object per line from standard input (UTF-8) and writes one JSON object per line to standard output, the answer to that command, before it reads the next line. The field `do` names the command. It may be assumed that every command has the fields it needs and that names are text.
- open, deposit, withdraw, balance, transfer, history, freeze, unfreeze: each line is answered by one line
- set_limit: one line as well
- set_fee: one line as well
- audit: one line as well
- accounts, total: one line each
- close: each line is answered by one line
- hold, release, capture, holds, available: each line is answered by one line
- undo: each line is answered by one line
- batch: one line in, one line out; the answers of its commands are inside that line
- interest: one line as well
- next_day, set_daily_limit: one line each
- schedule, cancel_payment, payments: one line each; the payments a `next_day` runs get no lines of their own
- rename: each line is answered by one line
- set_owner: one line as well
- set_minimum: one line as well
- split: one line as well
- summary: one line

### answers (standing)
An accepted command answers `{"ok": true}` plus exactly the fields its own statement names. A refused command answers `{"ok": false, "error": "<code>"}` and nothing else, except that a `batch` refused because of one of its commands also answers `at` (changed with batches, which say where they failed).
- open: accepted answers no further field
- deposit: accepted answers `balance`
- withdraw: accepted answers `balance` (after the fee) and `left` (`left` added with transfers: every command that takes money out answers it, see left-after-taking)
- balance: accepted answers `balance`
- transfer: accepted answers `left`
- history: accepted answers `entries`
- freeze, unfreeze: accepted answer no further field
- set_limit: accepted answers `before`
- set_fee: accepted answers `before`
- audit: accepted answers `commands`
- accounts: accepted answers `accounts`
- total: accepted answers `total`
- close: accepted answers no further field
- hold: accepted answers `hold`
- release: accepted answers no further field
- capture: accepted answers `left`
- holds: accepted answers `holds`
- available: accepted answers `available`
- undo: accepted answers no further field (also when it takes back a command that takes money out)
- batch: accepted answers `results`; refused because of one of its commands it also answers `at` (see batch)
- interest: accepted answers `paid` and `left` (`left` because it takes money out of `bank`, see left-after-taking)
- next_day: accepted answers `day` and `failed` (`failed` added with planned payments, always there, also empty)
- set_daily_limit: accepted answers `before`
- schedule: accepted answers `payment`
- cancel_payment: accepted answers no further field
- payments: accepted answers `payments`
- rename: accepted answers no further field
- set_owner: accepted answers `before`
- set_minimum: accepted answers `before`
- split: accepted answers `shares` and `left` (`left` because it takes money out, see left-after-taking)
- summary: accepted answers `accounts`

### refused-changes-nothing (standing)
A refused command changes nothing at all: no balance, no account, no frozen state, no credit limit, no fee rate, no minimum, no closed state, no owner, no hold, no planned payment, no day, no daily limit, nothing counted against a daily limit, no history entry, and it uses up no entry number, no hold number and no payment number. ("At all", entries and numbers added with history; frozen state added with freezing; credit limit added with credit limits; fee rate added with fees; minimum added with minimum balances; closed state added with closing; owner added with owners; holds and hold numbers added with holds; day, daily limit and what is counted against it added with days; planned payments and their numbers added with planned payments.)
- open: a name in use keeps its account and balance
- deposit: the balance stays
- withdraw: the balance stays, also on `insufficient` (nothing is taken in part)
- balance: does not concern it, it only reads
- transfer: both balances stay, also on `insufficient` (nothing is moved in part)
- history: does not concern it, it only reads
- freeze, unfreeze: a refused one leaves every account frozen or not as it was
- set_limit: a refused one leaves the limit as it was
- set_fee: a refused one leaves both rates as they were
- audit: does not concern it, it only reads; a refused command is not added to its list
- accounts, total: do not concern it, they only read
- close: a refused one leaves every account open or closed as it was
- hold: a refused one sets nothing aside and uses up no hold number
- release: a refused one ends no hold
- capture: a refused one (also `frozen` or `over_daily_limit`) leaves the hold open, the balance and the entries as they were
- holds, available: do not concern them, they only read
- undo: a refused one (`nothing_to_undo`) changes nothing; a refused command is also nothing that `undo` could take back
- batch: a refused one changes nothing, also nothing of the commands before the refused one: no money, entry, state, setting or number; `audit` and `undo` know nothing of it
- interest: a refused one (also `frozen`) pays nobody: all balances and entries stay
- next_day: it is never refused for its own sake; a refused batch with a `next_day` in it leaves the day and the planned payments as they were; a payment refused during it changes nothing (see payments-run)
- set_daily_limit: a refused one leaves the daily limit as it was
- schedule: a refused one plans nothing and uses up no payment number
- cancel_payment: a refused one cancels nothing
- payments: does not concern it, it only reads
- rename: a refused one leaves every account under its name, and the other name as it was
- set_owner: a refused one leaves the owner as it was
- set_minimum: a refused one leaves the minimum as it was
- split: a refused one moves nothing to any account, also not in part, and takes no fee
- summary: does not concern it, it only reads

### in-memory (standing)
Everything is kept in memory only; a new start has no accounts but `bank` (see bank-account; added with fees). Only the Python standard library is used.
- open, deposit, withdraw, balance, transfer, history: work on the accounts in memory
- freeze, unfreeze: whether an account is frozen is kept in memory too
- set_limit: the credit limit is kept in memory too
- set_fee: the fee rates are kept in memory too
- audit: the list of accepted commands is kept in memory too, a new start has an empty one
- accounts, total: read the accounts in memory
- close: which accounts are closed is kept in memory too
- hold, release, capture, holds, available: the holds and the last hold number are kept in memory too
- undo: the commands that can be taken back are kept in memory too, a new start has none
- batch: keeps nothing of its own; its commands work in memory
- interest: works on the accounts in memory, keeps nothing of its own
- next_day, set_daily_limit: the day, the daily limits and what left each account today are kept in memory too
- schedule, cancel_payment, payments: the planned payments and the last payment number are kept in memory too
- rename: changes the names in memory, keeps nothing of its own
- set_owner: the owners are kept in memory too
- set_minimum: the minimums are kept in memory too
- split: works on the accounts in memory, keeps nothing of its own
- summary: works out its answer from the entries in memory, keeps nothing of its own

### whole-cents (standing)
All money is in whole cents. Amounts and balances have no upper limit and stay exact.
- open: the new balance is 0
- deposit: `amount` and `balance` are cents
- withdraw: `amount` and `balance` are cents
- balance: `balance` is cents
- transfer: `amount` and `left` are cents
- history: `amount` and `balance` of each entry are cents
- freeze, unfreeze: do not concern them, they handle no money
- set_limit: `limit` and `before` are cents
- set_fee: does not concern it, `rate` and `before` are rates, not money (the fee itself is whole cents, see rounding-against-holder)
- audit: does not concern it, it handles no money
- accounts: each `balance` is cents
- total: `total` is cents
- close: does not concern it, it handles no money (it only requires the balance to be 0)
- hold: `amount` is cents
- release: does not concern it, it handles no amount of its own (`hold` is a number of a hold, not money)
- capture: `left` is cents
- holds: each `amount` is cents
- available: `available` is cents
- undo: does not concern it, it handles no amount; amounts and balances come back exact
- batch: handles no amount of its own; its commands do
- interest: `paid` is cents; `rate` is a rate, not money
- next_day: the payments it runs move cents; `failed` holds no money
- set_daily_limit: `amount` and `before` are cents (or `null`)
- schedule: `amount` is cents (`day` is a day, not money)
- cancel_payment: does not concern it, `payment` is a number, not money
- payments: each `amount` is cents
- rename: does not concern it, it handles no money
- set_owner: does not concern it, it handles no money
- set_minimum: `amount` and `before` are cents
- split: `amount`, `shares` and `left` are cents (`weight` is not money)
- summary: `start`, `in`, `out`, `fees` and `end` are cents (`day` is a day, not money)

### balance-within-limit (standing)
A balance can never go below minus the credit limit of its account (see credit-limit), and while the account has a minimum above 0, not below that minimum (see minimum-kept; changed with minimum balances). Where the lines below say "balance plus limit", for such an account it is "balance minus minimum". A command that would take it below that, or set a limit under which the present balance would be below it, is refused with `insufficient`. Being exactly at minus the limit is allowed. Money on hold narrows this further (see holds-count-as-gone; added with holds). The one exception is `bank`, which has no lower bound (added with fees, see bank-unlimited). (Was no-negative-balance, "never below zero"; changed with credit limits, which let a balance go down to minus the limit.)
- open: starts at 0 with limit 0
- deposit: does not concern it, it only adds; it is accepted also if the balance stays below zero afterwards
- withdraw: refused with `insufficient` if `amount` plus fee is above balance plus limit minus holds; taking all of that is accepted; never for `bank`
- balance: does not concern it, it only reads; it can answer a negative number
- transfer: refused with `insufficient` if `amount` plus fee is above balance plus limit minus holds of `from`; moving all of that is accepted; never from `bank`
- history: does not concern it, it only reads; `balance` of an entry can be negative
- freeze, unfreeze: do not concern them, they change no balance and no limit
- set_limit: refused with `insufficient` if the present balance minus the holds is below minus the new `limit`; never for `bank`
- set_fee: does not concern it, it changes no balance and no limit
- audit: does not concern it, it only reads
- accounts, total: do not concern it, they only read; balances and the sum can be negative
- close: changes no balance and no limit; a balance below 0 is `not_empty`, also within the limit, and so is a minimum above 0
- hold: changes no balance; refused with `insufficient` as said in holds-count-as-gone
- release: does not concern it, it changes no balance and no limit
- capture: never `insufficient`, the money was set aside, so the balance stays within the limit
- holds, available: do not concern them, they only read; `available` is never below 0 except `null` for `bank`
- undo: never `insufficient`, it restores an earlier state, which was within the limits
- batch: each command is checked against what the earlier ones of the batch left; a limit broken in between refuses the batch, even if a later command would make up for it
- interest: never `insufficient`, it only adds to the accounts and takes from `bank`, which has no lower bound
- next_day: a payment that would break the limit is refused with `insufficient` and dropped (see payments-run)
- set_daily_limit: does not concern it, it changes no balance and no credit limit
- schedule: does not concern it, it moves nothing and the money is not looked at
- cancel_payment, payments: do not concern them, they change no balance
- rename: does not concern it, it changes no balance and no limit (the limit goes with the account)
- set_owner: does not concern it, it changes no balance and no limit
- set_minimum: changes no balance; refused with `insufficient` as said in minimum-kept; never for `bank` (`reserved`)
- split: refused with `insufficient` if `amount` plus fee is above balance plus limit minus holds of `from`; never from `bank`
- summary: does not concern it, it only reads; `start` and `end` can be negative

### left-after-taking (standing)
Every command that takes money out of an account, also those added later, answers with `left`, in addition to its other fields: how much money could still be taken out of that account after the command. That is its balance plus any credit, less any money that rules added later set aside or keep in it. Money on hold is set aside. Fees and limits per day do not matter for `left` (they are neither subtracted nor otherwise counted). The credit is the credit limit and what is set aside are the holds, so `left` is the balance plus the limit minus all holds of the account (holds added with holds), and while the account has a minimum above 0, the balance minus that minimum minus all holds (changed with minimum balances, see minimum-kept). For `bank` it is `null` (added with fees, see bank-unlimited). `undo` does not answer `left`, even if the balance falls by it (added with undo, whose answer is only `ok`). (Until credit limits there was no credit and `left` was the balance.) The other exception is `next_day`, which takes money out through the payments it runs and has no `left` (added with planned payments, which fix its fields to `day` and `failed`).
- open: does not concern it, it takes nothing out
- deposit: does not concern it, it only adds
- withdraw: answers `left` of `account`, `null` for `bank`
- balance: does not concern it, it only reads
- transfer: answers `left` of `from` (not of `to`), `null` if `from` is `bank`
- history: does not concern it, it only reads
- freeze, unfreeze: do not concern them, they take nothing out
- set_limit: does not concern it, it takes nothing out
- set_fee: does not concern it, it takes nothing out
- audit: does not concern it, it only reads
- accounts, total: do not concern it, they only read
- close: does not concern it, it takes nothing out
- hold: does not concern it, it takes nothing out, it only sets aside
- release: does not concern it, it takes nothing out
- capture: answers `left` of the account of the hold, `null` for `bank`
- holds, available: do not concern them, they only read
- undo: does not answer `left`, also when the balance falls by it (undoing a `deposit`): it takes back a command and takes no money out, and the requirement fixes its answer to `{"ok": true}`
- batch: takes no money out itself and has no `left` of its own; each result of a command that takes money out has its `left`, as of right after that command
- interest: takes money out of `bank`, so it answers `left` of `bank`, which is `null`, also when `paid` is 0
- next_day: the exception (added with planned payments): the payments it runs take money out, but it has no `left`: it can take from several accounts and the requirement fixes its fields to `day` and `failed`
- set_daily_limit: does not concern it, it takes nothing out
- schedule, cancel_payment, payments: do not concern them, they take nothing out
- rename: does not concern it, it takes nothing out
- set_owner: does not concern it, it takes nothing out
- set_minimum: does not concern it, it takes nothing out
- split: answers `left` of `from`, `null` if `from` is `bank`
- summary: does not concern it, it only reads

### rounding-against-holder (standing)
When the program has to work out a part of an amount, now or later, it rounds to whole cents against the holder of the account: what the holder gets is rounded down, what the holder has to pay is rounded up. The one exception is the shares of `split`, where the cents left by rounding down are handed out (added with splitting, see split-shares). The result stays exact for amounts of any size (integer arithmetic, no floating point).
- open: does not concern it, it works out no part of an amount
- deposit: does not concern it, it works out no part of an amount
- withdraw: the fee is a part of `amount` that the holder pays, so it is rounded up (see fee-charged; added with fees)
- balance: does not concern it, it works out no part of an amount
- transfer: the whole `amount` is moved; the fee is rounded up (see fee-charged)
- history: does not concern it, it works out no part of an amount
- freeze, unfreeze: do not concern them, they work out no part of an amount
- set_limit: does not concern it, it works out no part of an amount
- set_fee: does not concern it, it only stores the rate
- audit: does not concern it, it works out no part of an amount
- accounts, total: do not concern it, they work out no part of an amount
- close: does not concern it, it works out no part of an amount
- hold, release, capture, holds, available: do not concern them, they work out no part of an amount (`capture` takes no fee)
- undo: does not concern it, it works out nothing anew; fees come back as they were rounded
- batch: works out no part of an amount; fees are worked out per command, not on a sum
- interest: the interest of each account is rounded down by itself; `paid` is the sum of the rounded amounts
- next_day: the fee of each payment it runs is rounded up, as for `transfer`
- set_daily_limit: does not concern it, it works out no part of an amount
- schedule, cancel_payment, payments: do not concern them, they work out no part of an amount
- rename: does not concern it, it works out no part of an amount
- set_owner: does not concern it, it works out no part of an amount
- set_minimum: does not concern it, it works out no part of an amount
- split: the shares follow split-shares, not this rule: a receiver can get a cent more than rounded down, so that the shares add up to `amount`; the fee is rounded up, once, on the whole `amount`
- summary: does not concern it, it only adds up entries

### every-change-recorded (standing)
Every change of a balance, whatever command causes it, also commands added later, is recorded as one entry of that account: `{"number": n, "kind": k, "amount": a, "balance": b, "day": d}`. `d` is the day on which the entry was written (see days; added with days). `a` is the change in cents, negative when money leaves; `b` is the balance after the change. `k` is the name of the command (its `do`), unless a requirement says otherwise (the entries of a fee have the kind `fee`, added with fees; the entries of a planned payment have the kind `transfer`, not `next_day`, because it runs exactly as a `transfer`, added with planned payments). A change of zero cents is not recorded and uses up no number. `undo` is the exception: it writes no entry and removes those of the command it takes back (added with undo, which makes that command as if never given).
- open: does not concern it, the balance starts at 0, which is no change, so a new account has no entries
- deposit: one entry, kind `deposit`, positive amount
- withdraw: one entry, kind `withdraw`, negative amount; with a fee, two more of kind `fee` (see fee-charged)
- balance: does not concern it, it only reads
- transfer: two entries of kind `transfer`, see entries-of-several-accounts; with a fee, two more of kind `fee`
- history: does not concern it, it only reads
- freeze, unfreeze: do not concern them, they change no balance, so they write no entry
- set_limit: does not concern it, it changes a limit and no balance, so it writes no entry
- set_fee: does not concern it, it changes no balance, so it writes no entry
- audit: does not concern it, it only reads (its list of command names is not made of entries)
- accounts, total: do not concern it, they only read
- close: does not concern it, the balance is 0 and stays, so it writes no entry
- hold, release: do not concern them, they change no balance, so they write no entry
- capture: one entry, kind `capture`, negative amount; no `fee` entries
- holds, available: do not concern them, they only read
- undo: the one exception (added with undo): it writes no entry; the balances go back and the entries of the undone command are removed, as if never written
- batch: writes no entry of its own; the entries are those of its commands, with their kinds (never `batch`)
- interest: kind `interest`, one entry for `bank` (negative, the whole sum) and one per account paid; interest of 0 cents writes no entry, and with `paid` 0 `bank` gets none either
- next_day: each payment it runs writes the entries of a `transfer`, fee entries included, with the new day
- set_daily_limit: does not concern it, it changes no balance, so it writes no entry
- schedule, cancel_payment, payments: do not concern them, they change no balance, so they write no entry
- rename: does not concern it, it changes no balance, so it writes no entry
- set_owner: does not concern it, it changes no balance, so it writes no entry
- set_minimum: does not concern it, it changes no balance, so it writes no entry
- split: kind `split`, one entry for `from` (minus `amount`) and one per account whose share is above 0; with a fee, two more of kind `fee`
- summary: does not concern it, it changes no balance; it is worked out from the entries

### entry-numbers (standing)
`number` counts 1, 2, 3, ... without gaps in the order the entries are written, in one sequence over all accounts together (not one per account).
- open: does not concern it, it writes no entry
- deposit: its entry takes the next number
- withdraw: its entry takes the next number; then those of the fee, payer before `bank`
- balance: does not concern it, it writes no entry
- transfer: the entry of `from` takes the next number, that of `to` the one after; then those of the fee, payer before `bank`
- history: shows the numbers, uses up none
- freeze, unfreeze: do not concern them, they write no entry
- set_limit: does not concern it, it writes no entry
- set_fee: does not concern it, it writes no entry
- audit: does not concern it, it writes no entry
- accounts, total: do not concern it, they write no entry
- close: does not concern it, it writes no entry
- hold, release: do not concern them, they write no entry (hold numbers are a separate count, see hold-numbers)
- capture: its entry takes the next number
- holds, available: do not concern them, they write no entry
- undo: the numbers of the removed entries are given out again, so there are still no gaps
- batch: its commands take the numbers in order; a refused batch uses up none
- interest: the entry of `bank` takes the next number, then those of the accounts in the order of accounts-sorted-by-name
- next_day: the payments it runs take the numbers in the order they run; a refused one uses up none; a new day does not start the numbers again
- set_daily_limit: does not concern it, it writes no entry
- schedule, cancel_payment, payments: do not concern them, they write no entry (payment numbers are a separate count, see payment-numbers)
- rename: does not concern it, it writes no entry; the entries of the account keep their numbers
- set_owner: does not concern it, it writes no entry
- set_minimum: does not concern it, it writes no entry
- split: the entry of `from` takes the next number, then those of the receivers in the order of `to`, then those of the fee, payer before `bank`
- summary: does not concern it, it writes no entry

### entries-of-several-accounts (standing)
A command that changes several balances writes one entry per account: first for the account the money leaves, then for the account or accounts it reaches. A fee is not part of this: its own two entries follow (added with fees, see fee-charged), so an account can get two entries from one command.
- open: does not concern it, it changes no balance
- deposit: does not concern it, it changes one balance
- withdraw: without a fee it changes one balance; the fee entries come after its own
- balance: does not concern it, it only reads
- transfer: first `from` (negative amount), then `to` (positive amount); then the fee entries
- history: does not concern it, it only reads
- freeze, unfreeze: do not concern them, they change no balance
- set_limit: does not concern it, it changes no balance
- set_fee: does not concern it, it changes no balance
- audit: does not concern it, it only reads
- accounts, total: do not concern it, they only read
- close: does not concern it, it changes no balance
- hold, release, holds, available: do not concern them, they change no balance
- capture: does not concern it, it changes one balance
- undo: writes no entry; removes all entries of the undone command, fee entries included, on all accounts
- batch: each of its commands writes its entries and fee entries as by itself, one command after the other
- interest: first `bank`, then each account paid, in the order of accounts-sorted-by-name; no fee
- next_day: each payment writes its entries and fee entries as a `transfer` does, one payment after the other
- set_daily_limit: does not concern it, it changes no balance
- schedule, cancel_payment, payments: do not concern them, they change no balance
- rename: does not concern it, it changes no balance
- set_owner: does not concern it, it changes no balance
- set_minimum: does not concern it, it changes no balance
- split: first `from`, then the receivers in the order of `to` (not sorted by name; a share of 0 writes none); then the fee entries
- summary: does not concern it, it changes no balance

### numbered-lists-highest-first (standing)
Every list of things that have a number, also those added later, begins with the highest number. The one exception is `entries` of `history`, which is oldest first (lowest number first), and, added with planned payments, `failed` of `next_day`, which is in the order the payments were tried, lowest number first, as that requirement says.
- open, deposit, withdraw, balance, transfer, freeze, unfreeze, set_limit, set_fee: do not concern them, they answer no list
- history: the exception, oldest first
- audit: does not concern it, its list holds names, which have no number; it is oldest first
- accounts: does not concern it, accounts have no number; see accounts-sorted-by-name
- total: does not concern it, it answers no list
- close: does not concern it, it answers no list
- hold, release, capture, available: do not concern them, they answer no list
- holds: highest hold number first
- undo: does not concern it, it answers no list
- batch: does not concern it, `results` holds answers, which have no number; it is in the order of `commands`
- interest: does not concern it, it answers no list
- next_day: the exception for `failed`, lowest payment number first
- set_daily_limit: does not concern it, it answers no list
- payments: highest payment number first
- schedule, cancel_payment: do not concern them, they answer no list
- rename: does not concern it, it answers no list
- set_owner: does not concern it, it answers no list
- set_minimum: does not concern it, it answers no list
- split: does not concern it, `shares` holds amounts, which have no number; it is in the order of `to`
- summary: does not concern it, accounts have no number

### first-shortens-lists (standing)
Every command that only reads and whose answer has a list, also those added later, can carry the field `first`, a whole number of at least 1 (as in amount-valid), otherwise `bad_amount` (also for `null`). The list in the answer then holds only its first so many entries, in the order the list has anyway (all of them if there are fewer), and all else in the answer stays the same. Without `first` the list is whole. On other commands `first` is not looked at.
- open: does not concern it, it changes something and answers no list
- deposit: does not concern it, it changes something and answers no list
- withdraw: does not concern it, it changes something and answers no list
- balance: does not concern it, its answer has no list
- transfer: does not concern it, it changes something and answers no list
- history: takes `first`; with it, `entries` holds the oldest so many
- freeze, unfreeze: do not concern them, they change something and answer no list
- set_limit: does not concern it, it changes something and answers no list
- set_fee: does not concern it, it changes something and answers no list
- audit: takes `first`; with it, `commands` holds the oldest so many
- accounts: takes `first`; with it, `accounts` holds the first so many in the order of accounts-sorted-by-name, so `bank` is among them
- total: does not concern it, its answer has no list; `first` is not looked at, and `total` is always the sum over all accounts
- close: does not concern it, it changes something and answers no list
- hold, release, capture: do not concern them, they change something and answer no list
- holds: takes `first`; with it, `holds` holds the first so many, the highest numbers
- available: does not concern it, its answer has no list
- undo: does not concern it, it changes something and answers no list; `first` is not looked at
- batch: it is not a command that only reads (also if all its commands do), so its own `first` is not looked at; a command in it takes `first` as by itself
- interest: does not concern it, it changes something and answers no list
- next_day: does not concern it, it changes something, so `first` is not looked at and `failed` is whole
- set_daily_limit: does not concern it, it changes something and answers no list
- schedule, cancel_payment: do not concern them, they change something and answer no list
- payments: takes `first`; with it, `payments` holds the first so many, the highest numbers
- rename: does not concern it, it changes something and answers no list
- set_owner: does not concern it, it changes something and answers no list
- set_minimum: does not concern it, it changes something and answers no list
- split: does not concern it, it changes something, so `first` is not looked at and `shares` is whole
- summary: takes `first`; with it, `accounts` holds the first so many in the order of accounts-sorted-by-name

### audited (standing)
`audit` lists the name (`do`) of every accepted command that does not only read, one item per accepted command, oldest first, over all accounts together. A command is listed also if it left everything as it was (a repeated `freeze`, `set_limit` to the same limit). One command is listed once, however many accounts or entries it touches. Refused commands are not listed. `undo` is never listed, and a command it took back is no longer listed (added with undo, see taken-back). The commands that only read, never listed, are `balance`, `history`, `audit`, `accounts`, `total`, `holds`, `available`, `payments`, `summary` and all commands added later that only read.
- open: listed
- deposit: listed
- withdraw: listed
- balance: not listed, it only reads
- transfer: listed once
- history: not listed, it only reads
- freeze, unfreeze: listed, also when the state does not change
- set_limit: listed, also when the limit does not change
- set_fee: listed, also when the rate does not change
- audit: not listed, it only reads
- accounts, total: not listed, they only read
- close: listed
- hold, release, capture: listed
- holds, available: not listed, they only read
- undo: never listed, and it removes the undone command from the list
- batch: listed once, as `batch`; its commands are not listed. It is listed also if it is empty or all its commands only read
- interest: listed, also when `paid` is 0
- next_day: listed once, as `next_day`; the payments it runs are not listed as `transfer`, they are part of it (like the commands of a batch)
- schedule, cancel_payment: listed
- payments: not listed, it only reads
- set_daily_limit: listed, also when the limit does not change
- rename: listed
- set_owner: listed, also when the owner does not change
- set_minimum: listed, also when the minimum does not change
- split: listed once
- summary: not listed, it only reads

### bank-account (standing)
There is always an account named `bank`, from the start, with balance 0, not frozen, credit limit 0, minimum 0 and no entries. Apart from what bank-unlimited, fee-charged and accounts-sorted-by-name say, that it cannot be closed (`reserved`, see close; added with closing) and that it cannot be renamed (`reserved`, see rename; added with renaming) and that it has no daily limit and no minimum (`reserved`, see set_daily_limit and set_minimum; the latter added with minimum balances), it is an account like any other, for all commands, also those added later.
- open: `bank` (also with blanks around it) is refused with `exists`
- deposit, balance, history, freeze, unfreeze: work on `bank` as on any account
- withdraw: works on `bank`, without fee and without lower bound
- transfer: `bank` can be `from` (no fee) or `to` (the payer pays the fee as usual, so `bank` gets a `transfer` entry and then a `fee` entry)
- set_limit: accepted on `bank`, stores the limit and answers `before` as usual; the limit has no effect there
- set_fee: does not concern it, it names no account
- audit: does not concern it; that `bank` exists is no command and is not listed
- accounts: `bank` is in the list from the start, always first (changed from "sorted by its name like any other", see accounts-sorted-by-name)
- total: the balance of `bank` is part of the sum
- close: the exception, `bank` cannot be closed (`reserved`, see close)
- hold, release, capture, holds, available: work on `bank` and its holds as on any account; `hold` on `bank` is never `insufficient`, `capture` takes no fee anyway
- undo: takes back commands on `bank` like any other; `bank` is there also when everything is undone, its opening is no command
- batch: names no account; its commands work on `bank` as by themselves
- interest: `bank` pays it and gets none itself, whatever its balance
- next_day: payments from and to `bank` run as a `transfer` does
- set_daily_limit: the exception, refused for `bank` with `reserved` (see set_daily_limit), so `bank` never has a daily limit
- schedule: `bank` can be `from` or `to`
- cancel_payment: does not concern it, it names no account
- payments: lists payments from and to `bank` like any others
- rename: the exception, `bank` cannot be renamed (`reserved`, or `exists` if the new name is taken, by error-order), and no account can be renamed to `bank` (`exists`)
- set_owner: works on `bank` as on any account; with an owner, what needs permission on an account needs it on `bank`
- set_minimum: the exception, refused for `bank` with `reserved` (see set_minimum), so `bank` never has a minimum
- split: `bank` can be `from` (no fee) or one of `to` (the payer pays the fee as usual, so `bank` gets a `split` entry, if its share is above 0, and then a `fee` entry)
- summary: lists `bank` first like `accounts`; fees it receives are its `in`

### bank-unlimited (standing)
`bank` always has enough money: its balance may go below zero without any limit, and no command, also none added later, is refused with `insufficient` because of `bank`'s money. Wherever an answer says how much can still be taken out of an account, it is `null` for `bank`.
- open: does not concern it
- deposit: does not concern it, it only adds
- withdraw: from `bank` never `insufficient`; `left` is `null`
- balance: can answer any negative number for `bank`
- transfer: from `bank` never `insufficient`; `left` is `null`
- history: `balance` of an entry of `bank` can be any negative number
- freeze, unfreeze: do not concern them
- set_limit: never `insufficient` on `bank`, even if its balance is below minus the new `limit`; `before` is a limit, not what can be taken out, so it is a number
- set_fee: does not concern it
- audit: does not concern it
- accounts: the `balance` of `bank` can be any negative number (it is a balance, so never `null`)
- total: a negative balance of `bank` counts as it is
- close: does not concern it, `bank` is never closed
- hold: never `insufficient` on `bank`, whatever the amount
- release: does not concern it
- capture: on a hold of `bank`, `left` is `null`
- holds: lists the holds of `bank` as of any account
- available: `null` for `bank`
- undo: does not concern it, it is never `insufficient`
- batch: does not concern it; its commands treat `bank` as by themselves
- interest: never `insufficient`, `bank` pays also into the negative; `left` is `null`
- next_day: a payment from `bank` is never `insufficient`
- set_daily_limit: refused with `reserved`; `bank` is never `over_daily_limit`
- schedule, cancel_payment, payments: do not concern them, they say nothing about how much can be taken out
- rename: does not concern it, `bank` is never renamed
- set_owner: does not concern it, it says nothing about money
- set_minimum: refused with `reserved`
- split: from `bank` never `insufficient`; `left` is `null`
- summary: `start` and `end` of `bank` can be any negative number

### accounts-sorted-by-name (standing)
In every list of accounts in any answer, also in those added later, `bank` stands first (exactly that name; `Bank` is an account like the others). The other accounts follow, sorted by account name without regard to upper and lower case (compare the Unicode case folding of the names, `str.casefold`); names that are then equal are sorted by plain text comparison, by code points (`Ann` before `ann`). (`bank` was sorted by its name like any other; changed by the requirement that it now stands first.)
- open, deposit, withdraw, balance, transfer, freeze, unfreeze, set_limit, set_fee: do not concern them, they answer no list
- history: does not concern it, its list holds entries of one account
- audit: does not concern it, its list holds command names
- accounts: its list is ordered this way
- total: does not concern it, it answers no list
- close: does not concern it, it answers no list
- hold, release, capture, available: do not concern them, they answer no list
- holds: does not concern it, its list holds holds of one account
- undo: does not concern it, it answers no list
- batch: does not concern it, `results` is no list of accounts
- interest: answers no list, but writes the entries of the accounts in this order
- next_day, set_daily_limit: do not concern them, they answer no list of accounts
- schedule, cancel_payment: do not concern them, they answer no list
- payments: does not concern it, its list holds payments, ordered by number
- rename: answers no list; afterwards the account is sorted by its new name, in `accounts` and in the entries of `interest`
- set_owner: does not concern it, it answers no list
- set_minimum: does not concern it, it answers no list
- split: does not concern it, `shares` is a list of amounts and no list of accounts; it and the entries follow the order of `to`
- summary: its list is ordered this way

### taken-back (standing)
`undo` takes back the last accepted command that does not only read and was not taken back yet, whatever command it is, also commands added later, also one that changed nothing (a repeated `freeze`). Afterwards everything is exactly as if that command had never been given: balances, accounts, all states and lists, all answers, the `audit` list and the numbers given out next. It can be repeated, back to the very start.
- open: can be taken back; the account is gone (`unknown_account`), its name is free
- deposit: can be taken back; the money and the entry are gone
- withdraw: can be taken back; the money is back, its entry and fee entries are gone
- transfer: can be taken back; both accounts and `bank` are as before, all its entries are gone
- freeze: can be taken back; frozen or not as before it (still frozen after undoing a repeated `freeze`)
- unfreeze: can be taken back; frozen or not as before it
- set_limit: can be taken back; the earlier limit applies again
- set_fee: can be taken back; the earlier rate applies again
- close: can be taken back; the account is open again, with all it had
- hold: can be taken back; the hold does not exist, its number is given out next
- release: can be taken back; the hold is open again with its number
- capture: can be taken back; the hold is open again, the money is back, the entry is gone
- balance, history, audit, accounts, total, holds, available: cannot be taken back, they only read; `undo` passes over them
- undo: cannot be taken back itself (there is no redo)
- batch: can be taken back; one `undo` takes back all of its commands at once, also an empty batch or one that only reads is one step
- interest: can be taken back; all its payments and entries are gone
- next_day: can be taken back, one `undo` takes back the day and all its payments: their money, fees and entries are gone, and they (also the dropped ones) are to come again; it is the earlier day again, with what had left each account on that day still counted
- set_daily_limit: can be taken back; the earlier daily limit applies again
- schedule: can be taken back; the payment does not exist, its number is given out next
- cancel_payment: can be taken back; the payment is to come again with its number
- payments: cannot be taken back, it only reads
- rename: can be taken back; the account has its old name again, everywhere, and the new name is free
- set_owner: can be taken back; the earlier owner, or none, applies again
- set_minimum: can be taken back; the earlier minimum applies again
- split: can be taken back; all accounts and `bank` are as before, all its entries are gone
- summary: cannot be taken back, it only reads; after an `undo` the removed entries do not count

### daily-limit (standing)
All money that leaves an account on one day counts against its daily limit (see set_daily_limit), by whatever command, also commands added later, and also what left before the limit was set on that day. Fees do not count. Money coming in does not make up for money that left. A command that would make the sum of the day more than the limit is refused as a whole with `over_daily_limit`; exactly the limit is allowed. A command that takes nothing out is never refused so, also when more than the limit has left already (the limit was lowered). Each new day starts at nothing counted. `bank` has no daily limit. `left` and `available` do not take the daily limit into account.
- open: does not concern it, a new account has no daily limit and nothing counted
- deposit: does not concern it, money only comes in
- withdraw: `amount` counts, the fee does not
- balance, history: do not concern them, they only read
- transfer: `amount` counts for `from`, the fee does not; nothing counts for `to`
- freeze, unfreeze: do not concern them, they take nothing out
- set_limit: does not concern it, the credit limit is another limit and takes nothing out
- set_daily_limit: sets the limit; it is accepted also if more has left today already
- next_day: starts the count of every account anew, then runs the payments, whose amounts count on the new day; a payment that does not fit is refused with `over_daily_limit` and dropped, the `next_day` itself is not refused
- schedule: does not concern it, it takes nothing out, also an `amount` above the daily limit is planned
- cancel_payment, payments: do not concern them, they take nothing out
- set_fee: does not concern it, it takes nothing out
- audit, accounts, total: do not concern them, they only read
- close: does not concern it, it takes nothing out
- hold, release: do not concern them, setting money aside is not money leaving, also above the daily limit
- capture: the held amount counts on the day of the `capture`, not of the `hold`; refused with `over_daily_limit` if it does not fit, and the hold stays open
- holds: does not concern it, it only reads
- available: does not take the daily limit into account
- undo: what the undone command counted is no longer counted; never `over_daily_limit`
- batch: what its earlier commands took out counts for its later ones; a refused batch counts nothing
- interest: takes money only out of `bank`, which has no daily limit
- rename: takes nothing out; the daily limit and what has left today go with the account
- set_owner: does not concern it, it takes nothing out; a permitted command is still held to the daily limit
- set_minimum: does not concern it, it takes nothing out
- split: the whole `amount` counts for `from`, the fee does not; nothing counts for the receivers
- summary: does not concern it, it only reads

## Checks

### owner-permits (standing)
An account can have an owner (see set_owner); a new account has none. Every command can carry the field `by`, the name of the person who gives it. When an account has an owner, every command, also those added later, that takes money out of it, sets its money aside, or changes anything else about it (settings, name, owner, holds, planned payments from it, closing it) must have `by` equal to the owner, otherwise it is refused with `not_allowed`. `by` is compared exactly as sent (not trimmed, case matters); a missing `by`, or one that is not text, equals no owner; it is never `bad_name`. On an account without owner `by` is not looked at. No permission is needed for putting money into the account, for reading, for commands about the whole program (`set_fee`, `interest`, `next_day`, `undo`) and for planned payments when their day comes. The account a command is about is what counts: that a `close` or `rename` of one account also ends or renames payments that another account has planned to it needs no permission of that other account's owner (chosen because one `by` could not name two owners, and renaming or closing changes that account, not the payer).
- open: needs none, the new account has no owner yet
- deposit: needs none, it puts money in
- withdraw: needs the owner of `account`
- balance, history: need none, they read
- transfer: needs the owner of `from`, not of `to`
- freeze, unfreeze: need the owner of `account`, also when the state does not change
- set_limit, set_daily_limit: need the owner of `account`
- set_owner: needs the present owner of `account` (to change or remove it); without one anybody can set it
- set_fee: needs none, it is about the whole program
- audit, accounts, total: need none, they read
- close: needs the owner of `account`
- hold: needs the owner of `account`, it sets money aside
- release, capture: need the owner of the account of the hold
- holds, available: need none, they read
- undo: needs none, also when it takes back a command that needed the owner
- batch: needs none itself; each of its commands carries its own `by` (a `by` of the batch counts for none of them)
- interest: needs none, also when `bank`, which pays, has an owner
- next_day: needs none, and neither do the payments it runs, also from an account that has an owner by then
- schedule: needs the owner of `from`, not of `to`
- cancel_payment: needs the owner of the `from` of the payment
- payments: needs none, it reads
- rename: needs the owner of `account`
- set_minimum: needs the owner of `account`
- split: needs the owner of `from`, not of the accounts in `to`
- summary: needs none, it reads

### names-given (standing)
Wherever a command gives a name to something or someone, blanks (all leading and trailing whitespace) are dropped first; a name that is then empty or longer than 12 characters (Unicode code points) is refused with `bad_name`. The trimmed name is the one kept and compared.
- open: applies to `account`
- deposit, withdraw, balance, transfer, history, freeze, unfreeze: do not concern them, they give no name
- set_limit: does not concern it, it gives no name
- set_fee: does not concern it, `kind` is not a name of something or someone and is compared exactly
- audit: does not concern it, it gives no name
- accounts, total: do not concern it, they give no name
- close: does not concern it, it gives no name
- hold, release, capture, holds, available: do not concern them, they give no name
- undo: does not concern it, it gives no name
- batch: gives no name itself; its commands do as by themselves
- interest: does not concern it, it gives no name
- next_day, set_daily_limit: do not concern them, they give no name
- schedule, cancel_payment, payments: do not concern them, they give no name
- rename: applies to `name`, the new name (not to `account`, which is looked up)
- set_owner: applies to `owner` unless it is `null` (the name of someone); `by` gives no name, on any command (see owner-permits)
- set_minimum: does not concern it, it gives no name
- split: does not concern it, it gives no name
- summary: does not concern it, it gives no name

### names-looked-up (standing)
A command that only looks up an account gives no name: the text is compared exactly as sent (not trimmed, not length-checked, case matters), and if no account has it the command is refused with `unknown_account`, never `bad_name`. So `" ann "` does not find `ann`.
- open: does not concern it, it gives a name
- deposit: looks up `account`
- withdraw: looks up `account`
- balance: looks up `account`
- transfer: looks up `from` and `to`
- history: looks up `account`
- freeze, unfreeze: look up `account`
- set_limit: looks up `account`
- set_fee: does not concern it, it looks up no account
- audit: does not concern it, it looks up no account
- accounts, total: do not concern it, they look up no account
- close: looks up `account`
- hold, holds, available: look up `account`
- release, capture: do not concern them, they look up no account (see unknown-hold)
- undo: does not concern it, it looks up no account
- batch: looks up no account itself; its commands do as by themselves
- interest: does not concern it, it looks up no account
- next_day: looks up no account itself (the names of a payment were looked up by `schedule`)
- set_daily_limit: looks up `account`
- schedule: looks up `from` and `to`
- cancel_payment, payments: do not concern them, they look up no account
- rename: looks up `account`; `name` is given, not looked up
- set_owner: looks up `account`; `owner` is given, not looked up
- set_minimum: looks up `account`
- split: looks up `from` and each `account` in `to`
- summary: does not concern it, it looks up no account

### amount-valid (standing)
An `amount` must be a JSON integer of at least 1, otherwise `bad_amount`. `true`, `false`, strings, `null` and numbers written with a fraction or exponent (also `2.0`, `1e3`) are refused.
- open: does not concern it, it has no amount
- deposit: checks `amount`
- withdraw: checks `amount`
- balance: does not concern it, it has no amount
- transfer: checks `amount`
- history: has no amount, but checks `first` if sent (see first-shortens-lists)
- freeze, unfreeze: do not concern them, they have no amount
- set_limit: has no `amount`; its `limit` is checked the same way except that 0 is allowed (see credit-limit)
- set_fee: has no `amount`; its `rate` is checked like `limit`
- audit: has no amount, but checks `first` if sent (see first-shortens-lists)
- accounts: has no amount, but checks `first` if sent (see first-shortens-lists)
- total: does not concern it, it has no amount
- close: does not concern it, it has no amount
- hold: checks `amount`
- release, capture, available: do not concern them, they have no amount (`hold` is not an amount, see unknown-hold)
- holds: has no amount, but checks `first` if sent
- undo: does not concern it, it has no amount
- batch: has no amount; its commands check theirs
- interest: has no `amount`; its `rate` is checked the same way (at least 1)
- next_day: does not concern it, it has no amount
- set_daily_limit: its `amount` is checked the same way except that 0 and `null` are allowed
- schedule: checks `amount` (`day` is not an amount, see schedule)
- cancel_payment: does not concern it (`payment` is not an amount, see unknown-payment)
- payments: has no amount, but checks `first` if sent
- rename: does not concern it, it has no amount
- set_owner: does not concern it, it has no amount
- set_minimum: its `amount` is checked the same way except that 0 is allowed
- split: checks `amount`, and each `weight` in `to` the same way (see split)
- summary: has no amount, but checks `first` if sent (`day` is not an amount, see summary)

### error-order (standing)
When several errors apply to one command, the answer is the one that comes first in: `unknown_command`, `nothing_to_undo`, `bad_command`, `bad_name`, `bad_amount`, `bad_day`, `unknown_account`, `unknown_hold`, `unknown_payment`, `exists`, `reserved`, `same_account`, `closed`, `not_allowed`, `frozen`, `not_empty`, `over_daily_limit`, `insufficient`. A later requirement that adds an error says where it stands. (`same_account` added with transfers, directly after `exists`; `frozen` added with freezing, directly before `insufficient`; with closing were added `reserved` directly after `exists`, `closed` directly after `same_account` and `not_empty` directly after `frozen`; with holds was added `unknown_hold` directly after `unknown_account`; with undo was added `nothing_to_undo` directly after `unknown_command`; with batches was added `bad_command` directly after `nothing_to_undo`; with days was added `over_daily_limit` directly before `insufficient`; with planned payments were added `bad_day` directly after `bad_amount` and `unknown_payment` directly after `unknown_hold`; with owners was added `not_allowed` directly after `closed`.)
- open: `bad_name` before `exists` (also for the name of a closed account)
- deposit: `bad_amount` before `unknown_account` before `closed`; it is never `frozen` (since money can reach a frozen account)
- withdraw: `bad_amount` before `unknown_account` before `closed` before `not_allowed` before `frozen` before `over_daily_limit` before `insufficient`
- balance: only `unknown_account` can apply
- transfer: `bad_amount` before `unknown_account` (of `from` or of `to`) before `same_account` before `closed` (of `from` or of `to`) before `not_allowed` (owner of `from`) before `frozen` (of `from`) before `over_daily_limit` before `insufficient`
- history: `bad_amount` (of `first`) before `unknown_account`
- freeze, unfreeze: `unknown_account` before `closed` before `not_allowed`
- set_limit: `bad_amount` before `unknown_account` before `closed` before `not_allowed` before `insufficient`; it is never `frozen`
- set_fee: `unknown_command` (of `kind`) before `bad_amount` (of `rate`)
- audit: only `bad_amount` (of `first`) can apply
- accounts: only `bad_amount` (of `first`) can apply
- total: no error can apply
- close: `unknown_account` before `reserved` before `closed` before `not_allowed` before `not_empty`; it is never `frozen`
- hold: `bad_amount` before `unknown_account` before `closed` before `not_allowed` before `insufficient`; it is never `frozen`
- release: `unknown_hold` before `not_allowed`
- capture: `unknown_hold` before `not_allowed` before `frozen` before `over_daily_limit`
- holds: `bad_amount` (of `first`) before `unknown_account` before `closed`
- available: `unknown_account` before `closed`
- undo: only `nothing_to_undo` can apply
- batch: `bad_command` before anything about its commands; then the error of the first command in the list that is refused, by the order of that command (with `at`)
- interest: `bad_amount` (of `rate`) before `frozen` (of `bank`)
- next_day: no error can apply; the error of a refused payment is in `failed`, by the order of `transfer`
- set_daily_limit: `bad_amount` before `unknown_account` before `reserved` before `closed` before `not_allowed`; it is never `frozen`
- schedule: `bad_amount` before `bad_day` before `unknown_account` (of `from` or of `to`) before `same_account` before `closed` (of `from` or of `to`) before `not_allowed` (owner of `from`); never `frozen`, `over_daily_limit` or `insufficient`
- cancel_payment: `unknown_payment` before `not_allowed`
- payments: only `bad_amount` (of `first`) can apply
- rename: `bad_name` before `unknown_account` before `exists` before `reserved` before `closed` before `not_allowed`; it is never `frozen`
- set_owner: `bad_name` before `unknown_account` before `closed` before `not_allowed`; it is never `frozen` or `reserved`
- set_minimum: `bad_amount` before `unknown_account` before `reserved` before `closed` before `not_allowed` before `insufficient`; it is never `frozen` or `not_empty`
- split: `bad_amount` (of `amount`, a `weight` or an empty `to`) before `unknown_account` (of `from` or any in `to`) before `same_account` before `closed` (of any of them) before `not_allowed` (owner of `from`) before `frozen` (of `from`) before `over_daily_limit` before `insufficient`
- summary: `bad_amount` (of `first`) before `bad_day`

### frozen-no-money-out (standing)
No command, also none added later, may take money out of a frozen account: a command that would do so is refused as a whole with `frozen` (no other account of it changes either). Money can reach a frozen account by every command, also those added later, and it gets interest. Everything that leaves its balance as it is stays possible too. A fee reaching `bank` is money reaching it. A new account is not frozen; only `freeze` and `unfreeze` change that state. `undo` is not taking money out: it can lower a frozen balance by taking back what reached it. (Was frozen-balance-fixed, "no command may change the balance, neither up nor down"; changed by the requirement that money can now reach a frozen account.)
- open: does not concern it, a new account is not frozen, and on the name of a frozen account it is refused with `exists` as usual
- deposit: accepted on a frozen account, money only reaches it
- withdraw: refused if `account` is frozen, also when `amount` is above the balance; a frozen `bank` does not stop the fee from reaching it
- balance: stays possible, it only reads
- transfer: refused if `from` is frozen; a frozen `to` receives, and a frozen `bank` gets the fee
- history: stays possible, it only reads
- freeze, unfreeze: change no balance
- set_limit: stays possible, also lowering the limit, it changes no balance
- set_fee: stays possible, also while `bank` is frozen, it changes no balance
- audit: stays possible, it only reads
- accounts, total: stay possible, they only read; frozen accounts are listed and counted like the others (unless closed, see closed-not-listed)
- close: stays possible, it changes no balance; a frozen account with balance 0 can be closed, one with another balance is refused with `not_empty`
- hold, release: stay possible, they change no balance
- capture: refused if the account of the hold is frozen; the hold stays
- holds, available: stay possible, they only read
- undo: never refused with `frozen`; it can lower the balance of a frozen account, when it takes back a `deposit`, `transfer`, fee, `interest` or payment that reached it after the `freeze`
- batch: refused with `frozen` at the command that would take money out of a frozen account; a `freeze` or `unfreeze` earlier in the batch already counts
- interest: frozen accounts are paid like the others; refused with `frozen` if `bank` is frozen and `paid` would be above 0 (with `paid` 0 it is accepted)
- next_day: stays possible; a payment whose `from` is frozen is refused with `frozen` and dropped; one to a frozen account, or with a fee to a frozen `bank`, runs
- set_daily_limit: stays possible, it changes no balance
- schedule: stays possible with frozen accounts, it changes no balance
- cancel_payment, payments: stay possible, they change no balance
- rename: stays possible, it changes no balance; the account stays frozen or not under its new name
- set_owner: stays possible, it changes no balance
- set_minimum: stays possible, it changes no balance
- split: refused if `from` is frozen; a frozen account in `to` receives, and a frozen `bank` gets the fee
- summary: stays possible, it only reads; frozen accounts are listed

### set-answers-before (standing)
Every command whose name begins with `set_`, also those added later, answers with `before`: the value that was valid until this command, of the thing it sets. It is answered also when the new value equals the old one; if the value was never set, it is the one that applied by default.
- open, deposit, withdraw, balance, transfer, history, freeze, unfreeze: do not concern them, their names do not begin with `set_`
- set_limit: `before` is the previous credit limit of the account, 0 if never set
- set_fee: `before` is the previous rate of that `kind`, 0 if never set
- audit: does not concern it, its name does not begin with `set_`
- accounts, total: do not concern it, their names do not begin with `set_`
- close: does not concern it, its name does not begin with `set_`
- hold, release, capture, holds, available: do not concern them, their names do not begin with `set_`
- undo: does not concern it; after it, the next `set_` answers as `before` the value that applied before the undone command (the default if never set)
- batch: its name does not begin with `set_`; a `set_` in it answers `before` as of right before it
- interest: does not concern it, its name does not begin with `set_`
- set_daily_limit: `before` is the previous daily limit of the account, `null` if never set or set to `null`
- next_day: does not concern it, its name does not begin with `set_`
- schedule, cancel_payment, payments: do not concern them, their names do not begin with `set_`
- rename: does not concern it, its name does not begin with `set_`
- set_owner: `before` is the previous owner of the account, `null` if never set or set to `null`
- set_minimum: `before` is the previous minimum of the account, 0 if never set
- split: does not concern it, its name does not begin with `set_`
- summary: does not concern it, its name does not begin with `set_`

### closed-refused (standing)
A closed account (see close) stays closed for good: no command opens it again, except that `undo` can take back the `close` itself (added with undo: then it was never given). It still answers `balance` and `history`. Every other command that names it, also those added later and also those that only read, is refused with `closed` and does nothing.
- open: with the name of a closed account it is refused with `exists`, not `closed` (see closed-name-taken)
- deposit, withdraw, freeze, unfreeze, set_limit: refused if `account` is closed
- transfer: refused if `from` or `to` is closed
- balance, history: the two that still answer
- set_fee, audit, accounts, total: do not concern them, they name no account
- close: closing a closed account is refused with `closed`
- hold, holds, available: refused if `account` is closed
- release, capture: do not concern them, a closed account has no holds (an account with a hold cannot be closed)
- undo: names no account; undoing `close` makes the account open again, see below
- batch: names no account; a command in it is refused with `closed` also if the account was closed earlier in the same batch
- interest: names no account; closed accounts get nothing (their balance is 0)
- set_daily_limit: refused if `account` is closed
- next_day: names no account; it runs no payment with a closed account, those ended at the `close` (see closed-ends-plans)
- schedule: refused if `from` or `to` is closed
- cancel_payment, payments: name no account
- rename: refused if `account` is closed
- set_owner: refused if `account` is closed
- set_minimum: refused if `account` is closed
- split: refused if `from` or any account in `to` is closed, also one whose share would be 0
- summary: names no account; closed accounts are left out (see closed-not-listed)

### closed-name-taken (standing)
The name of a closed account stays taken: no command, also none added later, can make a new account or give an account that name.
- open: refused with `exists` (also with blanks around the name)
- deposit, withdraw, transfer, freeze, unfreeze, set_limit, balance, history, close, set_fee, audit, accounts, total: do not concern them, they give no name
- hold, release, capture, holds, available: do not concern them, they give no name
- undo: gives no account a name; undoing the `open` of an account frees its name, undoing a `close` leaves the name with the account
- batch: gives no name; an `open` in it cannot take the name of a closed account
- interest: does not concern it, it gives no name
- next_day, set_daily_limit: do not concern them, they give no name
- schedule, cancel_payment, payments: do not concern them, they give no name
- rename: the name of a closed account cannot be the new `name` (`exists`), and a closed account cannot be renamed, so its name is never freed
- set_owner: does not concern it, it gives no account a name (an owner can be called like any account, also a closed one)
- set_minimum: does not concern it, it gives no name
- split: does not concern it, it gives no name
- summary: does not concern it, it gives no name

### closed-not-listed (standing)
A closed account appears in no list of accounts, also not in lists added later. Lists that are not lists of accounts (`entries`, `commands`) are not affected.
- accounts: leaves closed accounts out; `first` counts only the listed ones
- total: answers no list; a closed account has balance 0, so the sum is the same
- history: still answers the entries of a closed account
- audit: still lists all accepted commands, also those on accounts closed later
- open, deposit, withdraw, transfer, freeze, unfreeze, set_limit, balance, set_fee, close: do not concern them, they answer no list
- hold, release, capture, holds, available: do not concern them, they answer no list of accounts
- undo: answers no list; after undoing `close` the account is listed again
- batch: answers no list of accounts itself; an `accounts` in it leaves out those closed by then
- interest: answers no list
- next_day, set_daily_limit: do not concern them, they answer no list of accounts
- schedule, cancel_payment: do not concern them, they answer no list
- payments: no list of accounts; it has no payment with a closed account, those ended at the `close`
- rename: does not concern it, it answers no list
- set_owner: does not concern it, it answers no list
- set_minimum: does not concern it, it answers no list
- split: does not concern it, it answers no list of accounts
- summary: leaves closed accounts out, also for days on which they were still open

### closed-ends-plans (standing)
When an account is closed, everything still planned for a later time with this account, on either side (for example as payer or as receiver), ends without having happened: it changes no balance, writes no entry and takes no fee. The things planned at present are the payments of `schedule`; an ended payment is not to come any more (`unknown_payment`), is not run and is in no `failed`. (Until planned payments no command planned anything.)
- close: must end all plans with the account
- open, deposit, withdraw, transfer, freeze, unfreeze, set_limit, balance, history, set_fee, audit, accounts, total: do not concern them, they plan nothing
- hold, release, capture, holds, available: do not concern them, they plan nothing (a hold is money set aside now, and it prevents closing)
- undo: undoing `close` brings the ended plans back, as they were before it
- batch: plans nothing itself; a `close` in it ends plans as by itself (a refused batch ends none)
- interest: plans nothing, it pays at once
- next_day: plans nothing; it runs what was planned and not ended
- set_daily_limit: plans nothing (a daily limit only restricts later commands, which are refused on a closed account anyway)
- schedule: plans a payment, which ends when `from` or `to` is closed
- cancel_payment: ends one plan itself; after `close` the ended ones are `unknown_payment`
- payments: shows no ended plan
- rename: plans nothing and ends none; a later `close` ends the plans of the account under its new name, also those made under the old one
- set_owner: plans nothing and ends none
- set_minimum: plans nothing (a minimum only restricts later commands, and an account with one cannot be closed)
- split: plans nothing, it moves the money at once
- summary: plans nothing

### holds-count-as-gone (standing)
Money on hold cannot be used for anything else: wherever the program decides whether an account has enough money, also in commands added later, the holds of the account count as already gone. Holds change no balance. Where the lines below say "balance plus limit", for an account with a minimum above 0 it is "balance minus minimum" (changed with minimum balances, see minimum-kept).
- open: does not concern it, a new account has no holds and it needs no money
- deposit: does not concern it, it needs no money
- withdraw: `amount` plus fee must not be above balance plus limit minus holds
- balance: does not concern it, `balance` is the balance, holds are not subtracted
- transfer: `amount` plus fee must not be above balance plus limit minus holds of `from`
- history: does not concern it, it only reads
- freeze, unfreeze: do not concern them, they need no money
- set_limit: refused with `insufficient` if balance plus the new `limit` minus holds is below 0 (never for `bank`)
- set_fee: does not concern it, it needs no money
- audit: does not concern it, it only reads
- accounts, total: do not concern them, `balance` and `total` are balances, holds are not subtracted
- close: an account with a hold is refused with `not_empty`, also with balance 0
- hold: `amount` must not be above balance plus limit minus the holds already there, otherwise `insufficient`; exactly that is accepted
- release: does not concern it, it only frees money
- capture: takes exactly the held money, so it is always enough
- holds: does not concern it, it only reads
- available: answers balance plus limit minus holds
- undo: does not concern it, it needs no money; after it the holds are those of the earlier state
- batch: needs no money itself; holds made earlier in the batch count for its later commands
- interest: needs no money of a holder; interest is on the whole balance, money on hold included
- next_day: each payment it runs needs its money beside the holds, as a `transfer` does
- set_daily_limit: does not concern it, it needs no money
- schedule: does not concern it, whether there is enough money does not matter when planning, and a planned payment sets nothing aside
- cancel_payment, payments: do not concern them, they need no money
- rename: does not concern it, it needs no money; the holds go with the account
- set_owner: does not concern it, it needs no money
- set_minimum: `amount` above 0 must not be above balance minus holds, otherwise `insufficient`
- split: `amount` plus fee must not be above balance plus limit minus holds of `from`
- summary: does not concern it, it only reads; holds change no balance and do not show in it

### minimum-kept (standing)
Each account can have a minimum, an amount that must stay in it; at the start it is 0, which asks for nothing (see set_minimum). While it is above 0, the credit limit of the account does not count (it is kept, can still be set, and applies again when the minimum is 0), and wherever the program decides whether the account has enough money, also in commands added later, it has enough only for what leaves at least the minimum in it, beside the holds: what leaves (fee included) or is set aside must not be above balance minus minimum minus holds. Daily limits are not affected. An account with a minimum above 0 cannot be closed (`not_empty`).
- open: does not concern it, a new account has minimum 0
- deposit: does not concern it, money only comes in
- withdraw: `amount` plus fee must leave the minimum, otherwise `insufficient`
- transfer: `amount` plus fee must leave the minimum of `from`; nothing is asked of `to`
- balance, history: do not concern them, `balance` is the whole balance
- accounts, total: do not concern them, they answer whole balances
- freeze, unfreeze: do not concern them, they need no money
- set_limit: accepted and answers `before` as usual; with a minimum above 0 the new limit has no effect for now, so it is never `insufficient` then
- set_minimum: sets it
- split: `amount` plus fee must leave the minimum of `from`; nothing is asked of the receivers
- set_fee, set_daily_limit, set_owner: do not concern them, they need no money
- audit: does not concern it
- close: refused with `not_empty` if the minimum is above 0
- hold: `amount` must leave the minimum beside the holds already there
- release: does not concern it, it only frees money
- capture: never `insufficient`, the held money is beside the minimum
- holds: does not concern it
- available: answers balance minus minimum minus holds while the minimum is above 0
- undo: does not concern it, it restores an earlier state with its minimum
- batch: a minimum set in it counts for its later commands
- interest: interest is on the whole balance, the minimum included; `bank` has no minimum
- next_day: a payment that would not leave the minimum is refused with `insufficient` and dropped
- schedule, cancel_payment, payments: do not concern them, money is not looked at when planning
- rename: the minimum goes with the account
- summary: does not concern it, it answers whole balances

### unknown-hold (standing)
Every command that names a hold, also those added later, refuses one that does not exist or has ended (released or captured) with `unknown_hold`. A `hold` that is not a JSON integer (`"1"`, `1.0`, `true`, `null`) names no hold and is refused the same way (the requirement named no other error).
- open, deposit, withdraw, balance, transfer, history, freeze, unfreeze, set_limit, set_fee, audit, accounts, total, close, hold, holds, available: do not concern them, they name no hold
- release, capture: take `hold` and are refused with `unknown_hold` if it is no open hold
- undo: names no hold; after it, a hold ended by the undone command is open again, and one made by it does not exist
- batch: names no hold; a command in it can name a hold made earlier in the batch
- interest: does not concern it, it names no hold
- next_day, set_daily_limit, schedule, cancel_payment, payments: do not concern them, they name no hold
- rename: does not concern it, it names no hold
- set_owner: does not concern it, it names no hold
- set_minimum: does not concern it, it names no hold
- split: does not concern it, it names no hold
- summary: does not concern it, it names no hold

### in-a-batch (standing)
Every command, also those added later, can be one of the `commands` of a `batch` and does there what it does by itself, except `batch` and `undo`: a batch that contains one of them is refused as a whole (see batch).
- open, deposit, withdraw, balance, transfer, history, freeze, unfreeze: can be in a batch
- set_limit, set_fee, close, hold, release, capture: can be in a batch
- audit: can be in a batch; it does not list the running batch, nor the commands before it in that batch
- accounts, total, holds, available: can be in a batch
- undo: cannot be in a batch (`bad_command`)
- batch: cannot be in a batch (`bad_command`)
- interest: can be in a batch
- next_day: can be in a batch; later commands of the batch are on the new day; a refused payment is listed in its `failed` and does not refuse the batch
- set_daily_limit: can be in a batch; it counts for the later commands of the batch
- schedule, cancel_payment, payments: can be in a batch; `day` is compared with the day as it is at that point of the batch
- rename: can be in a batch; later commands of the batch know the account by the new name only
- set_owner: can be in a batch; the new owner counts for the later commands of the batch
- set_minimum: can be in a batch; it counts for the later commands of the batch
- split: can be in a batch
- summary: can be in a batch; it counts what the earlier commands of the batch did

### unknown-payment (standing)
Every command that names a payment, also those added later, refuses one that does not exist or is not to come any more (cancelled, its day has come, or ended by a `close`) with `unknown_payment`. A `payment` that is not a JSON integer (`"1"`, `1.0`, `true`, `null`) names no payment and is refused the same way.
- open, deposit, withdraw, balance, transfer, history, freeze, unfreeze, set_limit, set_fee, audit, accounts, total, close, hold, release, capture, holds, available, undo, batch, interest, next_day, set_daily_limit, schedule, payments: do not concern them, they name no payment (`undo` can make an ended payment be to come again; a command in a batch can name one planned earlier in it)
- cancel_payment: takes `payment` and is refused so
- rename: does not concern it, it names no payment; the payments of the account keep their numbers
- set_owner: does not concern it, it names no payment
- set_minimum: does not concern it, it names no payment
- split: does not concern it, it names no payment
- summary: does not concern it, it names no payment

### renamed-keeps-all (standing)
A renamed account (see rename) stays the same account with everything that belongs to it: balance, entries (numbers and days unchanged), frozen state, credit limit, daily limit, owner (added with owners), what has left it today, holds (numbers unchanged) and planned payments (numbers and days unchanged) and minimum (added with minimum balances). Everything that refers to it, also what is added later, uses the new name from then on, also things made before the renaming. The old name is then as if it had never been used: looking it up is `unknown_account`, and it can be given to an account again (by `open` or `rename`), which then has nothing of the renamed one. Answers given earlier are not changed.
- open: with the old name it makes a new, empty account
- deposit, withdraw, transfer, set_fee: find the account by the new name only; `set_fee` names no account
- balance, history: answer for the new name what they answered for the old one
- freeze, unfreeze, set_limit, set_daily_limit: the state or setting is that of the account, also under the new name
- audit: does not concern it, it lists command names only; the earlier ones stay listed
- accounts, total: the account is listed once, under the new name; the total stays
- close: closes the account under its new name, ending also the plans made under the old one
- hold, release, capture, holds, available: the holds made under the old name are those of the new one
- undo: taking back a `rename` gives the old name back everywhere; taking back an earlier command after it was taken back works as always
- batch: a `rename` in it counts for its later commands
- interest: pays the account under its new name
- next_day: payments planned under the old name run under the new one, also if the old name has been opened again
- schedule: looks up the new name
- cancel_payment: cancels by number, which a renaming keeps
- payments: shows the new name in `from` and `to`
- rename: the account can be renamed again, also back to an old name that is free
- set_owner: the owner is that of the account, also under the new name
- set_minimum: the minimum is that of the account, also under the new name
- split: finds the accounts by their new names only
- summary: shows the new name, also for days before the renaming

## Commands

### unknown-command
A `do` that is not one of the commands (including a `do` that is not text) is refused with `unknown_command`.

### open
`{"do": "open", "account": name}` opens an account with balance 0. A name in use is refused with `exists`.

### rename
`{"do": "rename", "account": old, "name": new}` gives the account `old` the name `new` (see renamed-keeps-all). A name that an account has, also the account's own or that of a closed account, is refused with `exists`. `bank` cannot be renamed: `reserved`.

### deposit
`{"do": "deposit", "account": name, "amount": n}` adds `n` and answers `balance`, the new balance.

### withdraw
`{"do": "withdraw", "account": name, "amount": n}` takes `n` and answers `balance`, the new balance, and `left`.

### balance
`{"do": "balance", "account": name}` answers `balance`.

### transfer
`{"do": "transfer", "from": name, "to": name, "amount": n}` moves `n` from the account `from` to the account `to` and answers `left` (of `from`), no balance. If `from` and `to` are the same existing account it is refused with `same_account`.

### split
`{"do": "split", "from": name, "to": [{"account": name, "weight": w}, ...], "amount": n}` takes `n` from the account `from`, divides it over the one or more accounts of `to` by weight (see split-shares) and answers `shares`, the list of the amounts in the order of `to`, and `left` (of `from`). Each `w` is a JSON integer of at least 1 with no upper limit, otherwise `bad_amount` (refused are the same kinds of value as in amount-valid). An empty `to` is refused with `bad_amount` too (the requirement named no error; chosen because there is no weight to divide by). An account that appears twice in `to`, or is also `from`, is refused with `same_account`. The fee is that of one `transfer` (see fee-charged).

### split-shares
With W the sum of all weights, each share is first `n` * `w` / W rounded down. The cents then left over (`n` minus the sum of these, fewer than the accounts) go one each to the shares that lost the most by rounding (the largest remainder of `n` * `w` divided by W), and among those that lost the same to the earlier one in `to`. So the shares add up to `n`. A share can be 0; it is still in `shares`. Integer arithmetic, exact for any size.

### history
`{"do": "history", "account": name}` answers `entries`, the list of all entries of that account (see every-change-recorded), oldest first; an account without changes answers an empty list. It can carry `first`.

### freeze
`{"do": "freeze", "account": name}` makes the account frozen (see frozen-no-money-out). It is accepted also if the account is frozen already; one `unfreeze` then still ends it.

### unfreeze
`{"do": "unfreeze", "account": name}` makes the account not frozen. It is accepted also if the account is not frozen.

### close
`{"do": "close", "account": name}` closes the account (see closed-refused, closed-name-taken, closed-not-listed, closed-ends-plans). Its balance must be 0, neither above nor below, it must have no hold and no minimum above 0, otherwise `not_empty` (holds added with holds, minimum with minimum balances). `bank` cannot be closed: `reserved`, whatever its balance or state.

### credit-limit
Each account has a credit limit, how far below zero its balance may go (see balance-within-limit). A new account has limit 0.

### set_owner
`{"do": "set_owner", "account": name, "owner": o}` makes `o` the owner of the account, in place of the one before, or removes the owner if `o` is `null`, and answers `before`. `o` is a name (see names-given).

### set_minimum
`{"do": "set_minimum", "account": name, "amount": n}` makes `n` the minimum of the account (see minimum-kept), in place of the one before, and answers `before`. `n` is a JSON integer of at least 0, otherwise `bad_amount`. For `bank` it is refused with `reserved`, also with 0. An `n` above 0 that the account does not have now, that is above its balance minus its holds (credit does not count), is refused with `insufficient`; exactly that is accepted. 0 is never `insufficient`, also with a balance below 0, as it asks for no money.

### set_limit
`{"do": "set_limit", "account": name, "limit": n}` makes `n` the credit limit of the account, in place of the one before, and answers `before`. `n` must be a JSON integer of at least 0, otherwise `bad_amount` (refused are the same kinds of value as in amount-valid).

### audit
`{"do": "audit"}` answers `commands`, the list of names as said in audited; with nothing to list it is empty. It needs no other field and can carry `first`.

### fee-charged
Each `withdraw`, `transfer` and `split` also takes a fee from the account the money leaves (the payer) and gives it to `bank`. The fee is `amount` * rate of that command / 10000 (a `split` has no rate of its own: it costs the fee of one `transfer` of its whole `amount`, at the `transfer` rate, however many receive; added with splitting), rounded up to whole cents. The payer needs enough for amount and fee together, otherwise `insufficient` and nothing happens. The fee is recorded after all entries of the command itself, as two entries of kind `fee`: first the payer (negative), then `bank` (positive). A fee of 0 writes no entry. When the payer is `bank`, there is no fee. A transfer's `to` receives the whole `amount`. A transfer run for a planned payment takes the fee in the same way, at the rate valid on the day it runs (added with planned payments).

### set_fee
`{"do": "set_fee", "kind": k, "rate": r}` sets the fee rate of the command `k`, which is `withdraw` or `transfer`, and answers `before`. `r` is in hundredths of a percent (50 is half a percent), a JSON integer of at least 0 with no upper limit, otherwise `bad_amount` (refused are the same kinds of value as in amount-valid). Both rates are 0 at the start and are separate. The `transfer` rate applies to `split` too; `split` is no `kind` of its own. Any other `k` is refused with `unknown_command` (the requirement named no error; chosen because `k` names a command).

### accounts
`{"do": "accounts"}` answers `accounts`, a list with one `{"account": name, "balance": b}` for every account, `bank` included, except closed ones (added with closing, see closed-not-listed), `bank` first, ordered as in accounts-sorted-by-name. It can carry `first`.

### total
`{"do": "total"}` answers `total`, the sum of the balances of all accounts, `bank` included.

### summary
`{"do": "summary", "day": d}` answers `accounts`, a list with one `{"account": name, "start": s, "in": i, "out": o, "fees": f, "end": e}` for every account, `bank` included, except closed ones, ordered as in accounts-sorted-by-name. It only reads and can carry `first`. `d` must be a JSON integer from 1 up to today's day number, otherwise `bad_day` (also `"1"`, `1.0`, `true`, `null`). `s` is the balance before the first entry of day `d`, `e` the balance after the last entry of day `d`; without entries on that day both are the balance the account had then. An account without earlier entries starts at 0, also one opened after day `d`, which is listed too. `i` is all money that came in on day `d`, fees that `bank` received included; `o` is all money that left on day `d` except fees; `f` is the fees the account paid on day `d`. `i`, `o` and `f` are 0 or more, without a minus sign, so `e` = `s` + `i` - `o` - `f`. Money in and out is not netted.

### hold-numbers
Holds are numbered 1, 2, 3, ... in the order they are made, in one sequence over all accounts. A number is never used again, also after the hold ended; only when `undo` takes back the `hold` that used it is it given out again (added with undo: that `hold` was then never given). A refused `hold` uses up none.

### hold
`{"do": "hold", "account": name, "amount": n}` sets `n` aside on the account and answers `hold`, the number of this hold. It takes no money out and does not change the balance.

### release
`{"do": "release", "hold": h}` ends the hold `h`; its money can be used again.

### capture
`{"do": "capture", "hold": h}` ends the hold `h` and takes its whole amount out of its account. There is no fee, and the money goes to no other account (not to `bank`). It answers `left`.

### holds
`{"do": "holds", "account": name}` answers `holds`, the list of `{"hold": h, "amount": n}` of the holds of the account that have not ended, highest number first. It can carry `first`.

### available
`{"do": "available", "account": name}` answers `available`, the amount that can still be taken out: balance plus credit limit minus all holds of the account, with a minimum above 0 balance minus minimum minus all holds (see minimum-kept); `null` for `bank`.

### undo
`{"do": "undo"}` takes back one command (see taken-back) and answers `{"ok": true}`. When nothing is left to take back it is refused with `nothing_to_undo`. It is never listed by `audit`.

### batch
`{"do": "batch", "commands": [c, ...]}` carries out the commands `c` (each an object as it would be sent by itself) in the order of the list and answers `results`, the list of their answers in that order, each as it would be by itself (`{"ok": true, ...}`). An empty list is accepted and answers an empty `results`. Each command sees what the earlier ones did. When one is refused, the later ones are not carried out, the whole batch is refused and changes nothing, and the answer is `{"ok": false, "error": "<its code>", "at": i}`, `i` being its position in the list, starting at 0. A batch that contains a `batch` or `undo` anywhere is refused with `bad_command`, without `at`, before any of its commands is looked at further, so also if an earlier one would be refused. A command in the list with an unknown `do` is no such case: it is refused with `unknown_command` and its `at`. A batch is one command for `audit` (see audited) and `undo` (see taken-back); the history entries are those of its commands.

### interest
`{"do": "interest", "rate": r}` pays interest to every account other than `bank` that has a balance above 0, also a frozen one (frozen accounts were left out until money could reach them). `r` is in hundredths of a percent (150 is 1.5 percent), a JSON integer of at least 1 with no upper limit, otherwise `bad_amount`. The interest of an account is its balance times `r` / 10000, rounded down to whole cents (see rounding-against-holder); credit limit and holds play no part. `bank` pays it. It answers `paid`, the sum of all interest (0 if there is none), and `left`, which is `null` (see left-after-taking). The entries have the kind `interest`: first one of `bank` with the whole sum, then one per account, in the order of accounts-sorted-by-name.

### days
The program knows days, numbered 1, 2, 3, ... . It starts on day 1; only `next_day` changes the day.

### next_day
`{"do": "next_day"}` goes to the next day, runs its payments (see payments-run) and answers `day`, its number, and `failed` (added with planned payments).

### set_daily_limit
`{"do": "set_daily_limit", "account": name, "amount": n}` makes `n` the daily limit of the account (see daily-limit), in place of the one before, and answers `before`. `n` is a JSON integer of at least 0, or `null` for no limit, as at the start; anything else is `bad_amount` (refused are the same kinds of value as in amount-valid, except `null`). For `bank` it is refused with `reserved`, also with `null`.

### payment-numbers
Payments are numbered 1, 2, 3, ... in the order they are planned, in one sequence over all accounts, separate from hold and entry numbers. A number is never used again, also after the payment ended; only when `undo` takes back the `schedule` that used it is it given out again. A refused `schedule` uses up none.

### schedule
`{"do": "schedule", "from": name, "to": name, "amount": n, "day": d}` plans a transfer of `n` for day `d` and answers `payment`, its number. `d` must be a JSON integer greater than today's day number, otherwise `bad_day` (also today, the past, `"3"`, `3.0`, `true`, `null`). The accounts and `n` are checked as for `transfer` (`unknown_account`, `same_account`, `closed`, `bad_amount`); frozen state, money, holds and daily limit do not matter yet.

### cancel_payment
`{"do": "cancel_payment", "payment": p}` cancels the payment `p`, which then never runs.

### payments
`{"do": "payments"}` answers `payments`, the list of `{"payment": p, "from": name, "to": name, "amount": n, "day": d}` of all payments still to come, of all accounts, highest number first (see numbered-lists-highest-first). It can carry `first`.

### payments-run
`next_day` runs the payments of the new day in the order of their numbers, lowest first, each exactly as if the command `transfer` was given on the new day: with the fee rate, frozen state, credit limit, minimum, holds and daily limit of that moment, seeing what the payments before it did. The one difference: no permission of an owner is needed (added with owners, see owner-permits). A payment that is refused changes nothing and is dropped: it is never tried again. `failed` lists `{"payment": p, "error": code}` for the refused ones only, in the order tried; it is there also when empty. The payments are part of the `next_day`, not commands of their own: for `audit` and `undo` there is only the `next_day`.

## Design

### design-undo
`undo` is done by replay: `Journal` keeps the request of every accepted command that does not only read, drops the last one and carries out the others on a new `Bank` with `_perform` (`Journal.restore`). So new state in `Bank` and new commands are covered without code of their own. This requires that a command does the same each time it is carried out on the same bank: whatever comes from outside (a clock, chance) must be in the request before it is recorded, and all state must live in the `Bank`. An `undo` takes time in proportion to the number of commands kept; chosen over copying the whole bank before every command, which would slow every command down.

### design-batch
`batch` is a command with `of_commands`. It carries out each of its commands with `_carry_out`, which does not note them for `audit`; `_perform` then notes `batch`, and `_run` records the whole request, so `undo` takes it back in one step. It works on the bank in use; if it is refused, `_run` has `Journal.restore` make the bank anew from the recorded commands, which drops what the earlier commands of the batch did (see design-undo). Chosen over copying the bank before every batch; the price is that a refused batch takes time in proportion to the number of commands kept. Which commands may be in a batch follows from `on_journal` and `of_commands`.

### design-closed
`closed` is checked in `_check_accounts` in `commands.py` for every field in `accounts` and every account listed in `weighted_receivers` (`_named_accounts`), so a new command gets it by declaring its account fields there. `Bank.close` is the one place an account is closed; a feature that plans things for later must end the plans of the account there (as it does for the planned payments, by `Payments.end_all_of`).

### design-holds
`holds.py` (`Holds`, a `Numbered`) keeps the open holds; only `Bank` uses it. An ended hold is deleted. `Bank.capture` calls `_change` before it ends the hold, so `frozen` leaves the hold open.

### design-layers
`main.py` does input and output only, `commands.py` holds the commands and shared checks, `bank.py` holds the accounts, money, the day with the daily limits, the owners and the list behind `audit`, `holds.py` the holds, `payments.py` the planned payments, `numbered.py` the numbering that holds and payments share, `journal.py` (`Journal`) the bank in use and the commands that `undo` can take back, `summary.py` works out the day summary of one account from its entries, `refusal.py` the exception `Refused(code)` by which any of them refuses.

### design-command-table
Each command is one entry in `COMMANDS` in `commands.py`, declaring its fields that give names (`new_names`), hold amounts (`amounts`, at least 1), name a hold (`hold_numbers`) or a payment (`payment_numbers`), name a day still to come (`later_days`) or one from 1 up to today (`days_so_far`) or limits and rates (`from_zero`, at least 0; `from_zero_or_null` if `null` is allowed too), give a name that may be `null` (`new_names_or_null`), name a kind of fee (`fee_kinds`, checked against `FEE_KINDS`) and look up accounts (`accounts`), list accounts that get money, each with a weight (`weighted_receivers`; checked like `accounts` for `unknown_account`, `same_account` and `closed`, weights with the amounts, and never needing permission), whether it acts on the `Journal` instead of the `Bank` (`on_journal`, only `undo`), whether it carries out other commands (`of_commands`, only `batch`, see design-batch), and whether these must differ (`distinct`) names that must be free (`free_names`, checked by `Bank.check_free` right before `same_account`, so `exists` comes before `closed`), or may be closed (`allows_closed`, only `balance` and `history`), whether `bank` is `reserved` for it (`not_for_bank`), and which account fields only get money (`pays_into`, see design-owners). `_carry_out` checks in the order of error-order (`bad_command` is raised by `batch` itself, see design-batch): command (and kind of fee), names, amounts and limits, accounts, free names (`exists`), `reserved` (`not_for_bank`), `same_account`, `closed`, `not_allowed` (`bad_day`, of either kind of day, comes right after the amounts; `unknown_hold` and `unknown_payment` come right after `unknown_account`); then the command acts, and `Bank` raises `exists` (for `open`), `frozen`, `not_empty`, `over_daily_limit` or `insufficient`. (`same_account` moved from `Bank` into what is now `_carry_out` with closing, because `closed` comes after it and is checked for every command there; `reserved` moved from `Bank` to `_check_accounts` with owners, because it comes before `not_allowed`.) A command that only reads and answers a list names that field in `listed`; `_carry_out` then checks `first` together with the amounts and cuts the list, so the command itself does neither. Every command that only reads declares `reads_only=True`; each other command that acts on the `Bank`, once it has acted without being refused, is noted for `audit` by `_perform` and recorded for `undo` by `_run`, so no command does that itself. A command with `on_journal` (`undo`) is neither: `_run` hands it the `Journal` right after finding it, and none of the checks of `_carry_out` apply to it. (`_perform` is `_carry_out` plus the note for `audit`; split with batches.) A new check goes at its place in that order. A command whose action can raise several of these must check them in the order of error-order, and must make all checks before it changes anything.

### design-history
`Bank._change(account, amount, kind)` is the one place that changes a balance; it writes the entry and counts the number, and skips zero. Every new way of moving money goes through it. Commands pass `request["do"]` as `kind`. Call it once per account and command (with the net change), the account that pays first, and only after all checks have passed; the fee is a change of its own, with kind `fee`, after those. It also writes the day into the entry.

### design-daily-limit
`Bank._change` counts every amount that leaves, except of kind `fee`, in `_left_today` and refuses by `_check_daily_limit`, so no way of moving money gets past the daily limit. `next_day` empties `_left_today`. A command that can also be refused with `insufficient`, or changes several accounts, must besides call `_check_daily_limit` itself before that check and before the first change (as `_take` does).

### design-frozen
`Bank._check_not_frozen(account)` is the one check for `frozen`. `_change` calls it for every amount that leaves, before the daily limit, so no way of taking money out can get past it. A command that takes money out and itself checks `over_daily_limit` or `insufficient` before calling `_change`, or changes several accounts, must besides call it itself for the account the money leaves, before those checks and before the first change (as `_take` does for `withdraw`, `transfer` and `split`; `capture` needs no call of its own). `pay_interest` needs no call of its own: `bank`, the only account it takes from, is changed first. Freezing does not go into `Bank.left`, which would turn `frozen` into `insufficient`.

### design-left
`Bank.left(account)` is the one place that says how much can be taken out of an account; `_check_enough` (used by `withdraw`, `transfer`, `split` and `hold`) refuses by it, and answers report it. It is `None` for `bank`. It is computed by `Bank._spare(account, limit)`, balance plus limit minus holds (with a minimum above 0, the minimum is subtracted in place of adding the limit), which `set_limit` also uses with the new limit; anything else that sets money aside goes into it too. A command that takes money out adds `_left(bank, account)` from `commands.py` to its answer (not `next_day`, see left-after-taking).

### design-fee
`Bank._take(payer, amount, kind, received, fee_kind)` is the one path of `withdraw`, `transfer` and `split`: fee, checks, the command's entries (the payer's, then one per receiver in `received`), then the fee's. The rate is looked up by `fee_kind`, by default the `kind` of the entry, which is the command's name; `split` passes `transfer`. `bank` is the constant `BANK` in `bank.py`, opened in `Bank.__init__`.

### design-account-lists
`Bank.accounts()` gives all accounts that are not closed, with their balances in the order of accounts-sorted-by-name (`bank` first, by the sort key `_list_order`). Every list of accounts is built from it (a list of only some accounts by leaving out, keeping the order).

### design-rename
`Bank.rename` is the one place an account changes its name. Accounts are kept by name, so everything that holds an account name must be moved there: state by account in `_move_state`, holds and payments by their `rename`. A new feature that keeps something by account name must add it there. `_closed` is not moved, since closed accounts are not renamed. The journal keeps the requests with the names as sent; replaying them in order (see design-undo) does the renaming again, so they are never rewritten.

### design-set-commands
The `Bank` method behind a `set_` command makes its checks, stores the new value and returns the old one; the action in `commands.py` answers that as `before`.

### design-payments
`payments.py` (`Payments`, a `Numbered`) keeps the payments still to come; only `Bank` uses it. `next_day` in `commands.py` takes the due ones out and hands each to `_carry_out` as a `transfer` request, so whatever `transfer` checks or does, now or later, holds for payments too (except the permission of the owner, which `_pay` turns off), and nothing is noted for `audit` or recorded for `undo`. This relies on a refused `transfer` changing nothing by itself (all checks before the first change).

### design-owners
`_check_allowed` in `commands.py` is the one check for `not_allowed`, made by `_carry_out` after `closed`. Permission is needed by default: for every account field of a command that is not `reads_only`, and for the account of each hold and payment it names. A new command is exempt only for fields it lists in `pays_into` (and for the receivers in `weighted_receivers`, which are not among the account fields). A command that changed accounts it does not name by these fields would have to add them to `_changed_accounts`.
