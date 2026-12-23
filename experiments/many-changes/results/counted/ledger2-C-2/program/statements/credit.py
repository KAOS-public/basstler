from kit import standing, statement

OPEN = {"do": "open", "account": "ann"}
BOB = {"do": "open", "account": "bob"}
LIMIT = {"do": "set_limit", "account": "ann", "limit": 300}
WITHDRAW = {"do": "withdraw", "account": "ann", "amount": 300}
MOVE = {"do": "transfer", "from": "ann", "to": "bob", "amount": 300}
BALANCE = {"do": "balance", "account": "ann"}
SHORT = {"ok": False, "error": "insufficient"}

credit = statement(
    "credit_limit",
    "Each account has a limit, its credit in whole cents, 0 when it is opened. `set_limit` sets the limit of the account "
    "`account` to `limit`; its only field of its own is `before` (see `set_answers_before`). `limit` must be a JSON "
    "whole number of at least 0, written as an `amount` is (see `amounts`), otherwise it is refused with `bad_amount`; "
    "there is no upper limit. A limit under which the present balance would already be too low (balance below minus "
    "`limit`) is refused with `insufficient`; a balance of exactly minus `limit` is allowed. Money on hold counts as gone here (see `holds_count_as_gone`); for `bank`, whose "
    "balance has no bound (see `bank_account`), every limit is accepted and bounds nothing. It concerns only that "
    "account, changes no balance and is therefore also possible while the account is frozen. While the minimum of the "
    "account is above 0 the limit does not count (see `minimum_is_kept`): it can then be set to any value and is kept "
    "for when the minimum is 0 again.",
)


@credit.case()
def limit_must_be_a_whole_number_of_at_least_zero(run):
    bad = [-1, 1.5, 0.0, 1e2, False, True, "5", None, [5]]
    got = run([OPEN, *({**LIMIT, "limit": value} for value in bad)])
    assert got[1:] == [{"ok": False, "error": "bad_amount"}] * len(bad)
    got = run([OPEN, {**LIMIT, "limit": 0}, {**LIMIT, "limit": 10**20}, {**LIMIT, "limit": 0}])
    assert got[1:] == [{"ok": True, "before": 0}, {"ok": True, "before": 0}, {"ok": True, "before": 10**20}]


@credit.case()
def limit_may_not_be_lowered_under_the_debt(run):
    got = run([OPEN, LIMIT, {**WITHDRAW, "amount": 200}, {**LIMIT, "limit": 199}, {**LIMIT, "limit": 0},
               {**LIMIT, "limit": 200}, BALANCE])
    assert got[3:] == [SHORT, SHORT, {"ok": True, "before": 300}, {"ok": True, "balance": -200}]


@credit.case()
def limit_concerns_one_account_and_can_be_set_while_frozen(run):
    got = run([OPEN, BOB, {"do": "freeze", "account": "ann"}, LIMIT, {**WITHDRAW, "account": "bob"}])
    assert got[3:] == [{"ok": True, "before": 0}, SHORT]


lowest = standing(
    "lowest_balance",
    "No command takes the balance of an account below minus its limit (see `credit_limit`), so below 0 while the limit "
    "is 0: a command that would do so, counting its fee (see `fees`), is refused with `insufficient`. While the minimum of an account is above 0, its bound is that minimum instead (see `minimum_is_kept`). Down to exactly "
    "the bound is allowed, or that much plus the holds of the account where these remain (see `holds_count_as_gone`). The only exception is `bank`, whose balance may go below zero without any bound. "
    "Design: how much can still be taken out is asked of `Bank.left`.",
)


@lowest.case("withdraw", "set_limit")
def withdrawal_goes_down_to_minus_the_limit(run):
    got = run([OPEN, LIMIT, {**WITHDRAW, "amount": 301}, WITHDRAW, {**WITHDRAW, "amount": 1}, BALANCE])
    assert got[2:] == [SHORT, {"ok": True, "balance": -300, "left": 0}, SHORT, {"ok": True, "balance": -300}]


@lowest.case("transfer", "set_limit")
def transfer_goes_down_to_minus_the_limit(run):
    got = run([OPEN, BOB, LIMIT, {**MOVE, "amount": 301}, {**MOVE, "amount": 100}, {**MOVE, "amount": 200}, BALANCE])
    assert got[3:] == [SHORT, {"ok": True, "left": 200}, {"ok": True, "left": 0}, {"ok": True, "balance": -300}]


@lowest.case("deposit", "set_limit")
def deposit_pays_back_a_debt_in_part(run):
    got = run([OPEN, LIMIT, WITHDRAW, {"do": "deposit", "account": "ann", "amount": 100}])
    assert got[-1] == {"ok": True, "balance": -200}


for do in ["open", "balance", "history", "freeze", "unfreeze", "set_fee", "audit", "accounts", "total"]:
    lowest.exempt_command(do, "it changes no balance")


before = standing(
    "set_answers_before",
    "Every command whose name begins with `set_` answers, in addition to its other fields, `before`: the value of what "
    "it sets that was valid until this command, also when the new value is the same. If it was never set, that is the "
    "value it had from the start. A refused command leaves the value as it was.",
)


@before.case("set_limit")
def set_limit_tells_the_limit_before(run):
    got = run([OPEN, LIMIT, LIMIT, {**LIMIT, "limit": -1}, {**LIMIT, "limit": 50}, LIMIT])
    assert [a.get("before") for a in got[1:]] == [0, 300, None, 300, 50]


@before.case("set_fee")
def set_fee_tells_the_rate_before(run):
    fee = {"do": "set_fee", "kind": "withdraw", "rate": 50}
    got = run([fee, fee, {**fee, "rate": -1}, {**fee, "kind": "transfer", "rate": 7}, {**fee, "rate": 0}, fee])
    assert [a.get("before") for a in got] == [0, 50, None, 0, 50, 0]


for do in ["open", "deposit", "withdraw", "balance", "transfer", "history", "freeze", "unfreeze", "audit", "accounts", "total"]:
    before.exempt_command(do, "its name does not begin with `set_`")
lowest.exempt_command("close", "it changes no balance")
before.exempt_command("close", "its name does not begin with `set_`")


@lowest.case("capture", "hold", "set_limit")
def capture_goes_down_to_minus_the_limit(run):
    hold = {"do": "hold", "account": "ann", "amount": 300}
    got = run([OPEN, LIMIT, {**hold, "amount": 301}, hold, {"do": "capture", "hold": 1}, BALANCE])
    assert got[2] == SHORT
    assert got[4:] == [{"ok": True, "left": 0}, {"ok": True, "balance": -300}]
for do in ["release", "holds", "available"]:
    lowest.exempt_command(do, "it changes no balance")
for do in ["hold", "release", "capture", "holds", "available"]:
    before.exempt_command(do, "its name does not begin with `set_`")
lowest.exempt_command("undo", "it only restores an earlier state, in which this held")
before.exempt_command("undo", "its name does not begin with `set_`")


@lowest.case("batch", "set_limit")
def a_batch_cannot_go_below_minus_the_limit(run):
    batch = {"do": "batch", "commands": [WITHDRAW, {**WITHDRAW, "amount": 1}]}
    got = run([OPEN, LIMIT, batch, BALANCE])
    assert got[2:] == [{**SHORT, "at": 1}, {"ok": True, "balance": 0}]


before.exempt_command("batch", "its name does not begin with `set_`")
lowest.exempt_command("interest", "only `bank`, which has no bound, gives money; all others only get some")
before.exempt_command("interest", "its name does not begin with `set_`")


lowest.exempt_command("set_daily_limit", "it changes no balance")
before.exempt_command("next_day", "its name does not begin with `set_`")


@before.case("set_daily_limit")
def set_daily_limit_tells_the_limit_before(run):
    limit = {"do": "set_daily_limit", "account": "ann", "amount": 300}
    got = run([OPEN, limit, limit, {**limit, "amount": -1}, {**limit, "amount": None}, limit])
    assert [a.get("before") for a in got[1:]] == [None, 300, None, 300, None]


@lowest.case("next_day", "schedule", "set_limit")
def a_planned_payment_goes_down_to_minus_the_limit(run):
    plan = {"do": "schedule", "from": "ann", "to": "bob", "amount": 300, "day": 2}
    got = run([OPEN, BOB, LIMIT, plan, {**plan, "amount": 1}, {"do": "next_day"}, BALANCE])
    assert got[5]["failed"] == [{"payment": 2, "error": "insufficient"}]
    assert got[6]["balance"] == -300


for do in ["schedule", "cancel_payment", "payments"]:
    lowest.exempt_command(do, "it changes no balance")
    before.exempt_command(do, "its name does not begin with `set_`")


lowest.exempt_command("rename", "it changes no balance")
before.exempt_command("rename", "its name does not begin with `set_`")


lowest.exempt_command("set_owner", "it changes no balance")


@before.case("set_owner")
def set_owner_tells_the_owner_before(run):
    own = {"do": "set_owner", "account": "ann", "owner": "Cy"}
    got = run([OPEN, own, {**own, "by": "Cy"}, own, {**own, "owner": None, "by": "Cy"}, own])
    assert [a.get("before") for a in got[1:]] == [None, "Cy", None, "Cy", None]


lowest.exempt_command("set_minimum", "it changes no balance")


@before.case("set_minimum")
def set_minimum_tells_the_minimum_before(run):
    keep = {"do": "set_minimum", "account": "ann", "amount": 50}
    got = run([OPEN, {"do": "deposit", "account": "ann", "amount": 100}, keep, keep, {**keep, "amount": 101},
               {**keep, "amount": 0}, keep])
    assert [a.get("before") for a in got[2:]] == [0, 50, None, 50, 0]


SPLIT = {"do": "split", "from": "ann", "to": [{"account": "bob", "weight": 1}], "amount": 100}


@lowest.case("split", "set_limit")
def a_split_goes_down_to_minus_the_limit(run):
    got = run([OPEN, BOB, LIMIT, {**SPLIT, "amount": 301}, {**SPLIT, "amount": 300}, BALANCE])
    assert got[3] == SHORT
    assert got[5] == {"ok": True, "balance": -300}


before.exempt_command("split", "its name does not begin with `set_`")

lowest.exempt_command("summary", "it changes no balance")
before.exempt_command("summary", "it sets nothing")
