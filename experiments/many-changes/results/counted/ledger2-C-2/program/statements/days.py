from kit import standing, statement

OPEN = {"do": "open", "account": "ann"}
BOB = {"do": "open", "account": "bob"}
DEPOSIT = {"do": "deposit", "account": "ann", "amount": 5000}
NEXT_DAY = {"do": "next_day"}
LIMIT = {"do": "set_daily_limit", "account": "ann", "amount": 1000}
WITHDRAW = {"do": "withdraw", "account": "ann", "amount": 600}
MOVE = {"do": "transfer", "from": "ann", "to": "bob", "amount": 600}
HOLD = {"do": "hold", "account": "ann", "amount": 600}
CAPTURE = {"do": "capture", "hold": 1}
UNDO = {"do": "undo"}
BALANCE = {"do": "balance", "account": "ann"}
DONE = {"ok": True}
OVER = {"ok": False, "error": "over_daily_limit"}


def errors(answers):
    return [answer.get("error") for answer in answers]


days = statement(
    "days",
    "The program knows days, numbered 1, 2, 3, ...; it starts on day 1. Only `next_day` changes the day (and `undo` "
    "taking it back): it goes to the next day, carries out its planned payments (see `planned_payments_run`) and answers `day`, the number of that day, and `failed`. It needs no other field, can "
    "always be given and there is no last day. Each history entry has the day on which it was written (see `history`).",
)


@days.case()
def next_day_counts_up_from_one(run):
    got = run([NEXT_DAY, NEXT_DAY, UNDO, NEXT_DAY, {"do": "batch", "commands": [NEXT_DAY, OPEN, OPEN]}, NEXT_DAY])
    assert [got[0], got[1], got[3], got[5]] == [{"ok": True, "day": day, "failed": []} for day in (2, 3, 3, 4)]


setting = statement(
    "set_daily_limit",
    "`set_daily_limit` sets the daily limit of the account `account`, how much money may leave it in one day (see "
    "`daily_limit`), to `amount`; its only field of its own is `before` (see `set_answers_before`). `amount` is a JSON "
    "whole number of at least 0, written as in `amounts`, or `null` for no limit; anything else is refused with "
    "`bad_amount`. At the start no account has a limit, so `before` is then `null`. For `bank` it is refused with "
    "`reserved`. A closed account is refused with `closed`; a frozen one can get a limit. A limit may be set below "
    "what has already left the account today. The limit stays on later days until it is set anew.",
)


@setting.case()
def a_limit_is_a_whole_number_or_null(run):
    bad = [-1, 1.5, 0.0, 1e2, False, True, "5", [5]]
    got = run([OPEN, *({**LIMIT, "amount": value} for value in bad)])
    assert got[1:] == [{"ok": False, "error": "bad_amount"}] * len(bad)
    got = run([OPEN, {**LIMIT, "amount": 0}, {**LIMIT, "amount": 10**20}, {**LIMIT, "amount": None}, LIMIT])
    assert [a["before"] for a in got[1:]] == [None, 0, 10**20, None]


@setting.case()
def bank_has_no_daily_limit(run):
    got = run([{**LIMIT, "account": "bank"}, {**LIMIT, "account": "bank", "amount": None}])
    assert got == [{"ok": False, "error": "reserved"}] * 2


@setting.case()
def it_can_be_set_while_frozen_and_below_what_has_left(run):
    got = run([OPEN, DEPOSIT, WITHDRAW, {"do": "freeze", "account": "ann"}, {**LIMIT, "amount": 100}])
    assert got[-1] == {"ok": True, "before": None}


limited = standing(
    "daily_limit",
    "The money that leaves an account on one day must not exceed its daily limit (see `set_daily_limit`): a command "
    "that would take the sum above it is refused as a whole with `over_daily_limit` (see `error_order`); exactly the "
    "limit is allowed. All money that leaves the account counts, whatever command takes it, also commands added later, "
    "and also what left before the limit was set that day. Fees do not count. Money that comes in does not make up for "
    "money that left. A `hold` takes no money out, so it neither counts nor is limited; its `capture` counts on the day "
    "of the capture, and a refused one leaves the hold. Each day starts again at zero, and each account counts on its "
    "own. `bank` has no limit. `left` and `available` do not consider the limit. A planned payment counts on the day on which it is carried out, and one that would go above the limit is dropped (see `planned_payments_run`). Design: `Bank._change` counts every "
    "amount that leaves unless its kind is `fee`; a command that takes money out asks `Days.require_within_limit` "
    "before it changes anything.",
)


@limited.case("withdraw", "set_daily_limit", "next_day")
def withdrawals_add_up_until_the_next_day(run):
    got = run([OPEN, DEPOSIT, LIMIT, WITHDRAW, {**WITHDRAW, "amount": 401}, {**WITHDRAW, "amount": 400},
               {**WITHDRAW, "amount": 1}, BALANCE, NEXT_DAY, {**WITHDRAW, "amount": 1000}])
    assert got[4] == OVER
    assert got[5] == {"ok": True, "balance": 4000, "left": 4000}
    assert got[6:8] == [OVER, {"ok": True, "balance": 4000}]
    assert got[9]["balance"] == 3000


@limited.case("transfer", "withdraw")
def transfers_count_for_the_payer_together_with_withdrawals(run):
    back = {**MOVE, "from": "bob", "to": "ann"}
    got = run([OPEN, BOB, DEPOSIT, LIMIT, MOVE, back, {**WITHDRAW, "amount": 401}, {**MOVE, "amount": 401},
               {**MOVE, "amount": 400}])
    assert errors(got[5:]) == [None, "over_daily_limit", "over_daily_limit", None]


@limited.case("capture", "hold", "release")
def a_capture_counts_and_a_hold_does_not(run):
    got = run([OPEN, DEPOSIT, LIMIT, HOLD, HOLD, CAPTURE, {**CAPTURE, "hold": 2}, {"do": "holds", "account": "ann"},
               {"do": "release", "hold": 2}, {**WITHDRAW, "amount": 401}])
    assert errors(got[3:7]) == [None, None, None, "over_daily_limit"]
    assert got[7]["holds"] == [{"hold": 2, "amount": 600}]
    assert got[9] == OVER


@limited.case("set_daily_limit", "withdraw", "transfer", "capture")
def what_left_before_the_limit_was_set_counts(run):
    got = run([OPEN, BOB, DEPOSIT, WITHDRAW, MOVE, HOLD, CAPTURE, {**LIMIT, "amount": 1800},
               {**WITHDRAW, "amount": 1}, {**LIMIT, "amount": None}, WITHDRAW])
    assert got[8] == OVER
    assert got[10]["ok"]


@limited.case("withdraw", "transfer")
def fees_do_not_count(run):
    fees = [{"do": "set_fee", "kind": kind, "rate": 1000} for kind in ["withdraw", "transfer"]]
    got = run([OPEN, BOB, DEPOSIT, *fees, LIMIT, WITHDRAW, {**MOVE, "amount": 400}])
    assert errors(got[6:]) == [None, None]


@limited.case("available")
def what_is_available_does_not_consider_the_limit(run):
    got = run([OPEN, DEPOSIT, LIMIT, {"do": "available", "account": "ann"}])
    assert got[-1] == {"ok": True, "available": 5000}


@limited.case("batch")
def a_batch_counts_and_a_refused_one_does_not(run):
    batch = {"do": "batch", "commands": [WITHDRAW, WITHDRAW]}
    got = run([OPEN, DEPOSIT, LIMIT, batch, {**batch, "commands": [WITHDRAW]}, {**WITHDRAW, "amount": 401}])
    assert got[3] == {**OVER, "at": 1}
    assert errors(got[4:]) == [None, "over_daily_limit"]


@limited.case("undo")
def undo_takes_back_what_was_counted_and_the_new_day(run):
    got = run([OPEN, DEPOSIT, LIMIT, WITHDRAW, UNDO, WITHDRAW, NEXT_DAY, UNDO, WITHDRAW])
    assert errors(got[5:]) == [None, None, None, "over_daily_limit"]


@limited.case("interest")
def interest_leaves_the_bank_which_has_no_limit(run):
    got = run([OPEN, DEPOSIT, {**LIMIT, "amount": 0}, {"do": "interest", "rate": 1000}])
    assert got[-1]["paid"] == 500


for do in ["open", "deposit", "balance", "history", "freeze", "unfreeze", "set_limit", "set_fee", "audit", "accounts",
           "total", "close", "holds"]:
    limited.exempt_command(do, "it takes no money out")


@limited.case("schedule", "next_day", "set_daily_limit")
def a_planned_payment_is_limited_only_when_it_runs(run):
    plan = {"do": "schedule", "from": "ann", "to": "bob", "amount": 600, "day": 2}
    got = run([OPEN, BOB, DEPOSIT, LIMIT, WITHDRAW, plan, plan, NEXT_DAY, {**WITHDRAW, "amount": 401}])
    assert errors(got[5:7]) == [None, None]
    assert got[7]["failed"] == [{"payment": 2, "error": "over_daily_limit"}]
    assert got[8] == OVER


for do in ["cancel_payment", "payments"]:
    limited.exempt_command(do, "it takes no money out")


@limited.case("rename")
def what_left_today_and_the_limit_move_with_the_account(run):
    rename = {"do": "rename", "account": "ann", "name": "anna"}
    take = {**WITHDRAW, "account": "anna"}
    got = run([OPEN, DEPOSIT, LIMIT, WITHDRAW, rename, {**take, "amount": 401}, {**take, "amount": 400}])
    assert errors(got[5:]) == ["over_daily_limit", None]


limited.exempt_command("set_owner", "it takes no money out")
limited.exempt_command("set_minimum", "it takes no money out")


SPLIT = {"do": "split", "from": "ann", "to": [{"account": "bob", "weight": 1}], "amount": 100}


@limited.case("split", "set_daily_limit")
def the_whole_amount_of_a_split_counts(run):
    got = run([OPEN, BOB, DEPOSIT, LIMIT, {**SPLIT, "amount": 1001}, {**SPLIT, "amount": 1000},
               {**SPLIT, "amount": 1}])
    assert errors(got[4:]) == ["over_daily_limit", None, "over_daily_limit"]

limited.exempt_command("summary", "no money leaves an account by it")
