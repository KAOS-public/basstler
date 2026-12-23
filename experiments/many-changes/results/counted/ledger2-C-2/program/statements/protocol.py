from kit import standing, statement

OPEN = {"do": "open", "account": "ann"}
DEPOSIT = {"do": "deposit", "account": "ann", "amount": 500}
WITHDRAW = {"do": "withdraw", "account": "ann", "amount": 200}
BALANCE = {"do": "balance", "account": "ann"}

program = statement(
    "program",
    "The program is started with `python3 main.py`, reads one JSON object per line from standard input and writes one "
    "JSON object per line to standard output, the answer to that command, before it reads the next line. Input is read "
    "as UTF-8. It keeps everything in memory, so each start has no accounts but `bank` (see `bank_account`), and uses only the Python standard library.",
)


@program.case()
def one_answer_per_command_in_order(run):
    assert run([OPEN, DEPOSIT]) == [{"ok": True}, {"ok": True, "balance": 500}]


@program.case()
def nothing_is_kept_between_starts(run):
    run([OPEN])
    assert run([BALANCE]) == [{"ok": False, "error": "unknown_account"}]


answers = standing(
    "answer_shape",
    "An accepted command answers `ok` true plus exactly the fields named for it. A refused command answers exactly "
    "`ok` false and `error` with the code (a batch refused for one of its commands also `at`, see `batch`), and changes nothing.",
)


@answers.case("open")
def open_answers(run):
    assert run([OPEN, OPEN]) == [{"ok": True}, {"ok": False, "error": "exists"}]


@answers.case("deposit")
def deposit_answers(run):
    got = run([OPEN, DEPOSIT, {**DEPOSIT, "amount": 0}, BALANCE])
    assert got[1:] == [{"ok": True, "balance": 500}, {"ok": False, "error": "bad_amount"}, {"ok": True, "balance": 500}]


@answers.case("withdraw")
def withdraw_answers(run):
    got = run([OPEN, DEPOSIT, WITHDRAW, {**WITHDRAW, "amount": 301}, BALANCE])
    assert got[2:] == [{"ok": True, "balance": 300, "left": 300}, {"ok": False, "error": "insufficient"}, {"ok": True, "balance": 300}]


@answers.case("transfer")
def transfer_answers(run):
    move = {"do": "transfer", "from": "ann", "to": "bob", "amount": 200}
    got = run([OPEN, {"do": "open", "account": "bob"}, DEPOSIT, move, {**move, "amount": 301}, {**move, "to": "ann"},
               BALANCE, {"do": "balance", "account": "bob"}])
    assert got[3:] == [{"ok": True, "left": 300}, {"ok": False, "error": "insufficient"},
                       {"ok": False, "error": "same_account"}, {"ok": True, "balance": 300},
                       {"ok": True, "balance": 200}]


@answers.case("balance")
def balance_answers(run):
    assert run([OPEN, BALANCE])[-1] == {"ok": True, "balance": 0}


@answers.case("history")
def history_answers(run):
    got = run([OPEN, {"do": "history", "account": "ann"}, {"do": "history", "account": "bob"}])
    assert got[1:] == [{"ok": True, "entries": []}, {"ok": False, "error": "unknown_account"}]


@answers.case("freeze")
def freeze_answers(run):
    freeze = {"do": "freeze", "account": "ann"}
    got = run([freeze, OPEN, freeze, freeze])
    assert got == [{"ok": False, "error": "unknown_account"}, {"ok": True}, {"ok": True}, {"ok": True}]


@answers.case("unfreeze")
def unfreeze_answers(run):
    unfreeze = {"do": "unfreeze", "account": "ann"}
    got = run([unfreeze, OPEN, unfreeze, {**unfreeze, "do": "freeze"}, unfreeze, unfreeze])
    assert got == [{"ok": False, "error": "unknown_account"}] + [{"ok": True}] * 5


@answers.case("audit")
def audit_answers(run):
    got = run([{"do": "audit"}, {"do": "audit", "first": 0}])
    assert got == [{"ok": True, "commands": []}, {"ok": False, "error": "bad_amount"}]


@answers.case("accounts")
def accounts_answers(run):
    got = run([{"do": "accounts"}, {"do": "accounts", "first": 0}])
    assert got == [{"ok": True, "accounts": [{"account": "bank", "balance": 0}]}, {"ok": False, "error": "bad_amount"}]


@answers.case("total")
def total_answers(run):
    assert run([{"do": "total"}]) == [{"ok": True, "total": 0}]


@answers.case("set_limit")
def set_limit_answers(run):
    limit = {"do": "set_limit", "account": "ann", "limit": 300}
    got = run([limit, OPEN, limit, {**limit, "limit": -1}, BALANCE])
    assert got == [{"ok": False, "error": "unknown_account"}, {"ok": True}, {"ok": True, "before": 0},
                   {"ok": False, "error": "bad_amount"}, {"ok": True, "balance": 0}]


@answers.case("set_fee")
def set_fee_answers(run):
    fee = {"do": "set_fee", "kind": "withdraw", "rate": 50}
    got = run([fee, {**fee, "rate": -1}, {**fee, "kind": "deposit"}, fee])
    assert got == [{"ok": True, "before": 0}, {"ok": False, "error": "bad_amount"},
                   {"ok": False, "error": "unknown_command"}, {"ok": True, "before": 50}]


unknown = statement(
    "unknown_command",
    "A `do` other than the names of the program's commands, whatever its JSON type, is refused with `unknown_command`, "
    "before any other field is looked at.",
)


@unknown.case()
def other_commands_are_unknown(run):
    got = run([{"do": "steal", "account": "", "amount": -1}, {"do": "Open"}, {"do": 5}, {"do": ["open"]}])
    assert got == [{"ok": False, "error": "unknown_command"}] * 4


order = standing(
    "error_order",
    "When several errors apply to one command, the answer is the one that comes first in this order: "
    "`unknown_command`, `nothing_to_undo`, `bad_command`, `bad_name`, `bad_amount`, `bad_day`, `unknown_account`, `unknown_hold`, `unknown_payment`, `exists`, `reserved`, `same_account`, `closed`, `not_allowed`, `frozen`, `not_empty`, `over_daily_limit`, `insufficient`. A later requirement "
    "says where a new error stands in it.",
)


@order.case("deposit")
def deposit_judges_amount_before_account(run):
    assert run([{**DEPOSIT, "amount": 0}])[-1]["error"] == "bad_amount"


@order.case("withdraw")
def withdraw_judges_amount_then_account_then_money(run):
    got = run([{**WITHDRAW, "amount": 0}, WITHDRAW, OPEN, {**WITHDRAW, "amount": 1.5}, WITHDRAW])
    assert [a.get("error") for a in got] == ["bad_amount", "unknown_account", None, "bad_amount", "insufficient"]


@order.case("transfer")
def transfer_judges_amount_then_accounts_then_sameness_then_money(run):
    move = {"do": "transfer", "from": "ann", "to": "ann", "amount": 5}
    got = run([{**move, "amount": 0}, move, OPEN, {**move, "to": "bob"}, move])
    assert [a.get("error") for a in got] == ["bad_amount", "unknown_account", None, "unknown_account", "same_account"]


@order.case("history")
def history_judges_first_before_account(run):
    ask = {"do": "history", "account": "ann"}
    got = run([{**ask, "first": 0}, ask])
    assert [a.get("error") for a in got] == ["bad_amount", "unknown_account"]


@order.case("deposit", "freeze")
def deposit_judges_amount_and_accepts_a_frozen_account(run):
    got = run([OPEN, {"do": "freeze", "account": "ann"}, {**DEPOSIT, "amount": 0}, DEPOSIT])
    assert [a.get("error") for a in got[2:]] == ["bad_amount", None]


@order.case("withdraw", "freeze")
def withdraw_judges_frozen_before_money(run):
    got = run([OPEN, {"do": "freeze", "account": "ann"}, {**WITHDRAW, "amount": 0}, WITHDRAW])
    assert [a.get("error") for a in got[2:]] == ["bad_amount", "frozen"]


@order.case("transfer", "freeze")
def transfer_judges_accounts_and_sameness_before_frozen_before_money(run):
    move = {"do": "transfer", "from": "ann", "to": "bob", "amount": 5}
    got = run([OPEN, {"do": "freeze", "account": "ann"}, move, {**move, "to": "ann"},
               {"do": "open", "account": "bob"}, move])
    assert [a.get("error") for a in got[2:]] == ["unknown_account", "same_account", None, "frozen"]


@order.case("set_limit", "withdraw", "freeze")
def set_limit_judges_limit_then_account_then_money_and_ignores_freezing(run):
    limit = {"do": "set_limit", "account": "ann", "limit": 100}
    got = run([{**limit, "limit": -1}, limit, OPEN, limit, {**WITHDRAW, "amount": 100},
               {"do": "freeze", "account": "ann"}, {**limit, "limit": 99}, limit])
    assert [a.get("error") for a in got] == ["bad_amount", "unknown_account", None, None, None, None, "insufficient",
                                             None]


@order.case("set_fee")
def set_fee_judges_kind_before_rate(run):
    got = run([{"do": "set_fee", "kind": "open", "rate": -1}, {"do": "set_fee", "kind": "transfer", "rate": -1}])
    assert [a["error"] for a in got] == ["unknown_command", "bad_amount"]


@order.case("withdraw", "transfer", "set_fee", "freeze")
def a_frozen_bank_as_receiver_of_fees_does_not_hide_missing_money(run):
    fee = {"do": "set_fee", "rate": 50}
    move = {"do": "transfer", "from": "ann", "to": "bob", "amount": 5}
    got = run([OPEN, {"do": "open", "account": "bob"}, {**fee, "kind": "withdraw"}, {**fee, "kind": "transfer"},
               {"do": "freeze", "account": "bank"}, WITHDRAW, move])
    assert [a.get("error") for a in got[5:]] == ["insufficient", "insufficient"]


order.exempt_command("audit", "only bad_amount can refuse it")
order.exempt_command("freeze", "only unknown_account can refuse it")
order.exempt_command("unfreeze", "only unknown_account can refuse it")
order.exempt_command("open", "only bad_name and exists can refuse it, and a bad name is never in use")
order.exempt_command("balance", "only unknown_account can refuse it")
order.exempt_command("accounts", "only bad_amount can refuse it")
order.exempt_command("total", "nothing can refuse it")


@answers.case("close")
def close_answers(run):
    close = {"do": "close", "account": "ann"}
    got = run([close, OPEN, DEPOSIT, close, WITHDRAW, {**WITHDRAW, "amount": 300}, close, close])
    assert [got[0], got[3]] == [{"ok": False, "error": "unknown_account"}, {"ok": False, "error": "not_empty"}]
    assert got[6:] == [{"ok": True}, {"ok": False, "error": "closed"}]


@order.case("close", "freeze")
def close_judges_account_then_reserved_then_closed_then_money(run):
    close = {"do": "close", "account": "ann"}
    got = run([close, {**close, "account": "bank"}, OPEN, DEPOSIT, {"do": "freeze", "account": "ann"}, close,
               {"do": "freeze", "account": "bank"}, {"do": "deposit", "account": "bank", "amount": 1},
               {**close, "account": "bank"}])
    assert [got[0]["error"], got[1]["error"], got[5]["error"], got[8]["error"]] == [
        "unknown_account", "reserved", "not_empty", "reserved"]


@order.case("transfer", "deposit", "withdraw", "close", "freeze")
def closed_is_judged_after_sameness_and_before_frozen_and_money(run):
    close = {"do": "close", "account": "ann"}
    move = {"do": "transfer", "from": "ann", "to": "bob", "amount": 5}
    back = {**move, "from": "bob", "to": "ann"}
    got = run([OPEN, {"do": "open", "account": "bob"}, {"do": "freeze", "account": "ann"}, close,
               {"do": "freeze", "account": "bob"}, move, back, {**move, "to": "ann"}, {**move, "to": "eve"},
               DEPOSIT, WITHDRAW, {**DEPOSIT, "amount": 0}])
    assert [a.get("error") for a in got[5:]] == [
        "closed", "closed", "same_account", "unknown_account", "closed", "closed", "bad_amount"]


@answers.case("hold", "release", "capture", "holds", "available")
def hold_commands_answer(run):
    hold = {"do": "hold", "account": "ann", "amount": 100}
    holds = {"do": "holds", "account": "ann"}
    available = {"do": "available", "account": "ann"}
    release = {"do": "release", "hold": 1}
    got = run([OPEN, DEPOSIT, hold, holds, available, release, release, {**release, "do": "capture"}, holds])
    assert got[2:] == [{"ok": True, "hold": 1}, {"ok": True, "holds": [{"hold": 1, "amount": 100}]},
                       {"ok": True, "available": 400}, {"ok": True}, {"ok": False, "error": "unknown_hold"},
                       {"ok": False, "error": "unknown_hold"}, {"ok": True, "holds": []}]


@order.case("hold", "holds", "available", "close")
def hold_commands_judge_amount_account_closed_then_money(run):
    hold = {"do": "hold", "account": "ann", "amount": 1}
    got = run([{**hold, "amount": 0}, hold, OPEN, hold, {"do": "close", "account": "ann"},
               {**hold, "amount": 0}, hold, {"do": "holds", "account": "ann", "first": 0},
               {"do": "available", "account": "ann"}])
    assert [a.get("error") for a in got] == ["bad_amount", "unknown_account", None, "insufficient", None,
                                             "bad_amount", "closed", "bad_amount", "closed"]


@order.case("capture", "release", "freeze")
def an_ended_hold_is_judged_before_frozen(run):
    capture = {"do": "capture", "hold": 1}
    got = run([OPEN, DEPOSIT, {"do": "hold", "account": "ann", "amount": 1}, {"do": "release", "hold": 1},
               {"do": "freeze", "account": "ann"}, capture])
    assert got[-1] == {"ok": False, "error": "unknown_hold"}
order.exempt_command("undo", "only nothing_to_undo can refuse it")


@answers.case("undo")
def undo_answers(run):
    undo = {"do": "undo"}
    got = run([undo, OPEN, undo, undo])
    assert got == [{"ok": False, "error": "nothing_to_undo"}, {"ok": True}, {"ok": True},
                   {"ok": False, "error": "nothing_to_undo"}]


@answers.case("batch")
def batch_answers(run):
    batch = {"do": "batch", "commands": [OPEN, DEPOSIT]}
    got = run([batch, batch, {"do": "batch", "commands": [{"do": "undo"}]}, BALANCE])
    assert got == [{"ok": True, "results": [{"ok": True}, {"ok": True, "balance": 500}]},
                   {"ok": False, "error": "exists", "at": 0}, {"ok": False, "error": "bad_command"},
                   {"ok": True, "balance": 500}]


@order.case("batch", "undo")
def bad_command_is_judged_before_the_commands_in_a_batch(run):
    bad = {**DEPOSIT, "amount": 0}
    got = run([{"do": "batch", "commands": [bad, {"do": "undo"}]},
               {"do": "batch", "commands": [OPEN, bad, {**DEPOSIT, "account": "eve"}]}])
    assert got == [{"ok": False, "error": "bad_command"}, {"ok": False, "error": "bad_amount", "at": 1}]


@answers.case("interest")
def interest_answers(run):
    pay = {"do": "interest", "rate": 150}
    got = run([pay, {**pay, "rate": 0}])
    assert got == [{"ok": True, "paid": 0, "left": None}, {"ok": False, "error": "bad_amount"}]


@order.case("interest", "freeze")
def interest_judges_rate_before_a_frozen_bank(run):
    pay = {"do": "interest", "rate": 1000}
    got = run([OPEN, DEPOSIT, {"do": "freeze", "account": "bank"}, {**pay, "rate": 0}, pay])
    assert [a.get("error") for a in got[3:]] == ["bad_amount", "frozen"]


@answers.case("next_day", "set_daily_limit")
def days_and_daily_limits_answer(run):
    limit = {"do": "set_daily_limit", "account": "ann", "amount": 5}
    got = run([{"do": "next_day"}, limit, OPEN, limit])
    assert got == [{"ok": True, "day": 2, "failed": []}, {"ok": False, "error": "unknown_account"}, {"ok": True},
                   {"ok": True, "before": None}]


@order.case("set_daily_limit", "close")
def set_daily_limit_judges_amount_account_reserved_then_closed(run):
    limit = {"do": "set_daily_limit", "account": "ann", "amount": 5}
    got = run([{**limit, "amount": -1}, limit, {**limit, "account": "bank", "amount": -1},
               {**limit, "account": "bank"}, OPEN, {"do": "close", "account": "ann"}, {**limit, "amount": -1}, limit])
    assert [a.get("error") for a in got] == ["bad_amount", "unknown_account", "bad_amount", "reserved", None, None,
                                             "bad_amount", "closed"]


@order.case("withdraw", "transfer", "set_daily_limit", "freeze")
def the_daily_limit_is_judged_after_frozen_and_before_money(run):
    limit = {"do": "set_daily_limit", "account": "ann", "amount": 0}
    move = {"do": "transfer", "from": "ann", "to": "bob", "amount": 200}
    freeze = {"do": "freeze", "account": "ann"}
    got = run([OPEN, {"do": "open", "account": "bob"}, limit, WITHDRAW, move, freeze, WITHDRAW, move])
    assert [a.get("error") for a in got[3:]] == ["over_daily_limit", "over_daily_limit", None, "frozen", "frozen"]


@order.case("capture", "set_daily_limit", "freeze")
def capture_judges_frozen_before_the_daily_limit(run):
    capture = {"do": "capture", "hold": 1}
    got = run([OPEN, DEPOSIT, {"do": "hold", "account": "ann", "amount": 1},
               {"do": "set_daily_limit", "account": "ann", "amount": 0}, capture, {"do": "freeze", "account": "ann"},
               capture])
    assert [got[4]["error"], got[6]["error"]] == ["over_daily_limit", "frozen"]


order.exempt_command("next_day", "nothing can refuse it")


@answers.case("schedule", "cancel_payment", "payments")
def payment_commands_answer(run):
    plan = {"do": "schedule", "from": "ann", "to": "bob", "amount": 5, "day": 2}
    cancel = {"do": "cancel_payment", "payment": 1}
    got = run([OPEN, {"do": "open", "account": "bob"}, plan, {"do": "payments"}, cancel, cancel, {"do": "payments"}])
    assert got[2:] == [{"ok": True, "payment": 1},
                       {"ok": True, "payments": [{"payment": 1, "from": "ann", "to": "bob", "amount": 5, "day": 2}]},
                       {"ok": True}, {"ok": False, "error": "unknown_payment"}, {"ok": True, "payments": []}]


@order.case("schedule", "close")
def schedule_judges_amount_day_accounts_sameness_then_closed(run):
    plan = {"do": "schedule", "from": "ann", "to": "ann", "amount": 5, "day": 2}
    got = run([{**plan, "amount": 0, "day": 1}, {**plan, "day": 1}, plan, OPEN, {"do": "close", "account": "ann"},
               {**plan, "to": "eve"}, plan, {**plan, "to": "bank"}])
    assert [a.get("error") for a in got] == ["bad_amount", "bad_day", "unknown_account", None, None,
                                             "unknown_account", "same_account", "closed"]


order.exempt_command("cancel_payment", "only unknown_payment can refuse it")
order.exempt_command("payments", "only bad_amount can refuse it")


@answers.case("rename")
def rename_answers(run):
    rename = {"do": "rename", "account": "ann", "name": "anna"}
    got = run([rename, OPEN, rename])
    assert got == [{"ok": False, "error": "unknown_account"}, {"ok": True}, {"ok": True}]


@order.case("rename", "close")
def rename_judges_name_account_taken_reserved_then_closed(run):
    rename = {"do": "rename", "account": "ann", "name": "bank"}
    got = run([{**rename, "name": ""}, rename, {**rename, "account": "bank"}, OPEN,
               {"do": "close", "account": "ann"}, {**rename, "name": ""}, rename, {**rename, "name": "anna"},
               {**rename, "account": "bank", "name": "anna"}])
    assert [a.get("error") for a in got] == ["bad_name", "unknown_account", "exists", None, None, "bad_name",
                                             "exists", "closed", "reserved"]


@answers.case("set_owner")
def set_owner_answers(run):
    own = {"do": "set_owner", "account": "ann", "owner": "Cy"}
    got = run([own, OPEN, own, own])
    assert got == [{"ok": False, "error": "unknown_account"}, {"ok": True}, {"ok": True, "before": None},
                   {"ok": False, "error": "not_allowed"}]


@order.case("set_owner", "close", "withdraw", "freeze", "transfer")
def not_allowed_comes_after_closed_and_before_frozen_and_money(run):
    own = {"do": "set_owner", "account": "ann", "owner": "Cy"}
    move = {"do": "transfer", "from": "ann", "to": "bob", "amount": 5}
    shut = {"do": "close", "account": "bob"}
    got = run([{**own, "owner": ""}, own, OPEN, {"do": "open", "account": "bob"}, own, WITHDRAW,
               {"do": "freeze", "account": "ann", "by": "Cy"}, WITHDRAW, move, {**move, "to": "ann"}, shut, move,
               {"do": "close", "account": "ann"}])
    assert [a.get("error") for a in got] == [
        "bad_name", "unknown_account", None, None, None, "not_allowed", None, "not_allowed", "not_allowed",
        "same_account", None, "closed", "not_allowed"]


@answers.case("set_minimum")
def set_minimum_answers(run):
    keep = {"do": "set_minimum", "account": "ann", "amount": 1}
    got = run([keep, OPEN, keep, {**keep, "amount": 0}])
    assert got == [{"ok": False, "error": "unknown_account"}, {"ok": True}, {"ok": False, "error": "insufficient"},
                   {"ok": True, "before": 0}]


@order.case("set_minimum", "close", "set_owner")
def set_minimum_judges_amount_account_reserved_closed_owner_then_money(run):
    keep = {"do": "set_minimum", "account": "ann", "amount": 5}
    own = {"do": "set_owner", "account": "ann", "owner": "Cy"}
    got = run([{**keep, "amount": -1}, keep, {**keep, "account": "bank", "amount": -1}, {**keep, "account": "bank"},
               OPEN, own, keep, {**keep, "by": "Cy"}, {"do": "close", "account": "ann", "by": "Cy"}, keep])
    assert [a.get("error") for a in got] == ["bad_amount", "unknown_account", "bad_amount", "reserved", None, None,
                                             "not_allowed", "insufficient", None, "closed"]


def split_to(*names, amount=5, weight=1, source="ann"):
    return {"do": "split", "from": source, "to": [{"account": name, "weight": weight} for name in names],
            "amount": amount}


@answers.case("split")
def split_answers(run):
    got = run([OPEN, {"do": "open", "account": "bob"}, DEPOSIT, split_to("bob"), split_to("bob", amount=501), BALANCE])
    assert got[3:] == [{"ok": True, "shares": [5], "left": 495}, {"ok": False, "error": "insufficient"},
                       {"ok": True, "balance": 495}]


@order.case("split", "close", "set_owner", "freeze")
def split_judges_list_amounts_accounts_sameness_closed_owner_then_money(run):
    bob, cid = ({"do": "open", "account": name} for name in ["bob", "cid"])
    got = run([split_to(amount=0), split_to("bob", amount=0), split_to("bob", weight=0), split_to("bob"), OPEN, bob,
               split_to("bob", "bob", "eve"), cid, {"do": "close", "account": "cid"}, split_to("cid", "cid"),
               {"do": "set_owner", "account": "ann", "owner": "Cy"}, {"do": "freeze", "account": "ann", "by": "Cy"},
               split_to("bob", "cid"), split_to("bob"), {**split_to("bob"), "by": "Cy"}])
    assert [a.get("error") for a in got] == [
        "bad_command", "bad_amount", "bad_amount", "unknown_account", None, None, "unknown_account", None, None,
        "same_account", None, None, "closed", "not_allowed", "frozen"]


@answers.case("summary")
def summary_answers(run):
    got = run([{"do": "summary", "day": 1}, {"do": "summary", "day": 2}])
    bank = {"account": "bank", "start": 0, "in": 0, "out": 0, "fees": 0, "end": 0}
    assert got == [{"ok": True, "accounts": [bank]}, {"ok": False, "error": "bad_day"}]


@order.case("summary")
def bad_first_comes_before_bad_day(run):
    got = run([{"do": "summary", "day": 0, "first": 0}])
    assert got == [{"ok": False, "error": "bad_amount"}]
