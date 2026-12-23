from kit import standing, statement

OPEN = {"do": "open", "account": "ann"}
BOB = {"do": "open", "account": "bob"}
DEPOSIT = {"do": "deposit", "account": "ann", "amount": 1000}
LIMIT = {"do": "set_limit", "account": "ann", "limit": 300}
KEEP = {"do": "set_minimum", "account": "ann", "amount": 200}
NONE = {**KEEP, "amount": 0}
WITHDRAW = {"do": "withdraw", "account": "ann", "amount": 800}
MOVE = {"do": "transfer", "from": "ann", "to": "bob", "amount": 800}
HOLD = {"do": "hold", "account": "ann", "amount": 800}
AVAILABLE = {"do": "available", "account": "ann"}
CLOSE = {"do": "close", "account": "ann"}
SHORT = {"ok": False, "error": "insufficient"}


setting = statement(
    "set_minimum",
    "`set_minimum` sets the minimum of the account `account`, the amount that must stay in it (see `minimum_is_kept`), "
    "to `amount`; its only field of its own is `before` (see `set_answers_before`). `amount` is a JSON whole number of "
    "at least 0, written as in `amounts` (`null` is not one), otherwise `bad_amount`; there is no upper limit. Every "
    "account starts with the minimum 0, which means no minimum. For `bank` it is refused with `reserved`, also with 0. "
    "A minimum above 0 that the account does not have now, that is more than its balance minus its holds (the credit "
    "limit not counted), is refused with `insufficient`; exactly that much is allowed. 0 is always accepted, also while "
    "the balance is below zero. It changes no balance, so a frozen account can get a minimum; a closed one is refused "
    "with `closed`.",
)


@setting.case()
def the_account_must_have_the_minimum_now(run):
    keep = {**KEEP, "amount": 1001}
    got = run([OPEN, LIMIT, DEPOSIT, keep, {**KEEP, "amount": 1000}, {"do": "freeze", "account": "ann"}, KEEP])
    assert got[3:5] == [SHORT, {"ok": True, "before": 0}]
    assert got[6] == {"ok": True, "before": 1000}


@setting.case()
def zero_is_accepted_while_in_debt(run):
    take = {"do": "withdraw", "account": "ann", "amount": 100}
    got = run([OPEN, LIMIT, take, NONE, {**KEEP, "amount": 1}])
    assert got[3:] == [{"ok": True, "before": 0}, SHORT]


@setting.case()
def bank_has_no_minimum(run):
    got = run([{**KEEP, "account": "bank"}, {**NONE, "account": "bank"}])
    assert got == [{"ok": False, "error": "reserved"}] * 2


kept = standing(
    "minimum_is_kept",
    "While the minimum of an account (see `set_minimum`) is above 0, its credit limit does not count, and the account "
    "has enough money only for what leaves at least the minimum: wherever the program decides whether it has enough, "
    "also in commands added later, what can be taken out is the balance minus the minimum minus the holds, and fees "
    "must fit into that too; more is refused with `insufficient`. With the minimum 0 the credit limit counts again. An "
    "account with a minimum above 0 cannot be closed (`not_empty`). Design: ask `Bank.left` or `Bank._require_left`.",
)


@kept.case("set_minimum", "withdraw", "transfer", "hold", "set_limit")
def only_what_is_above_the_minimum_can_be_used(run):
    more = [{**command, "amount": 801} for command in (WITHDRAW, MOVE, HOLD)]
    got = run([OPEN, BOB, LIMIT, DEPOSIT, KEEP, *more, {**LIMIT, "limit": 10**6}, *more, WITHDRAW])
    assert got[5:8] == got[9:12] == [SHORT] * 3
    assert got[12] == {"ok": True, "balance": 200, "left": 0}


@kept.case("available", "set_limit", "set_minimum")
def the_limit_counts_again_without_a_minimum(run):
    got = run([OPEN, LIMIT, DEPOSIT, KEEP, AVAILABLE, {**LIMIT, "limit": 0}, LIMIT, NONE, AVAILABLE])
    assert got[4] == {"ok": True, "available": 800}
    assert got[5:7] == [{"ok": True, "before": 300}, {"ok": True, "before": 0}]
    assert got[8] == {"ok": True, "available": 1300}


@kept.case("withdraw")
def the_fee_must_fit_above_the_minimum(run):
    fee = {"do": "set_fee", "kind": "withdraw", "rate": 100}
    got = run([OPEN, DEPOSIT, KEEP, fee, {**WITHDRAW, "amount": 793}, {**WITHDRAW, "amount": 792}])
    assert got[4:] == [SHORT, {"ok": True, "balance": 200, "left": 0}]


@kept.case("capture", "hold", "available")
def a_hold_above_the_minimum_can_be_captured(run):
    got = run([OPEN, DEPOSIT, KEEP, HOLD, AVAILABLE, {"do": "capture", "hold": 1}])
    assert got[4:] == [{"ok": True, "available": 0}, {"ok": True, "left": 0}]


@kept.case("next_day", "schedule")
def a_planned_payment_keeps_the_minimum(run):
    plan = {"do": "schedule", "from": "ann", "to": "bob", "amount": 801, "day": 2}
    got = run([OPEN, BOB, LIMIT, DEPOSIT, KEEP, plan, {"do": "next_day"}])
    assert got[-1]["failed"] == [{"payment": 1, "error": "insufficient"}]


@kept.case("close", "set_minimum")
def an_account_with_a_minimum_is_not_empty(run):
    take = {**WITHDRAW, "amount": 1000}
    got = run([OPEN, DEPOSIT, KEEP, CLOSE, NONE, take, CLOSE])
    assert got[3] == {"ok": False, "error": "not_empty"}
    assert got[6] == {"ok": True}


@kept.case("batch", "undo", "set_minimum", "withdraw")
def it_holds_in_a_batch_and_after_undo(run):
    over = {**WITHDRAW, "amount": 801}
    got = run([OPEN, DEPOSIT, {"do": "batch", "commands": [KEEP, over]}, KEEP, NONE, {"do": "undo"}, over])
    assert got[2] == {**SHORT, "at": 1}
    assert got[6] == SHORT


for do in ["open", "deposit", "balance", "history", "freeze", "unfreeze", "set_fee", "set_daily_limit", "set_owner",
           "rename", "release", "holds", "accounts", "total", "audit", "cancel_payment", "payments"]:
    kept.exempt_command(do, "it does not decide whether an account has enough money")
kept.exempt_command("interest", "it takes money only from `bank`, which has no minimum")


@kept.case("split", "set_minimum")
def a_split_keeps_the_minimum(run):
    give = {"do": "split", "from": "ann", "to": [{"account": "bob", "weight": 1}], "amount": 801}
    got = run([OPEN, BOB, DEPOSIT, KEEP, give, {**give, "amount": 800}])
    assert got[4:] == [SHORT, {"ok": True, "shares": [800], "left": 0}]

kept.exempt_command("summary", "it does not decide whether an account has enough money")
