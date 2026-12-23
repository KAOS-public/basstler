from kit import standing, statement

OPEN = {"do": "open", "account": "ann"}
BOB = {"do": "open", "account": "bob"}
CLOSE = {"do": "close", "account": "ann"}
DEPOSIT = {"do": "deposit", "account": "ann", "amount": 500}
WITHDRAW = {"do": "withdraw", "account": "ann", "amount": 500}
LIMIT = {"do": "set_limit", "account": "ann", "limit": 300}
BALANCE = {"do": "balance", "account": "ann"}
HISTORY = {"do": "history", "account": "ann"}
CLOSED = {"ok": False, "error": "closed"}
NOT_EMPTY = {"ok": False, "error": "not_empty"}

closing = statement(
    "closing",
    "`close` closes the account `account` for good (only `undo` takes that back) and answers no field of its own. An account that does not exist is "
    "`unknown_account`. `bank` cannot be closed: `reserved`, whatever its balance. The balance must be exactly zero, "
    "above or below it is refused with `not_empty`, and so is an account with a hold that has not ended (see `hold`); the limit of the account does not matter. An account with a minimum above 0 (see `set_minimum`) is refused with `not_empty` too. A frozen account with "
    "balance zero can be closed, as closing changes no balance. An account that is closed already is refused with "
    "`closed` (see `closed_accounts`).",
)


@closing.case()
def only_a_balance_of_zero_can_be_closed(run):
    got = run([OPEN, DEPOSIT, CLOSE, WITHDRAW, LIMIT, {**WITHDRAW, "amount": 1}, CLOSE,
               {**DEPOSIT, "amount": 1}, CLOSE])
    assert [got[2], got[6], got[8]] == [NOT_EMPTY, NOT_EMPTY, {"ok": True}]


@closing.case()
def bank_cannot_be_closed(run):
    bank = {**CLOSE, "account": "bank"}
    got = run([bank, {**WITHDRAW, "account": "bank"}, bank])
    assert [got[0], got[2]] == [{"ok": False, "error": "reserved"}] * 2


closed = standing(
    "closed_accounts",
    "A closed account still answers `balance` and `history`, as before. Every other command that names it, on any "
    "side, is refused with `closed` (see `error_order`), and so changes nothing. Its name stays taken: `open` with it "
    "is refused with `exists`. Closing concerns only that account. Design: every command but `balance` and `history` "
    "asks `Bank._usable_balance` (or `Bank._require_may_pay`, which does so) for every account it names.",
)


def is_refused(run, command):
    got = run([OPEN, CLOSE, command, BALANCE, HISTORY])
    assert got[2:] == [CLOSED, {"ok": True, "balance": 0}, {"ok": True, "entries": []}]


@closed.case("deposit")
def nothing_can_be_put_in(run):
    is_refused(run, DEPOSIT)


@closed.case("withdraw")
def nothing_can_be_taken_out(run):
    is_refused(run, WITHDRAW)


@closed.case("transfer")
def nothing_moves_from_or_to_it(run):
    move = {"do": "transfer", "from": "ann", "to": "bob", "amount": 5}
    got = run([OPEN, BOB, {**DEPOSIT, "account": "bob"}, CLOSE, move, {**move, "from": "bob", "to": "ann"},
               {**move, "from": "bank", "to": "ann"}, {**BALANCE, "account": "bob"}])
    assert got[4:] == [CLOSED, CLOSED, CLOSED, {"ok": True, "balance": 500}]


@closed.case("freeze")
def it_cannot_be_frozen(run):
    is_refused(run, {"do": "freeze", "account": "ann"})


@closed.case("unfreeze")
def it_cannot_be_unfrozen(run):
    is_refused(run, {"do": "unfreeze", "account": "ann"})


@closed.case("set_limit")
def it_gets_no_limit(run):
    is_refused(run, LIMIT)


@closed.case("close")
def it_cannot_be_closed_again(run):
    is_refused(run, CLOSE)


@closed.case("open")
def its_name_stays_taken(run):
    got = run([OPEN, CLOSE, OPEN, {"do": "open", "account": " ann "}])
    assert got[2:] == [{"ok": False, "error": "exists"}] * 2


@closed.case("balance", "history")
def it_can_still_be_read(run):
    got = run([OPEN, DEPOSIT, WITHDRAW, CLOSE, BALANCE, HISTORY])
    assert got[4] == {"ok": True, "balance": 0}
    assert [e["amount"] for e in got[5]["entries"]] == [500, -500]


for do in ["set_fee", "audit", "accounts", "total"]:
    closed.exempt_command(do, "it names no account")


unlisted = standing(
    "closed_not_listed",
    "A closed account appears in no list of accounts in any answer. Design: such lists are made from `Bank.names`, "
    "which leaves closed accounts out.",
)


@unlisted.case("accounts", "close")
def accounts_leaves_closed_ones_out(run):
    got = run([OPEN, BOB, CLOSE, {"do": "accounts"}, {"do": "accounts", "first": 1}])
    bank = {"account": "bank", "balance": 0}
    assert got[3:] == [{"ok": True, "accounts": [bank, {"account": "bob", "balance": 0}]},
                       {"ok": True, "accounts": [bank]}]


unlisted.exempt_command("audit", "its list holds names of commands, not accounts")
unlisted.exempt_command("history", "its list holds the entries of one account, not accounts")
for do in ["open", "deposit", "withdraw", "balance", "transfer", "freeze", "unfreeze", "set_limit", "set_fee", "total"]:
    unlisted.exempt_command(do, "it answers no list")


plans = standing(
    "closing_ends_plans",
    "When an account is closed, everything still planned for a later time that has this account on either side (as "
    "payer or as receiver) ends at once without having happened: it changes no balance, writes no entry and is never "
    "carried out later. Design: `Bank.close` is the place that ends it.",
)
for do in ["open", "deposit", "withdraw", "balance", "transfer", "history", "freeze", "unfreeze", "set_limit",
           "set_fee", "audit", "accounts", "total"]:
    plans.exempt_command(do, "it plans nothing for a later time")
def plan(day=2, source="ann", target="bob", amount=100):
    return {"do": "schedule", "from": source, "to": target, "amount": amount, "day": day}


@plans.case("close", "schedule", "next_day")
def payments_from_and_to_it_end(run):
    got = run([OPEN, BOB, {"do": "open", "account": "cy"}, plan(), plan(source="bob", target="ann"),
               plan(source="bob", target="cy"), CLOSE, {"do": "payments"}, {"do": "cancel_payment", "payment": 1},
               {"do": "next_day"}, HISTORY])
    assert [p["payment"] for p in got[7]["payments"]] == [3]
    assert got[8] == {"ok": False, "error": "unknown_payment"}
    assert got[9]["failed"] == [{"payment": 3, "error": "insufficient"}]
    assert got[10]["entries"] == []


@closed.case("hold", "holds", "available")
def it_has_nothing_to_hold(run):
    for command in [{"do": "hold", "amount": 1}, {"do": "holds"}, {"do": "available"}]:
        is_refused(run, {**command, "account": "ann"})
for do in ["release", "capture"]:
    closed.exempt_command(do, "it names no account, and a closed account has no holds (see `closing`)")
for do in ["hold", "release", "capture", "available"]:
    unlisted.exempt_command(do, "it answers no list")
for do in ["holds"]:
    unlisted.exempt_command(do, "its list holds the holds of one account, not accounts")
for do in ["hold", "release", "capture", "holds", "available"]:
    plans.exempt_command(do, "it plans nothing for a later time: an account with a hold cannot be closed")
closed.exempt_command("undo", "it names no account")
unlisted.exempt_command("undo", "it answers no list")
plans.exempt_command("undo", "it plans nothing for a later time")


@closed.case("batch", "close")
def a_batch_naming_a_closed_account_is_refused(run):
    got = run([OPEN, BOB, CLOSE, {"do": "batch", "commands": [{**DEPOSIT, "account": "bob"}, DEPOSIT]},
               {**BALANCE, "account": "bob"}])
    assert got[3:] == [{**CLOSED, "at": 1}, {"ok": True, "balance": 0}]


@unlisted.case("batch", "close", "accounts")
def lists_in_a_batch_leave_closed_ones_out(run):
    got = run([OPEN, {"do": "batch", "commands": [CLOSE, {"do": "accounts"}]}])
    assert got[-1]["results"][-1] == {"ok": True, "accounts": [{"account": "bank", "balance": 0}]}


plans.exempt_command("batch", "it plans nothing for a later time of its own")


for do in ["interest"]:
    closed.exempt_command(do, "it names no account, and a closed account has balance 0, so it earns nothing")
    unlisted.exempt_command(do, "it answers no list")
    plans.exempt_command(do, "it pays at once and plans nothing for a later time")


closed.exempt_command("next_day", "it names no account")
unlisted.exempt_command("next_day", "its list holds refused payments, not accounts; those of closed ones have ended")
unlisted.exempt_command("set_daily_limit", "it answers no list")
plans.exempt_command("next_day", "it plans nothing for a later time")
plans.exempt_command("set_daily_limit", "it plans nothing for a later time")


@closed.case("set_daily_limit")
def it_gets_no_daily_limit(run):
    is_refused(run, {"do": "set_daily_limit", "account": "ann", "amount": 5})


@closed.case("schedule")
def nothing_can_be_planned_from_or_to_it(run):
    is_refused(run, plan(target="bank"))
    is_refused(run, plan(source="bank", target="ann"))


@unlisted.case("payments", "close")
def its_payments_are_not_listed(run):
    got = run([OPEN, BOB, plan(), CLOSE, {"do": "payments"}])
    assert got[-1] == {"ok": True, "payments": []}


for do in ["cancel_payment", "payments"]:
    closed.exempt_command(do, "it names no account, and the payments of a closed account have ended")
    plans.exempt_command(do, "it plans nothing for a later time")
for do in ["schedule", "cancel_payment"]:
    unlisted.exempt_command(do, "it answers no list")


@closed.case("rename")
def it_cannot_be_renamed(run):
    is_refused(run, {"do": "rename", "account": "ann", "name": "anna"})


unlisted.exempt_command("rename", "it answers no list")
plans.exempt_command("rename", "it plans nothing for a later time")


@closed.case("set_owner")
def it_gets_no_owner(run):
    is_refused(run, {"do": "set_owner", "account": "ann", "owner": "Ann Lee"})


unlisted.exempt_command("set_owner", "it answers no list")
plans.exempt_command("set_owner", "it plans nothing for a later time")


@closed.case("set_minimum")
def it_gets_no_minimum(run):
    is_refused(run, {"do": "set_minimum", "account": "ann", "amount": 0})


unlisted.exempt_command("set_minimum", "it answers no list")
plans.exempt_command("set_minimum", "it plans nothing for a later time")


SPLIT = {"do": "split", "from": "ann", "to": [{"account": "bob", "weight": 1}], "amount": 100}


@closed.case("split")
def nothing_is_split_from_or_to_it(run):
    is_refused(run, {**SPLIT, "to": [{"account": "bank", "weight": 1}]})
    is_refused(run, {**SPLIT, "from": "bank", "to": [{"account": "ann", "weight": 1}]})


unlisted.exempt_command("split", "its list holds shares, not accounts")
plans.exempt_command("split", "it plans nothing for a later time")

closed.exempt_command("summary", "it names no account; that closed ones are left out is stated in `closed_not_listed`")
plans.exempt_command("summary", "it only reads and plans nothing")


@unlisted.case("summary", "close")
def summary_leaves_closed_ones_out_also_for_earlier_days(run):
    got = run([OPEN, {"do": "next_day"}, CLOSE, {"do": "summary", "day": 1}])
    assert [a["account"] for a in got[-1]["accounts"]] == ["bank"]
