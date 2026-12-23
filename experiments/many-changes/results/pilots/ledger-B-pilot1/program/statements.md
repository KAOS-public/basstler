# Statements

Commands of the program: `open`, `deposit`, `withdraw`, `balance`,
`transfer`, `history`, `freeze`, `unfreeze`, `set_limit`, `audit`, `set_fee`, `accounts`, `total`, `close`,
`hold`, `release`, `capture`, `available`, `undo`, `batch`, `interest`,
`next_day`, `set_daily_limit`, `schedule`, `cancel_payment`, `payments`.

## Running

- **start** (standing): `python3 main.py` reads one JSON object per line from
  standard input and writes one JSON object per line to standard output: the
  answer to that command, written and flushed before the next line is read.
  - `open`, `deposit`, `withdraw`, `balance`, `transfer`, `history`, `freeze`,
    `unfreeze`, `set_limit`, `audit`, `set_fee`, `accounts`, `total`,
    `close`, `hold`, `release`, `capture`, `available`, `undo`, `interest`,
    `next_day`, `set_daily_limit`, `schedule`, `cancel_payment`, `payments`:
    one answer line each.
  - `batch`: one answer line for the whole batch; the answers of its commands
    are inside it.
- **memory-only**: All state is kept in memory; nothing is stored between runs.
- **standard-library**: The program uses only Python 3 and its standard library.
- **given-input**: It may be assumed that each line is a JSON object, that a
  command has the fields it needs, that account names are non-empty text and
  that the `kind` of `set_fee` is `withdraw` or `transfer`. (`kind` was added
  with fees, which name no error for another value.) The `commands` of a `batch`
  are a list, possibly empty, of such commands. (Added with batches.)

## Answers

- **command-field** (standing): The field `do` names the command.
  - `open`, `deposit`, `withdraw`, `balance`, `transfer`, `history`, `freeze`,
    `unfreeze`, `set_limit`, `audit`, `set_fee`, `accounts`, `total`,
    `close`, `hold`, `release`, `capture`, `available`, `undo`, `interest`,
    `next_day`, `set_daily_limit`, `schedule`, `cancel_payment`, `payments`:
    chosen by `do` with that word.
  - `batch`: chosen by `do` with that word; so is each command in it.
- **accepted** (standing): An accepted command answers `{"ok": true}` plus
  exactly the fields its own statement names.
  - `open`, `transfer`, `freeze`, `unfreeze`, `set_limit`, `set_fee`, `close`,
    `release`, `capture`, `undo`, `set_daily_limit`, `cancel_payment`: no
    further field.
  - `deposit`, `withdraw`, `balance`: `balance`.
  - `history`: `entries`.
  - `audit`: `commands`.
  - `accounts`: `accounts`.
  - `total`: `total`.
  - `hold`: `hold`.
  - `available`: `available`.
  - `batch`: `results`.
  - `interest`: `paid`.
  - `next_day`: `day` and `failed` (`failed` added with planned payments).
  - `schedule`: `payment`.
  - `payments`: `payments`.
- **refused** (standing): A refused command answers
  `{"ok": false, "error": "<code>"}` and changes nothing at all: no balance, no
  account, no history entry, and it uses up no entry number. A batch refused
  because of one of its commands also has `at` (see **batch-refused**; added
  with batches).
  - `open`: `exists`.
  - `deposit`: `bad_amount`, `unknown_account`, `closed`, `frozen`.
  - `withdraw`: `bad_amount`, `unknown_account`, `closed`, `frozen`,
    `over_daily_limit`, `insufficient`.
  - `balance`: `unknown_account`.
  - `transfer`: `bad_amount`, `unknown_account`, `same_account`, `closed`,
    `frozen`, `over_daily_limit`, `insufficient`.
  - `history`: `unknown_account`.
  - `freeze`, `unfreeze`: `unknown_account`, `closed`.
  - `set_limit`: `bad_amount`, `unknown_account`, `closed`, `insufficient`.
  - `audit`: never refused.
  - `set_fee`: `bad_amount`.
  - `accounts`, `total`: never refused.
  - `close`: `unknown_account`, `reserved`, `closed`, `not_empty`.
  - `hold`: `bad_amount`, `unknown_account`, `closed`, `insufficient`.
  - `release`: `unknown_hold`.
  - `capture`: `unknown_hold`, `frozen`, `over_daily_limit`.
  - `available`: `unknown_account`, `closed`.
  - `undo`: `nothing_to_undo`.
  - `batch`: `bad_command`, or with `at` any code of a command in it.
  - `interest`: `bad_amount`, `frozen` (only for a frozen `bank`, see
    **interest-frozen-bank**).
  - `next_day`: never refused; a refused payment is reported in `failed`.
  - `set_daily_limit`: `bad_amount`, `unknown_account`, `reserved`, `closed`.
  - `schedule`: `bad_amount`, `bad_day`, `unknown_account`, `same_account`,
    `closed`.
  - `cancel_payment`: `unknown_payment`.
  - `payments`: never refused.
- **error-order** (standing): When several errors apply, the answer is the first
  of: `unknown_command`, `nothing_to_undo`, `bad_command`, `bad_amount`, `bad_day`, `unknown_account`,
  `unknown_hold`, `unknown_payment`, `exists`, `reserved`, `same_account`, `closed`, `frozen`, `not_empty`, `over_daily_limit`, `insufficient`. A later requirement says where a new
  error stands. (`same_account` was added directly after `exists` for
  transfers; `frozen` directly before `insufficient` for freezing; `reserved`
  directly after `exists`, `closed` directly after `same_account` and
  `not_empty` directly after `frozen` for closing; `unknown_hold` directly after
  `unknown_account` for holds; `nothing_to_undo` directly after
  `unknown_command` for undo; `bad_command` directly after `nothing_to_undo`
  for batches; `over_daily_limit` directly before `insufficient` for daily
  limits; `bad_day` directly after `bad_amount` and `unknown_payment` directly
  after `unknown_hold` for planned payments.)
  - `open`: only `exists` can apply.
  - `deposit`: `bad_amount`, then `unknown_account`, then `closed`, then
    `frozen`.
  - `withdraw`: `bad_amount`, then `unknown_account`, then `closed`, then
    `frozen`, then `over_daily_limit`, then `insufficient`.
  - `balance`: only `unknown_account` can apply.
  - `transfer`: `bad_amount`, then `unknown_account`, then `same_account`, then
    `closed`, then `frozen`, then `over_daily_limit`, then
    `insufficient`.
  - `history`: only `unknown_account` can apply.
  - `freeze`, `unfreeze`: `unknown_account`, then `closed`.
  - `set_limit`: `bad_amount`, then `unknown_account`, then `closed`, then
    `insufficient`.
  - `audit`, `accounts`, `total`: no error can apply.
  - `set_fee`: only `bad_amount` can apply.
  - `close`: `unknown_account`, then `reserved`, then `closed`, then
    `not_empty`.
  - `hold`: `bad_amount`, then `unknown_account`, then `closed`, then
    `insufficient`.
  - `release`: only `unknown_hold` can apply.
  - `capture`: `unknown_hold`, then `frozen`, then `over_daily_limit`.
  - `available`: `unknown_account`, then `closed`.
  - `undo`: only `nothing_to_undo` can apply.
  - `batch`: `bad_command` comes before any error of a command in it. Otherwise
    the error is that of the first refused command by position, chosen among
    that command's errors by this order; later commands do not matter.
  - `interest`: `bad_amount`, then `frozen`.
  - `next_day`: no error can apply.
  - `set_daily_limit`: `bad_amount`, then `unknown_account`, then `reserved`,
    then `closed`.
  - `schedule`: `bad_amount`, then `bad_day`, then `unknown_account`, then
    `same_account`, then `closed`.
  - `cancel_payment`: only `unknown_payment` can apply.
  - `payments`: no error can apply.
- **unknown-command**: Any other value of `do`, of any JSON type, is refused
  with `unknown_command`; in a batch with `at`, like any refused command.

## Batches

- **batch**: `{"do": "batch", "commands": [...]}` runs the commands in order,
  each seeing what those before it did, and answers with `results`, the list of
  their answers, each exactly as the command would answer alone. An empty list
  gives empty `results`.
- **batch-refused**: When a command in a batch is refused, the whole batch is
  refused and changes nothing (no entry, entry number or hold number is used
  up), and the commands after it are not run. The answer is
  `{"ok": false, "error": "<its code>", "at": i}`, `i` its position starting
  at 0.
- **bad-command**: A batch that contains a command whose `do` is `batch` or
  `undo`, at any position, is refused as a whole with
  `{"ok": false, "error": "bad_command"}`, without `at`, before any of its
  commands is run or checked. So this is the answer also when an earlier command
  in it would be refused, or an `undo` in it has nothing to undo.
- **batch-is-one-command**: An accepted batch is one command: `audit` lists it
  once as `batch` and not the commands in it, and one `undo` takes all of it
  back. It is listed and undone like this also when it is empty or all its
  commands only read (design decision: the requirement makes no exception). An
  `audit` inside a batch lists neither this batch nor the commands in it, as the
  batch is not yet accepted (design decision).

## Money

- **whole-cents** (standing): All money is in whole cents.
  - `open`: the balance starts at 0 cents.
  - `deposit`, `withdraw`: `amount` and `balance` are whole cents.
  - `balance`: `balance` is whole cents.
  - `transfer`: `amount` is whole cents.
  - `history`: each entry's `amount` and `balance` are whole cents.
  - `freeze`, `unfreeze`: no money in command or answer.
  - `set_limit`: `limit` is whole cents.
  - `audit`: no money in command or answer.
  - `set_fee`: `amount` is whole cents.
  - `accounts`: each `balance` is whole cents.
  - `total`: `total` is whole cents.
  - `close`: no money in command or answer; the balance must be 0 cents.
  - `hold`: `amount` is whole cents.
  - `release`, `capture`: no money in command or answer; the held amount is
    whole cents.
  - `available`: `available` is whole cents.
  - `undo`: no money in command or answer; restores earlier amounts exactly.
  - `batch`: as in each command in it.
  - `interest`: `paid` and each share are whole cents, rounded as in
    **interest**; `rate` is no money.
  - `next_day`: no money in command or answer; `day` is a count. Its payments
    move whole cents.
  - `set_daily_limit`: `amount` is whole cents, or `null`.
  - `schedule`: `amount` is whole cents; `day` is a count.
  - `cancel_payment`: no money in command or answer.
  - `payments`: each `amount` is whole cents.
- **valid-amount** (standing): An `amount` must be a JSON integer of at least 1,
  and a `limit` or the `amount` of `set_fee` a JSON integer of at least 0,
  otherwise `bad_amount`. The `amount` of
  `set_daily_limit` must be a JSON integer of at least 0 or `null` (added with
  daily limits). `true` is
  not a number. A number written with a fraction or exponent (`5.0`, `5e2`) is
  refused too (design decision). (`limit` was added with credit limits, the
  amount of a fee with fees.)
  - `deposit`, `withdraw`, `transfer`, `hold`, `schedule`: checked.
  - `cancel_payment`, `payments`: take no amount.
  - `set_limit`: `limit` checked; 0 is allowed.
  - `set_fee`: `amount` checked; 0 is allowed.
  - `open`, `balance`, `history`, `freeze`, `unfreeze`, `audit`, `accounts`,
    `total`, `close`, `release`, `capture`, `available`, `undo`: take no amount.
  - `batch`: takes no amount itself; those of its commands are checked.
  - `interest`: takes no amount; its `rate` is checked by the same rule, at
    least 1.
  - `next_day`: takes no amount.
  - `set_daily_limit`: `amount` checked; 0 and `null` are allowed.
- **balance-floor** (standing): A balance never goes below minus the limit of
  its account (see **credit-limit**), except that of `bank`, which has no floor
  (see **bank-account**; added with fees). Money on hold counts as gone: balance
  minus holds never goes below minus the limit (see **held-money**; added with
  holds). With limit 0 it never goes below zero;
  reaching exactly minus the limit is allowed. (Replaces
  **no-negative-balance**: credit limits let a balance be negative.)
  - `open`: starts at 0 with limit 0.
  - `deposit`: only adds, so it is also accepted while the balance stays
    negative.
  - `withdraw`: refused with `insufficient` if `amount` plus fee exceeds balance
    plus limit minus holds (see **fees**).
  - `balance`: changes nothing; may answer a negative `balance`.
  - `transfer`: refused with `insufficient` if `amount` plus fee exceeds balance
    plus limit minus holds of `from`. `to` and `bank` are only added to.
  - `history`: changes nothing; entries may show a negative `balance`.
  - `freeze`, `unfreeze`: change no balance and no limit.
  - `set_limit`: refused with `insufficient` if the present balance minus holds
    is below minus the new limit (never for `bank`).
  - `audit`, `set_fee`: change no balance.
  - `accounts`, `total`: change no balance; may answer negative amounts.
  - `close`: changes no balance and no limit; a negative balance is not zero,
    so it is refused with `not_empty`.
  - `hold`: changes no balance; refused with `insufficient` if `amount` exceeds
    balance plus limit minus holds (never for `bank`).
  - `release`: changes no balance.
  - `capture`: takes the held amount; the ending hold no longer counts, so it is
    never refused with `insufficient`.
  - `available`: changes no balance.
  - `undo`: goes back to an earlier state, which kept the floor; it is never
    refused with `insufficient`.
  - `batch`: the floor holds after each command in it, not only at its
    end: money that a later command would bring does not count.
  - `interest`: only adds to accounts other than `bank`, which has no floor;
    never refused with `insufficient`.
  - `next_day`: each of its payments keeps the floor like a `transfer`; one
    that would not is dropped. (Changed with planned payments.)
  - `set_daily_limit`: changes no balance and no limit of credit.
  - `schedule`, `cancel_payment`, `payments`: change no balance; a payment
    larger than what the account has can be planned.

## Accounts

- **account-must-exist** (standing): A command on an account that does not exist
  is refused with `unknown_account`.
  - `deposit`, `withdraw`, `balance`, `history`, `freeze`, `unfreeze`,
    `set_limit`, `close`, `hold`, `available`, `set_daily_limit`: checked.
  - `transfer`: checked for both `from` and `to`; either one missing is enough.
  - `open`: does not concern it, as it creates the account.
  - `audit`, `set_fee`, `accounts`, `total`: does not concern them, as they name
    no account.
  - `release`, `capture`: name a hold, not an account; a hold's account always
    exists.
  - `undo`: names no account. An account whose `open` is undone no longer
    exists.
  - `batch`: names no account; its commands are checked, and see
    accounts opened earlier in the batch.
  - `interest`: names no account.
  - `next_day`: names no account; the accounts of its payments exist, as
    undoing an `open` needs the later `schedule` undone first.
  - `schedule`: checked for both `from` and `to`.
  - `cancel_payment`, `payments`: name no account.
- **open**: `{"do": "open", "account": name}` opens an account with balance 0
  and limit 0. A name in use, including `bank` and the names of closed accounts, is refused
  with `exists`. (Closed names added with closing.)
- **deposit**: `{"do": "deposit", "account": name, "amount": n}` adds `n` and
  answers with `balance`, the new balance.
- **withdraw**: `{"do": "withdraw", "account": name, "amount": n}` takes `n`,
  and the fee (see **fees**), and answers with `balance`, the new balance after
  the fee. (Fee added with fees.)
- **balance**: `{"do": "balance", "account": name}` answers with `balance`.
- **transfer**: `{"do": "transfer", "from": a, "to": b, "amount": n}` takes `n`
  from account `a` and adds it to account `b`, both or neither, and answers
  `{"ok": true}` without a balance. It also takes the fee from `a` (see
  **fees**).
- **same-account**: A transfer whose `from` and `to` are the same existing
  account is refused with `same_account`, whatever its balance. If that account
  does not exist, the answer is `unknown_account` (see **error-order**).

## Fees

- **bank-account** (standing): There is always an account named `bank`; it exists
  from the start with balance 0 and limit 0. It always has enough money: its
  balance may go below zero without any limit, and no command is refused with
  `insufficient` because of it. It cannot be closed (see **close**; added with
  closing). In everything else it is an account like any other.
  - `open`: on `bank` refused with `exists`.
  - `deposit`, `balance`, `history`: work on `bank` as on any account.
  - `withdraw`: from `bank` takes any amount, without fee.
  - `transfer`: from `bank` takes any amount, without fee; to `bank` the sender
    pays the fee as usual.
  - `freeze`, `unfreeze`: work on `bank`; while it is frozen, a command that
    would change its balance, also by a fee, is refused with `frozen`.
  - `set_limit`: accepted on `bank` for every valid limit; it refuses nothing and
    lifts no floor; only `available` counts it (changed with holds, which define
    `available` as balance plus limit minus holds).
  - `audit`: the existence of `bank` is no command and is not listed.
  - `set_fee`: names no account.
  - `undo`: can undo commands on `bank`, but never the existence of `bank`.
  - `accounts`: lists `bank` like any account, also when nothing has happened
    yet (design decision: the requirement says all accounts).
  - `total`: includes the balance of `bank`, so fees do not change the total.
  - `close`: on `bank` refused with `reserved`, whatever its balance or freeze.
  - `hold`: on `bank` accepted for every valid amount.
  - `release`, `capture`: work on holds of `bank` as on others; `capture` may
    take its balance below zero.
  - `available`: on `bank` answers balance plus its limit minus its holds, which
    may be negative (design decision: the same formula as for every account).
  - `batch`: its commands treat `bank` as they do alone; the batch has no
    rule of its own for it.
  - `interest`: `bank` pays it and gets none on its own balance, which may be
    or become negative.
  - `next_day`: its payments treat `bank` as `transfer` does.
  - `schedule`: accepted with `bank` as `from` or `to`.
  - `cancel_payment`, `payments`: treat payments of `bank` like others.
  - `set_daily_limit`: on `bank` refused with `reserved`, so `bank` never has a
    daily limit.
- **set-fee**: `{"do": "set_fee", "kind": k, "amount": n}` sets the fee of the
  command `k`, `withdraw` or `transfer`, to `n` cents, replacing the earlier
  fee, and answers `{"ok": true}`. `n` is a whole number of at least 0, otherwise
  `bad_amount`. At the start both fees are 0.
- **fees** (standing): An accepted command that has a fee also takes it from the
  account the money leaves and gives it to `bank`, both or neither with the rest
  of the command. The paying account needs enough money (balance plus limit minus
  holds) for amount and fee together, otherwise `insufficient`. When the money leaves
  `bank` itself, there is no fee.
  - `withdraw`: the fee set for `withdraw`, paid by `account`.
  - `transfer`: the fee set for `transfer`, paid by `from`; `to` gets the full
    `amount`.
  - `open`, `deposit`, `balance`, `history`, `freeze`, `unfreeze`, `set_limit`,
    `audit`, `set_fee`, `accounts`, `total`, `close`, `hold`, `release`,
    `capture`, `available`, `undo`, `set_daily_limit`, `schedule`,
    `cancel_payment`, `payments`: have no fee. Undoing a command also takes
    back its fee.
  - `next_day`: no fee of its own; each payment pays the `transfer` fee set on
    the day it runs, not when it was planned. (Changed with planned payments.)
  - `batch`: no fee of its own; each command in it pays its fee, at the fee set at
    that point of the batch.
  - `interest`: has no fee.

## Credit limits

- **credit-limit**: `{"do": "set_limit", "account": a, "limit": n}` sets the
  limit of account `a` to `n`, which lets its balance go down to `-n`, and
  answers `{"ok": true}`. It replaces the earlier limit, higher or lower; 0
  allows no negative balance. Each account has its own limit, 0 when opened.
  A limit under which the present balance would already be too low
  (balance minus holds below `-n`) is refused with `insufficient`.

## Freezing

- **freeze**: `{"do": "freeze", "account": a}` freezes account `a` and answers
  `{"ok": true}`, also when it is already frozen.
- **unfreeze**: `{"do": "unfreeze", "account": a}` ends the freeze and answers
  `{"ok": true}`, also when it is not frozen. One `unfreeze` is enough, however
  often the account was frozen.
- **frozen-balance** (standing): While an account is frozen, no command may
  change its balance; a command that would is refused with `frozen`. Everything
  else stays possible. A new account is not frozen. `undo` is the exception
  (see below; added with undo).
  - `open`: creates an unfrozen account; on a frozen account's name it is
    refused with `exists` as usual.
  - `deposit`, `withdraw`: refused.
  - `transfer`: refused if `from` or `to` is frozen.
  - `balance`, `history`: change no balance; work as usual.
  - `freeze`, `unfreeze`: change no balance; work on frozen accounts.
  - `set_limit`: changes no balance; works on frozen accounts, where it can
    still be refused with `insufficient`.
  - `audit`, `set_fee`: change no balance; work whatever is frozen.
  - `accounts`, `total`: change no balance; include frozen accounts.
  - `close`: changes no balance, so a frozen account with balance 0 can be
    closed (design decision: freezing only protects the balance).
  - A fee changes the balances of the payer and of `bank`, so `withdraw` and
    `transfer` with a fee above 0 are refused while `bank` is frozen; with fee 0
    `bank` is not changed by the fee (added with fees).
  - `hold`, `release`: change no balance; work on frozen accounts.
  - `capture`: refused; the hold stays.
  - `available`: changes no balance; works on frozen accounts and does not
    subtract anything for the freeze.
  - `undo`: works whatever is frozen and can change the balance of an account
    that is frozen now, as it only takes back a command (undoing a `freeze` or
    `unfreeze` restores the earlier freeze). (Added with undo.)
  - `batch`: each command in it is refused or not as alone, with the
    freezes as they are at that point of the batch.
  - `interest`: skips frozen accounts instead of being refused. It is refused
    with `frozen` if `bank` is frozen and the sum is above 0 (see
    **interest-frozen-bank**). (Added with interest, which leaves out frozen
    accounts so that they do not make it fail.)
  - `next_day`: works whatever is frozen; a payment that would change a frozen
    balance is dropped with `frozen`. (Changed with planned payments.)
  - `schedule`, `cancel_payment`, `payments`: change no balance; work whatever
    is frozen.
  - `set_daily_limit`: changes no balance; works on frozen accounts.

## History

- **recorded-changes** (standing): Every change of a balance, whatever command
  caused it, is recorded as exactly one entry of that account, except a change
  back by `undo`, which removes entries instead (added with undo). A fee is a change
  of its own, apart from the change by the command itself (added with fees).
  - `open`: the starting balance of 0 is no change; no entry.
  - `deposit`: one entry.
  - `withdraw`: one entry, plus two for a fee (payer and `bank`).
  - `balance`, `history`, `freeze`, `unfreeze`: change no balance; no entry.
  - `transfer`: two entries, one for `from` and one for `to`, plus two for a fee
    (`from` and `bank`).
  - `set_limit`: changes no balance; no entry.
  - `audit`, `set_fee`, `accounts`, `total`, `close`: change no balance; no
    entry.
  - `hold`, `release`, `available`: change no balance; no entry.
  - `capture`: one entry.
  - `undo`: writes no entry; removes those of the undone command.
  - `batch`: no entry of its own; the entries are those of the
    commands in it, none if it is refused.
  - `interest`: one entry for `bank` with the whole sum, and one for each
    account that gets interest.
  - `next_day`: for each payment that is not refused, the entries of a
    `transfer`. (Changed with planned payments.)
  - `set_daily_limit`, `schedule`, `cancel_payment`, `payments`: change no
    balance; no entry.
- **no-zero-entry** (standing): A change of zero cents is not recorded and uses
  up no number.
  - `open`: starts at 0, not recorded.
  - `deposit`: `amount` is at least 1, so its change is never zero.
  - `withdraw`, `transfer`: `amount` is at least 1; a fee of 0 is not recorded.
  - `balance`, `history`, `freeze`, `unfreeze`, `set_limit`, `audit`, `set_fee`,
    `accounts`, `total`, `close`, `hold`, `release`, `available`: change no
    balance.
  - `next_day`: as `transfer` for each payment.
  - `set_daily_limit`, `schedule`, `cancel_payment`, `payments`: change no
    balance.
  - `capture`: a held amount is at least 1, so its change is never zero.
  - `undo`: writes no entry.
  - `batch`: changes no balance except through its commands.
  - `interest`: an account whose interest rounds to 0 gets no entry; with a
    sum of 0, `bank` gets none either.
- **entry-fields** (standing): An entry is exactly `number`, `kind`, `amount`,
  `balance` and `day` (`day` added with days). `day` is the number of the day
  (see **days**) on which the entry was written; it does not change later. `amount` is the change, negative when money leaves. `balance`
  is the account's balance after the change. `kind` is the name of the command,
  unless a requirement says otherwise.
  - `deposit`: `kind` `deposit`, positive `amount`.
  - `withdraw`: `kind` `withdraw`, negative `amount`; fee entries have `kind`
    `fee`, negative for the payer, positive for `bank`.
  - `transfer`: `kind` `transfer` in both entries; negative for `from`,
    positive for `to`; fee entries as for `withdraw`.
  - `open`, `balance`, `history`, `freeze`, `unfreeze`, `set_limit`, `audit`,
    `set_fee`, `accounts`, `total`, `close`, `hold`, `release`, `available`,
    `set_daily_limit`, `schedule`, `cancel_payment`, `payments`: write no
    entries.
  - `next_day`: the entries of its payments have `kind` `transfer` (or `fee`),
    never `next_day`, and the new day (changed with planned payments).
  - `capture`: `kind` `capture`, negative `amount`.
  - `undo`: writes no entries; the remaining ones are unchanged.
  - `batch`: writes exactly the entries of its commands, whose `kind` is
    the name of that command (or `fee`), never `batch`.
  - `interest`: `kind` `interest` in all entries; negative for `bank`,
    positive for the accounts.
- **entry-numbers** (standing): `number` counts 1, 2, 3, ... over all accounts
  together, in the order the entries are written.
  - `deposit`: takes the next number.
  - `withdraw`: takes one number, or three with a fee.
  - `transfer`: takes two numbers, the lower one for `from`, or four with a fee.
  - `open`, `balance`, `history`, `freeze`, `unfreeze`, `set_limit`, `audit`,
    `set_fee`, `accounts`, `total`, `close`, `hold`, `release`, `available`,
    `set_daily_limit`, `schedule`, `cancel_payment`, `payments`: take no entry
    number.
  - `next_day`: its payments take numbers like `transfer`, in the order of the
    payments; a refused one takes none. Numbers go on across days. (Changed
    with planned payments.)
  - `capture`: takes the next number.
  - `undo`: the numbers of the removed entries are given out next again (added
    with undo).
  - `batch`: its commands take numbers in order; a refused batch takes
    none.
  - `interest`: one number per entry it writes, `bank` the lowest.
- **source-first** (standing): A command that changes several balances writes
  the entry of the account the money leaves first, then that of the account or
  accounts it reaches. The entries of a fee come after all entries of the command
  itself: first the payer's, then `bank`'s (added with fees).
  - `withdraw`: `account`; then the fee of `account`, of `bank`.
  - `transfer`: `from`, `to`; then the fee of `from`, of `bank`. This holds also
    when `to` is `bank`, which then gets two entries.
  - `open`, `deposit`, `balance`, `history`, `freeze`, `unfreeze`, `set_limit`,
    `audit`, `set_fee`, `accounts`, `total`, `close`, `hold`, `release`,
    `capture`, `available`, `set_daily_limit`, `schedule`, `cancel_payment`,
    `payments`: change at most one balance.
  - `next_day`: the order holds within each payment; the entries of one, fees
    included, come before those of the next (changed with planned payments).
  - `undo`: writes no entries.
  - `batch`: the order holds within each command in it; the entries of one
    command, fees included, come before those of the next.
  - `interest`: `bank`, then the accounts in the order of
    **account-list-order**.
- **history**: `{"do": "history", "account": a}` answers with `entries`, the
  list of all entries of account `a`, oldest first; empty if there are none.

## Audit

- **audit**: `{"do": "audit"}` answers with `commands`, the list of the names
  (the `do` text) of the commands in **audit-log**, oldest first, one item per
  accepted command (repeats stay), without those taken back by `undo`; empty if there are none. It needs no other
  field.
- **audit-log** (standing): Every accepted command that does not only read is
  listed by `audit`, also when it changed nothing (such as freezing a frozen
  account). A command that only reads is never listed. Refused and unknown
  commands are never listed. A command added later is listed unless it only
  reads. `undo` is the exception: it is never listed, and the command it takes
  back is no longer listed (added with undo).
  - `open`, `deposit`, `withdraw`, `transfer`, `freeze`, `unfreeze`,
    `set_limit`, `set_fee`, `close`, `hold`, `release`, `capture`, `interest`,
    `next_day`, `set_daily_limit`, `schedule`, `cancel_payment`:
    listed once when accepted (`transfer` and `interest` once, though they
    change several balances; `interest` also when it paid 0).
  - `balance`, `history`, `audit`, `accounts`, `total`, `available`, `payments`: only read; never listed.
  - The transfers that `next_day` runs are not commands of their own: only
    `next_day` is listed (see **payments-run**).
  - `undo`: never listed.
  - `batch`: listed once as `batch` when accepted (see
    **batch-is-one-command**); the commands in it are not listed.

## Closing

- **close**: `{"do": "close", "account": a}` closes account `a` and answers
  `{"ok": true}`. The balance must be exactly 0, and the account must have no
  hold (added with holds), otherwise `not_empty`. `bank`
  cannot be closed (`reserved`). A closed account cannot be closed again
  (`closed`) and cannot be opened again. Only
  `undo` of the `close` opens it again (added with undo).
- **closed-account** (standing): A closed account still answers `balance` and
  `history`. Every other command that names it is refused with `closed`, unless
  an error earlier in **error-order** applies. Its name stays taken.
  - `open`: names it, but is refused with `exists`, which comes first.
  - `deposit`, `withdraw`, `freeze`, `unfreeze`, `set_limit`, `close`, `set_daily_limit`: refused.
  - `transfer`: refused if `from` or `to` is closed (`same_account` if both are
    the same).
  - `balance`, `history`: answered as before closing.
  - `audit`, `set_fee`, `accounts`, `total`: name no account.
  - `hold`, `available`: refused.
  - `release`, `capture`: name no account; a closed account has no hold.
  - `undo`: names no account; undoing a `close` makes the account usable again.
  - `batch`: names no account; its commands are refused as alone, also
    for an account closed earlier in the batch.
  - `interest`: names no account; a closed account has balance 0, so it gets
    none.
  - `next_day`: names no account; a payment from or to a closed account is
    dropped with `closed`.
  - `schedule`: refused if `from` or `to` is closed.
  - `cancel_payment`, `payments`: name no account; payments of a closed account
    stay planned until their day, and can be cancelled and are listed.
- **closed-unlisted** (standing): A closed account appears in no list of
  accounts.
  - `accounts`: leaves it out.
  - `open`, `deposit`, `withdraw`, `balance`, `transfer`, `history`, `freeze`,
    `unfreeze`, `set_limit`, `audit`, `set_fee`, `total`, `close`, `hold`,
    `release`, `capture`, `available`, `undo`, `next_day`, `set_daily_limit`,
    `schedule`, `cancel_payment`: answer no list of accounts
    (`audit` still lists the names of commands on it).
  - `batch`: an `accounts` answer in `results` leaves it out.
  - `interest`: answers no list of accounts; a closed account gets no entry.
  - `payments`: a list of payments, not of accounts, so a payment that names a
    closed account stays in it (design decision).

## Lists of accounts

- **accounts**: `{"do": "accounts"}` answers with `accounts`, a list with one
  item `{"account": name, "balance": cents}` (exactly these two fields) for
  every account that is not closed, `bank` and frozen accounts included.
  (Closed accounts were left out with closing.)
- **total**: `{"do": "total"}` answers with `total`, the sum of the balances of
  all accounts, `bank` included. (Closed accounts have balance 0, so they do
  not matter to it.)
- **account-list-order** (standing): Every list of accounts in any answer is
  sorted by name without regard to upper and lower case; names that are then
  equal are sorted by plain text comparison (by code point; `Ann` before
  `ann`). "Without regard to case" means Unicode case folding, so `ß` counts
  as `ss` (design decision).
  - `accounts`: its list is sorted so.
  - `open`, `deposit`, `withdraw`, `balance`, `transfer`, `history`, `freeze`,
    `unfreeze`, `set_limit`, `audit`, `set_fee`, `total`, `close`, `hold`,
    `release`, `capture`, `available`, `undo`, `next_day`, `set_daily_limit`,
    `schedule`, `cancel_payment`: answer no list of accounts
    (`history` lists entries, `audit` command names).
  - `batch`: an `accounts` answer in `results` is sorted so.
  - `interest`: answers no list of accounts; its entries are written in this
    order.
  - `payments`: a list of payments, sorted as in **payments**, not by name.

## Holds

- **hold**: `{"do": "hold", "account": a, "amount": n}` sets `n` of account `a`
  aside and answers with `hold`, the number of this hold. It does not change the
  balance. An account can have several holds. `insufficient` if `n` exceeds what
  is available.
- **hold-numbers**: Holds are numbered 1, 2, 3, ... over all accounts, apart
  from entry numbers. A number is never used again, except that the number of an
  undone `hold` is given out next again (changed with undo); a refused `hold`
  uses none, nor does a `hold` in a refused batch (added with batches).
- **release**: `{"do": "release", "hold": h}` ends hold `h`; its money can be
  used again. Answers `{"ok": true}`.
- **capture**: `{"do": "capture", "hold": h}` ends hold `h` and takes its whole
  amount out of its account, without fee. Answers `{"ok": true}`. If refused,
  the hold stays.
- **unknown-hold**: `release` and `capture` are refused with `unknown_hold` if
  `h` is not the number of a hold that exists and has not ended (by release or
  capture). Only a JSON integer names a hold: `true`, `1.0` and `"1"` do not
  (design decision, as for amounts).
- **available**: `{"do": "available", "account": a}` answers with `available`,
  the balance plus the credit limit minus all holds of `a`.
- **held-money** (standing): Money on hold cannot be used for anything else:
  wherever it is decided whether an account has enough money, the holds count as
  already gone. This holds for commands added later too. (`bank` always has
  enough money.)
  - `withdraw`, `transfer`: amount plus fee must be covered without the holds.
  - `set_limit`: the new limit must cover balance minus holds.
  - `hold`: earlier holds count.
  - `capture`: uses the money of its own hold; the other holds stay covered.
  - `close`: a hold prevents closing (`not_empty`).
  - `available`: subtracts the holds.
  - `release`: only frees money.
  - `open`, `deposit`: take no money from an account.
  - `balance`, `history`, `total`, `accounts`: show balances, holds not
    subtracted.
  - `freeze`, `unfreeze`, `audit`, `set_fee`: decide nothing about money.
  - `undo`: restores earlier holds along with earlier balances, so held money
    stays covered.
  - `batch`: its commands count the holds as they are at that point of the
    batch.
  - `interest`: paid on the whole balance, held money included; holds stay as
    they are. `bank` pays whatever it holds.
  - `next_day`: its payments must be covered without the holds, like any
    `transfer`; holds stay over days. (Changed with planned payments.)
  - `set_daily_limit`, `cancel_payment`, `payments`: decide nothing about money.
  - `schedule`: does not check money, and a planned payment sets none aside.

## Undo

- **undo**: `{"do": "undo"}` takes back the last accepted command that does not
  only read and has not been taken back yet, and answers `{"ok": true}`.
  Repeated, it goes further back, to the very start. With nothing left it is
  refused with `nothing_to_undo`. A command accepted after an `undo` is the next
  to be undone; an undone command cannot be brought back by `undo`.
- **as-never-given** (standing): After `undo`, everything is exactly as if the
  undone command had never been given: balances, accounts, limits, freezes,
  closings, fees, holds, histories, the audit list, all answers, and the entry
  and hold numbers given out next. This holds for every part of the state and
  every command, also those added later. Commands that only read and refused
  commands change nothing, so `undo` passes over them.
  - `open`: the account is gone; its name is free.
  - `deposit`, `withdraw`, `transfer`, `capture`: balances and entries go back,
    fees included, and the entry numbers are free; `capture` restores the hold.
  - `freeze`, `unfreeze`: the earlier freeze state returns (no change if the
    command changed none, but it is still one step of `undo`).
  - `set_limit`, `set_fee`: the earlier limit or fee returns.
  - `close`: the account is open again.
  - `hold`: the hold is gone and its number free.
  - `release`: the hold exists again.
  - `balance`, `history`, `audit`, `accounts`, `total`, `available`,
    `payments`: only read;
    nothing of them to undo.
  - `undo`: cannot itself be undone.
  - `batch`: all its commands are taken back together, by one `undo`.
  - `interest`: all its entries go back, for `bank` and the accounts, and
    their numbers are free.
  - `next_day`: the day before returns, with what had left each account on it;
    its payments are planned again and their transfers and fees taken back.
  - `schedule`: the payment is gone and its number free.
  - `cancel_payment`: the payment is planned again.
  - `set_daily_limit`: the earlier daily limit, or none, returns.

## Interest

- **interest**: `{"do": "interest", "rate": r}` pays interest to every account
  other than `bank` that has a balance above 0 and is not frozen, and answers
  with `paid`, the sum of all interest. `r` is in hundredths of a percent (150
  is 1.5 percent), a whole number of at least 1, otherwise `bad_amount` (see
  **valid-amount**). The sum is paid out of `bank`. With nobody to pay, or all
  shares 0, it is accepted with `paid` 0.
- **interest-rounding**: The interest of an account is balance times `r` divided
  by 10000, in cents, rounded to the nearest cent; exactly half a cent is
  rounded to the even cent (0.5 to 0, 1.5 to 2, 2.5 to 2). Each account is
  rounded alone; `paid` is the sum of the rounded shares. It is computed with
  whole numbers, exact for any size.
- **interest-frozen-bank**: If `bank` is frozen and `paid` would be above 0,
  `interest` is refused with `frozen`; with `paid` 0 it is accepted. (Design
  decision: the frozen accounts that the requirement skips are those that would
  receive; `bank` is the payer, and **frozen-balance** stays in force for it.)

## Days

- **days**: The program counts days and starts on day 1. `{"do": "next_day"}`
  goes to the next day, runs its payments (see **payments-run**) and answers
  with `day`, its number, and `failed`. (Payments added with planned payments.)
- **set-daily-limit**: `{"do": "set_daily_limit", "account": a, "amount": n}`
  sets how much money may leave account `a` in one day, replacing the earlier
  daily limit, and answers `{"ok": true}`. `n` is a whole number of at least 0,
  otherwise `bad_amount`, or `null` for no limit, as at the start. It holds for
  every day until set again. It is accepted also when more than `n` has already
  left today. For `bank` it is refused with `reserved`.
- **daily-limit** (standing): The money that leaves an account on one day, by
  whatever command, also before the limit was set, is counted together; fees
  are not counted. A command that would make this sum greater than the daily
  limit of the account is refused with `over_daily_limit`; reaching the limit
  exactly is allowed. Money coming in does not reduce the sum. Each new day
  starts at 0.
  - `open`, `deposit`: no money leaves an account.
  - `withdraw`: `amount` counts for `account`, without the fee.
  - `transfer`: `amount` counts for `from`, without the fee, whoever `to` is.
  - `capture`: the held amount counts, on the day of the capture; if refused,
    the hold stays.
  - `hold`, `release`: no money leaves, so a hold is neither counted nor
    refused, also when it is larger than the daily limit.
  - `interest`: money leaves only `bank`, which has no daily limit.
  - `balance`, `history`, `freeze`, `unfreeze`, `set_limit`, `audit`, `set_fee`,
    `accounts`, `total`, `close`, `available`: move no money. `available` does
    not subtract anything for the daily limit.
  - `set_daily_limit`: moves no money and keeps what has been counted.
  - `next_day`: starts the count of every account at 0, then runs its payments,
    which count on the new day. (Changed with planned payments.)
  - `schedule`, `cancel_payment`, `payments`: move no money; a planned payment
    counts only on the day it runs, and can be planned above the limit.
  - `undo`: the money of the undone command no longer counts; it is never
    refused with `over_daily_limit`.
  - `batch`: the limit holds after each command in it, with what left earlier in
    the batch counted; a refused batch counts nothing.

## Planned payments

- **schedule**: `{"do": "schedule", "from": a, "to": b, "amount": n, "day": d}`
  plans a transfer of `n` from `a` to `b` on day `d` and answers with `payment`,
  its number. It is refused as `transfer` would be for `bad_amount`,
  `unknown_account`, `same_account` and `closed`. Whether an account is frozen,
  has enough money or would pass its daily limit does not matter yet.
- **bad-day**: `d` must be a JSON integer later than today, otherwise `bad_day`.
  `true`, `3.0` and `"3"` are refused too (design decision, as for amounts).
- **payment-numbers**: Payments are numbered 1, 2, 3, ... over all accounts,
  apart from entry and hold numbers. A number is never used again, except that
  that of an undone `schedule` is given out next again; a refused `schedule`
  uses none, nor does one in a refused batch.
- **cancel-payment**: `{"do": "cancel_payment", "payment": p}` cancels payment
  `p` and answers `{"ok": true}`. It is refused with `unknown_payment` if `p` is
  not the number of a payment still to come: one that does not exist, was
  cancelled, or whose day has come (whether it was made or dropped). Only a JSON
  integer names a payment (design decision, as for holds).
- **payments**: `{"do": "payments"}` answers with `payments`, a list with one
  item `{"payment": p, "from": a, "to": b, "amount": n, "day": d}` (exactly
  these fields) for every payment still to come, sorted by day, then by number.
- **payments-run**: `next_day` runs the payments of the new day in the order of
  their numbers, each exactly as if `transfer` was given on the new day: with
  the fee, freezes, closings, limits, holds and balances of that moment, those
  left by earlier payments included. A refused one changes nothing and is
  dropped, never tried again. `failed` is the list of
  `{"payment": p, "error": "<code>"}` for the refused ones, in the order of
  their numbers, empty if none. The transfers are part of `next_day`: `audit`
  does not list them and one `undo` takes back the day with all of them (design
  decision, as for batches).

## Design

- **layout**: `main.py` does input and output; `bank.py` holds the state and the
  commands, one method per command, listed in one table, which also says for
  each command whether it only reads, changes the state or undoes.
- **one-place-to-log**: Only `Bank.execute` adds to the list of accepted
  commands, after the command was accepted, going by the table. Commands do not
  log themselves. `batch` runs its commands through `Bank._carry_out`, which
  does not list them; `next_day` runs its payments as `transfer` commands the
  same way (added with planned payments). `audit` answers the names from this
  list.
- **undo-by-replay**: `Bank._rebuild` sets the state back to the start
  (`Bank._start_over`) and executes the given listed commands again;
  `Bank._undo` gives it all but the last, a refused `batch` all of them (so it
  too takes time in proportion to their number). So
  every part of the state must be set in `_start_over`, and what a command does
  may depend only on the command and the state (no clock, no chance). Then
  later commands can be undone with no code of their own. Chosen over saved
  copies of the state, whose memory would grow with every command times the
  size of the state; the price is that one `undo` takes time in proportion to
  the number of earlier commands.
- **refusal**: A command refuses by raising `Refused`; it makes its checks in
  the order of **error-order** and changes state only after all of them.
  `batch` is the exception: it learns of a refusal only after earlier commands
  have changed the state, and takes that back with `Bank._rebuild`.
  `next_day` catches the refusal of a payment, which has changed nothing, and
  reports it.
- **one-way-to-transfer**: A payment runs through the same method as `transfer`,
  and `schedule` shares `Bank._check_transfer_accounts` with it, so a later rule
  for `transfer` holds for payments too.
- **one-way-to-change**: Commands change balances only through
  `Bank._change_balances`, which gets all changes of a command at once, fees
  included, each with its entry kind; it refuses with `frozen`, `over_daily_limit` or
  `insufficient` (the last two by the sum per account) before changing any,
  counts what leaves each account today (all negative changes not of kind
  `fee`), and records the entries.
  So no command, also a later one, can change a frozen balance, pass a daily
  limit or leave a change unrecorded. `set_limit` changes no balance; it shares the test "is this balance
  below the limit" with it. (Replaces `Bank._store`, which changed one balance at a time and
  so could not check `frozen` for all accounts before `insufficient`.)
- **one-way-to-check-money**: Whether an account has enough money is decided
  only by `Bank._is_short`, which subtracts the holds and, through
  `is_below_limit`, exempts `bank`. `_change_balances`, `set_limit` and `hold`
  use it; `capture` passes the hold it ends to `_change_balances`.
- **one-way-to-list**: Every list of accounts in an answer is built by
  `Bank._account_list`, which leaves out closed accounts and sorts, so a later
  list does both too. `interest` takes the order of its entries from it.
- **one-way-to-name**: Every command that names an account and is refused
  when it is closed, also one that only reads, checks it with `Bank._usable_balance` (or, where another error stands
  between, `_existing_balance` and later `_check_not_closed`); only commands
  that a closed account still answers use `_existing_balance` alone.
