from kit import standing, statement

OPEN = {"do": "open", "account": "ann"}
BOB = {"do": "open", "account": "bob"}
DEPOSIT = {"do": "deposit", "account": "ann", "amount": 500}
WITHDRAW = {"do": "withdraw", "account": "ann", "amount": 200}
MOVE = {"do": "transfer", "from": "ann", "to": "bob", "amount": 100}
HISTORY = {"do": "history", "account": "ann"}


def entry(number, kind, amount, balance, day=1):
    return {"number": number, "kind": kind, "amount": amount, "balance": balance, "day": day}


listing = statement(
    "history",
    "`history` answers `entries`, the list of the entries of the account `account`, oldest first (so the lowest number "
    "first). Each entry has exactly the fields `number`, `kind`, `amount`, `balance` and `day`, the number of the day "
    "(see `days`) on which it was written, which later days do not change. An account without entries has an empty list.",
)


@listing.case()
def entries_of_one_account_oldest_first(run):
    got = run([OPEN, BOB, DEPOSIT, {**DEPOSIT, "account": "bob"}, WITHDRAW, HISTORY])
    assert got[-1] == {"ok": True, "entries": [entry(1, "deposit", 500, 500), entry(3, "withdraw", -200, 300)]}


@listing.case()
def each_entry_keeps_the_day_it_was_written(run):
    next_day = {"do": "next_day"}
    got = run([OPEN, DEPOSIT, next_day, next_day, WITHDRAW, HISTORY])
    assert got[-1]["entries"] == [entry(1, "deposit", 500, 500), entry(2, "withdraw", -200, 300, day=3)]


recorded = standing(
    "changes_are_recorded",
    "Every change of a balance is recorded as one entry of that account, whatever command caused it. `amount` is the "
    "change in whole cents, negative when money leaves; `balance` is the balance after the change; `kind` is the name "
    "of the command, unless a requirement says otherwise (the entries of a fee have the kind `fee`, see `fees`; those of a planned payment the kind `transfer`, see `planned_payments_run`). `number` counts 1, 2, 3, ... over all accounts together. A "
    "command that changes several balances writes one entry per account: first for the account the money leaves, then "
    "for the account or accounts it reaches; the entries of its fee come after all of these. A refused command records nothing and uses up no number. "
    "`undo` is the exception: it records nothing, but removes the entries of the command it takes back and frees their "
    "numbers (see `undo`). Design: balances "
    "change only in `Bank._change`, which also writes the entry.",
)


@recorded.case("deposit")
def deposit_is_recorded(run):
    got = run([OPEN, {**DEPOSIT, "amount": 0}, DEPOSIT, HISTORY])
    assert got[-1]["entries"] == [entry(1, "deposit", 500, 500)]


@recorded.case("withdraw")
def withdraw_is_recorded_unless_refused(run):
    got = run([OPEN, DEPOSIT, {**WITHDRAW, "amount": 501}, WITHDRAW, HISTORY])
    assert got[-1]["entries"] == [entry(1, "deposit", 500, 500), entry(2, "withdraw", -200, 300)]


@recorded.case("transfer")
def transfer_is_recorded_for_payer_then_receiver(run):
    got = run([OPEN, BOB, DEPOSIT, {**MOVE, "amount": 501}, {**MOVE, "to": "ann"}, {**MOVE, "to": "eve"}, MOVE,
               HISTORY, {**HISTORY, "account": "bob"}])
    assert got[-2]["entries"] == [entry(1, "deposit", 500, 500), entry(2, "transfer", -100, 400)]
    assert got[-1]["entries"] == [entry(3, "transfer", 100, 100)]


recorded.exempt_command("audit", "it only reads")
recorded.exempt_command("open", "a new account starts at 0, which changes no balance")
recorded.exempt_command("balance", "it only reads")
recorded.exempt_command("freeze", "it changes no balance")
recorded.exempt_command("unfreeze", "it changes no balance")
recorded.exempt_command("history", "it only reads")
recorded.exempt_command("set_limit", "it changes no balance")
recorded.exempt_command("set_fee", "it changes no balance")


zero = standing("zero_not_recorded", "A change of zero cents is not recorded: it writes no entry and uses up no number.")
zero.exempt_command("deposit", "its amount is at least 1, so it never changes a balance by zero")
for do in ["open", "balance", "history", "freeze", "unfreeze", "set_limit", "set_fee", "audit", "accounts", "total"]:
    zero.exempt_command(do, "it changes no balance")


@zero.case("withdraw")
def withdraw_without_fee_records_no_fee(run):
    got = run([OPEN, DEPOSIT, WITHDRAW, DEPOSIT, HISTORY, {**HISTORY, "account": "bank"}])
    assert [e["number"] for e in got[-2]["entries"]] == [1, 2, 3]
    assert got[-1]["entries"] == []


@zero.case("transfer")
def transfer_without_fee_records_no_fee(run):
    got = run([OPEN, BOB, DEPOSIT, MOVE, DEPOSIT, HISTORY, {**HISTORY, "account": "bank"}])
    assert [e["number"] for e in got[-2]["entries"]] == [1, 2, 4]
    assert got[-1]["entries"] == []


highest = standing(
    "highest_number_first",
    "Every list of things that have a number begins with the highest number. The only exceptions are the `entries` of "
    "`history`, which are oldest first (see `history`), and the `failed` of `next_day`, which are in the order in "
    "which the payments were tried (see `planned_payments_run`).",
)
highest.exempt_command("audit", "its list holds names of commands, which have no number")
highest.exempt_command("history", "it is the exception: its entries are oldest first")
for do in ["open", "deposit", "withdraw", "balance", "transfer", "freeze", "unfreeze", "set_limit", "set_fee", "accounts", "total"]:
    highest.exempt_command(do, "it answers no list")


first = standing(
    "first_entries",
    "Every command that only reads and whose answer has a list can carry `first`, a whole number of at least 1 (written "
    "as an `amount` is, see `amounts`; `null` is not one), otherwise it is refused with `bad_amount` (see "
    "`error_order`). The list in the answer then holds only its first so many entries, in its usual order, and all else "
    "stays the same. Without `first` the whole list is answered.",
)


@first.case("history")
def history_can_be_cut_short(run):
    got = run([OPEN, DEPOSIT, WITHDRAW, {**HISTORY, "first": 1}, {**HISTORY, "first": 2}, {**HISTORY, "first": 10**20},
               HISTORY])
    assert got[3] == {"ok": True, "entries": [entry(1, "deposit", 500, 500)]}
    assert got[4] == got[5] == got[6]
    assert len(got[6]["entries"]) == 2


@first.case("history")
def history_refuses_a_bad_first(run):
    bad = [0, -1, 1.5, 1.0, True, "1", None, [1]]
    got = run([OPEN, *({**HISTORY, "first": value} for value in bad)])
    assert got[1:] == [{"ok": False, "error": "bad_amount"}] * len(bad)


@first.case("audit")
def audit_can_be_cut_short(run):
    ask = {"do": "audit"}
    got = run([OPEN, DEPOSIT, {**ask, "first": 1}, {**ask, "first": 2}, {**ask, "first": 10**20}, ask])
    assert got[2] == {"ok": True, "commands": ["open"]}
    assert got[3] == got[4] == got[5] == {"ok": True, "commands": ["open", "deposit"]}


@first.case("audit")
def audit_refuses_a_bad_first(run):
    bad = [0, -1, 1.5, 1.0, True, "1", None, [1]]
    got = run([{"do": "audit", "first": value} for value in bad])
    assert got == [{"ok": False, "error": "bad_amount"}] * len(bad)


@first.case("accounts")
def accounts_can_be_cut_short_after_sorting(run):
    ask = {"do": "accounts"}
    got = run([OPEN, {**ask, "first": 1}, {**ask, "first": 2}, {**ask, "first": 10**20}, ask])
    assert got[1] == {"ok": True, "accounts": [{"account": "bank", "balance": 0}]}
    assert got[2] == got[3] == got[4]
    assert len(got[4]["accounts"]) == 2


@first.case("accounts")
def accounts_refuses_a_bad_first(run):
    bad = [0, -1, 1.5, 1.0, True, "1", None, [1]]
    got = run([{"do": "accounts", "first": value} for value in bad])
    assert got == [{"ok": False, "error": "bad_amount"}] * len(bad)


first.exempt_command("total", "it only reads, but its answer has no list")
first.exempt_command("balance", "it only reads, but its answer has no list")
for do in ["open", "deposit", "withdraw", "transfer", "freeze", "unfreeze", "set_limit", "set_fee", "accounts", "total"]:
    first.exempt_command(do, "it does not only read")
recorded.exempt_command("accounts", "it only reads")
recorded.exempt_command("total", "it only reads")
recorded.exempt_command("close", "it changes no balance: the balance is already zero")
zero.exempt_command("close", "it changes no balance")
highest.exempt_command("close", "it answers no list")
first.exempt_command("close", "it does not only read")


@recorded.case("capture")
def capture_is_recorded_unless_refused(run):
    capture = {"do": "capture", "hold": 1}
    got = run([OPEN, DEPOSIT, {"do": "hold", "account": "ann", "amount": 200}, capture, capture, HISTORY,
               {**HISTORY, "account": "bank"}])
    assert got[-2]["entries"] == [entry(1, "deposit", 500, 500), entry(2, "capture", -200, 300)]
    assert got[-1]["entries"] == []


@highest.case("holds")
def holds_begin_with_the_highest_number(run):
    hold = {"do": "hold", "account": "ann", "amount": 1}
    got = run([OPEN, DEPOSIT, hold, {**hold, "amount": 2}, {**hold, "amount": 3}, {"do": "holds", "account": "ann"}])
    assert [h["hold"] for h in got[-1]["holds"]] == [3, 2, 1]


@first.case("holds")
def holds_can_be_cut_short(run):
    hold = {"do": "hold", "account": "ann", "amount": 1}
    ask = {"do": "holds", "account": "ann"}
    got = run([OPEN, DEPOSIT, hold, hold, {**ask, "first": 1}, {**ask, "first": 0}])
    assert got[4:] == [{"ok": True, "holds": [{"hold": 2, "amount": 1}]}, {"ok": False, "error": "bad_amount"}]
for do in ["hold", "release"]:
    recorded.exempt_command(do, "it changes no balance")
for do in ["holds", "available"]:
    recorded.exempt_command(do, "it only reads")
for do in ["capture"]:
    zero.exempt_command(do, "the amount of a hold is at least 1, so it never changes a balance by zero")
for do in ["hold", "release", "holds", "available"]:
    zero.exempt_command(do, "it changes no balance")
for do in ["hold", "release", "capture", "available"]:
    highest.exempt_command(do, "it answers no list")
for do in ["hold", "release", "capture"]:
    first.exempt_command(do, "it does not only read")
for do in ["available"]:
    first.exempt_command(do, "it only reads, but its answer has no list")
zero.exempt_command("undo", "it writes no entry")
highest.exempt_command("undo", "it answers no list")
first.exempt_command("undo", "it does not only read")


@recorded.case("undo")
def undo_removes_the_entries_and_frees_their_numbers(run):
    got = run([OPEN, BOB, DEPOSIT, MOVE, {"do": "undo"}, HISTORY, {**HISTORY, "account": "bob"}, WITHDRAW, HISTORY])
    assert got[5]["entries"] == [entry(1, "deposit", 500, 500)]
    assert got[6]["entries"] == []
    assert got[8]["entries"][-1] == entry(2, "withdraw", -200, 300)


@recorded.case("batch")
def a_batch_records_the_entries_of_its_commands(run):
    got = run([{"do": "batch", "commands": [OPEN, DEPOSIT, WITHDRAW]}, HISTORY])
    assert got[-1]["entries"] == [entry(1, "deposit", 500, 500), entry(2, "withdraw", -200, 300)]


@zero.case("batch")
def a_batch_records_no_fee_of_zero(run):
    got = run([{"do": "batch", "commands": [OPEN, DEPOSIT, WITHDRAW, DEPOSIT]}, HISTORY])
    assert [e["number"] for e in got[-1]["entries"]] == [1, 2, 3]


@highest.case("batch", "holds")
def results_follow_the_commands_and_holds_inside_begin_highest(run):
    hold = {"do": "hold", "account": "ann", "amount": 1}
    got = run([{"do": "batch", "commands": [OPEN, DEPOSIT, hold, hold, {"do": "holds", "account": "ann"}]}])
    results = got[0]["results"]
    assert [results[2]["hold"], results[3]["hold"]] == [1, 2]
    assert [h["hold"] for h in results[4]["holds"]] == [2, 1]


first.exempt_command("batch", "it does not only read")


@recorded.case("interest")
def interest_is_recorded_for_bank_then_receiver(run):
    got = run([OPEN, DEPOSIT, {"do": "interest", "rate": 1000}, HISTORY, {**HISTORY, "account": "bank"}])
    assert got[-2]["entries"][-1] == entry(3, "interest", 50, 550)
    assert got[-1]["entries"] == [entry(2, "interest", -50, -50)]


@zero.case("interest")
def interest_of_zero_is_not_recorded(run):
    small = {"do": "deposit", "account": "bob", "amount": 9}
    got = run([OPEN, BOB, small, {"do": "interest", "rate": 1000}, DEPOSIT, HISTORY,
               {**HISTORY, "account": "bank"}])
    assert got[-2]["entries"] == [entry(2, "deposit", 500, 500)]
    assert got[-1]["entries"] == []


highest.exempt_command("interest", "it answers no list")
first.exempt_command("interest", "it does not only read")


recorded.exempt_command("set_daily_limit", "it changes no balance")
zero.exempt_command("set_daily_limit", "it changes no balance")
highest.exempt_command("set_daily_limit", "it answers no list")
first.exempt_command("next_day", "it does not only read")
first.exempt_command("set_daily_limit", "it does not only read")


def plan(day=2, source="ann", target="bob", amount=100):
    return {"do": "schedule", "from": source, "to": target, "amount": amount, "day": day}


NEXT_DAY = {"do": "next_day"}


@recorded.case("next_day", "schedule")
def a_planned_payment_is_recorded_as_a_transfer(run):
    got = run([OPEN, BOB, DEPOSIT, plan(), plan(amount=1000), NEXT_DAY, HISTORY, {**HISTORY, "account": "bob"}])
    assert got[-2]["entries"][1:] == [entry(2, "transfer", -100, 400, day=2)]
    assert got[-1]["entries"] == [entry(3, "transfer", 100, 100, day=2)]


@zero.case("next_day")
def a_planned_payment_without_fee_records_no_fee(run):
    got = run([OPEN, BOB, DEPOSIT, plan(), NEXT_DAY, DEPOSIT, HISTORY, {**HISTORY, "account": "bank"}])
    assert [e["number"] for e in got[-2]["entries"]] == [1, 2, 4]
    assert got[-1]["entries"] == []


@highest.case("next_day")
def failed_payments_are_in_the_order_tried(run):
    got = run([OPEN, BOB, plan(), plan(), NEXT_DAY])
    assert [f["payment"] for f in got[-1]["failed"]] == [1, 2]


@highest.case("payments")
def payments_begin_with_the_highest_number(run):
    got = run([OPEN, BOB, plan(day=3), plan(day=2), plan(day=4), {"do": "payments"}])
    assert [p["payment"] for p in got[-1]["payments"]] == [3, 2, 1]


@first.case("payments")
def payments_can_be_cut_short(run):
    ask = {"do": "payments"}
    got = run([OPEN, BOB, plan(), plan(), {**ask, "first": 1}, {**ask, "first": 0}])
    assert [p["payment"] for p in got[4]["payments"]] == [2]
    assert got[5] == {"ok": False, "error": "bad_amount"}


for do in ["schedule", "cancel_payment", "payments"]:
    recorded.exempt_command(do, "it changes no balance")
    zero.exempt_command(do, "it changes no balance")
for do in ["schedule", "cancel_payment"]:
    highest.exempt_command(do, "it answers no list")
    first.exempt_command(do, "it does not only read")


recorded.exempt_command("rename", "it changes no balance")
zero.exempt_command("rename", "it changes no balance")
highest.exempt_command("rename", "it answers no list")
first.exempt_command("rename", "it does not only read")


recorded.exempt_command("set_owner", "it changes no balance")
zero.exempt_command("set_owner", "it changes no balance")
highest.exempt_command("set_owner", "it answers no list")
first.exempt_command("set_owner", "it does not only read")


recorded.exempt_command("set_minimum", "it changes no balance")
zero.exempt_command("set_minimum", "it changes no balance")
highest.exempt_command("set_minimum", "it answers no list")
first.exempt_command("set_minimum", "it does not only read")


SPLIT = {"do": "split", "from": "ann", "to": [{"account": "bob", "weight": 1}], "amount": 100}


@recorded.case("split")
def split_is_recorded_for_payer_then_receivers(run):
    got = run([OPEN, BOB, DEPOSIT, SPLIT, HISTORY, {**HISTORY, "account": "bob"}])
    assert got[-2]["entries"][-1] == entry(2, "split", -100, 400)
    assert got[-1]["entries"] == [entry(3, "split", 100, 100)]


@zero.case("split")
def a_share_of_zero_is_not_recorded(run):
    to = [{"account": name, "weight": 1} for name in ["bob", "bank"]]
    got = run([OPEN, BOB, DEPOSIT, {**SPLIT, "to": to, "amount": 1}, DEPOSIT, HISTORY,
               {**HISTORY, "account": "bank"}])
    assert [e["number"] for e in got[-2]["entries"]] == [1, 2, 4]
    assert got[-1]["entries"] == []


highest.exempt_command("split", "its list holds amounts, which have no number; they are in the order of `to`")
first.exempt_command("split", "it does not only read")

recorded.exempt_command("summary", "it changes no balance")
zero.exempt_command("summary", "it changes no balance")
highest.exempt_command("summary", "its list holds accounts, which have no number")


@first.case("summary")
def summary_can_be_cut_short(run):
    ask = {"do": "summary", "day": 1}
    got = run([OPEN, BOB, ask, {**ask, "first": 2}, {**ask, "first": 10**20}])
    assert got[3]["accounts"] == got[2]["accounts"][:2]
    assert got[4] == got[2]
    assert len(got[2]["accounts"]) == 3
