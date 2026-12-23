from kit import standing, statement

OPEN = {"do": "open", "account": "ann"}

opening = statement("open", "`open` opens the account `account` with balance 0. A name in use is refused with `exists`.")


@opening.case()
def new_account_is_empty_and_name_is_taken(run):
    got = run([OPEN, {"do": "balance", "account": "ann"}, OPEN])
    assert got == [{"ok": True}, {"ok": True, "balance": 0}, {"ok": False, "error": "exists"}]


@opening.case()
def names_differ_by_case_of_letters(run):
    assert run([OPEN, {"do": "open", "account": "Ann"}])[-1] == {"ok": True}


money = statement(
    "moving_money",
    "`deposit` adds `amount` to the account and `withdraw` takes it; both answer `balance`, the new balance in whole "
    "cents; `withdraw` also answers `left` (see `money_left`). A balance cannot go below minus the limit of the account, "
    "or below its minimum while that is above 0 (see `minimum_is_kept`), plus its holds (see `lowest_balance` and `holds_count_as_gone`; `bank` has no such bound), counting the fee (see `fees`): such a withdrawal is refused with `insufficient`. The `balance` that `withdraw` answers is the one after the fee. `balance` answers `balance`, the balance of the account. Each account has its own "
    "balance.",
)


@money.case()
def money_goes_in_and_out(run):
    got = run([OPEN, {"do": "open", "account": "bob"},
               {"do": "deposit", "account": "ann", "amount": 500},
               {"do": "withdraw", "account": "ann", "amount": 500},
               {"do": "withdraw", "account": "ann", "amount": 1},
               {"do": "balance", "account": "bob"}])
    assert got[2:] == [{"ok": True, "balance": 500}, {"ok": True, "balance": 0, "left": 0},
                       {"ok": False, "error": "insufficient"}, {"ok": True, "balance": 0}]


transfers = statement(
    "transfer",
    "`transfer` moves `amount` from the account named in `from` to the account named in `to`. It answers `left` (see "
    "`money_left`), that of the `from` account, and no other field of its own. Both accounts must exist "
    "(`unknown_account`). If `from` and `to` are the same existing account it is refused with `same_account`, whatever "
    "the amount and balance. An amount that together with its fee (see `fees`) is more than the balance of `from` "
    "plus its limit (see `credit_limit`; while its minimum is above 0: less that minimum instead, see `minimum_is_kept`) minus its holds (see `holds_count_as_gone`) is refused with `insufficient`; exactly that much may be moved. From `bank` "
    "any amount may be moved.",
)
BOB = {"do": "open", "account": "bob"}
FUND = {"do": "deposit", "account": "ann", "amount": 500}
MOVE = {"do": "transfer", "from": "ann", "to": "bob", "amount": 100}


def balances(*names):
    return [{"do": "balance", "account": name} for name in names]


@transfers.case()
def money_moves_between_accounts(run):
    got = run([OPEN, BOB, FUND, MOVE, *balances("ann", "bob"), {**MOVE, "amount": 400}, *balances("ann", "bob")])
    assert got[3] == {"ok": True, "left": 400}
    assert [a["balance"] for a in got[4:6]] == [400, 100]
    assert got[6] == {"ok": True, "left": 0}
    assert [a["balance"] for a in got[7:]] == [0, 500]


@transfers.case()
def same_account_and_too_much_are_refused(run):
    got = run([OPEN, BOB, FUND, {**MOVE, "to": "ann"}, {**MOVE, "to": "ann", "amount": 501},
               {**MOVE, "amount": 501}, *balances("ann", "bob")])
    assert [a.get("error") for a in got[3:6]] == ["same_account", "same_account", "insufficient"]
    assert [a["balance"] for a in got[6:]] == [500, 0]


money_left = standing(
    "money_left",
    "Every command that takes money out of an account answers, in addition to its other fields, `left`: how much money "
    "could still be taken out of that account after the command, in whole cents. That is its balance plus any credit, "
    "less any money that rules set aside or keep in it. Fees and limits per day do not matter for `left`. While there "
    "is no credit and no money set aside or kept, `left` is the balance. For `bank` it is `null` (see `bank_left`). "
    "The only exception is `next_day`, whose planned payments may take money from many accounts: it answers no "
    "`left`.",
)


@money_left.case("withdraw")
def withdraw_tells_what_is_left(run):
    got = run([OPEN, FUND, {"do": "withdraw", "account": "ann", "amount": 200}])
    assert got[-1] == {"ok": True, "balance": 300, "left": 300}


@money_left.case("transfer")
def transfer_tells_what_is_left_to_the_payer(run):
    got = run([OPEN, BOB, FUND, {"do": "deposit", "account": "bob", "amount": 50}, MOVE])
    assert got[-1] == {"ok": True, "left": 400}


money_left.exempt_command("audit", "it takes no money out")
money_left.exempt_command("open", "it takes no money out")
money_left.exempt_command("freeze", "it takes no money out")
money_left.exempt_command("unfreeze", "it takes no money out")
money_left.exempt_command("deposit", "it takes no money out")
money_left.exempt_command("balance", "it takes no money out")
money_left.exempt_command("history", "it takes no money out")
money_left.exempt_command("set_limit", "it takes no money out")
money_left.exempt_command("set_fee", "it takes no money out")


rounding = standing(
    "rounding",
    "When the program has to work out a part of an amount, it rounds to whole cents against the holder of the account: "
    "what the holder gets is rounded down, what the holder has to pay is rounded up. An exact number of cents stays "
    "as it is. The one exception are the shares of a `split`, which must add up to its `amount`: the cents left over "
    "by rounding down are handed out again (see `split`).",
)
for do in ["open", "deposit", "balance", "history", "freeze", "unfreeze", "set_limit", "set_fee", "audit", "accounts", "total"]:
    rounding.exempt_command(do, "it works out no part of an amount")


def pays_a_rounded_up_fee(run, kind, command):
    fee = {"do": "set_fee", "kind": kind, "rate": 50}
    for amount, paid in [(1, 1), (199, 1), (200, 1), (201, 2), (10**20, 5 * 10**17)]:
        got = run([OPEN, BOB, {**FUND, "amount": 2 * 10**20}, fee, {**command, "amount": amount}, *balances("ann")])
        assert got[-1]["balance"] == 2 * 10**20 - amount - paid


@rounding.case("withdraw")
def withdraw_fee_is_rounded_up(run):
    pays_a_rounded_up_fee(run, "withdraw", {"do": "withdraw", "account": "ann"})


@rounding.case("transfer")
def transfer_fee_is_rounded_up(run):
    pays_a_rounded_up_fee(run, "transfer", MOVE)


amounts = standing(
    "amounts",
    "An `amount` must be a JSON whole number of at least 1, written without fraction or exponent (so `true`, `1.0`, "
    "`1e2` and text are not), otherwise the command is refused with `bad_amount`. There is no upper limit. The only "
    "exceptions are the `amount` of `set_daily_limit`, which may also be 0 or `null` (see `set_daily_limit`), and that "
    "of `set_minimum`, which may also be 0 (see `set_minimum`).",
)
BAD = [0, -1, 1.5, 1.0, 1e2, True, "5", None, [5]]


def refuses_bad_amounts(run, do, names=None):
    names = names or {"account": "ann"}
    got = run([OPEN, *({"do": do, **names, "amount": bad} for bad in BAD)])
    assert got[1:] == [{"ok": False, "error": "bad_amount"}] * len(BAD)


@amounts.case("deposit")
def deposit_refuses_bad_amounts(run):
    refuses_bad_amounts(run, "deposit")
    assert run([OPEN, {"do": "deposit", "account": "ann", "amount": 10**20}])[-1]["balance"] == 10**20


@amounts.case("withdraw")
def withdraw_refuses_bad_amounts(run):
    refuses_bad_amounts(run, "withdraw")


@amounts.case("transfer")
def transfer_refuses_bad_amounts(run):
    refuses_bad_amounts(run, "transfer", {"from": "ann", "to": "bob"})


amounts.exempt_command("audit", "it takes no amount; its `first` is stated in `first_entries`")
amounts.exempt_command("open", "it takes no amount")
amounts.exempt_command("set_fee", "it takes no `amount`; its `rate`, which may be 0, is stated in `fees`")
amounts.exempt_command("set_limit", "it takes no `amount`; its `limit`, which may be 0, is stated in `credit_limit`")
amounts.exempt_command("freeze", "it takes no amount")
amounts.exempt_command("unfreeze", "it takes no amount")
amounts.exempt_command("balance", "it takes no amount")
amounts.exempt_command("history", "it takes no amount; its `first` is stated in `first_entries`")
money_left.exempt_command("accounts", "it takes no money out")
money_left.exempt_command("total", "it takes no money out")
amounts.exempt_command("accounts", "it takes no amount; its `first` is stated in `first_entries`")
amounts.exempt_command("total", "it takes no amount")
money_left.exempt_command("close", "it takes no money out: it needs a balance of zero")
rounding.exempt_command("close", "it works out no part of an amount")
amounts.exempt_command("close", "it takes no amount")


@money_left.case("capture")
def capture_tells_what_is_left_beside_other_holds(run):
    hold = {"do": "hold", "account": "ann", "amount": 100}
    got = run([OPEN, FUND, hold, {**hold, "amount": 50}, {"do": "capture", "hold": 1}])
    assert got[-1] == {"ok": True, "left": 350}


@amounts.case("hold")
def hold_refuses_bad_amounts(run):
    refuses_bad_amounts(run, "hold")
for do in ["hold", "release", "holds", "available"]:
    money_left.exempt_command(do, "it takes no money out")
for do in ["hold", "release", "capture", "holds", "available"]:
    rounding.exempt_command(do, "it works out no part of an amount")
for do in ["release", "capture", "available"]:
    amounts.exempt_command(do, "it takes no amount")
for do in ["holds"]:
    amounts.exempt_command(do, "it takes no amount; its `first` is stated in `first_entries`")
money_left.exempt_command("undo", "it takes no money out by a rule of its own: it only restores an earlier state, and answers only `ok`")
rounding.exempt_command("undo", "it works out no part of an amount of its own")
amounts.exempt_command("undo", "it takes no amount")


@money_left.case("batch")
def a_batch_tells_what_is_left_in_its_results(run):
    got = run([{"do": "batch", "commands": [OPEN, BOB, FUND, MOVE]}])
    assert got[0]["results"][-1] == {"ok": True, "left": 400}


rounding.exempt_command("batch", "it works out no part of an amount of its own: its commands do so as alone (see `batchable`)")
amounts.exempt_command("batch", "it takes no amount of its own: its commands judge theirs as alone (see `batchable`)")


@money_left.case("interest")
def interest_takes_from_the_bank_and_leaves_null(run):
    got = run([OPEN, FUND, {"do": "interest", "rate": 100}])
    assert got[-1] == {"ok": True, "paid": 5, "left": None}


@rounding.case("interest")
def interest_is_rounded_down_for_each_account(run):
    got = run([OPEN, BOB, {**FUND, "amount": 199}, {**FUND, "account": "bob", "amount": 199},
               {"do": "interest", "rate": 100}, *balances("ann", "bob")])
    assert got[4]["paid"] == 2
    assert [a["balance"] for a in got[5:]] == [200, 200]


amounts.exempt_command("interest", "it takes no `amount`; its `rate` is stated in `interest`")


money_left.exempt_command("next_day", "the exception in the text: its planned payments answer no `left`")
money_left.exempt_command("set_daily_limit", "it takes no money out")
rounding.exempt_command("set_daily_limit", "it works out no part of an amount")
amounts.exempt_command("next_day", "it takes no amount")


@amounts.case("set_daily_limit")
def set_daily_limit_also_takes_zero_and_null(run):
    limit = {"do": "set_daily_limit", "account": "ann"}
    got = run([OPEN, *({**limit, "amount": value} for value in [0, None, *BAD[1:-2], [5]])])
    assert [a.get("error") for a in got[1:3]] == [None, None]
    assert all(a["error"] == "bad_amount" for a in got[3:])


@rounding.case("next_day")
def the_fee_of_a_planned_payment_is_rounded_up(run):
    plan = {"do": "schedule", "from": "ann", "to": "bob", "amount": 201, "day": 2}
    fee = {"do": "set_fee", "kind": "transfer", "rate": 50}
    got = run([OPEN, BOB, FUND, fee, plan, {"do": "next_day"}, *balances("ann")])
    assert got[-1]["balance"] == 500 - 201 - 2


@amounts.case("schedule")
def schedule_refuses_bad_amounts(run):
    refuses_bad_amounts(run, "schedule", {"from": "ann", "to": "bob", "day": 2})


for do in ["schedule", "cancel_payment", "payments"]:
    money_left.exempt_command(do, "it takes no money out")
    rounding.exempt_command(do, "it works out no part of an amount")
for do in ["cancel_payment", "payments"]:
    amounts.exempt_command(do, "it takes no amount")


money_left.exempt_command("rename", "it takes no money out")
rounding.exempt_command("rename", "it works out no part of an amount")
amounts.exempt_command("rename", "it takes no amount")


money_left.exempt_command("set_owner", "it takes no money out")
rounding.exempt_command("set_owner", "it works out no part of an amount")
amounts.exempt_command("set_owner", "it takes no amount")


money_left.exempt_command("set_minimum", "it takes no money out")
rounding.exempt_command("set_minimum", "it works out no part of an amount")


@amounts.case("set_minimum")
def set_minimum_also_takes_zero(run):
    got = run([OPEN, *({"do": "set_minimum", "account": "ann", "amount": value} for value in [*BAD[1:], 0])])
    assert got[1:-1] == [{"ok": False, "error": "bad_amount"}] * (len(BAD) - 1)
    assert got[-1] == {"ok": True, "before": 0}


SPLIT = {"do": "split", "from": "ann", "to": [{"account": "bob", "weight": 1}], "amount": 100}


@money_left.case("split")
def split_tells_what_is_left_to_the_payer(run):
    got = run([OPEN, BOB, FUND, SPLIT])
    assert got[-1] == {"ok": True, "shares": [100], "left": 400}


@amounts.case("split")
def split_refuses_bad_amounts(run):
    refuses_bad_amounts(run, "split", {"from": "ann", "to": [{"account": "bob", "weight": 1}]})


@rounding.case("split")
def shares_add_up_and_the_fee_is_rounded_up(run):
    fee = {"do": "set_fee", "kind": "transfer", "rate": 50}
    to = [{"account": name, "weight": 1} for name in ["bob", "bank"]]
    got = run([OPEN, BOB, FUND, fee, {**SPLIT, "to": to, "amount": 201}, *balances("ann")])
    assert got[4]["shares"] == [101, 100]
    assert got[5]["balance"] == 500 - 201 - 2

money_left.exempt_command("summary", "it takes no money out")
rounding.exempt_command("summary", "it works out no part of an amount")


@amounts.case("summary")
def summary_refuses_a_bad_first(run):
    bad = [0, -1, 1.5, 1.0, True, "1", None, [1]]
    got = run([*({"do": "summary", "day": 1, "first": value} for value in bad)])
    assert got == [{"ok": False, "error": "bad_amount"}] * len(bad)
