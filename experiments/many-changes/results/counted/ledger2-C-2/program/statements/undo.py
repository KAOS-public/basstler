from kit import standing, statement

OPEN = {"do": "open", "account": "ann"}
BOB = {"do": "open", "account": "bob"}
DEPOSIT = {"do": "deposit", "account": "ann", "amount": 500}
WITHDRAW = {"do": "withdraw", "account": "ann", "amount": 200}
MOVE = {"do": "transfer", "from": "ann", "to": "bob", "amount": 100}
FREEZE = {"do": "freeze", "account": "ann"}
UNFREEZE = {"do": "unfreeze", "account": "ann"}
LIMIT = {"do": "set_limit", "account": "ann", "limit": 300}
FEE = {"do": "set_fee", "kind": "withdraw", "rate": 1000}
CLOSE = {"do": "close", "account": "ann"}
HOLD = {"do": "hold", "account": "ann", "amount": 100}
RELEASE = {"do": "release", "hold": 1}
CAPTURE = {"do": "capture", "hold": 1}
UNDO = {"do": "undo"}
DONE = {"ok": True}
NOTHING = {"ok": False, "error": "nothing_to_undo"}

# Questions whose answers show all that is kept, the numbers given out next by what is done before them.
LOOK = [{"do": "payments"}, {"do": "accounts"}, {"do": "total"}, {"do": "audit"},
        *({"do": do, "account": name} for name in ["ann", "bob", "bank"]
          for do in ["balance", "history", "holds", "available"])]
NEXT = [{"do": "open", "account": "cy"}, {"do": "deposit", "account": "cy", "amount": 1000},
        {"do": "hold", "account": "cy", "amount": 1}, {"do": "withdraw", "account": "cy", "amount": 100},
        {"do": "transfer", "from": "cy", "to": "bank", "amount": 100}, {"do": "history", "account": "cy"},
        {"do": "set_limit", "account": "cy", "limit": 1}, {"do": "set_fee", "kind": "withdraw", "rate": 0},
        {"do": "set_fee", "kind": "transfer", "rate": 0},
        {"do": "schedule", "from": "cy", "to": "bank", "amount": 1, "day": 9}, {"do": "next_day"}]

undoing = statement(
    "undo",
    "`undo` takes back the last accepted command that does not only read and has not been taken back yet, whatever "
    "command it is, also one added later, and also one that changed nothing (such as freezing a frozen account). It "
    "answers no field of its own and needs no other field. Afterwards everything is exactly as if that command had "
    "never been given: balances, entries, holds, planned payments, the day, limits, fee rates, frozen and closed accounts, which accounts exist, "
    "`audit`, all later answers and the numbers given out next (of entries, holds and payments). Repeated, it goes further "
    "back, one command each time, to the very start. Refused and reading commands are passed over. `undo` itself is "
    "never listed by `audit` and cannot be undone (there is no redo). With nothing left to take back it is refused "
    "with `nothing_to_undo` (see `error_order`). Design: `commands.Session` keeps the accepted changing commands and "
    "builds the bank anew from all but the last, so a command must do the same each time it is given to the same bank.",
)


@undoing.case()
def repeated_undo_goes_back_to_the_start(run):
    got = run([OPEN, DEPOSIT, WITHDRAW, UNDO, UNDO, UNDO, UNDO, {"do": "audit"}, {"do": "accounts"}])
    assert got[3:] == [DONE, DONE, DONE, NOTHING, {"ok": True, "commands": []},
                       {"ok": True, "accounts": [{"account": "bank", "balance": 0}]}]


@undoing.case()
def undo_is_not_undone_and_later_commands_are(run):
    balance = {"do": "balance", "account": "ann"}
    got = run([OPEN, DEPOSIT, WITHDRAW, UNDO, DEPOSIT, UNDO, balance, UNDO, balance])
    assert [got[6]["balance"], got[8]["balance"]] == [500, 0]


undoable = standing(
    "undoable",
    "Every accepted command that does not only read can be taken back by `undo` (see `undo`), after which all answers "
    "are those of a run in which it was never given. A command that only reads is passed over by `undo`.",
)


def is_taken_back(run, command, *before):
    without = run([*before, *LOOK, *NEXT, *LOOK])
    got = run([*before, command, UNDO, *LOOK, *NEXT, *LOOK])
    start = len(before)
    assert got[start]["ok"], got[start]
    assert got[start + 1] == DONE
    assert got[:start] + got[start + 2:] == without


@undoable.case("open")
def an_opened_account_is_gone(run):
    is_taken_back(run, BOB, OPEN)


@undoable.case("deposit")
def a_deposit_is_taken_back(run):
    is_taken_back(run, DEPOSIT, OPEN)


@undoable.case("withdraw")
def a_withdrawal_and_its_fee_are_taken_back(run):
    is_taken_back(run, WITHDRAW, OPEN, DEPOSIT, FEE)


@undoable.case("transfer")
def a_transfer_is_taken_back(run):
    is_taken_back(run, MOVE, OPEN, BOB, DEPOSIT)


@undoable.case("freeze")
def a_freeze_is_taken_back(run):
    is_taken_back(run, FREEZE, OPEN, DEPOSIT)
    is_taken_back(run, FREEZE, OPEN, FREEZE)


@undoable.case("unfreeze")
def an_unfreeze_is_taken_back(run):
    is_taken_back(run, UNFREEZE, OPEN, DEPOSIT, FREEZE)


@undoable.case("set_limit")
def a_limit_is_taken_back(run):
    is_taken_back(run, {**LIMIT, "limit": 50}, OPEN, LIMIT)


@undoable.case("set_fee")
def a_fee_rate_is_taken_back(run):
    is_taken_back(run, {**FEE, "rate": 5}, OPEN, DEPOSIT, FEE)


@undoable.case("close")
def a_closed_account_is_open_again(run):
    is_taken_back(run, CLOSE, OPEN)


@undoable.case("hold")
def a_hold_and_its_number_are_taken_back(run):
    is_taken_back(run, HOLD, OPEN, DEPOSIT)


@undoable.case("release")
def a_released_hold_is_back(run):
    is_taken_back(run, RELEASE, OPEN, DEPOSIT, HOLD)


@undoable.case("capture")
def a_captured_hold_is_back(run):
    is_taken_back(run, CAPTURE, OPEN, DEPOSIT, HOLD)


@undoable.case("balance", "history", "holds", "available", "accounts", "total", "audit")
def reading_is_passed_over(run):
    reads = [{"do": do, "account": "ann"} for do in ["balance", "history", "holds", "available"]]
    reads += [{"do": do} for do in ["accounts", "total", "audit"]]
    got = run([OPEN, *reads, UNDO, UNDO])
    assert all(answer["ok"] for answer in got[:-1])
    assert got[-1] == NOTHING


undoable.exempt_command("undo", "it cannot be undone: a further `undo` goes further back (see `undo`)")


@undoable.case("batch")
def a_whole_batch_is_taken_back(run):
    is_taken_back(run, {"do": "batch", "commands": [BOB, MOVE, FEE, HOLD, FREEZE]}, OPEN, DEPOSIT)


@undoable.case("interest")
def interest_is_taken_back(run):
    is_taken_back(run, {"do": "interest", "rate": 1000}, OPEN, DEPOSIT)


@undoable.case("next_day")
def a_new_day_is_taken_back(run):
    is_taken_back(run, {"do": "next_day"}, OPEN, DEPOSIT)


@undoable.case("set_daily_limit")
def a_daily_limit_is_taken_back(run):
    limit = {"do": "set_daily_limit", "account": "ann", "amount": 5}
    is_taken_back(run, limit, OPEN, DEPOSIT)
    got = run([OPEN, DEPOSIT, limit, UNDO, WITHDRAW, limit])
    assert [got[4]["ok"], got[5]["before"]] == [True, None]


PLAN = {"do": "schedule", "from": "ann", "to": "bob", "amount": 100, "day": 2}


@undoable.case("schedule")
def a_planned_payment_and_its_number_are_taken_back(run):
    is_taken_back(run, PLAN, OPEN, BOB, DEPOSIT)


@undoable.case("cancel_payment")
def a_cancelled_payment_is_planned_again(run):
    is_taken_back(run, {"do": "cancel_payment", "payment": 1}, OPEN, BOB, DEPOSIT, PLAN)


@undoable.case("next_day", "schedule")
def carried_out_and_dropped_payments_are_planned_again(run):
    is_taken_back(run, {"do": "next_day"}, OPEN, BOB, DEPOSIT, PLAN, {**PLAN, "amount": 1000})


@undoable.case("payments")
def reading_payments_is_passed_over(run):
    got = run([OPEN, {"do": "payments"}, UNDO, UNDO])
    assert got[2:] == [DONE, NOTHING]


@undoable.case("rename")
def a_rename_is_taken_back(run):
    is_taken_back(run, {"do": "rename", "account": "ann", "name": "anna"}, OPEN, BOB, DEPOSIT, HOLD, PLAN, FREEZE)


@undoable.case("set_owner")
def an_owner_is_taken_back(run):
    own = {"do": "set_owner", "account": "ann", "owner": "Cy"}
    is_taken_back(run, own, OPEN, DEPOSIT)
    got = run([OPEN, own, {**own, "owner": None, "by": "Cy"}, UNDO, {**own, "by": "Cy"}])
    assert got[-1] == {"ok": True, "before": "Cy"}


@undoable.case("set_minimum")
def a_minimum_is_taken_back(run):
    keep = {"do": "set_minimum", "account": "ann", "amount": 50}
    is_taken_back(run, keep, OPEN, DEPOSIT)
    is_taken_back(run, {**keep, "amount": 0}, OPEN, DEPOSIT, keep)


SPLIT = {"do": "split", "from": "ann", "to": [{"account": "bob", "weight": 1}], "amount": 100}


@undoable.case("split")
def a_split_is_taken_back(run):
    fee = {"do": "set_fee", "kind": "transfer", "rate": 1000}
    is_taken_back(run, SPLIT, OPEN, BOB, DEPOSIT, fee)


@undoable.case("summary")
def reading_a_summary_is_passed_over(run):
    got = run([OPEN, {"do": "summary", "day": 1}, UNDO, UNDO])
    assert got[2:] == [DONE, NOTHING]
