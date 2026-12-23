from kit import standing, statement

OPEN = {"do": "open", "account": "ann"}
BOB = {"do": "open", "account": "bob"}
DEPOSIT = {"do": "deposit", "account": "ann", "amount": 500}
WITHDRAW = {"do": "withdraw", "account": "ann", "amount": 200}
MOVE = {"do": "transfer", "from": "ann", "to": "bob", "amount": 100}
FREEZE = {"do": "freeze", "account": "ann"}
UNFREEZE = {"do": "unfreeze", "account": "ann"}
BALANCE = {"do": "balance", "account": "ann"}
HISTORY = {"do": "history", "account": "ann"}
REFUSED = {"ok": False, "error": "frozen"}

freezing = statement(
    "freezing",
    "`freeze` makes the account `account` frozen and `unfreeze` ends that; both answer no field of their own, also "
    "when the account already is in that state. A new account is not frozen. Freezing does not count how often: one "
    "`unfreeze` ends it however many `freeze` came before. It concerns only that account.",
)


@freezing.case()
def one_unfreeze_ends_any_number_of_freezes(run):
    got = run([OPEN, BOB, DEPOSIT, FREEZE, FREEZE, {**DEPOSIT, "account": "bob"}, UNFREEZE, DEPOSIT])
    assert got[3:] == [{"ok": True}, {"ok": True}, {"ok": True, "balance": 500}, {"ok": True},
                       {"ok": True, "balance": 1000}]


frozen = standing(
    "frozen_accounts",
    "While an account is frozen, no command may take money out of it: a command that would lower its balance is "
    "refused with `frozen` (see `error_order`), and the whole command is refused, so no other account changes either. "
    "Money can reach a frozen account, by every command, also one added later: deposits, transfers, planned payments, "
    "fees (when `bank` is frozen) and interest all arrive as at any other account. `next_day` is not refused: a planned "
    "payment that would take money out of a frozen account is refused and dropped (see `planned_payments_run`). "
    "Everything that takes no money out stays possible. Design: before changing any balance, a command that takes money "
    "out asks `Bank._require_may_pay` for the account it takes it from.",
)


@frozen.case("deposit", "freeze")
def money_can_be_put_in(run):
    got = run([OPEN, FREEZE, DEPOSIT, BALANCE])
    assert got[2:] == [{"ok": True, "balance": 500}] * 2


@frozen.case("withdraw")
def nothing_can_be_taken_out(run):
    got = run([OPEN, DEPOSIT, FREEZE, WITHDRAW, BALANCE, UNFREEZE, WITHDRAW])
    assert got[3:] == [REFUSED, {"ok": True, "balance": 500}, {"ok": True},
                       {"ok": True, "balance": 300, "left": 300}]


@frozen.case("transfer", "freeze")
def money_moves_to_but_not_from_a_frozen_account(run):
    back = {**MOVE, "from": "bob", "to": "ann"}
    got = run([OPEN, BOB, DEPOSIT, {**DEPOSIT, "account": "bob"}, FREEZE, MOVE, back, BALANCE,
               {**BALANCE, "account": "bob"}])
    assert got[5:7] == [REFUSED, {"ok": True, "left": 400}]
    assert [a["balance"] for a in got[7:]] == [600, 400]


frozen.exempt_command("open", "it changes no balance: a new account starts at 0 and is not frozen")
for do in ["balance", "history", "freeze", "unfreeze", "set_limit", "set_fee", "audit", "accounts", "total"]:
    frozen.exempt_command(do, "it changes no balance")


@frozen.case("close")
def an_empty_frozen_account_can_be_closed_as_its_balance_stays(run):
    got = run([OPEN, FREEZE, {"do": "close", "account": "ann"}])
    assert got[-1] == {"ok": True}


@frozen.case("capture", "hold", "release")
def holds_can_be_made_and_released_but_not_captured(run):
    hold = {"do": "hold", "account": "ann", "amount": 100}
    capture = {"do": "capture", "hold": 1}
    got = run([OPEN, DEPOSIT, hold, FREEZE, capture, hold, {"do": "release", "hold": 2}, BALANCE, UNFREEZE, capture])
    assert got[4:8] == [REFUSED, {"ok": True, "hold": 2}, {"ok": True}, {"ok": True, "balance": 500}]
    assert got[-1] == {"ok": True, "left": 400}
for do in ["holds", "available"]:
    frozen.exempt_command(do, "it changes no balance")


@frozen.case("undo", "freeze")
def undo_takes_back_the_freeze_before_what_came_earlier(run):
    undo = {"do": "undo"}
    got = run([OPEN, DEPOSIT, FREEZE, undo, BALANCE, undo, BALANCE])
    assert [got[4], got[6]] == [{"ok": True, "balance": 500}, {"ok": True, "balance": 0}]


@frozen.case("batch", "freeze")
def a_batch_changes_nothing_when_it_takes_from_a_frozen_account(run):
    batch = {"do": "batch", "commands": [BOB, DEPOSIT, FREEZE, MOVE]}
    got = run([OPEN, batch, BALANCE, DEPOSIT])
    assert got[1:] == [{**REFUSED, "at": 3}, {"ok": True, "balance": 0}, {"ok": True, "balance": 500}]


@frozen.case("interest", "freeze")
def frozen_accounts_get_interest_but_a_frozen_bank_cannot_pay_it(run):
    pay = {"do": "interest", "rate": 1000}
    got = run([OPEN, DEPOSIT, FREEZE, pay, BALANCE, {**FREEZE, "account": "bank"}, pay, BALANCE])
    assert got[3:5] == [{"ok": True, "paid": 50, "left": None}, {"ok": True, "balance": 550}]
    assert got[6:] == [REFUSED, {"ok": True, "balance": 550}]


frozen.exempt_command("set_daily_limit", "it changes no balance")


@frozen.case("schedule", "next_day", "freeze")
def a_payment_reaches_but_does_not_leave_a_frozen_account(run):
    plan = {"do": "schedule", "from": "ann", "to": "bob", "amount": 100, "day": 2}
    back = {**plan, "from": "bob", "to": "ann"}
    got = run([OPEN, BOB, DEPOSIT, {**DEPOSIT, "account": "bob"}, FREEZE, plan, back, {"do": "next_day"}, BALANCE])
    assert [a["ok"] for a in got[5:7]] == [True, True]
    assert got[7]["failed"] == [{"payment": 1, "error": "frozen"}]
    assert got[8]["balance"] == 600


for do in ["cancel_payment", "payments"]:
    frozen.exempt_command(do, "it changes no balance")


@frozen.case("rename", "freeze")
def a_frozen_account_can_be_renamed_and_stays_frozen(run):
    rename = {"do": "rename", "account": "ann", "name": "anna"}
    got = run([OPEN, DEPOSIT, FREEZE, rename, {**WITHDRAW, "account": "anna"}])
    assert got[3:] == [{"ok": True}, REFUSED]


frozen.exempt_command("set_owner", "it changes no balance")
frozen.exempt_command("set_minimum", "it changes no balance")


SPLIT = {"do": "split", "from": "ann", "to": [{"account": "bob", "weight": 1}], "amount": 100}


@frozen.case("split", "freeze")
def a_split_reaches_but_does_not_leave_a_frozen_account(run):
    back = {**SPLIT, "from": "bob", "to": [{"account": "ann", "weight": 1}]}
    got = run([OPEN, BOB, DEPOSIT, {**DEPOSIT, "account": "bob"}, FREEZE, SPLIT, back])
    assert got[5] == REFUSED
    assert got[6] == {"ok": True, "shares": [100], "left": 400}

frozen.exempt_command("summary", "it changes no balance")
