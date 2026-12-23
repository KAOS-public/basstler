# Statements

## The program

### protocol (standing)
Started with `python3 main.py`, the program reads one JSON object per line from standard input (UTF-8) and writes one JSON object per line to standard output, the answer to that line, flushed before the next line is read. The field `do` names the command. It ends when the input ends.
- open, deposit, withdraw, balance, transfer, history: one line in, one answer line out
- freeze, unfreeze: the same
- set_limit: the same
- audit: the same
- set_fee: the same
- accounts, total: one line in, one answer line out
- close: one line in, one answer line out
- hold, release, capture, holds, available: one line in, one answer line out
- undo: one line in, one answer line out
- batch: one line in, one answer line out, whatever the number of commands in it
- interest: one line in, one answer line out
- next_day, set_daily_limit: one line in, one answer line out
- schedule, cancel_payment, payments: one line in, one answer line out
- rename: one line in, one answer line out
- set_owner: one line in, one answer line out
- set_minimum: one line in, one answer line out
- split: one line in, one answer line out
- summary: one line in, one answer line out

### memory-and-stdlib (standing)
Everything is kept in memory, nothing outlives the process. Only the Python standard library is used (pytest for tests only).
- open, deposit, withdraw, balance, transfer, history: work on the in-memory accounts and their entries
- freeze, unfreeze: which accounts are frozen is kept in memory too
- set_limit: the credit limits are kept in memory too
- audit: the accepted commands it lists are kept in memory too
- set_fee: the fee rates are kept in memory too
- accounts, total: work out their answer from the in-memory balances
- close: which accounts are closed is kept in memory too
- hold, release, capture, holds, available: the holds and the last hold number are kept in memory too
- undo: the accepted commands it replays are kept in memory too
- batch: keeps nothing of its own; it is kept in memory among the accepted commands
- interest: keeps nothing of its own; it works on the in-memory balances and is kept among the accepted commands
- next_day, set_daily_limit: the day, the daily limits and what left each account today are kept in memory too
- schedule, cancel_payment, payments: the planned payments and the last payment number are kept in memory too
- rename: keeps nothing of its own; it moves what is in memory to the new name and is kept among the accepted commands
- set_owner: the owners are kept in memory too
- set_minimum: the minimums are kept in memory too
- split: keeps nothing of its own; it works on the in-memory balances and is kept among the accepted commands
- summary: keeps nothing of its own; it works its answer out from the in-memory entries

### answer-shape (standing)
An accepted command answers `{"ok": true}` plus exactly the fields named for it. A refused command answers exactly `{"ok": false, "error": "<code>"}`; only a batch refused because of a command in it also has `at` (see batch). (Changed: batches were added.)
- open: accepted answers `{"ok": true}`
- deposit, balance: accepted answers `ok` and `balance`
- withdraw: accepted answers `ok`, `balance` and `left`
- transfer: accepted answers `ok` and `left`
- history: accepted answers `ok` and `entries`
- freeze, unfreeze: accepted answer `{"ok": true}`
- set_limit: accepted answers `ok` and `before`
- audit: accepted answers `ok` and `commands`
- set_fee: accepted answers `ok` and `before`
- accounts: accepted answers `ok` and `accounts`
- total: accepted answers `ok` and `total`
- close: accepted answers `{"ok": true}`
- hold: accepted answers `ok` and `hold`
- release: accepted answers `{"ok": true}`
- capture: accepted answers `ok` and `left`
- holds: accepted answers `ok` and `holds`
- available: accepted answers `ok` and `available`
- undo: accepted answers `{"ok": true}`
- batch: accepted answers `ok` and `results`; refused because of a command in it, it answers `ok`, `error` and `at`
- interest: accepted answers `ok`, `paid` and `left`
- next_day: accepted answers `ok`, `day` and `failed`, the last one always, also when empty (changed: planned payments were added)
- set_daily_limit: accepted answers `ok` and `before`
- schedule: accepted answers `ok` and `payment`
- cancel_payment: accepted answers `{"ok": true}`
- payments: accepted answers `ok` and `payments`
- rename: accepted answers `{"ok": true}`
- set_owner: accepted answers `ok` and `before`
- set_minimum: accepted answers `ok` and `before`
- split: accepted answers `ok`, `shares` and `left`
- summary: accepted answers `ok` and `accounts`

### refused-changes-nothing (standing)
A refused command changes nothing at all: no balance, no account, no frozen or closed state, no history entry, no hold, no planned payment, and it uses up no entry, hold or payment number. (Changed: planned payments; entries and their numbers were added, for history; the frozen state was added, for freezing; the closed state, for closing; holds and their numbers, for holds.)
- open: a refused open leaves an existing account's balance as it was, and opens nothing
- deposit, withdraw: a refused one leaves the balance as it was
- balance: does not concern it, it only reads
- transfer: a refused one leaves both balances as they were and writes no entry
- history: does not concern it, it only reads
- freeze, unfreeze: a refused one leaves every account frozen or not as it was
- set_limit: a refused one leaves the limit as it was
- audit: does not concern it, it only reads
- set_fee: a refused one leaves both rates as they were
- accounts, total: do not concern them, they only read
- close: a refused one leaves the account open or closed as it was
- hold: a refused one sets nothing aside and uses up no hold number
- release, capture: a refused one leaves the hold and the balance as they were
- holds, available: do not concern them, they only read
- undo: a refused one (`nothing_to_undo`) changes nothing
- batch: when one command in it is refused, also what the earlier ones did is taken back, numbers included; refused with `bad_command`, nothing in it runs
- interest: a refused one (`bad_amount`, `frozen`) pays nobody, writes no entry and uses up no number
- next_day: cannot be refused alone; in a refused batch the day, its payments and what they moved are taken back. A refused payment inside it changes nothing, but the payment is dropped (see next_day)
- set_daily_limit: a refused one leaves the daily limit as it was. A command refused with `over_daily_limit` counts nothing towards the day
- schedule: a refused one plans nothing and uses up no payment number
- cancel_payment: a refused one leaves every payment as it was
- payments: does not concern it, it only reads
- rename: a refused one leaves every name, and all that belongs to it, as it was
- set_owner: a refused one leaves the owner as it was. A command refused with `not_allowed` changes nothing, as every refused one
- set_minimum: a refused one leaves the minimum as it was
- split: a refused one changes no balance, neither of `from` nor of any account in `to`, writes no entry and uses up no number
- summary: does not concern it, it only reads

### whole-cents (standing)
All money is in whole cents, held and answered as integers.
- open: the new balance is 0
- deposit, withdraw: take `amount` in cents, answer cents
- balance: answers cents
- transfer: takes `amount` in cents, answers `left` in cents
- history: `amount` and `balance` of each entry are cents
- freeze, unfreeze: do not concern them, they handle no money
- set_limit: `limit` and `before` are cents
- audit: does not concern it, it handles no money
- set_fee: `rate` and `before` are not money but hundredths of a percent, also integers
- accounts: each `balance` is cents
- total: `total` is cents
- close: does not concern it, it takes no money value; it compares the balance with 0
- hold: takes `amount` in cents; `hold` is a number, not money
- release: handles no money value
- capture: `left` is cents
- holds: each `amount` is cents
- available: `available` is cents
- undo: takes and answers no money; the amounts it brings back are cents
- batch: takes and answers no money itself; the commands in it do as they always do
- interest: `paid` and the interest of each account are cents; `rate` is hundredths of a percent, an integer
- next_day: answers no money; `day` is a number of a day; its payments move whole cents
- set_daily_limit: `amount` and `before` are cents (or `null`)
- schedule: takes `amount` in cents; `day` and `payment` are numbers, not money
- cancel_payment: handles no money value
- payments: each `amount` is cents
- rename: handles no money value
- set_owner: handles no money value
- set_minimum: `amount` and `before` are cents
- split: takes `amount` in cents; `shares` and `left` are cents; a `weight` is not money but a whole number
- summary: `start`, `in`, `out`, `fees` and `end` are cents; `day` is a number of a day

### rounding (standing)
When the program has to work out a part of an amount, it rounds to whole cents against the holder of the account: what the holder gets is rounded down, what the holder has to pay is rounded up. Compute with integers only (amounts have no upper limit, floats would lose cents). The exception are the shares of `split`, which must add up to the amount (see split-shares; changed: splitting was added).
- open, deposit, balance, history: do not concern them, they work out no part of an amount
- withdraw, transfer: the fee is a part of the amount the holder pays, so it is rounded up (see fees). (Changed: fees were added.)
- freeze, unfreeze: do not concern them, they work out no part of an amount
- set_limit: does not concern it, it works out no part of an amount
- audit: does not concern it, it works out no part of an amount
- set_fee: does not concern it, it only stores a rate
- accounts, total: do not concern them, they work out no part of an amount
- close: does not concern it, it works out no part of an amount
- hold, release, capture, holds, available: do not concern them, they work out no part of an amount (capture has no fee)
- undo: works out no new part of an amount; replayed fees are rounded as before
- batch: works out no part of an amount itself; fees of the commands in it are rounded as always
- interest: the interest of each account is what its holder gets, so it is rounded down, each account by itself; `paid` is the sum of the rounded amounts
- next_day: the fee of each payment is rounded up, as for `transfer`
- set_daily_limit: works out no part of an amount
- schedule, cancel_payment, payments: work out no part of an amount
- rename: works out no part of an amount
- set_owner: works out no part of an amount
- set_minimum: works out no part of an amount
- split: divides an amount by weight, with a rule of its own that keeps the sum exact (see split-shares), so a share may be rounded up; the fee is rounded up as always
- summary: works out no part of an amount, it only adds up entries

### left (standing)
Every command that takes money out of an account answers, besides its other fields, `left`: how much money could still be taken out of that account after the command. That is its balance plus any credit, less any money that rules set aside or keep in it (while a minimum above 0 is set, there is no credit and the minimum is kept, see minimum-balance). The one exception is `next_day`, whose planned payments take money out but which answers no `left` (see below; changed: planned payments were added). Fees and limits per day do not count: they never change `left`. That is, `left` is not lowered for a fee that a later command would cost; a fee already taken has of course lowered the balance. So with a fee, taking all of `left` out can be `insufficient`. The credit is the account's credit limit (see credit-limit); money on hold is set aside (see held-money), so `left` is the balance plus the credit limit minus all holds, or, while the minimum is above 0, the balance minus the minimum and all holds. For `bank` there is no end to what can be taken out (see bank-account): `left`, and any other field saying how much can still be taken out of an account, is `null` for it. Being frozen sets nothing aside: it changes neither `left` nor what `insufficient` decides (`frozen` refuses first). A rule that adds one of these changes `Bank.available`, which gives `left` and also decides `insufficient` for money taken out. (Changed: credit limits were added, so `left` is no longer just the balance. Fees and the account `bank` were added. Holds were added. Minimum balances were added.)
- open: does not concern it, it takes no money out
- deposit: does not concern it, it only puts money in
- withdraw: answers `left` of `account` after the fee; `null` for `bank`
- balance: does not concern it, it only reads
- transfer: answers `left` of `from` (not of `to`) after the fee; `null` if `from` is `bank`
- history: does not concern it, it only reads
- freeze, unfreeze: do not concern them, they take no money out
- set_limit: does not concern it, it takes no money out; it changes what later commands answer as `left`
- audit: does not concern it, it only reads
- set_fee: does not concern it, it takes no money out
- accounts, total: do not concern them, they only read; the balances and the sum they answer are not how much can be taken out, so `bank` has a number there, not `null`
- close: does not concern it, it takes no money out
- hold: takes no money out, so it answers no `left`; it lowers what later commands answer
- release: takes no money out; it raises `left` again
- capture: answers `left` of the hold's account, `null` for `bank`
- holds: does not concern it, it only reads
- available: its `available` is the same amount as `left`, `null` for `bank`
- undo: takes no money out, so it answers no `left`; later answers are those of the earlier state
- batch: has no `left` of its own; each result of a command that takes money out has its `left`, as it was right after that command
- interest: takes money out of `bank`, so it answers `left` of `bank`, which is `null`, also when `paid` is 0
- next_day: answers `day` and `failed` only, no `left` (planned payments were added: the money is moved by its payments, possibly out of several accounts, and the requirement named no `left` for its answer)
- set_daily_limit: takes no money out; it never changes `left` or `available`
- schedule: takes no money out and sets nothing aside; no `left`
- cancel_payment: takes no money out; it does not change `left`
- payments: does not concern it, it only reads
- rename: takes no money out; `left` of the account is the same under the new name
- set_owner: takes no money out; no `left`, and it changes no `left`
- set_minimum: takes no money out, so it answers no `left`; it changes what later commands answer as `left`
- split: answers `left` of `from` after the fee; `null` if `from` is `bank`
- summary: does not concern it, it only reads; `end` is a balance, not what can be taken out, so `bank` has numbers there

## Values

### names-given (standing)
Wherever a command gives a name to something or someone (not only accounts), blanks (leading and trailing whitespace) around it are dropped, and the trimmed name is what is stored and compared. A trimmed name that is empty or longer than 12 characters is refused with `bad_name`. Blanks inside a name stay and count; upper and lower case differ. Names are text; a given name that is not text is `bad_name` (changed: owners were added, and an owner that is no text must be refused).
- open: gives the account its name, so the rule applies; `" ann "` opens `ann`
- deposit, withdraw, balance, transfer, history: give no name, see names-looked-up
- freeze, unfreeze: the same
- set_limit: gives no name, see names-looked-up
- audit: gives no name and looks up no account
- set_fee: gives no name; `kind` is a fixed word, not a name
- accounts, total: give no name and look up no account; `accounts` answers the names as stored (trimmed)
- close: gives no name, see names-looked-up
- hold, release, capture, holds, available: give no name; holds are numbered, not named
- undo: gives no name
- batch: gives no name itself; names given by commands in it follow the rule (`bad_name` with `at`)
- interest: gives no name
- next_day, set_daily_limit: give no name
- schedule, cancel_payment, payments: give no name, see names-looked-up
- rename: `name` gives a name, so the rule applies; `" anna "` renames to `anna`; `account` gives none
- set_owner: `owner` names someone, so the rule applies (`" Ann Lee "` is stored as `Ann Lee`; empty, too long or not text is `bad_name`); `null` is no name and removes the owner. `by` gives no name (see by-field). `account` gives none
- set_minimum: gives no name, see names-looked-up
- split: gives no name, see names-looked-up
- summary: gives no name and looks up no account; it answers the names as stored (trimmed)

### names-looked-up (standing)
A command that only looks up an account gives no name: the value, also one that is not text, is compared as it is (not trimmed, not length-checked), and if no account has exactly that name it is `unknown_account`, never `bad_name`.
- open: does not concern it, it gives a name
- deposit, withdraw, balance, history: `" ann "`, `""` or a 13-character name answer `unknown_account`
- transfer: the same for `from` and for `to`
- freeze, unfreeze: like balance
- set_limit: like balance
- audit: does not concern it, it looks up no account
- set_fee: does not concern it, it looks up no account
- accounts, total: do not concern them, they look up no account
- close: like balance
- hold, holds, available: like balance
- release, capture: do not concern them, they name a hold, not an account
- undo: does not concern it, it looks up no account
- batch: looks up no account itself; commands in it look up as always
- interest: does not concern it, it looks up no account
- next_day: looks up no account
- set_daily_limit: like balance
- schedule: like transfer, for `from` and for `to`
- cancel_payment, payments: look up no account
- rename: like balance for `account`; `name` is a given name
- set_owner: like balance
- set_minimum: like balance
- split: like transfer, for `from` and for every `account` in `to`
- summary: looks up no account

### amounts (standing)
An `amount` must be a whole number of at least 1, otherwise `bad_amount`. It must be a JSON integer: `true`, `"5"`, `null`, `1.5` and also `5.0` or `1e3` are refused. There is no upper limit. The exceptions are amounts that are not money to be moved: the `amount` of `set_daily_limit`, a limit, may be 0 or `null`, and that of `set_minimum` may be 0 (changed: daily limits and minimum balances were added). A `weight` of `split` is checked like an amount, also `bad_amount` (changed: splitting was added).
- deposit, withdraw, transfer: check `amount`
- open, balance: do not concern them, they take no amount
- history: takes no amount; its `first` follows the same rule (see first)
- freeze, unfreeze: do not concern them, they take no amount
- set_limit: takes no `amount`; its `limit` follows the same rule except that 0 is allowed (see credit-limit)
- audit: takes no `amount`; its `first` follows the same rule (see first)
- set_fee: takes no `amount`; its `rate` follows the same rule except that 0 is allowed (see fees)
- accounts: takes no `amount`; its `first` follows the same rule (see first)
- total: does not concern it, it takes no amount
- close: does not concern it, it takes no amount
- hold: checks `amount`
- release, capture: take no amount; `hold` is not one (see unknown-hold)
- holds: takes no `amount`; its `first` follows the same rule (see first)
- available: does not concern it, it takes no amount
- undo: does not concern it, it takes no amount
- batch: takes no amount itself; amounts of commands in it are checked when their turn comes
- interest: takes no `amount`; its `rate` follows the same rule (at least 1, unlike the rate of set_fee)
- next_day: takes no amount; the amounts of its payments were checked by `schedule`
- set_daily_limit: its `amount` is a limit, so it follows the same rule except that 0 and `null` are allowed (see daily-limit)
- schedule: checks `amount`; `day` is not one (see bad-day)
- cancel_payment: takes no amount; `payment` is not one (see unknown-payment)
- payments: takes no `amount`; its `first` follows the same rule (see first)
- rename: takes no amount
- set_owner: takes no amount
- set_minimum: its `amount` is money to be kept, so it follows the same rule except that 0 is allowed (`null` is not)
- split: checks `amount`; every `weight` in `to` follows the same rule (see split)
- summary: takes no `amount`; its `first` follows the same rule (see first); `day` is not one (see bad-day)

### error-order (standing)
When several errors apply, the answer is the first of: `unknown_command`, `nothing_to_undo`, `bad_command`, `bad_name`, `bad_amount`, `bad_day`, `unknown_account`, `unknown_hold`, `unknown_payment`, `exists`, `reserved`, `same_account`, `closed`, `not_allowed`, `frozen`, `not_empty`, `over_daily_limit`, `insufficient`. A later requirement that adds an error says where it stands. (Changed: `same_account` was added directly after `exists`, for transfers. A bad `first` is `bad_amount` and stands where `bad_amount` does, as lists got `first`. `frozen` was added directly before `insufficient`, for freezing. `reserved` was added directly after `exists`, `closed` directly after `same_account` and `not_empty` directly after `frozen`, for closing accounts. `unknown_hold` was added directly after `unknown_account`, for holds. `nothing_to_undo` was added directly after `unknown_command`, for undo. `bad_command` was added directly after `nothing_to_undo`, for batches. `over_daily_limit` was added directly before `insufficient`, for daily limits. `bad_day` was added directly after `bad_amount` and `unknown_payment` directly after `unknown_hold`, for planned payments. `not_allowed` was added directly after `closed`, for owners.)
- open: `bad_name` before `exists`
- deposit: `bad_amount` before `unknown_account` before `closed`; `frozen` never applies (changed: money can reach a frozen account)
- withdraw: `bad_amount` before `unknown_account` before `closed` before `not_allowed` before `frozen` before `over_daily_limit` before `insufficient`
- balance: only `unknown_account` can apply
- transfer: `bad_amount` before `unknown_account` (either account) before `same_account` before `closed` (either account) before `not_allowed` (owner of `from`) before `frozen` (of `from`) before `over_daily_limit` (of `from`) before `insufficient`
- history: `bad_amount` (for `first`) before `unknown_account`
- freeze, unfreeze: `unknown_account` before `closed` before `not_allowed`
- set_limit: `bad_amount` (for `limit`) before `unknown_account` before `closed` before `not_allowed` before `insufficient`; `frozen` never applies
- audit: only `bad_amount` (for `first`) can apply
- set_fee: `unknown_command` (for `kind`) before `bad_amount` (for `rate`)
- accounts: only `bad_amount` (for `first`) can apply
- total: no error of this list can apply
- close: `unknown_account` before `reserved` before `closed` before `not_allowed` before `not_empty`; `frozen` never applies
- hold: `bad_amount` before `unknown_account` before `closed` before `not_allowed` before `insufficient`; `frozen` never applies
- release: `unknown_hold` before `not_allowed`
- capture: `unknown_hold` before `not_allowed` before `frozen` before `over_daily_limit`; it is never `insufficient`, and `closed` cannot happen (no closed account has a hold)
- holds: `bad_amount` (for `first`) before `unknown_account` before `closed`
- available: `unknown_account` before `closed`
- undo: only `nothing_to_undo` can apply
- batch: `bad_command` for the whole batch, before anything in it runs; then the commands in turn, each with its own order, the first refused one giving `error` and `at` (an earlier command's later error wins over a later command's earlier one)
- interest: `bad_amount` (for `rate`) before `frozen` (only a frozen `bank`, see interest)
- next_day: no error of this list can apply to it; the error of each refused payment is chosen in the order of transfer
- set_daily_limit: `bad_amount` before `unknown_account` before `reserved` before `closed` before `not_allowed`; `frozen` and `over_daily_limit` never apply
- schedule: `bad_amount` before `bad_day` before `unknown_account` (either account) before `same_account` before `closed` (either account) before `not_allowed` (owner of `from`); `frozen`, `over_daily_limit` and `insufficient` never apply
- cancel_payment: `unknown_payment` before `not_allowed`
- payments: only `bad_amount` (for `first`) can apply
- rename: `bad_name` (for `name`) before `unknown_account` (for `account`) before `exists` before `reserved` before `closed` before `not_allowed`; `frozen` never applies
- set_owner: `bad_name` (for `owner`) before `unknown_account` before `closed` before `not_allowed`; `frozen` never applies
- set_minimum: `bad_amount` before `unknown_account` before `reserved` before `closed` before `not_allowed` before `insufficient`; `frozen` and `over_daily_limit` never apply
- split: `bad_command` (for the form of `to`) before `bad_amount` (`amount` or any `weight`) before `unknown_account` (any account) before `same_account` before `closed` (any account) before `not_allowed` (owner of `from`) before `frozen` (of `from`) before `over_daily_limit` (of `from`) before `insufficient`
- summary: `bad_amount` (for `first`) before `bad_day`

### unknown-command (standing)
Any other `do` is `unknown_command`, whatever its other fields hold. So is a line that is not a command at all: not JSON (`NaN` and `Infinity` are not JSON), nested too deeply to be decoded, not an object (blank lines too), without `do`, or with a `do` that is not text. The program carries on with the next line.
- open, deposit, withdraw, balance, transfer, history, freeze, unfreeze, set_limit, audit, set_fee, accounts, total, close, hold, release, capture, holds, available: known values of `do`, matched exactly; only the commands listed here are known
- set_fee: a `kind` other than exactly `withdraw` or `transfer` (also one that is not text) is `unknown_command` too
- undo: `undo` is a known value of `do`, matched exactly
- batch: `batch` is a known value of `do`, matched exactly; something in `commands` that is no known command is refused in its turn with `unknown_command` and `at`
- interest: `interest` is a known value of `do`, matched exactly
- next_day, set_daily_limit: known values of `do`, matched exactly
- schedule, cancel_payment, payments: known values of `do`, matched exactly
- rename: `rename` is a known value of `do`, matched exactly
- set_owner: `set_owner` is a known value of `do`, matched exactly
- set_minimum: `set_minimum` is a known value of `do`, matched exactly
- split: `split` is a known value of `do`, matched exactly
- summary: `summary` is a known value of `do`, matched exactly

### fields-present (standing)
A known command may be assumed to have every field it needs. `first` is optional (see first). (Changed: `first` was added as the first optional field, for history and later lists.)
- open: `account`
- deposit, withdraw: `account`, `amount`
- balance: `account`
- transfer: `from`, `to`, `amount`
- history: `account`; may have `first`
- freeze, unfreeze: `account`
- set_limit: `account`, `limit`
- audit: none; may have `first`
- set_fee: `kind`, `rate`
- accounts: none; may have `first`
- total: none
- close: `account`
- hold: `account`, `amount`
- release, capture: `hold`
- holds: `account`; may have `first`
- available: `account`
- undo: needs no field
- batch: `commands`
- interest: `rate`
- next_day: needs no field
- set_daily_limit: `account`, `amount`
- schedule: `from`, `to`, `amount`, `day`
- cancel_payment: `payment`
- payments: none; may have `first`
- rename: `account`, `name`
- set_owner: `account`, `owner`
- set_minimum: `account`, `amount`
- every command may have `by` (see by-field); without it nobody is named, so an owned account refuses with `not_allowed` what needs permission (changed: owners were added)
- split: `from`, `to`, `amount`; a `to` of the wrong form is refused all the same (see split)
- summary: `day`; may have `first`

## Credit and settings

### credit-limit (standing)
Every account has a credit limit, a whole number of cents of at least 0, without upper limit; a new account has 0. The balance may go down to minus the limit: no command may take more out of an account, fee included, than `left` was before it (else `insufficient`; taking exactly that much is allowed). Money on hold counts as already gone (see held-money). The account `bank` is the exception: no limit holds for it (see bank-account). While the account has a minimum above 0, the credit limit does not count (see minimum-balance); it is still stored, can be set, and counts again when the minimum is 0. (Changed: fees, `bank`, holds and minimum balances were added.) `set_limit` sets it. A value for `limit` that is not a JSON integer of at least 0 (`true`, `"5"`, `null`, `1.5`, `5.0`, `-1`) is `bad_amount`. A limit under which the present balance would already be too low (balance minus all holds below minus the new limit) is refused with `insufficient`; a balance of exactly minus the limit is allowed. The lines below on what the limit allows are for an account whose minimum is 0.
- open: the new account has limit 0
- deposit: always allowed by the limit, also when the balance stays below zero
- withdraw: may take the balance, fee included, down to minus the limit
- balance: answers the balance, which may be negative; the limit is not part of it
- transfer: may take `from`, fee included, down to minus its limit; the limit of `to` plays no part
- history: `balance` of an entry may be negative
- freeze, unfreeze: keep the limit as it is
- set_limit: sets it
- audit: does not concern it, it only reads; `set_limit` commands are listed by name only
- set_fee: does not concern it, it neither reads nor changes a limit
- accounts: answers the balances, which may be negative; limits are not part of them
- total: adds up the balances, negative ones too; limits are not part of it
- close: needs a balance of exactly 0, no hold and no minimum; a negative balance within the limit is `not_empty`
- hold: may set aside at most balance plus limit minus the other holds
- release: keeps the limit
- capture: never goes below minus the limit, the money was set aside
- holds: does not concern it, it only reads
- available: the limit is part of its answer
- undo: brings back the earlier limits
- batch: has no part of its own; the limit is checked for each command in it at its turn, so a deposit earlier in the batch counts, a later one does not
- interest: takes money only from `bank`, for which no limit holds; limits neither add to nor lower interest, and a balance of 0 or below gets none
- next_day: keeps the limits; each payment is checked against them as a transfer
- set_daily_limit: a different limit; it neither reads nor changes the credit limit
- schedule: not checked against any limit
- cancel_payment, payments: neither read nor change a limit
- rename: the limit stays with the account; the old name, opened again, has limit 0
- set_owner: neither reads nor changes a limit
- set_minimum: neither reads nor changes the credit limit; while the minimum is above 0 the limit does not count (see minimum-balance)
- split: may take `from`, fee included, down to minus its limit; the limits of the receiving accounts play no part
- summary: `start` and `end` may be negative; limits are not part of them

### set-answers-before (standing)
Every command whose name begins with `set_`, also those added later, answers `before`: the value that the command sets, as it was valid until then (the initial value if it was never set, the same value if it is set again unchanged).
- open, deposit, withdraw, balance, transfer, history, freeze, unfreeze: do not concern them, their names do not begin with `set_`
- set_limit: answers `before`, the previous credit limit, 0 for a new account
- audit: does not concern it, its name does not begin with `set_`
- set_fee: answers `before`, the previous rate of that `kind`, 0 at the start
- accounts, total: do not concern them, their names do not begin with `set_`
- close: does not concern it, its name does not begin with `set_`
- hold, release, capture, holds, available: do not concern them, their names do not begin with `set_`
- undo: does not concern it, its name does not begin with `set_`; after it, `before` is the value of the earlier state
- batch: its name does not begin with `set_`; a `set_` command in it answers `before` as it was at its turn
- interest: does not concern it, its name does not begin with `set_`
- next_day: does not concern it, its name does not begin with `set_`
- set_daily_limit: answers `before`, the previous daily limit, `null` if there was none
- schedule, cancel_payment, payments: do not concern them, their names do not begin with `set_`
- rename: does not concern it, its name does not begin with `set_`; after it, `before` under the new name is the account's value
- set_owner: answers `before`, the previous owner, `null` if there was none
- set_minimum: answers `before`, the previous minimum, 0 if it was never set
- split: does not concern it, its name does not begin with `set_`
- summary: does not concern it, its name does not begin with `set_`

### bank-account (standing)
There is always an account named `bank`. It exists from the start with balance 0, without any entry and without an `open` in the audit. It always has enough money: its balance may go below zero without any limit, and taking money out of it is never `insufficient`. Wherever an answer says how much can still be taken out of an account, that is `null` for `bank`. It cannot be closed and cannot be given a daily limit or a minimum (all `reserved`). In everything else it is an account like any other. (Changed: closing accounts, daily limits and minimum balances were added.)
- open: `bank` (also `" bank "`) is `exists`
- deposit, balance, history: work on it as on any account
- withdraw: never `insufficient` on `bank`, no fee, `left` is `null`
- transfer: from `bank` never `insufficient`, no fee, `left` is `null`; to `bank` it is an ordinary transfer, `from` pays the fee
- freeze, unfreeze: work on it; while frozen no money can be taken out of it (see frozen-balance)
- set_limit: works on it and answers `before`, but the limit has no effect and no limit is `insufficient`
- audit: does not concern it, it looks up no account
- set_fee: does not concern it, it looks up no account
- accounts: lists `bank` like any account (it is never closed), also at the start and when its balance is 0 or negative
- total: includes the balance of `bank`
- close: refused with `reserved`
- hold: never `insufficient` on `bank`, whatever the amount
- release: works on holds of `bank` as on others
- capture: takes the money from `bank` also below zero, `left` is `null`
- holds: lists the holds of `bank` as of any account
- available: `null` for `bank`, also with holds
- undo: never removes `bank`; at the start, where only `bank` exists, it is `nothing_to_undo`
- batch: names no account itself; commands in it treat `bank` as always
- interest: `bank` gets no interest and pays all of it, never `insufficient`, also below zero; `left` is `null`
- next_day: names no account; its payments treat `bank` as `transfer` does
- set_daily_limit: refused with `reserved`, so `bank` never has a daily limit
- schedule: `bank` may be `from` or `to`
- cancel_payment: names no account
- payments: lists payments of `bank` like any other
- rename: `bank` cannot be renamed (`reserved`; `exists` if `name` is taken), and no account can be renamed to `bank` (`exists`)
- set_owner: `bank` can have an owner like any account (the requirement excluded none); then `withdraw`, `transfer` from it and so on need `by`, while fees, `interest` and `set_fee` need none
- set_minimum: refused with `reserved`, so `bank` never has a minimum
- split: from `bank` never `insufficient`, no fee, `left` is `null`; `bank` may be in `to`, then `from` pays the fee as for any split
- summary: lists `bank` first, like any account; fees it receives count in its `in`

### fees (standing)
`withdraw` and `transfer` each have a fee rate, a whole number of hundredths of a percent (50 is half a percent) of at least 0, without upper limit; both are 0 at the start. The fee is `amount * rate / 10000`, rounded up to whole cents. It is taken from the account the money leaves and given to `bank`, in addition to the command itself. That account needs enough for amount and fee together, otherwise `insufficient`. It is recorded after the entries of the command, with kind `fee`: first for the payer (negative), then for `bank`. A `split` costs the fee of one `transfer`, on its whole amount. When the money leaves `bank` there is no fee. A fee of 0 changes nothing and writes no entry. Only `withdraw`, `transfer` and `split` cost a fee. (Changed: splitting was added.)
- open, balance, history, freeze, unfreeze, set_limit, audit: do not concern them, they take no money out
- deposit: does not concern it, it costs no fee
- withdraw: costs the `withdraw` fee; the answered `balance` is the balance after the fee
- transfer: costs the `transfer` fee, paid by `from`; `to` gets the full `amount`
- set_fee: sets a rate; it applies to the commands that follow
- accounts, total: do not concern them, they take no money out
- close: does not concern it, it takes no money out
- hold, release, holds, available: do not concern them, they take no money out
- capture: takes money out, but costs no fee
- undo: costs no fee; it takes back a fee together with its command, and earlier rates
- batch: costs no fee itself; each command in it costs its own, at the rate valid at its turn
- interest: costs no fee
- next_day: costs no fee itself; each payment costs the `transfer` fee as rated at that moment, not at `schedule` (planned payments were added)
- set_daily_limit: takes no money out, costs no fee
- schedule, cancel_payment, payments: take no money out, cost no fee
- rename: takes no money out, costs no fee
- set_owner: takes no money out, costs no fee
- set_minimum: takes no money out, costs no fee
- split: costs the `transfer` fee once, on the whole `amount`, at the rate set for `transfer`; paid by `from`, the receiving accounts get their full shares
- summary: takes no money out, costs no fee; it answers fees paid in `fees` and fees `bank` received in `in`

## History and lists

### commands-recorded (standing)
Every accepted command that does not only read is recorded by its name (`do`), in the order of acceptance, over all accounts together, for `audit`. It is recorded once per accepted command, also when it changes nothing (a repeated `freeze`, a `set_limit` to the same value). A refused command is not recorded. The commands that only read are `balance`, `history`, `audit`, `accounts`, `total`, `holds`, `available`, `payments`, `summary` and all commands added later that only read; they are never recorded. `undo` is never recorded either, and what it takes back is no longer recorded. The commands inside a `batch` are not recorded one by one, only the `batch`, and the transfers of planned payments are not recorded, only the `next_day` that ran them. (Changed: undo, batches and planned payments were added.)
- open, deposit, withdraw, transfer, freeze, unfreeze, set_limit, set_fee: recorded (once, however many entries are written)
- balance, history, audit: not recorded, they only read
- accounts, total: not recorded, they only read
- close: recorded
- hold, release, capture: recorded
- holds, available: not recorded, they only read
- undo: not recorded, and it removes the name of the command it takes back
- batch: recorded once as `batch`, the commands in it are not recorded by themselves; also when it is empty or holds only reading commands (it counts as a command that does not only read)
- interest: recorded once, also when it pays nothing
- next_day, set_daily_limit: recorded
- schedule, cancel_payment: recorded
- payments: not recorded, it only reads
- rename: recorded
- set_owner: recorded
- set_minimum: recorded
- split: recorded once as `split`
- summary: not recorded, it only reads

### changes-recorded (standing)
Every change of an account's balance, whatever command causes it, is recorded as one entry of that account (except `undo`, which restores an earlier state and removes entries instead; changed: undo was added): `{"number": n, "kind": k, "amount": a, "balance": b, "day": d}`. `d` is the day on which the entry was written (see days; changed: days were added). `a` is the change in cents, negative when money leaves; `b` is the balance after the change. A change of zero cents is not recorded and uses up no number.
- open: does not concern it, a new account has balance 0 and no entries
- deposit: one entry, `amount` positive
- withdraw: one entry, `amount` negative; with a fee two more (see fees)
- balance, history: do not concern them, they only read
- transfer: two entries, `-amount` for `from` and `amount` for `to`; with a fee two more (see fees). (Changed: fees were added.)
- freeze, unfreeze: do not concern them, they change no balance and write no entry
- set_limit: does not concern it, it changes no balance and writes no entry
- audit: does not concern it, it only reads
- set_fee: does not concern it, it changes no balance and writes no entry
- accounts, total: do not concern them, they only read
- close: does not concern it, it changes no balance
- hold, release: do not concern them, they change no balance
- capture: one entry, `amount` negative
- holds, available: do not concern them, they only read
- undo: writes no entry; it removes the entries of the command it takes back
- batch: writes no entry of its own; the commands in it write theirs
- interest: one entry for `bank` (minus the sum), one for each account paid; interest of 0 writes none, a sum of 0 writes none at all
- next_day: its payments write the entries a `transfer` writes, fees too; a refused payment writes none
- set_daily_limit: changes no balance, writes no entry
- schedule, cancel_payment, payments: change no balance, write no entry
- rename: changes no balance, writes no entry; the account keeps its entries
- set_owner: changes no balance, writes no entry
- set_minimum: changes no balance, writes no entry
- split: one entry for `from` (`-amount`), one for each account in `to` whose share is above 0; with a fee two more
- summary: changes no balance; it adds up the entries of one day

### entry-kind (standing)
`kind` is the name of the command (its `do`) that caused the change, unless a requirement says otherwise. The entries of a fee have the kind `fee`. (Changed: fees were added.)
- open, balance, history: do not concern them, they change no balance
- deposit: `deposit`
- withdraw: `withdraw`; `fee` on the fee entries
- transfer: `transfer`, on both entries; `fee` on the fee entries
- freeze, unfreeze: do not concern them, they change no balance
- set_limit: does not concern it, it changes no balance
- audit: does not concern it, it changes no balance
- set_fee: does not concern it, it changes no balance
- accounts, total: do not concern them, they change no balance
- close: does not concern it, it changes no balance
- capture: `capture`
- hold, release, holds, available: do not concern them, they change no balance
- undo: does not concern it, it writes no entry
- batch: the entries have the kind of the command in the batch (`deposit`, `fee`, ...), never `batch`
- interest: `interest`, on the entry of `bank` too
- next_day: the entries of its payments have the kind `transfer`, never `next_day`; `fee` on the fee entries
- set_daily_limit: does not concern it, it changes no balance
- schedule, cancel_payment, payments: do not concern them, they change no balance
- rename: does not concern it, it changes no balance
- set_owner: does not concern it, it changes no balance
- set_minimum: does not concern it, it changes no balance
- split: `split`, on the entries of `from` and of the receivers; `fee` on the fee entries
- summary: changes no balance; it counts negative entries of kind `fee` in `fees`, other negative ones in `out`

### entry-number (standing)
`number` counts 1, 2, 3, ... over all accounts together, without gaps, in the order the entries are written. Entries removed by `undo` do not count. (Changed: undo was added.)
- open, balance, history: do not concern them, they write no entry
- deposit: takes the next number
- withdraw: takes the next number, with a fee the next three
- transfer: takes two numbers, the lower one for `from`; with a fee four
- freeze, unfreeze: do not concern them, they write no entry
- set_limit: does not concern it, it writes no entry
- audit: does not concern it, it writes no entry
- set_fee: does not concern it, it writes no entry
- accounts, total: do not concern them, they write no entry
- close: does not concern it, it writes no entry
- capture: takes the next number
- hold, release, holds, available: do not concern them, they write no entry (hold numbers are counted apart)
- undo: writes no entry; the numbers of removed entries are given out again
- batch: takes the numbers of the commands in it, in their order; a refused batch uses up none
- interest: takes one number for `bank`, then one per account paid, in list order
- next_day: takes the numbers of its payments' entries, in the order tried; numbers go on over the days
- set_daily_limit: does not concern it, it writes no entry
- schedule, cancel_payment, payments: write no entry (payment numbers are counted apart)
- rename: writes no entry; entries keep their numbers
- set_owner: does not concern it, it writes no entry
- set_minimum: does not concern it, it writes no entry
- split: takes one number for `from`, then one per receiver with a share above 0, then with a fee two
- summary: writes no entry

### entry-order-within-command (standing)
A command that changes several balances writes one entry per account: first for the account the money leaves, then for the account or accounts it reaches. A fee comes after all these entries, again the paying account first, then `bank`; so an account can get several entries from one command. (Changed: fees were added.)
- open, balance, history: do not concern them, they change no balance
- deposit: does not concern it, it changes one balance
- withdraw: its entry, then the fee of `account`, then the fee for `bank`
- transfer: `from`, `to`, then the fee of `from`, then the fee for `bank` (also when `to` is `bank`)
- freeze, unfreeze: do not concern them, they change no balance
- set_limit: does not concern it, it changes no balance
- audit: does not concern it, it changes no balance
- set_fee: does not concern it, it changes no balance
- accounts, total: do not concern them, they change no balance
- close: does not concern it, it changes no balance
- capture: does not concern it, it changes one balance
- hold, release, holds, available: do not concern them, they change no balance
- undo: does not concern it, it writes no entry
- batch: the entries of each command in it, complete with its fee, before those of the next
- interest: `bank` first with the whole sum, then each account paid, in the order of account-list-order
- next_day: the entries of each payment, complete with its fee, before those of the next
- set_daily_limit: does not concern it, it changes no balance
- schedule, cancel_payment, payments: do not concern them, they change no balance
- rename: does not concern it, it changes no balance
- set_owner: does not concern it, it changes no balance
- set_minimum: does not concern it, it changes no balance
- split: `from`, then the receivers in the order of `to`, then the fee of `from`, then the fee for `bank` (also when `bank` is in `to`)
- summary: does not concern it, it changes no balance

### list-order (standing)
Every list of things that have a number begins with the highest number. The exceptions are `entries` of `history`, which is oldest (lowest number) first, and `failed` of `next_day`, which is in the order tried, so lowest payment number first (changed: planned payments were added).
- open, deposit, withdraw, balance, transfer: do not concern them, they answer no list
- history: the exception, oldest first
- freeze, unfreeze: do not concern them, they answer no list
- set_limit: does not concern it, it answers no list
- audit: does not concern it, commands have no number; `commands` is oldest first (see audit)
- set_fee: does not concern it, it answers no list
- accounts: does not concern it, accounts have no number; `bank` first, then by name (see account-list-order)
- total: does not concern it, it answers no list
- close: does not concern it, it answers no list
- holds: highest hold number first
- hold, release, capture, available: do not concern them, they answer no list
- undo: does not concern it, it answers no list
- batch: `results` have no number; they are in the order of `commands`. Lists inside a result keep their own order
- interest: does not concern it, it answers no list
- next_day: `failed` is the exception, lowest payment number first
- set_daily_limit: does not concern it, it answers no list
- schedule, cancel_payment: do not concern them, they answer no list
- payments: highest payment number first, whatever their days
- rename: answers no list; holds and payments keep their numbers and so their places
- set_owner: does not concern it, it answers no list
- set_minimum: does not concern it, it answers no list
- split: does not concern it, `shares` are amounts without a number; they are in the order of `to`
- summary: does not concern it, accounts have no number; `bank` first, then by name

### first (standing)
Every command that only reads and whose answer has a list can carry `first`, a whole JSON integer of at least 1 (checked like amounts, no upper limit), otherwise `bad_amount` (also for `null`). The list in the answer then holds only its first so many entries, in the list's own order; all else in the answer stays the same. A shorter list is answered whole. Without `first` the list is whole.
- open, deposit, withdraw, transfer: do not concern them, they change things; a `first` field is ignored
- balance: does not concern it, its answer has no list; a `first` field is ignored
- history: takes `first`, so it answers the oldest so many entries
- freeze, unfreeze: do not concern them, they change things; a `first` field is ignored
- set_limit: does not concern it, it changes things; a `first` field is ignored
- audit: takes `first`, so it answers the oldest so many names
- set_fee: does not concern it, it changes things; a `first` field is ignored
- accounts: takes `first`, so it answers the first so many accounts of its list order (`bank` first)
- total: does not concern it, its answer has no list; a `first` field is ignored
- close: does not concern it, it changes things; a `first` field is ignored
- hold, release, capture: do not concern them, they change things; a `first` field is ignored
- holds: takes `first`, so it answers that many holds with the highest numbers
- available: does not concern it, its answer has no list; a `first` field is ignored
- undo: does not concern it, it changes things; a `first` field is ignored
- batch: changes things; a `first` on the batch itself is ignored, a reading command in it takes its own `first`
- interest: changes things; a `first` field is ignored
- next_day, set_daily_limit: change things; a `first` field is ignored
- schedule, cancel_payment: change things; a `first` field is ignored
- payments: takes `first`, so it answers that many payments with the highest numbers
- rename: changes things; a `first` field is ignored
- set_owner: changes things; a `first` field is ignored
- set_minimum: changes things; a `first` field is ignored
- split: changes things; a `first` field is ignored
- summary: takes `first`, so it answers the first so many accounts of its list order

### account-list-order (standing)
Every list of accounts in any answer, also in the answers of commands added later, has `bank` first (exactly that name; `Bank` is an ordinary account). The others follow sorted by name without regard to upper and lower case (compare the names after Unicode case folding, Python's `str.casefold`); names that are then equal are sorted by plain text comparison of the names themselves (`Ann` before `ann`). This goes before any other order of lists. (Changed: `bank` took its place by its name before; the requirement "frozen accounts and the bank" puts it first.)
- open, deposit, withdraw, balance, transfer, freeze, unfreeze, set_limit, set_fee, total: do not concern them, they answer no list
- history: does not concern it, it lists entries of one account, not accounts
- audit: does not concern it, it lists command names, not accounts
- accounts: its list is sorted this way; closed accounts are not in it (see closed-not-listed)
- close: does not concern it, it answers no list
- hold, release, capture, available: do not concern them, they answer no list
- holds: does not concern it, it lists holds of one account, not accounts
- undo: does not concern it, it answers no list
- batch: `results` is no list of accounts; an `accounts` result inside it is sorted as always
- interest: answers no list, but writes the accounts' entries in this order
- next_day: `failed` lists payments, not accounts
- set_daily_limit: does not concern it, it answers no list
- schedule, cancel_payment: answer no list
- payments: lists payments, not accounts; sorted by number (see list-order)
- rename: answers no list; later lists sort the account by its new name
- set_owner: does not concern it, it answers no list
- set_minimum: does not concern it, it answers no list
- split: `shares` is no list of accounts; it and the entries follow the order of `to`, as required
- summary: its list is sorted this way

## Owners

### set_owner
`{"do": "set_owner", "account": "ann", "owner": "Ann Lee"}` gives the account that owner, `"owner": null` removes it, and answers `before` (see set-answers-before). A new account has no owner. A missing account is `unknown_account`; a closed one is `closed`; if the account already has an owner, `by` must be that owner (`not_allowed`). An account without owner can be given one by anybody.

### by-field
Every command can carry `by`, the name of the person who gives it. It gives nobody a name, it says who is there, so like a looked-up name it is compared as it is with the stored owner: not trimmed, not length-checked, upper and lower case differ, never `bad_name`. Anything else than the owner's exact name (also no `by`, `null`, a number) is not the owner. Where no permission is needed, `by` is ignored. In a batch each command carries its own `by`; a `by` on the batch counts for nothing.

### owner-permission (standing)
When an account has an owner, every command, also those added later, that takes money out of it, sets its money aside, or changes anything else about it (its settings, its name, its owner, its holds, the planned payments from it, closing it) needs `by` equal to the owner, else `not_allowed` (directly after `closed`). Putting money in and reading need none. Commands about the whole program (`set_fee`, `interest`, `next_day`, `undo`) need none, also when they move money of an owned account, and planned payments need none when their day comes. What counts is the owner at the time of the command. Only the owner of the account a command acts on is asked: when `close` or `rename` of that account also ends or renames a planned payment from another account to it, that other owner is not asked (chosen: one `by` cannot be two owners, and the payment only follows its receiver).
- open: needs none, a new account has no owner
- deposit: needs none, money comes in
- withdraw: needs the owner of `account`
- transfer: needs the owner of `from`; that of `to` plays no part
- balance, history, audit, accounts, total, holds, available, payments: only read, need none
- freeze, unfreeze, set_limit, set_daily_limit: need the owner (settings)
- set_owner: needs the present owner
- set_minimum: needs the owner (a setting)
- rename, close: need the owner
- hold: needs the owner (sets money aside)
- release, capture: need the owner of the hold's account
- schedule: needs the owner of `from`; that of `to` plays no part
- cancel_payment: needs the owner of the payment's `from`
- set_fee, interest, undo: about the whole program, need none
- next_day: needs none, and its payments need none
- batch: needs none itself; each command in it is checked with its own `by` against the owner at its turn
- split: needs the owner of `from`; those of the receiving accounts play no part
- summary: only reads, needs none

## Freezing

### frozen-balance (standing)
An account is frozen or not; a new one is not. While it is frozen, no command may take money out of it: a command that would do so is refused with `frozen` and changes nothing at all. Money can reach a frozen account, by every command, also those added later (interest and fees too). So only the accounts whose balance a command would lower matter; a change of zero cents takes nothing out and is not refused. Everything else stays possible on a frozen account (reading it, unfreezing it, closing it, and whatever takes no money out of it). `undo` is no taking out in this sense: it restores an earlier state and is never refused with `frozen`. (Changed: before, no command could change a frozen balance in either direction, and `interest` skipped frozen accounts; the requirement "frozen accounts and the bank" lets money reach them.)
- open: does not concern it, it moves no money; the name of a frozen account is still `exists`
- deposit: works on a frozen account
- withdraw: refused on a frozen account, also when the amount is more than the balance; a fee goes to `bank` also if `bank` is frozen
- balance, history: work as always, they only read
- transfer: refused if `from` is frozen; `to` may be frozen, and so may `bank` when it gets the fee
- freeze, unfreeze: move no money, work on frozen and unfrozen accounts
- set_limit: moves no money, works on frozen and unfrozen accounts
- audit: works as always, it only reads
- set_fee: moves no money, works whatever is frozen
- accounts, total: work as always, they only read; frozen accounts are listed and counted
- close: moves no money, so a frozen account with balance 0 can be closed
- hold, release: take no money out, work on frozen accounts
- capture: refused on a frozen account; the hold stays
- holds, available: work as always, they only read
- undo: never refused with `frozen`, also when it takes back money that reached an account that is frozen at that moment (a `deposit` after the `freeze`), so that account's balance goes down again
- batch: a command in it that would take money out of a frozen account refuses the whole batch with `frozen`, also if a later command would unfreeze; `freeze` and `unfreeze` in it hold from their turn on
- interest: pays frozen accounts like others; a frozen `bank` is the payer and refuses it with `frozen` if the sum is above 0
- next_day: never refused with `frozen`; a payment whose `from` is frozen goes to `failed` with `frozen`
- set_daily_limit: moves no money, works on frozen and unfrozen accounts
- schedule, cancel_payment: move no money, work on frozen accounts
- payments: works as always, it only reads
- rename: moves no money, works on frozen accounts; the account stays frozen under the new name
- set_owner: moves no money, works on frozen accounts
- set_minimum: moves no money, works on frozen and unfrozen accounts
- split: refused if `from` is frozen; accounts in `to` may be frozen, and so may `bank` when it gets the fee
- summary: works as always, it only reads

### minimum-balance (standing)
An account has a minimum, an amount that must stay in it, a whole number of cents of at least 0 without upper limit; at the start it is 0. `bank` has none. While it is above 0, the credit limit does not count, and the account has enough money only for what leaves at least the minimum: what can be taken out or set aside is balance minus minimum minus all holds, fees included in what is taken. This holds also for commands added later. While it is 0, the credit limit counts as usual. An account with a minimum above 0 cannot be closed: `not_empty`.
- open: a new account has minimum 0
- deposit: always allowed, also when the balance stays below the minimum
- withdraw: amount and fee together must leave at least the minimum, else `insufficient`
- transfer: the same for `from`; the minimum of `to` plays no part
- balance: answers the whole balance, the minimum included
- history: does not concern it, a minimum writes no entry
- freeze, unfreeze: keep the minimum
- set_limit: stores the limit and answers `before` also while the minimum is above 0; it cannot be `insufficient` then
- audit: does not concern it; `set_minimum` is listed by name
- set_fee: neither reads nor changes a minimum
- accounts, total: answer whole balances
- close: `not_empty` while the minimum is above 0
- hold: may set aside at most what `available` answers, so the minimum stays besides the holds
- release: keeps the minimum
- capture: cannot go below the minimum, the money was set aside besides it
- holds: does not concern it, it lists holds only
- available: answers balance minus minimum minus holds while the minimum is above 0
- undo: brings back the earlier minimums
- batch: each command in it is checked against the minimum at its turn
- interest: takes money only from `bank`, which has no minimum; interest is on the whole balance
- next_day: keeps minimums; each payment is checked against them as a transfer
- set_daily_limit: a different limit; neither reads nor changes the minimum
- schedule: not checked against any minimum
- cancel_payment, payments: neither read nor change a minimum
- rename: the minimum stays with the account
- set_owner: neither reads nor changes a minimum
- set_minimum: sets it
- split: amount and fee together must leave at least the minimum of `from`; minimums of receivers play no part
- summary: answers whole balances

## Holds

### held-money (standing)
A hold sets an amount of one account aside until it ends, by `release` or `capture`. It changes no balance. Money on hold cannot be used for anything else: wherever the program decides whether an account has enough money, also in commands added later, all holds of the account that have not ended count as already gone (`Bank.available` = balance plus credit limit minus holds, or balance minus minimum minus holds while the minimum is above 0, see minimum-balance; `bank` still always has enough). An account with a hold cannot be closed: `not_empty`. (Changed: minimum balances were added.)
- open: does not concern it, a new account has no holds
- deposit: does not concern it, it decides nothing about enough money
- withdraw, transfer: holds count as gone for amount and fee, else `insufficient`
- balance: answers the balance, holds not taken off
- history: does not concern it, holds write no entry
- freeze, unfreeze: keep the holds
- set_limit: `insufficient` if balance minus holds is below minus the new limit
- set_fee, audit: do not concern them
- accounts, total: answer balances, holds not taken off
- close: `not_empty` with a hold, also at balance 0
- hold: needs enough money besides the other holds, else `insufficient`
- release, capture: end the hold
- holds: lists the holds that have not ended
- available: answers what is left besides the holds
- undo: brings back the earlier holds, ended ones too
- batch: holds made or ended earlier in the batch count at once for later commands in it
- interest: decides nothing about enough money; interest is on the whole balance, money on hold included
- next_day: holds stay over the days; they count as gone for its payments
- set_daily_limit: does not concern it, holds are no money that left; it is never `insufficient`
- schedule: decides nothing about enough money, and a planned payment sets nothing aside
- cancel_payment, payments: do not concern them
- rename: decides nothing about enough money; the holds stay with the account
- set_owner: decides nothing about enough money; holds stay when the owner changes
- set_minimum: `insufficient` if a minimum above 0 is more than the balance minus holds
- split: holds of `from` count as gone for amount and fee, else `insufficient`
- summary: answers balances, holds not taken off; holds are neither `out` nor anything else

### unknown-hold (standing)
A `hold` field must be the number of a hold that has not ended, otherwise `unknown_hold`. That covers numbers never given, ended holds and every value that is not a JSON integer (`true`, `"1"`, `1.0`, `null`, a list). It stands directly after `unknown_account`.
- release, capture: refuse with it
- hold, holds, available: do not concern them, they take no hold number
- open, deposit, withdraw, balance, transfer, history, freeze, unfreeze, set_limit, set_fee, audit, accounts, total, close: do not concern them, they take no hold number
- undo: takes no hold number; a hold it takes back counts as never given
- batch: takes no hold number itself; a later command in it may name a hold made earlier in it
- interest: takes no hold number
- next_day, set_daily_limit: take no hold number
- schedule, cancel_payment, payments: take no hold number
- rename: takes no hold number; holds keep their numbers
- set_owner: takes no hold number
- set_minimum: takes no hold number
- split: takes no hold number
- summary: takes no hold number

## Closing

### closed-refused (standing)
A closed account stays closed for good (only `undo` of the `close` reopens it; changed: undo was added) and keeps its name, balance (0) and history. It still answers `balance` and `history`. Every other command that names it, also every command added later (also one that only reads), is refused with `closed`; errors earlier in the order come first.
- open: its name stays taken: `exists`
- deposit, withdraw, freeze, unfreeze, set_limit: `closed`
- transfer: `closed` if `from` or `to` is closed
- balance, history: answer as before
- set_fee, audit, accounts, total: do not concern them, they name no account
- close: closing a closed account is `closed`
- hold, holds, available: `closed`
- release, capture: do not concern them: an account with a hold cannot be closed, so their hold is never on a closed one
- undo: names no account; it can take back a `close`
- batch: names no account itself; a command in it naming an account closed before or earlier in the batch is refused with `closed`
- interest: names no account; a closed account has balance 0 and gets nothing, it does not make the command fail
- next_day: names no account; its payments never meet a closed account, as `close` ends them
- set_daily_limit: `closed`
- schedule: `closed` if `from` or `to` is closed
- cancel_payment, payments: name no account
- rename: a closed `account` is `closed`; its name is taken for `name` (`exists`)
- set_owner: `closed`, also with `owner` `null`
- set_minimum: `closed`
- split: `closed` if `from` or any account in `to` is closed, also one whose share would be 0
- summary: names no account; a closed account is left out (see closed-not-listed)

### closed-ends-plans (standing)
When an account is closed, whatever is still planned for a later time with it, on either side (as payer or as receiver, or in any other role), ends without having happened: it is never carried out, changes nothing and writes no entry. Only `undo` of the `close` brings it back. (Changed: undo was added.)
- open, deposit, withdraw, balance, transfer, history, freeze, unfreeze, set_limit, set_fee, audit, accounts, total: plan nothing for later
- close: ends all such plans: every planned payment from or to the account is dropped, in `Bank.close` (changed: planned payments were added)
- hold, release, capture, holds, available: plan nothing for later; a hold is not a plan, it prevents closing (see held-money)
- undo: plans nothing; taking back a `close` brings the ended plans back
- batch: plans nothing
- interest: plans nothing
- next_day: plans nothing; an ended payment is not run and not listed in `failed`
- set_daily_limit: plans nothing for later; a daily limit is a setting, not a plan
- schedule: makes such a plan
- cancel_payment: an ended payment is `unknown_payment`
- payments: does not list ended payments
- rename: plans nothing and ends no plan; planned payments go on with the new name
- set_owner: plans nothing and ends no plan; planned payments stay when the owner changes
- set_minimum: plans nothing for later; a minimum is a setting, not a plan
- split: plans nothing for later
- summary: plans nothing for later

### closed-not-listed (standing)
A closed account appears in no list of accounts, also not in lists added later. `first` counts only the accounts that are listed. (`history` and `audit` are not lists of accounts.)
- open, deposit, withdraw, balance, transfer, freeze, unfreeze, set_limit, set_fee, close: answer no list
- history: does not concern it, it lists entries; it works for a closed account
- audit: does not concern it, it lists command names, `close` among them
- accounts: leaves closed accounts out
- total: answers no list; a closed account has balance 0, so the sum is the same with or without it
- hold, release, capture, holds, available: answer no list of accounts
- undo: answers no list; an account whose `close` it takes back is listed again
- batch: `results` is no list of accounts; an `accounts` result inside leaves out what was closed by then
- interest: answers no list; a closed account gets no entry
- next_day: `failed` is no list of accounts
- set_daily_limit: answers no list
- schedule, cancel_payment: answer no list
- payments: lists payments, not accounts; those of a closed account have ended (see closed-ends-plans)
- rename: answers no list; a closed account cannot be renamed
- set_owner: answers no list
- set_minimum: answers no list
- split: answers no list of accounts
- summary: leaves closed accounts out, also for days on which they were open and had entries

## Commands

### open
`{"do": "open", "account": name}` opens an account with balance 0. A name already in use, also that of a closed account, is refused with `exists`.

### deposit
`{"do": "deposit", "account": name, "amount": n}` adds `n` to the account and answers `balance`, the new balance. A missing account is `unknown_account`.

### withdraw
`{"do": "withdraw", "account": name, "amount": n}` takes `n` from the account and answers `balance`, the new balance, and `left` (see left; added because every command that takes money out answers it). It also takes the fee (see fees), and `balance` is the one after the fee. More than could be taken out (see left. Changed: credit limits, holds, minimum balances) is `insufficient`, the fee counting too; exactly that much is allowed. `bank` is never `insufficient` (see bank-account). Before `insufficient`, `n` (without the fee) can be `over_daily_limit` (see daily-limit; changed: daily limits were added). A missing account is `unknown_account`.

### balance
`{"do": "balance", "account": name}` answers `balance`. A missing account is `unknown_account`.

### transfer
`{"do": "transfer", "from": a, "to": b, "amount": n}` moves `n` from account `a` to account `b` and answers `left` of `a`, no balance. If either account is missing it is `unknown_account`. `a` and `b` being the same (existing) account is `same_account`, whatever the amount and balance. If `amount` plus the fee (see fees) is more than could be taken out of `a` (see left) it is `insufficient`; exactly that much is allowed. `bank` as `a` is never `insufficient`. Before `insufficient`, `amount` can be `over_daily_limit` for `a` (see daily-limit; changed: daily limits were added).

### history
`{"do": "history", "account": "ann"}` answers `entries`, the list of the account's entries (see changes-recorded), oldest first; empty if its balance never changed. It can carry `first`. A missing account is `unknown_account`.

### freeze, unfreeze
`{"do": "freeze", "account": "ann"}` makes the account frozen (see frozen-balance), `{"do": "unfreeze", "account": "ann"}` makes it not frozen. Both answer `{"ok": true}`, also when the account already is in that state (states do not count up: one `unfreeze` undoes any number of `freeze`). A missing account is `unknown_account`.

### close
`{"do": "close", "account": "ann"}` closes the account (see closed-refused, closed-ends-plans, closed-not-listed) and answers `{"ok": true}`. A missing account is `unknown_account`; `bank` is `reserved` (it cannot be closed); an account already closed is `closed`; a balance other than 0, positive or negative, a hold that has not ended, or a minimum above 0, is `not_empty` (changed: holds and minimum balances were added). A frozen account can be closed.

### set_fee
`{"do": "set_fee", "kind": "withdraw", "rate": 50}` sets the fee rate of the command `kind`, `withdraw` or `transfer` (see fees), and answers `before`, the previous rate. A `rate` that is not a JSON integer of at least 0 is `bad_amount`. Any other `kind` is `unknown_command` (the requirement named no error for it; chosen because there is no such command to set a fee for).

### audit
`{"do": "audit"}` answers `commands`, the list of the names of the recorded commands (see commands-recorded), oldest first: just the texts, e.g. `["open", "deposit"]`. Empty if there are none. It can carry `first`. It needs no account.

### set_limit
`{"do": "set_limit", "account": "ann", "limit": 300}` sets the credit limit of the account (see credit-limit) and answers `before` (see set-answers-before). A missing account is `unknown_account`.

### accounts
`{"do": "accounts"}` answers `accounts`, a list with one `{"account": name, "balance": b}` for every account that is not closed (see closed-not-listed), `bank` included, `bank` first and the others by name (see account-list-order). It can carry `first` (see first). It only reads.

### total
`{"do": "total"}` answers `total`, the sum of the balances of all accounts, `bank` included; it may be negative or zero. It only reads.

### hold
`{"do": "hold", "account": "ann", "amount": 100}` sets the amount aside (see held-money) and answers `hold`, the number of this hold: 1, 2, 3, ... over all accounts, never used twice, except that the number of a hold taken back by `undo` is given out again (changed: undo was added). More than could be taken out (see left) is `insufficient`; exactly that much is allowed. No money is taken and there is no fee. A missing account is `unknown_account`.

### release
`{"do": "release", "hold": 1}` ends the hold, so its money can be used again, and answers `{"ok": true}`.

### capture
`{"do": "capture", "hold": 1}` ends the hold and takes its whole amount out of the hold's account, without fee. It answers `left` (see left). If the amount may not leave the account any more today it is `over_daily_limit` and the hold stays (see daily-limit; changed: daily limits were added).

### holds
`{"do": "holds", "account": "ann"}` answers `holds`, a list with one `{"hold": n, "amount": a}` for every hold of the account that has not ended, highest number first. It can carry `first`. It only reads. A missing account is `unknown_account`.

### available
`{"do": "available", "account": "ann"}` answers `available`, the amount that can still be taken out (see left; changed: minimum balances were added); `null` for `bank`. It only reads. A missing account is `unknown_account`.

### undo
`{"do": "undo"}` takes back the last accepted command that does not only read (a `batch` as a whole), whatever command it was, also commands added later, and answers `{"ok": true}`. Afterwards everything is exactly as if that command had never been given: balances, accounts, frozen and closed states, limits, fee rates, holds, entries, `audit`, all other answers and the numbers given out next. Repeating it goes further back, to the very start. `undo` never appears in `audit` and cannot be undone (there is no redo). A command accepted without changing anything (a repeated `freeze`) still counts as one that can be taken back; reading and refused commands do not count and are skipped. When nothing is left to take back it is `nothing_to_undo`.

### next_day
`{"do": "next_day"}` goes to the next day (see days) and answers `day`, its number, and `failed`. Then it runs the planned payments of the new day in the order of their numbers, each exactly as if `{"do": "transfer", "from": ..., "to": ..., "amount": ...}` was given on the new day (fee rate, freezing, holds, limits as they are then, and as left by the payments before it), except that it needs no permission and so is never `not_allowed` (changed: owners were added). Each of them, run or refused, is then no longer to come. `failed` is a list of `{"payment": n, "error": "<code>"}` for the refused ones, in the order tried; a refused payment is dropped, not tried again. (Changed: planned payments were added.)

### schedule
`{"do": "schedule", "from": "ann", "to": "bob", "amount": 100, "day": 3}` plans a transfer and answers `payment`, its number: 1, 2, 3, ..., never used twice, except that the number of one taken back by `undo` is given out again. It moves nothing yet. Whether the accounts are frozen, have enough money or are within their daily limit does not matter yet. `amount` follows amounts, `day` bad-day; then `unknown_account`, `same_account`, `closed` as for `transfer`.

### bad-day
A `day` field must be a JSON integer, otherwise `bad_day` (also `true`, `"3"`, `3.0`, `null`). For `schedule` it must be larger than the current day, without upper limit; for `summary` it must be from 1 to the current day. (Changed: day summaries were added, which ask about a day up to today.) It stands directly after `bad_amount`.

### cancel_payment
`{"do": "cancel_payment", "payment": 1}` cancels the planned payment, so it never runs, and answers `{"ok": true}`.

### unknown-payment
A `payment` field must be the number of a payment still to come, otherwise `unknown_payment`: numbers never given, cancelled payments, those whose day has come (run or refused), those ended by `close`, and every value that is not a JSON integer. It stands directly after `unknown_hold`.

### payments
`{"do": "payments"}` answers `payments`, a list with one `{"payment": n, "from": a, "to": b, "amount": x, "day": d}` for every payment still to come, of all accounts, highest number first (see list-order). It can carry `first`. It only reads.

### set_daily_limit
`{"do": "set_daily_limit", "account": "ann", "amount": 1000}` sets the daily limit of the account (see daily-limit) and answers `before` (see set-answers-before). `amount` is a JSON integer of at least 0 or `null` for no limit; anything else is `bad_amount`. A missing account is `unknown_account`; `bank` is `reserved`; a closed account is `closed`.

### split
`{"do": "split", "from": "ann", "to": [{"account": "bob", "weight": 2}, {"account": "cid", "weight": 1}], "amount": 100}` takes `amount` from `from`, divides it over the accounts in `to` by weight (see split-shares) and answers `shares`, the list of the amounts in the order of `to`, and `left` of `from` (see left; added because every command that takes money out answers it). `to` lists one or more accounts, each with its `weight`, a JSON integer of at least 1 without upper limit, otherwise `bad_amount`. A `to` that is not a list, is empty, or holds something that is not an object with `account` and `weight` is `bad_command` (the requirement named no error for it; chosen as for the `commands` of batch). In a batch such a `split` is refused in its turn, with `at`; only what batch-contents names refuses a batch before it runs. An account that appears twice in `to`, or is also `from`, is `same_account`. A split costs the fee of one `transfer` (see fees). The entries of the receiving accounts come in the order of `to`.

### split-shares
The share of an account is `amount * weight / (sum of all weights)`, first rounded down. The cents then left over go, one each, to the shares that lost the most by rounding, and to the earlier one in `to` when they lost the same. So the shares add up to `amount`; a share may be 0.

### summary
`{"do": "summary", "day": 2}` answers `accounts`, a list with one `{"account": name, "start": s, "in": i, "out": o, "fees": f, "end": e}` for every account that is not closed now (see closed-not-listed), `bank` included, in the order of account-list-order. Every such account is listed, also one without entries that day, and also one opened after that day (all zeros). It can carry `first`. It only reads. `day` follows bad-day.

### summary-values
For the day asked about: `start` is the balance before the first entry of that day, `end` the balance after the last; without an entry that day both are the balance left by the latest earlier day, 0 if there is none. `in` is the sum of all money that came into the account that day (fees that `bank` receives too), `fees` the sum of the fees the account paid, `out` the sum of all other money that left it. `in`, `out` and `fees` are never negative; `start` and `end` may be. So `end` = `start` + `in` - `out` - `fees`. Entries taken back by `undo` do not count.

### set_minimum
`{"do": "set_minimum", "account": "ann", "amount": 200}` sets the minimum of the account (see minimum-balance) and answers `before` (see set-answers-before). `amount` is a JSON integer of at least 0, otherwise `bad_amount`. A missing account is `unknown_account`; `bank` is `reserved`; a closed account is `closed`. A minimum that the account does not have now, that is, more than its balance minus all holds (credit does not count), is refused with `insufficient`; exactly that much is allowed. An `amount` of 0 is never `insufficient`, also with a balance below zero (chosen: it asks for no money to be there).

### interest
`{"do": "interest", "rate": 150}` pays interest to every account other than `bank` that has a balance above zero, frozen or not. `rate` is in hundredths of a percent (150 is 1.5 percent) and must be a JSON integer of at least 1, without upper limit, otherwise `bad_amount`. The interest of an account is its balance times the rate (`balance * rate / 10000`), rounded down (see rounding). It is paid out of `bank`: one entry for `bank` with the whole sum, then one entry for each account, in the order of account-list-order. It answers `paid`, the sum of all interest (0 if nobody gets any), and `left`, `null` (see left). (Changed: frozen accounts were skipped before; the requirement "frozen accounts and the bank" gives them interest.) A frozen `bank` is the payer, money would leave it, so by frozen-balance the command is refused with `frozen` if the sum is above 0, and accepted if it is 0.

### batch
`{"do": "batch", "commands": [c, ...]}` runs the commands in order, each as if given alone at that moment (so it sees what the earlier ones did), and answers `results`, the list of their answers, each complete with its `ok`. When one is refused, the whole batch is refused and changes nothing; the answer is `{"ok": false, "error": "<its code>", "at": <its position, starting at 0>}`, and the commands after it do not matter. A batch is one command: `audit` lists it once as `batch` (an `audit` inside a batch does not see that batch yet), one `undo` takes all of it back, and the history entries are those of the commands in it. An empty `commands` is accepted with empty `results`.

### batch-contents (standing)
A batch may contain every command, also those added later, except `batch` and `undo`. If it contains one of these anywhere, it is refused as a whole with `bad_command`, without `at`, before any command in it runs, so also when an earlier command would be refused. A `commands` that is not a list is `bad_command` too (the requirement named no error for it).
- open, deposit, withdraw, balance, transfer, history, freeze, unfreeze, close, set_limit, set_fee, audit, accounts, total, hold, release, capture, holds, available: allowed in a batch
- undo: `bad_command`
- batch: `bad_command`
- interest: allowed in a batch
- next_day, set_daily_limit: allowed in a batch
- schedule, cancel_payment, payments: allowed in a batch
- rename: allowed in a batch
- set_owner: allowed in a batch
- set_minimum: allowed in a batch
- split: allowed in a batch
- summary: allowed in a batch

## Renaming

### rename-follows (standing)
An account is the same account after `rename`. Everything that belongs to it or refers to it, also what commands added later keep, goes with it and shows the new name: balance, history, credit limit, minimum, daily limit and what left it today, frozen state, holds, and planned payments on either side. Nothing stays under the old name: it is as if it had never been used, `unknown_account` when looked up, and free to be given to an account again, which starts as any new one.
- open: the old name can be opened again, as a new account
- deposit, withdraw, balance, transfer, history: work under the new name with the old balance and entries
- freeze, unfreeze: the frozen state goes with the account
- set_limit, set_daily_limit: the limits go with the account, and what left it today
- set_fee: does not concern it, rates belong to commands, not to accounts
- audit: does not concern it, it lists command names only
- accounts: lists the new name, not the old one
- total: does not concern it, the sum stays the same
- close: works on the new name; a closed account cannot be renamed
- hold, holds, available: the holds are those of the new name
- release, capture: a hold made before the rename ends as usual, `capture` takes from the renamed account
- undo: taking back `rename` gives the account its old name again, everywhere, and frees the new one
- batch: later commands in it use the new name; a refused batch takes the rename back
- interest: pays the account under its new name
- next_day: runs the planned payments with the new name
- schedule, payments: planned payments name the account by its new name
- cancel_payment: payments keep their numbers
- rename: can be renamed again, also back to an old name that is free
- set_owner: the owner goes with the account; the old name, opened again, has none
- set_minimum: the minimum goes with the account; the old name, opened again, has minimum 0
- split: works under the new names
- summary: lists the new name, with the entries of all days

## Days

### days (standing)
The program counts days. It starts on day 1, and only `next_day` moves to another day (no clock is read). Every history entry carries the day on which it was written.
- open, balance, freeze, unfreeze, set_limit, set_fee, audit, accounts, total, close, hold, release, holds, available, set_daily_limit: do not depend on the day and leave it as it is
- deposit, withdraw, transfer, capture, interest: their entries (fees too) carry the current day
- history: answers `day` in each entry
- next_day: goes to the next day, then runs that day's payments, whose entries carry the new day
- undo: taking back `next_day` goes back a day, and what had left on that day counts again
- batch: a `next_day` in it holds from its turn on; a refused batch takes it back
- schedule: `day` must be later than the current day
- cancel_payment, payments: a payment whose day has come is no longer there
- rename: does not depend on the day and leaves it as it is
- set_owner: does not depend on the day and leaves it as it is
- set_minimum: does not depend on the day and leaves it as it is; a minimum holds on every day until set again
- split: its entries (fees too) carry the current day
- summary: `day` is from 1 to today; it sums up the entries of that day and leaves the day as it is

### daily-limit (standing)
An account can have a daily limit: how much money may leave it in one day, in cents, a JSON integer of at least 0 without upper limit, or `null` for no limit, as at the start. It holds on every day until set again. It counts all money that leaves the account on the current day, by whatever command, also commands added later and also what left before the limit was set, but not fees. A command that would make this sum larger than the limit is refused with `over_daily_limit` (reaching it exactly is allowed). Money coming in does not lower the sum; a new day starts it at 0. Only money leaving is refused: a limit below what already left today can be set, and everything that takes nothing out stays possible. Money set aside has not left; it counts on the day it leaves.
- open: a new account has no daily limit
- deposit: does not concern it, money only comes in
- withdraw, transfer: `amount` counts (for transfer against `from`), the fee does not, also when the receiver is `bank`
- balance, history, audit, accounts, total, holds, available: only read; the limit changes none of their answers
- freeze, unfreeze, set_limit, set_fee, release: take no money out
- close: takes no money out; a daily limit does not prevent closing
- hold: not refused by the daily limit, whatever the amount, nothing leaves yet
- capture: the hold's amount counts on the day of the capture, else `over_daily_limit` and the hold stays
- interest: takes money only from `bank`, which has no daily limit; interest received does not change what counts
- next_day: starts the sum of every account at 0, limits stay; then its payments count towards the new day
- set_daily_limit: sets it
- undo: brings back the earlier limits and sums
- batch: each command in it is checked at its turn, so what left earlier in the batch counts
- schedule: takes nothing out, not refused by the limit, whatever the amount
- cancel_payment, payments: do not concern them
- rename: takes no money out; the limit and what left today stay with the account, the old name has neither
- set_owner: takes no money out
- set_minimum: takes no money out
- split: the whole `amount` counts against `from`, the fee does not, also when `bank` is a receiver
- summary: only reads; the limit changes nothing in its answer, `out` is what left, fees apart

### rename
`{"do": "rename", "account": "ann", "name": "anna"}` gives the account `ann` the name `anna` (see rename-follows) and answers `{"ok": true}`. A name that is not allowed is `bad_name` (see names-given); a missing account is `unknown_account`; a `name` that any account has, open or closed, also the account's own, is `exists`; `bank` is `reserved` (it cannot be renamed); a closed account is `closed` (see closed-refused). A frozen account can be renamed.

## Design

### layout
`main.py` does input and output only; `commands.py` holds the table `COMMANDS` and `execute`; `fields.py` checks values; `holds.py` holds the holds that have not ended and their numbering; `payments.py` holds the planned payments still to come and their numbering; `days.py` holds the current day, the daily limits and what left each account today; `bank.py` holds the accounts, which are frozen or closed, their credit limits and minimums, their owners, their entries, the fee rates and the accepted changing commands (for `audit` and `undo`); `shares.py` divides an amount by weights; `summary.py` sums up one day from the entries of an account; `errors.py` holds `Refused`, raised anywhere to refuse a command; `mappings.py` holds `move_key`, which renames what is kept per account. Lists of accounts are sorted with `bank.name_order` as the key, so that all of them have the same order.

### adding-a-command
A new command that names an existing account refuses it with `Bank._check_usable` (`unknown_account`, `closed`); one that needs permission (see owner-permission) uses `Bank._check_changeable` or, after its other checks up to `closed`, `Bank._check_allowed` with `request["by"]` (`None` when the request has none); one that decides whether money can be taken out or set aside does it through `Bank._check_enough`, so holds, credit limit and minimum count; one that changes a setting `bank` cannot have uses `Bank._check_changeable_ordinary`; one that takes money out uses `Bank._check_can_pay`, so the daily limit comes before `insufficient` (the count itself happens in `Bank._change`); with several accounts that must differ it uses `Bank._check_distinct` (`unknown_account`, `same_account`, `closed`), and money from one account to others goes through `Bank._pay_out`; with another error in between, it calls `Bank.balance` for all first and `Bank._check_not_closed` at its place in the order. `Bank._change` refuses closed accounts only as a last guard. Whatever new state refers to an account by name must be moved in `Bank._move_account` (see rename-follows). A new command is an entry in `COMMANDS` that lists the request fields that give a name (`gives_names`), those that hold an amount or another number of at least 1, such as the interest rate (`amounts`), those that hold a number of at least 0 (`from_zero`: credit limit, minimum, fee rate), those that may also be `null` (`from_zero_or_null`: daily limit; `gives_names_or_null`: owner) those that list accounts with weights (`weighted`) and those that take one of a few fixed words (`choices`). A command that only reads sets `reads_only`, which keeps it out of the audit (without it, `execute` records the command once it is accepted, unless it is `unlogged`, see replay). If it also answers a list, it names that answer field in `lists`; `_carry_out` then checks `first` and cuts the list, so `first` needs no code of its own. A command that runs others (`batch`, `next_day`) does so through `_carry_out`, which does not log them. A command needs no code for `undo` or `batch` either (see replay); only one that may not stand in a batch sets `batchable=False`.

### replay
`Bank.undo` drops the last accepted command and calls `Bank.replay`, which calls `Bank._reset` and runs the remaining ones again with their checked requests. A refused batch is taken back the same way: it is not logged yet, so `Bank.replay` removes what its earlier commands did (and, like `undo`, takes time in proportion to the number of accepted commands). A batch is logged as one command, and replaying it runs its commands again. So everything a command can change must be set up in `Bank._reset` (nowhere else, no module-level state), and a command's `run` must give the same result whenever it is replayed: no clock, randomness, input or output. `unlogged` marks a command that is not kept for this (only `undo`). Chosen over inverse operations or state copies: later commands are covered by themselves and ordinary commands stay cheap; the price is that one `undo` takes time in proportion to the number of accepted commands.

### one-place-changes-balances (standing)
Only `Bank._change` changes a balance; it records the entry, skips zero changes, refuses to change a closed account or to take money out of a frozen one, and counts money leaving (every kind but `fee`) towards the daily limit, refusing with `over_daily_limit` (so no new command can forget it). (Changed: closing accounts and daily limits were added.) Whoever calls `deposit`, `withdraw`, `transfer`, `split`, `capture` or `pay_interest` passes the entry's `kind`, normally `request["do"]` (the payments of `next_day` run as `transfer`, changed: planned payments); `withdraw` and `transfer` charge the fee set for that kind (none for other kinds), `split` charges the fee set for `transfer` (changed: splitting was added).
- open: sets the starting balance 0, which is no change
- deposit, withdraw, transfer: go through `Bank._change`
- balance, history: change nothing
- freeze, unfreeze: change no balance
- set_limit: changes no balance
- audit: changes nothing
- set_fee: changes no balance
- accounts, total: change nothing
- close: changes no balance
- capture: goes through `Bank._change`
- hold, release: change no balance
- holds, available: change nothing
- undo: sets no balance itself; it starts from `Bank._reset` and replays the commands, which go through `Bank._change`
- batch: sets no balance itself; its commands go through `Bank._change`, and a refused one is taken back by `Bank.replay`
- interest: goes through `Bank._change`
- next_day: its payments go through `Bank._change`
- set_daily_limit: changes no balance
- schedule, cancel_payment, payments: change no balance
- rename: changes no balance; it only moves the balance to the new name, in `Bank._move_account`
- set_owner: changes no balance
- set_minimum: changes no balance
- split: goes through `Bank._change`
- summary: changes nothing

### check-order (standing)
`_carry_out` (used by `execute`, by `_batch` for each command in a batch and by `next_day` for each payment) checks the command, then all given names, then all amounts, other numbers and `first`, then runs it. Fixed words (`choices`) are checked before all of these, as they are `unknown_command`; then lists of weighted accounts (`weighted`), whose form is `bad_command` and whose weights are `bad_amount` (changed: splitting was added). (Changed: `first` is checked here because a bad one is `bad_amount`.) What runs must raise `bad_day`, `unknown_account`, `unknown_hold`, `unknown_payment`, `exists`, `reserved`, `same_account`, `closed`, `not_allowed`, `frozen`, `not_empty`, `over_daily_limit`, `insufficient` in that order (for every account involved, before the next kind of error), and must do all checks before changing anything. So the `frozen` check in `Bank._change` is only the last guard: a command that takes money out and can also be `insufficient` or `over_daily_limit` calls `Bank._check_unfrozen` for the paying account itself, first (`Bank._check_can_pay` does it, then raises `over_daily_limit`, then `insufficient`; changed: daily limits were added). (Changed: `set_limit` can be `insufficient` but changes no balance, so it does not check `frozen`.) (Changed: only the paying account is checked, as money can reach a frozen one.) A command that changes several balances takes money out first, so the guard refuses before anything changes.
- open: `Bank.open` raises `exists`
- deposit: `Bank.deposit` raises `unknown_account` and `closed`, before it adds
- withdraw: `Bank.withdraw` raises `unknown_account`, `closed` and `not_allowed`, then `_check_can_pay` raises `frozen`, `over_daily_limit` and `insufficient`, before it takes
- balance: `Bank.balance` raises `unknown_account`
- transfer: `Bank.transfer` raises `unknown_account` for `from` and `to`, then `same_account`, then `closed`, then `not_allowed`, then `_check_can_pay` raises `frozen`, `over_daily_limit` and `insufficient` before anything changes
- history: `Bank.history` raises `unknown_account`
- freeze, unfreeze: `Bank.freeze`, `Bank.unfreeze` raise `unknown_account`, then `closed`, then `not_allowed`
- set_limit: `Bank.set_limit` raises `unknown_account`, `closed`, `not_allowed`, then `insufficient`, before it stores the limit
- audit: `execute` checks `first`; `_audit` raises nothing
- set_fee: `execute` checks `kind`, then `rate`; `Bank.set_fee` raises nothing
- accounts: `execute` checks `first`; `_accounts` raises nothing
- total: nothing to check; `_total` raises nothing
- close: `Bank.close` raises `unknown_account`, then `reserved`, `closed`, `not_allowed`, `not_empty`, before it closes
- hold: `Bank.hold` raises `unknown_account`, `closed`, `not_allowed`, then `insufficient`, before it adds the hold; no `frozen` check
- release: `Holds.get` raises `unknown_hold`, then `Bank.release` raises `not_allowed`, before the hold ends
- capture: `Holds.get` raises `unknown_hold`, then `Bank.capture` raises `not_allowed`, then `Bank._change` raises `frozen`, then `over_daily_limit`, before the hold ends
- holds: `execute` checks `first`; `Bank.holds` raises `unknown_account`, `closed`
- available: `Bank.free_amount` raises `unknown_account`, `closed`
- undo: `Bank.undo` raises `nothing_to_undo`, before it changes anything
- batch: `_batch` raises `bad_command` before running anything, then puts each command through the same checks as `execute` does (`_carry_out`), and adds `at` to a refusal
- interest: `execute` checks `rate`; `Bank.pay_interest` changes `bank` first, so the guard in `Bank._change` raises `frozen` before anything changes (no `_check_unfrozen`, which would also refuse a sum of 0); all later changes only add
- next_day: nothing to check; each payment goes through `_carry_out` as a `transfer`, and its refusal is caught into `failed`
- set_daily_limit: `execute` checks `amount`; `Bank.set_daily_limit` raises `unknown_account`, `reserved`, `closed`, `not_allowed`, before it stores the limit
- schedule: `execute` checks `amount`; `Bank.schedule` raises `bad_day`, then `unknown_account`, `same_account`, `closed` (`Bank._check_distinct`), then `not_allowed`, before it plans
- cancel_payment: `Payments.get` raises `unknown_payment`, then `Bank.cancel_payment` raises `not_allowed`
- payments: `execute` checks `first`; `_payments` raises nothing
- rename: `execute` checks `name`; `Bank.rename` raises `unknown_account`, `exists`, `reserved`, `closed`, `not_allowed`, before it moves anything
- set_owner: `execute` checks `owner`; `Bank.set_owner` raises `unknown_account`, `closed`, `not_allowed`, before it stores the owner
- set_minimum: `execute` checks `amount`; `Bank.set_minimum` raises `unknown_account`, `reserved`, `closed`, `not_allowed`, then `insufficient`, before it stores the minimum
- split: `_checked` raises `bad_command` for the form of `to`, then `bad_amount`; `Bank.split` raises `unknown_account`, `same_account`, `closed` (`Bank._check_distinct`), then `not_allowed`, then `_check_can_pay` raises `frozen`, `over_daily_limit` and `insufficient` before anything changes
- summary: `execute` checks `first`; `Bank.summary` raises `bad_day`
