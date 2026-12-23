from kit import standing, statement

OPEN = {"do": "open", "account": "ann"}
BOB = {"do": "open", "account": "bob"}
DEPOSIT = {"do": "deposit", "account": "ann", "amount": 500}
HOLD = {"do": "hold", "account": "ann", "amount": 100}
RELEASE = {"do": "release", "hold": 1}
CAPTURE = {"do": "capture", "hold": 1}
HOLDS = {"do": "holds", "account": "ann"}
AVAILABLE = {"do": "available", "account": "ann"}
BALANCE = {"do": "balance", "account": "ann"}
SHORT = {"ok": False, "error": "insufficient"}
UNKNOWN = {"ok": False, "error": "unknown_hold"}

holding = statement(
    "hold",
    "`hold` sets `amount` (see `amounts`) of the account `account` aside and answers `hold`, the number of this hold: "
    "1, 2, 3, ... over all accounts together; a refused `hold` uses up no number and the number of an ended hold is "
    "not used again (only a `hold` taken back by `undo` frees its number). It takes no money out: the balance stays and no entry is written. If less than `amount` can still "
    "be taken out (see `available`) it is refused with `insufficient`; exactly that much may be held; on `bank` any "
    "amount. There is no fee. A frozen account can get holds.",
)


@holding.case()
def holds_are_numbered_over_all_accounts(run):
    got = run([OPEN, BOB, DEPOSIT, {**DEPOSIT, "account": "bob"}, HOLD, {**HOLD, "amount": 401},
               {**HOLD, "account": "bob"}, RELEASE, {**HOLD, "amount": 500}, BALANCE])
    assert got[4:7] == [{"ok": True, "hold": 1}, SHORT, {"ok": True, "hold": 2}]
    assert got[8:] == [{"ok": True, "hold": 3}, {"ok": True, "balance": 500}]


ending = statement(
    "ending_holds",
    "`release` ends the hold whose number is `hold`, so its money can be used again; it answers no field of its own, "
    "changes no balance and is possible while the account is frozen. `capture` ends the hold and takes its amount out "
    "of the account, without any fee; besides `left` (see `money_left`) it answers no field. It takes money out, "
    "so it is refused with `frozen` while the account is frozen, and the hold then stays.",
)


@ending.case()
def release_frees_and_capture_takes_without_fee(run):
    fee = {"do": "set_fee", "kind": "withdraw", "rate": 1000}
    got = run([OPEN, DEPOSIT, fee, HOLD, HOLD, RELEASE, AVAILABLE, {**CAPTURE, "hold": 2}, BALANCE, AVAILABLE])
    assert got[5:] == [{"ok": True}, {"ok": True, "available": 400}, {"ok": True, "left": 400},
                       {"ok": True, "balance": 400}, {"ok": True, "available": 400}]


unknown = statement(
    "unknown_hold",
    "`release` and `capture` are refused with `unknown_hold` when `hold` is not the number of a hold that has not "
    "ended: never given, released or captured. Any value that is not a JSON whole number written without fraction or "
    "exponent (`true`, `1.0`, `\"1\"`, `null`, a list) is no number of a hold. See `error_order`.",
)


@unknown.case()
def missing_ended_and_odd_numbers_are_unknown(run):
    bad = [0, 3, -1, True, 1.0, "1", None, [1], {}]
    got = run([OPEN, DEPOSIT, HOLD, HOLD, *({**do, "hold": value} for do in (RELEASE, CAPTURE) for value in bad),
               RELEASE, CAPTURE, {**CAPTURE, "hold": 2}, {**RELEASE, "hold": 2}])
    assert got[4:-4] == [UNKNOWN] * 2 * len(bad)
    assert [a.get("error") for a in got[-4:]] == [None, "unknown_hold", None, "unknown_hold"]


listing = statement(
    "holds",
    "`holds` answers `holds`, the list of the holds of the account `account` that have not ended, each with exactly "
    "the fields `hold`, its number, and `amount`; the highest number first (see `highest_number_first`). It only reads "
    "(for `first` see `first_entries`).",
)


@listing.case()
def only_the_open_holds_of_the_account(run):
    got = run([OPEN, BOB, DEPOSIT, {**DEPOSIT, "account": "bob"}, HOLD, {**HOLD, "account": "bob"},
               {**HOLD, "amount": 7}, {**HOLD, "amount": 8}, {**RELEASE, "hold": 3}, HOLDS])
    assert got[-1] == {"ok": True, "holds": [{"hold": 4, "amount": 8}, {"hold": 1, "amount": 100}]}


free = statement(
    "available",
    "`available` answers `available`, the amount that can still be taken out of the account `account`: the balance "
    "plus the credit limit (while its minimum is above 0: minus that minimum instead, see `minimum_is_kept`) minus all its holds that have not ended, fees not considered; for `bank` it is `null` (see "
    "`bank_left`). It only reads.",
)


@free.case()
def balance_plus_limit_minus_holds(run):
    got = run([OPEN, DEPOSIT, {"do": "set_limit", "account": "ann", "limit": 30}, HOLD, AVAILABLE])
    assert got[-1] == {"ok": True, "available": 430}


gone = standing(
    "holds_count_as_gone",
    "Money on hold cannot be used for anything else: wherever the program decides whether an account has enough money, "
    "also in commands added later, its holds that have not ended count as already gone. An account with a hold cannot "
    "be closed (`not_empty`). Design: ask `Bank.left` or `Bank._require_left`, which subtract the holds.",
)


@gone.case("withdraw", "transfer", "hold")
def held_money_cannot_be_spent(run):
    move = {"do": "transfer", "from": "ann", "to": "bob", "amount": 401}
    take = {"do": "withdraw", "account": "ann", "amount": 401}
    got = run([OPEN, BOB, DEPOSIT, HOLD, take, move, {**HOLD, "amount": 401}, {**take, "amount": 400}])
    assert got[4:] == [SHORT, SHORT, SHORT, {"ok": True, "balance": 100, "left": 0}]


@gone.case("withdraw")
def the_fee_must_be_free_too(run):
    fee = {"do": "set_fee", "kind": "withdraw", "rate": 100}
    got = run([OPEN, DEPOSIT, HOLD, fee, {"do": "withdraw", "account": "ann", "amount": 397}])
    assert got[-1] == SHORT


@gone.case("set_limit")
def a_limit_cannot_be_lowered_under_the_holds(run):
    limit = {"do": "set_limit", "account": "ann", "limit": 100}
    got = run([OPEN, limit, HOLD, {**limit, "limit": 99}, limit])
    assert got[3:] == [SHORT, {"ok": True, "before": 100}]


@gone.case("close", "release")
def an_account_with_a_hold_cannot_be_closed(run):
    limit = {"do": "set_limit", "account": "ann", "limit": 100}
    close = {"do": "close", "account": "ann"}
    got = run([OPEN, limit, HOLD, close, RELEASE, close])
    assert [got[3], got[5]] == [{"ok": False, "error": "not_empty"}, {"ok": True}]


@gone.case("capture", "available")
def capturing_leaves_the_other_holds_covered(run):
    got = run([OPEN, DEPOSIT, HOLD, {**HOLD, "amount": 400}, CAPTURE, AVAILABLE, {**CAPTURE, "hold": 2}])
    assert got[4:] == [{"ok": True, "left": 0}, {"ok": True, "available": 0}, {"ok": True, "left": 0}]


for do in ["open", "deposit", "balance", "history", "freeze", "unfreeze", "set_fee", "audit", "accounts", "total",
           "holds"]:
    gone.exempt_command(do, "it does not decide whether an account has enough money")
gone.exempt_command("undo", "it only restores an earlier state, in which this held")


@gone.case("batch", "hold", "withdraw")
def money_held_in_a_batch_is_gone_for_its_later_commands(run):
    batch = {"do": "batch", "commands": [HOLD, {"do": "withdraw", "account": "ann", "amount": 401}]}
    got = run([OPEN, DEPOSIT, batch, AVAILABLE])
    assert got[2:] == [{**SHORT, "at": 1}, {"ok": True, "available": 500}]
gone.exempt_command("interest", "it takes money only from `bank`, which has no bound; holds do not lower interest")


@gone.case("next_day", "schedule", "hold")
def a_planned_payment_cannot_spend_held_money(run):
    plan = {"do": "schedule", "from": "ann", "to": "bob", "amount": 401, "day": 2}
    got = run([OPEN, BOB, DEPOSIT, HOLD, plan, {"do": "next_day"}, BALANCE])
    assert got[4]["ok"]
    assert got[5]["failed"] == [{"payment": 1, "error": "insufficient"}]
    assert got[6]["balance"] == 500


for do in ["cancel_payment", "payments"]:
    gone.exempt_command(do, "it does not decide whether an account has enough money")
gone.exempt_command("set_daily_limit", "it does not decide whether an account has enough money")


gone.exempt_command("rename", "it does not decide whether an account has enough money")

gone.exempt_command("set_owner", "it does not decide whether an account has enough money")


@gone.case("set_minimum")
def held_money_does_not_count_for_a_minimum(run):
    keep = {"do": "set_minimum", "account": "ann", "amount": 401}
    got = run([OPEN, DEPOSIT, HOLD, keep, {**keep, "amount": 400}])
    assert got[3:] == [SHORT, {"ok": True, "before": 0}]


@gone.case("split", "hold")
def a_split_cannot_spend_held_money(run):
    give = {"do": "split", "from": "ann", "to": [{"account": "bob", "weight": 1}], "amount": 401}
    got = run([OPEN, BOB, DEPOSIT, HOLD, give, {**give, "amount": 400}])
    assert got[4:] == [SHORT, {"ok": True, "shares": [400], "left": 0}]

gone.exempt_command("summary", "it does not decide whether an account has enough money")
