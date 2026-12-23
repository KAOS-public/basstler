from kit import standing, statement

DONE = {"ok": True}
FROZEN = {"ok": False, "error": "frozen"}


def on(do, account="ann", **more):
    return {"do": do, "account": account, **more}


def move(source, target, amount=1):
    return {"do": "transfer", "from": source, "to": target, "amount": amount}


def ann_and_bob_with_ten_each():
    return [on("open"), on("open", "bob"), on("deposit", amount=10), on("deposit", "bob", amount=10)]


def fee(kind, rate):
    return {"do": "set_fee", "kind": kind, "rate": rate}


freezing = statement(
    "freeze",
    '`{"do": "freeze", "account": name}` freezes the account and `{"do": "unfreeze", "account": name}` ends that. Both '
    'answer `{"ok": true}` with no further fields, also when the account already is in that state. A new account is '
    "not frozen. Freezing is a state, not a count: one `unfreeze` ends it however often the account was frozen. It "
    "concerns only that account. Names are looked up as in `lookups`. What being frozen forbids is in `frozen-balance`.",
)


@freezing.case()
def freezing_is_a_state_of_one_account(run):
    commands = ann_and_bob_with_ten_each() + [on("unfreeze"), on("freeze"), on("freeze")]
    commands += [on("withdraw", "bob", amount=1), on("unfreeze"), on("withdraw", amount=1), on("unfreeze")]
    taken = {"ok": True, "balance": 9, "left": 9}
    assert run(commands)[4:] == [DONE, DONE, DONE, taken, DONE, taken, DONE]


frozen = standing(
    "frozen-balance",
    "While an account is frozen, no command, also none added later, may take money out of it: a command that would "
    "is refused with `frozen` (its place is in `error-order`), and so changes nothing at all, also not the balances of "
    "other accounts. Money can reach a frozen account, by every command (deposits, transfers, planned payments, fees "
    "for a frozen `bank`, interest). Everything else stays possible with a frozen account too. `undo` is never refused "
    "with `frozen`: it restores the earlier state, also when that lowers the balance of an account that is frozen. "
    "Design: `Bank._change` refuses a negative change of a frozen account.",
)


@frozen.case("deposit", "withdraw")
def money_goes_in_but_not_out(run):
    commands = ann_and_bob_with_ten_each() + [on("freeze"), on("deposit", amount=1), on("withdraw", amount=1)]
    commands += [on("balance"), on("unfreeze"), on("withdraw", amount=1)]
    assert run(commands)[5:] == [
        {"ok": True, "balance": 11}, FROZEN, {"ok": True, "balance": 11}, DONE, {"ok": True, "balance": 10, "left": 10},
    ]


@frozen.case("transfer")
def a_frozen_account_receives_transfers_but_pays_none(run):
    commands = ann_and_bob_with_ten_each() + [on("freeze"), move("ann", "bob"), move("bob", "ann")]
    commands += [on("balance"), on("balance", "bob")]
    assert run(commands)[5:] == [FROZEN, {"ok": True, "left": 9}, {"ok": True, "balance": 11}, {"ok": True, "balance": 9}]


@frozen.case("withdraw", "transfer")
def a_frozen_bank_receives_fees(run):
    commands = ann_and_bob_with_ten_each() + [on("freeze", "bank"), fee("withdraw", 10000), fee("transfer", 10000)]
    commands += [on("withdraw", amount=1), move("bob", "ann"), on("balance", "bank")]
    assert run(commands)[-3:] == [
        {"ok": True, "balance": 8, "left": 8}, {"ok": True, "left": 8}, {"ok": True, "balance": 2},
    ]


@frozen.case("open", "balance", "history", "freeze", "unfreeze")
def everything_else_stays_possible(run):
    commands = [on("open"), on("freeze"), on("open"), on("open", "bob"), on("balance"), on("history"), on("freeze"), on("unfreeze")]
    assert run(commands)[2:] == [
        {"ok": False, "error": "exists"},
        DONE,
        {"ok": True, "balance": 0},
        {"ok": True, "entries": []},
        DONE,
        DONE,
    ]


@frozen.case("set_limit")
def a_limit_can_be_set_while_frozen(run):
    commands = [on("open"), on("freeze"), on("set_limit", limit=5), on("withdraw", amount=1)]
    assert run(commands)[2:] == [{"ok": True, "before": 0}, FROZEN]


frozen.exempt_command("audit", "it concerns no account and only reads")


@frozen.case("set_fee")
def a_fee_can_be_set_while_frozen(run):
    assert run([on("freeze", "bank"), fee("transfer", 5)])[1:] == [{"ok": True, "before": 0}]

for command in ("accounts", "total"):
    frozen.exempt_command(command, "it only reads")


@frozen.case("close")
def a_frozen_empty_account_can_be_closed(run):
    assert run([on("open"), on("freeze"), on("close")])[-1] == {"ok": True}


@frozen.case("capture", "hold", "release", "holds", "available")
def holds_work_while_frozen_but_capture_does_not(run):
    capture = {"do": "capture", "hold": 1}
    commands = [on("open"), on("deposit", amount=5), on("freeze"), on("hold", amount=2), on("hold", amount=1), capture]
    commands += [on("holds"), on("available"), {"do": "release", "hold": 2}, on("unfreeze"), capture]
    assert run(commands)[3:] == [
        {"ok": True, "hold": 1},
        {"ok": True, "hold": 2},
        FROZEN,
        {"ok": True, "holds": [{"hold": 2, "amount": 1}, {"hold": 1, "amount": 2}]},
        {"ok": True, "available": 2},
        DONE,
        DONE,
        {"ok": True, "left": 3},
    ]


@frozen.case("undo")
def undo_never_changes_a_frozen_balance(run):
    commands = [on("open"), on("deposit", amount=5), on("freeze"), on("open", "bob"), {"do": "undo"}, on("balance")]
    commands += [{"do": "undo"}, on("balance"), {"do": "undo"}, on("balance")]
    assert run(commands)[-5:] == [{"ok": True, "balance": 5}, DONE, {"ok": True, "balance": 5}, DONE, {"ok": True, "balance": 0}]


@frozen.case("batch", "deposit", "withdraw")
def a_batch_may_pay_in_but_not_take_out(run):
    pay = on("deposit", amount=1)
    batch = {"do": "batch", "commands": [pay, on("withdraw", amount=1)]}
    commands = ann_and_bob_with_ten_each() + [on("freeze"), batch, on("balance"), {"do": "batch", "commands": [pay]}]
    assert run(commands)[-3:] == [
        {"ok": False, "error": "frozen", "at": 1},
        {"ok": True, "balance": 10},
        {"ok": True, "results": [{"ok": True, "balance": 11}]},
    ]


@frozen.case("undo", "deposit")
def undo_takes_back_money_that_reached_a_frozen_account(run):
    commands = [on("open"), on("freeze"), on("deposit", amount=5), {"do": "undo"}, on("balance")]
    assert run(commands)[-2:] == [DONE, {"ok": True, "balance": 0}]


def interest(rate):
    return {"do": "interest", "rate": rate}


def paid(cents):
    return {"ok": True, "paid": cents, "left": None}


@frozen.case("interest")
def interest_reaches_frozen_accounts_but_a_frozen_bank_cannot_pay(run):
    commands = ann_and_bob_with_ten_each() + [on("freeze"), interest(10000), on("freeze", "bank"), interest(10000)]
    commands += [on("balance"), on("balance", "bob")]
    assert run(commands)[5:] == [paid(20), DONE, FROZEN, {"ok": True, "balance": 20}, {"ok": True, "balance": 20}]


@frozen.case("set_daily_limit", "next_day")
def daily_limits_and_days_work_while_frozen(run):
    commands = [on("open"), on("freeze"), on("set_daily_limit", amount=0), {"do": "next_day"}, on("withdraw", amount=1)]
    assert run(commands)[2:] == [{"ok": True, "before": None}, {"ok": True, "day": 2, "failed": []}, FROZEN]


def plan(amount, source="ann", target="bob", day=2):
    return {"do": "schedule", "from": source, "to": target, "amount": amount, "day": day}


def cancel(number):
    return {"do": "cancel_payment", "payment": number}


@frozen.case("schedule", "cancel_payment", "payments", "next_day")
def a_planned_payment_reaches_a_frozen_account_but_takes_nothing_out(run):
    commands = ann_and_bob_with_ten_each() + [on("freeze"), plan(1), plan(1, "bob", "ann"), plan(1), cancel(3)]
    commands += [{"do": "payments"}, {"do": "next_day"}, on("balance"), on("balance", "bob")]
    answers = run(commands)
    assert [answer["ok"] for answer in answers[4:10]] == [True] * 6
    assert answers[-3:] == [
        {"ok": True, "day": 2, "failed": [{"payment": 1, "error": "frozen"}]},
        {"ok": True, "balance": 11},
        {"ok": True, "balance": 9},
    ]


def rename(name="anna", account="ann"):
    return {"do": "rename", "account": account, "name": name}


@frozen.case("rename", "withdraw")
def a_frozen_account_can_be_renamed_and_stays_frozen(run):
    commands = [on("open"), on("deposit", amount=1), on("freeze"), rename(), on("withdraw", "anna", amount=1)]
    assert run(commands)[3:] == [DONE, FROZEN]


@frozen.case("set_owner")
def a_frozen_account_gets_an_owner(run):
    commands = [on("open"), on("freeze"), on("set_owner", owner="Bo")]
    assert run(commands)[-1] == {"ok": True, "before": None}


def minimum(amount, account="ann", **more):
    return {"do": "set_minimum", "account": account, "amount": amount, **more}


@frozen.case("set_minimum")
def a_minimum_can_be_set_while_frozen(run):
    commands = ann_and_bob_with_ten_each() + [on("freeze"), minimum(10), on("balance")]
    assert run(commands)[-2:] == [{"ok": True, "before": 0}, {"ok": True, "balance": 10}]


def split(amount, *parts, source="ann", **more):
    to = [{"account": name, "weight": weight} for name, weight in parts]
    return {"do": "split", "from": source, "to": to, "amount": amount, **more}


@frozen.case("split")
def a_frozen_account_gets_shares_but_splits_nothing(run):
    commands = ann_and_bob_with_ten_each() + [on("freeze"), split(1, ("bob", 1)), split(2, ("ann", 1), source="bob")]
    commands += [on("balance"), on("balance", "bob")]
    assert run(commands)[5:] == [
        FROZEN, {"ok": True, "shares": [2], "left": 8}, {"ok": True, "balance": 12}, {"ok": True, "balance": 8},
    ]


frozen.exempt_command("summary", "it only reads")
