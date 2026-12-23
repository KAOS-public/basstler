import ast
from pathlib import Path

from kit import standing, statement

ROOT = Path(__file__).resolve().parents[1]
COMMANDS_SO_FAR = ("open", "deposit", "withdraw", "balance", "transfer", "history")


def opened(*names):
    return [{"do": "open", "account": name} for name in names]


def pay(do, amount, account="ann"):
    return {"do": do, "account": account, "amount": amount}


def history(account="ann", **more):
    return {"do": "history", "account": account, **more}


def entry(number, kind, amount, balance):
    return {"number": number, "kind": kind, "amount": amount, "balance": balance, "day": 1}


shown = statement(
    "history",
    '`{"do": "history", "account": name}` answers with `entries`, the list of the entries of that account (see '
    "`history-records-every-change`), oldest first, so lowest number first. Each entry is an object with exactly "
    '`number`, `kind`, `amount`, `balance` and `day`, such as `{"number": 1, "kind": "deposit", "amount": 500, '
    '"balance": 500, "day": 1}`. An account without changes has an empty list. It only reads.',
)


@shown.case()
def lists_the_entries_of_one_account_oldest_first(run):
    commands = opened("ann", "bob") + [history(), pay("deposit", 500), pay("deposit", 7, "bob"), pay("withdraw", 200), history(), history()]
    answers = run(commands)
    assert answers[2] == {"ok": True, "entries": []}
    expected = {"ok": True, "entries": [entry(1, "deposit", 500, 500), entry(3, "withdraw", -200, 300)]}
    assert answers[-2:] == [expected, expected]


recorded = standing(
    "history-records-every-change",
    "Every change of a balance, whatever command causes it, is recorded as one entry of that account. `amount` is the "
    "change in cents, negative when money leaves. `balance` is the balance after the change. `kind` is the name of the "
    "command, unless a requirement says otherwise. `day` is the day on which the entry was written (see `next-day`). `number` counts 1, 2, 3, ... over all accounts together. A command "
    "that changes several balances writes one entry per account: first for the account the money leaves, then for the "
    "account or accounts it reaches (so the leaving entry has the lower number). A fee (see `fees`) is a change of its "
    "own: after those entries of the command come two more with the kind `fee`, first for the account that pays, then "
    "for `bank`. `undo` is the exception: it writes no entry, but removes those of the command it takes back, and their "
    "numbers are given out again (see `undo`).",
)


@recorded.case("deposit", "withdraw")
def deposits_and_withdrawals_are_numbered_over_all_accounts(run):
    commands = opened("ann", "bob") + [pay("deposit", 9), pay("deposit", 4, "bob"), pay("withdraw", 9), history(), history("bob")]
    assert [answer["entries"] for answer in run(commands)[-2:]] == [
        [entry(1, "deposit", 9, 9), entry(3, "withdraw", -9, 0)],
        [entry(2, "deposit", 4, 4)],
    ]


@recorded.case("transfer")
def a_transfer_records_the_paying_account_first(run):
    move = {"do": "transfer", "from": "bob", "to": "ann", "amount": 3}
    commands = opened("ann", "bob") + [pay("deposit", 10, "bob"), move, history(), history("bob")]
    assert [answer["entries"] for answer in run(commands)[-2:]] == [
        [entry(3, "transfer", 3, 3)],
        [entry(1, "deposit", 10, 10), entry(2, "transfer", -3, 7)],
    ]


recorded.exempt_command("open", "it creates an account with balance 0, which is no change")
recorded.exempt_command("balance", "it only reads")
recorded.exempt_command("history", "it only reads")
recorded.exempt_command("freeze", "it changes no balance")
recorded.exempt_command("unfreeze", "it changes no balance")
recorded.exempt_command("set_limit", "it changes no balance")

zero = standing("no-entry-for-zero", "A change of zero cents is not recorded: it makes no entry and uses up no number.")

for command in ("open", "deposit", "withdraw", "transfer"):
    zero.exempt_command(command, "it cannot change a balance by zero cents: amounts are at least 1 and `open` changes none")
for command in ("balance", "history"):
    zero.exempt_command(command, "it only reads")
for command in ("freeze", "unfreeze", "set_limit"):
    zero.exempt_command(command, "it changes no balance")

descending = standing(
    "highest-number-first",
    "Every list in an answer of things that have a number begins with the highest number. The one exception is "
    "`entries` of `history`, which is oldest first (see `history`), and `failed` of `next_day`, which is in the order in "
    "which the payments were tried (see `planned-payments-run`).",
)

for command in ("open", "deposit", "withdraw", "balance", "transfer", "freeze", "unfreeze", "set_limit"):
    descending.exempt_command(command, "its answer has no list")
descending.exempt_command("history", "it is the exception: oldest first")

first = standing(
    "first-entries",
    "Every command that only reads and whose answer has a list can carry `first`, a JSON integer of at least 1, of any "
    "size; anything else, `null` included, is refused with `bad_amount` (which has that place in `error-order`). The "
    "list then holds only its first so many entries, in the order it has without `first` (all of them when there are "
    "not that many), and all else in the answer stays the same. Without `first` the list is whole. Other commands "
    "ignore the field.",
)


@first.case("history")
def history_keeps_its_first_entries(run):
    commands = opened("ann") + [pay("deposit", 1), pay("deposit", 2), pay("deposit", 3)]
    commands += [history(first=n) for n in (1, 2, 3, 10**30)] + [history()]
    whole = [entry(1, "deposit", 1, 1), entry(2, "deposit", 2, 3), entry(3, "deposit", 3, 6)]
    assert run(commands)[4:] == [{"ok": True, "entries": whole[:n]} for n in (1, 2, 3, 3, 3)]


@first.case("history")
def history_refuses_a_bad_first(run):
    bad = [0, -1, 1.5, 1.0, True, False, None, "1", [1], {}]
    assert run(opened("ann") + [history(first=n) for n in bad])[1:] == [{"ok": False, "error": "bad_amount"}] * len(bad)


@first.case("balance", "deposit")
def commands_without_a_list_ignore_first(run):
    commands = opened("ann") + [{**pay("deposit", 5), "first": 0}, {"do": "balance", "account": "ann", "first": 0}]
    assert run(commands)[1:] == [{"ok": True, "balance": 5}] * 2


for command in ("open", "withdraw", "transfer", "freeze", "unfreeze", "set_limit"):
    first.exempt_command(command, "it changes something, so it does not only read")

@first.case("audit")
def audit_keeps_its_first_entries(run):
    commands = opened("ann") + [pay("deposit", 1), pay("withdraw", 1)]
    commands += [{"do": "audit", "first": n} for n in (1, 2, 3, 10**30)] + [{"do": "audit"}]
    whole = ["open", "deposit", "withdraw"]
    assert run(commands)[3:] == [{"ok": True, "commands": whole[:n]} for n in (1, 2, 3, 3, 3)]


recorded.exempt_command("audit", "it only reads")
zero.exempt_command("audit", "it only reads")
descending.exempt_command("audit", "its list holds names, which have no number; it is oldest first (see `audit`)")

one_way = statement(
    "design-one-way-to-change-a-balance",
    "Design: `Bank._change` in `bank.py` is the only place that changes the balance of an open account; it writes the "
    "history entry, with the present day, and skips a change of zero. Its `kind` is `Bank.kind`, which `Bank._run` sets, also for each command of a batch, to the name of the "
    "command unless `_change` is given another (`fee`). A new command that takes money out does so only through "
    "`_take_out`, which is given what other accounts receive, checks the daily limit (see `daily-limit`), adds that to them and then charges the fee of the running "
    "command (none unless `Bank.rates` has one for it, or for the command that `FEE_AS` names for it); money that leaves no account is added with `_change`. `_change` refuses to take money out of a frozen account (see `frozen-balance`). A command that changes several balances must be refused before the first change: `_take_out` tests the paying account before it changes anything. A command that ends or changes something before it calls `_take_out` calls `_require_unfrozen` and `_require_within_daily_limit` first, as `capture` does. `undo` changes no balance in place: it starts over (see `design-undo-replays`).",
)


@one_way.case()
def only_change_adds_to_a_balance(run):
    tree = ast.parse((ROOT / "bank.py").read_text(encoding="utf-8"))
    changing = [
        function.name
        for function in ast.walk(tree)
        if isinstance(function, ast.FunctionDef)
        for node in ast.walk(function)
        if isinstance(node, ast.AugAssign) and ast.unparse(node.target).startswith("self.balances")
    ]
    assert changing == ["_change"]
recorded.exempt_command("set_fee", "it changes no balance")
zero.exempt_command("set_fee", "it changes no balance")
descending.exempt_command("set_fee", "its answer has no list")
first.exempt_command("set_fee", "it changes something, so it does not only read")


@zero.case("withdraw", "transfer")
def a_fee_of_zero_is_not_recorded(run):
    move = {"do": "transfer", "from": "ann", "to": "bob", "amount": 1}
    commands = opened("ann", "bob") + [pay("deposit", 10), pay("withdraw", 1), move, history("bank"), pay("deposit", 1), history()]
    answers = run(commands)
    assert answers[-3] == {"ok": True, "entries": []}
    assert [e["number"] for e in answers[-1]["entries"]] == [1, 2, 3, 5]

for command in ("accounts", "total"):
    recorded.exempt_command(command, "it only reads")

for command in ("accounts", "total"):
    zero.exempt_command(command, "it only reads")

descending.exempt_command("accounts", "accounts have no number; the list is sorted by name (see `account-lists-sorted`)")
descending.exempt_command("total", "its answer has no list")

@first.case("accounts")
def accounts_keeps_the_first_of_the_sorted_list(run):
    commands = opened("cat", "Ann") + [{"do": "accounts", "first": n} for n in (1, 2, 10**30)]
    whole = [{"account": name, "balance": 0} for name in ("bank", "Ann", "cat")]
    assert run(commands)[2:] == [{"ok": True, "accounts": whole[:n]} for n in (1, 2, 3)]


@first.case("total")
def total_ignores_first(run):
    commands = opened("ann") + [pay("deposit", 5), {"do": "total", "first": 0}]
    assert run(commands)[-1] == {"ok": True, "total": 5}


recorded.exempt_command("close", "it changes no balance")
zero.exempt_command("close", "it changes no balance")
descending.exempt_command("close", "its answer has no list")
first.exempt_command("close", "it changes something, so it does not only read")


@recorded.case("capture")
def a_capture_is_recorded(run):
    commands = opened("ann") + [pay("deposit", 9), pay("hold", 4), {"do": "capture", "hold": 1}, history()]
    assert run(commands)[-1]["entries"][1:] == [entry(2, "capture", -4, 5)]


for command in ("hold", "release"):
    recorded.exempt_command(command, "it changes no balance")
    zero.exempt_command(command, "it changes no balance")
for command in ("holds", "available"):
    recorded.exempt_command(command, "it only reads")
    zero.exempt_command(command, "it only reads")
zero.exempt_command("capture", "it cannot change a balance by zero cents: a hold is at least 1")


@descending.case("holds")
def holds_begin_with_the_highest_number(run):
    commands = opened("ann") + [pay("deposit", 9), pay("hold", 1), pay("hold", 2), pay("hold", 3), {"do": "holds", "account": "ann"}]
    assert [each["hold"] for each in run(commands)[-1]["holds"]] == [3, 2, 1]


for command in ("hold", "release", "capture", "available"):
    descending.exempt_command(command, "its answer has no list")


@first.case("holds")
def holds_keeps_its_first_entries(run):
    ask = {"do": "holds", "account": "ann"}
    commands = opened("ann") + [pay("deposit", 9), pay("hold", 1), pay("hold", 2)]
    commands += [{**ask, "first": n} for n in (1, 2, 10**30)] + [{**ask, "first": 0}]
    whole = [{"hold": 2, "amount": 2}, {"hold": 1, "amount": 1}]
    expected = [{"ok": True, "holds": whole[:n]} for n in (1, 2, 2)]
    assert run(commands)[4:] == expected + [{"ok": False, "error": "bad_amount"}]


@first.case("available")
def available_ignores_first(run):
    commands = opened("ann") + [{"do": "available", "account": "ann", "first": 0}]
    assert run(commands)[-1] == {"ok": True, "available": 0}


for command in ("hold", "release", "capture"):
    first.exempt_command(command, "it changes something, so it does not only read")


recorded.exempt_command("undo", "it removes the entries of what it takes back and writes none, see `undo`")
zero.exempt_command("undo", "it records nothing")
descending.exempt_command("undo", "its answer has no list")


@first.case("undo")
def undo_ignores_first(run):
    assert run(opened("ann") + [{"do": "undo", "first": 0}])[-1] == {"ok": True}


@recorded.case("batch", "deposit", "withdraw")
def a_batch_records_the_entries_of_its_commands(run):
    batch = {"do": "batch", "commands": [pay("deposit", 9), pay("withdraw", 4)]}
    commands = opened("ann") + [{"do": "set_fee", "kind": "withdraw", "rate": 10000}, batch, history()]
    assert run(commands)[-1]["entries"] == [entry(1, "deposit", 9, 9), entry(2, "withdraw", -4, 5), entry(3, "fee", -4, 1)]


zero.exempt_command("batch", "it changes a balance only through its commands, which record as they do alone")
descending.exempt_command("batch", "`results` are answers in the order of the commands, not things that have a number")
first.exempt_command("batch", "it is no command that only reads; `first` works inside it, see `batch`")


def interest(rate):
    return {"do": "interest", "rate": rate}


def paid(cents):
    return {"ok": True, "paid": cents, "left": None}


@recorded.case("interest")
def interest_records_the_bank_first(run):
    commands = opened("ann") + [pay("deposit", 200), interest(100), history("bank"), history()]
    assert [answer["entries"] for answer in run(commands)[-2:]] == [
        [entry(2, "interest", -2, -2)],
        [entry(1, "deposit", 200, 200), entry(3, "interest", 2, 202)],
    ]


@zero.case("interest")
def interest_of_zero_is_not_recorded(run):
    commands = opened("ann") + [pay("deposit", 99), interest(100), history("bank"), pay("deposit", 1), history()]
    answers = run(commands)
    assert answers[-3] == {"ok": True, "entries": []}
    assert [e["number"] for e in answers[-1]["entries"]] == [1, 2]


descending.exempt_command("interest", "its answer has no list")
first.exempt_command("interest", "it changes something, so it does not only read")


@recorded.case("next_day", "deposit", "capture", "interest")
def entries_carry_the_day_they_are_written_on(run):
    commands = opened("ann") + [pay("deposit", 100), pay("hold", 4), {"do": "next_day"}, {"do": "capture", "hold": 1}]
    commands += [{"do": "next_day"}, interest(10000), history()]
    assert [e["day"] for e in run(commands)[-1]["entries"]] == [1, 2, 3]


recorded.exempt_command("set_daily_limit", "it changes no balance")


zero.exempt_command("set_daily_limit", "it changes no balance")
zero.exempt_command("next_day", "it changes a balance only by planned payments, which are at least 1")


descending.exempt_command("set_daily_limit", "its answer has no list")


first.exempt_command("set_daily_limit", "it changes something, so it does not only read")
first.exempt_command("next_day", "it changes something, so it does not only read")


def plan(amount, source="ann", target="bob", day=2):
    return {"do": "schedule", "from": source, "to": target, "amount": amount, "day": day}


def cancel(number):
    return {"do": "cancel_payment", "payment": number}


for command in ("schedule", "cancel_payment", "payments"):
    recorded.exempt_command(command, "it changes no balance")
    zero.exempt_command(command, "it changes no balance")
for command in ("schedule", "cancel_payment"):
    descending.exempt_command(command, "its answer has no list")
    first.exempt_command(command, "it changes something, so it does not only read")


@descending.case("payments")
def payments_begin_with_the_highest_number(run):
    commands = opened("ann", "bob") + [plan(1, day=4), plan(2), plan(3, day=3), {"do": "payments"}]
    assert [each["payment"] for each in run(commands)[-1]["payments"]] == [3, 2, 1]


@descending.case("next_day")
def failed_payments_are_in_the_order_they_were_tried(run):
    commands = opened("ann", "bob") + [plan(1), plan(2), {"do": "next_day"}]
    assert [each["payment"] for each in run(commands)[-1]["failed"]] == [1, 2]


@first.case("payments")
def payments_keeps_its_first_entries(run):
    ask = {"do": "payments"}
    commands = opened("ann", "bob") + [plan(1), plan(2)]
    commands += [{**ask, "first": n} for n in (1, 2, 10**30)] + [{**ask, "first": 0}, ask]
    answers = run(commands)
    whole = answers[-1]["payments"]
    assert [each["payment"] for each in whole] == [2, 1]
    assert answers[4:7] == [{"ok": True, "payments": whole[:n]} for n in (1, 2, 2)]
    assert answers[7] == {"ok": False, "error": "bad_amount"}


def rename(name="anna", account="ann"):
    return {"do": "rename", "account": account, "name": name}


recorded.exempt_command("rename", "it changes no balance")
zero.exempt_command("rename", "it changes no balance")
descending.exempt_command("rename", "its answer has no list")
first.exempt_command("rename", "it changes something, so it does not only read")


recorded.exempt_command("set_owner", "it changes no balance")
descending.exempt_command("set_owner", "its answer has no list")
first.exempt_command("set_owner", "it changes something, so it does not only read")


zero.exempt_command("set_owner", "it changes no balance")


recorded.exempt_command("set_minimum", "it changes no balance")


zero.exempt_command("set_minimum", "it changes no balance")


descending.exempt_command("set_minimum", "its answer has no list")


first.exempt_command("set_minimum", "it changes something, so it does not only read")


def split(amount, *parts, source="ann", **more):
    to = [{"account": name, "weight": weight} for name, weight in parts]
    return {"do": "split", "from": source, "to": to, "amount": amount, **more}


@recorded.case("split")
def a_split_records_the_payer_then_the_receivers_as_listed_then_the_fee(run):
    commands = opened("ann", "bob", "cat") + [pay("deposit", 100), {"do": "set_fee", "kind": "transfer", "rate": 1000}]
    commands += [split(30, ("cat", 1), ("bob", 2))] + [history(name) for name in ("ann", "cat", "bob", "bank")]
    assert [answer["entries"] for answer in run(commands)[-4:]] == [
        [entry(1, "deposit", 100, 100), entry(2, "split", -30, 70), entry(5, "fee", -3, 67)],
        [entry(3, "split", 10, 10)],
        [entry(4, "split", 20, 20)],
        [entry(6, "fee", 3, 3)],
    ]


@zero.case("split")
def a_share_of_nothing_is_not_recorded(run):
    commands = opened("ann", "bob", "cat") + [pay("deposit", 9), split(1, ("bob", 1), ("cat", 1)), history("cat"), pay("deposit", 1), history()]
    answers = run(commands)
    assert answers[-3] == {"ok": True, "entries": []}
    assert [e["number"] for e in answers[-1]["entries"]] == [1, 2, 4]


descending.exempt_command("split", "its list holds shares, which have no number; it is in the order of `to`")
first.exempt_command("split", "it changes something, so it does not only read")


recorded.exempt_command("summary", "it only reads")
zero.exempt_command("summary", "it only reads")
descending.exempt_command("summary", "accounts have no number; the list is sorted by name (see `account-lists-sorted`)")


@first.case("summary")
def summary_keeps_its_first_entries(run):
    ask = {"do": "summary", "day": 1}
    commands = opened("bob", "ann") + [{**ask, "first": n} for n in (1, 2, 10**30)] + [{**ask, "first": 0}, ask]
    answers = run(commands)
    whole = answers[-1]["accounts"]
    assert [each["account"] for each in whole] == ["bank", "ann", "bob"]
    assert answers[2:5] == [{"ok": True, "accounts": whole[:n]} for n in (1, 2, 3)]
    assert answers[5] == {"ok": False, "error": "bad_amount"}
