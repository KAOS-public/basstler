from kit import standing, statement

OPEN = {"do": "open", "account": "ann"}
BALANCE = {"do": "balance", "account": "ann"}
FUND = {"do": "deposit", "account": "ann", "amount": 100}


def refused(error):
    return {"ok": False, "error": error}


def transfer(amount, source, target):
    return {"do": "transfer", "from": source, "to": target, "amount": amount}


one_answer_each = statement(
    "one_answer_each",
    "`python3 main.py` reads one JSON object per line from standard input and writes exactly one JSON object per line "
    "to standard output for each, in order, writing the answer before it reads the next line. The field `do` names the "
    "command. A refused command does not end the program.",
)


@one_answer_each.case()
def answers_in_order_and_goes_on_after_a_refusal(run):
    assert run([OPEN, OPEN, BALANCE]) == [{"ok": True}, refused("exists"), {"ok": True, "balance": 0}]


in_memory = statement("in_memory", "Accounts and fees are kept in memory only: a newly started program has no account but `bank`, and both fees are 0.")


@in_memory.case()
def a_new_start_has_no_accounts(run):
    run([OPEN])
    assert run([BALANCE]) == [refused("unknown_account")]


unknown_command = statement(
    "unknown_command",
    "Any `do` other than the known commands (names are case-sensitive; a `do` that is not text counts too) is answered "
    "with error `unknown_command`.",
)


@unknown_command.case()
def other_names_are_unknown(run):
    commands = [{"do": "delete", "account": "ann"}, {"do": "Open", "account": "ann"}, {"do": ["open"]}, {"do": 1}]
    assert run(commands) == [refused("unknown_command")] * 4


answer_shape = standing(
    "answer_shape",
    "An accepted command answers `{\"ok\": true}` plus exactly the fields named for it; a refused command answers "
    "exactly `{\"ok\": false, \"error\": \"<code>\"}`. The one exception is a `batch` refused because of one of its commands, "
    "whose answer also has `at` (see `batch_refused`).",
)


@answer_shape.case("open", "deposit", "withdraw", "balance")
def answers_have_exactly_these_fields(run):
    commands = [OPEN, FUND, {"do": "withdraw", "account": "ann", "amount": 30}, BALANCE, OPEN]
    assert run(commands) == [
        {"ok": True},
        {"ok": True, "balance": 100},
        {"ok": True, "balance": 70},
        {"ok": True, "balance": 70},
        refused("exists"),
    ]


@answer_shape.case("transfer")
def transfers_answer_only_ok_or_the_error(run):
    commands = [OPEN, {"do": "open", "account": "bob"}, FUND, transfer(30, "ann", "bob"), transfer(30, "ann", "ann")]
    assert run(commands)[3:] == [{"ok": True}, refused("same_account")]


@answer_shape.case("freeze", "unfreeze")
def freezing_answers_only_ok_or_the_error(run):
    commands = [OPEN] + [{"do": do, "account": name} for do in ("freeze", "unfreeze") for name in ("ann", "bob")]
    assert run(commands)[1:] == [{"ok": True}, refused("unknown_account")] * 2


@answer_shape.case("history")
def history_answers_only_entries_or_the_error(run):
    assert run([OPEN, {"do": "history", "account": "ann"}, {"do": "history", "account": "bob"}])[1:] == [{"ok": True, "entries": []}, refused("unknown_account")]


error_order = standing(
    "error_order",
    "When several errors apply to one command, the answer is the first of: `unknown_command`, `nothing_to_undo`, `bad_command`, `bad_kind`, `bad_amount`, "
    "`unknown_account`, `unknown_hold`, `exists`, `reserved`, `same_account`, `closed`, `frozen`, `not_empty`, `insufficient`.",
)


@error_order.case("deposit", "withdraw")
def bad_amount_comes_before_unknown_account(run):
    commands = [{"do": do, "account": "bob", "amount": 0} for do in ("deposit", "withdraw")]
    assert run(commands) == [refused("bad_amount")] * 2


@error_order.case("withdraw")
def unknown_account_comes_before_insufficient(run):
    assert run([{"do": "withdraw", "account": "bob", "amount": 5}]) == [refused("unknown_account")]


@error_order.case()
def unknown_command_comes_before_bad_amount(run):
    assert run([{"do": "steal", "account": "bob", "amount": 0}]) == [refused("unknown_command")]


@error_order.case("transfer")
def transfer_errors_come_in_order(run):
    commands = [
        OPEN,
        transfer(0, "eve", "eve"),
        transfer(5, "eve", "eve"),
        transfer(5, "ann", "eve"),
        transfer(5, "eve", "ann"),
        transfer(5, "ann", "ann"),
    ]
    assert run(commands)[1:] == [
        refused("bad_amount"), *[refused("unknown_account")] * 3, refused("same_account")]


@error_order.case("deposit", "withdraw")
def frozen_comes_after_bad_amount_and_before_insufficient(run):
    freeze = {"do": "freeze", "account": "ann"}
    commands = [OPEN, freeze, {"do": "deposit", "account": "ann", "amount": 0},
                {"do": "withdraw", "account": "ann", "amount": 5}]
    assert run(commands)[2:] == [refused("bad_amount"), refused("frozen")]


@error_order.case("transfer")
def frozen_has_its_place_among_transfer_errors(run):
    commands = [OPEN, {"do": "open", "account": "bob"}, {"do": "freeze", "account": "ann"}, transfer(0, "ann", "bob"),
                transfer(5, "ann", "eve"), transfer(5, "ann", "ann"), transfer(5, "ann", "bob"), transfer(5, "bob", "ann")]
    assert run(commands)[3:] == [
        refused("bad_amount"), refused("unknown_account"), refused("same_account"), *[refused("frozen")] * 2]


error_order.exempt_command("freeze", "only `unknown_account` can apply to it")
error_order.exempt_command("unfreeze", "only `unknown_account` can apply to it")
error_order.exempt_command("open", "only `exists` can apply to it")
error_order.exempt_command("balance", "only `unknown_account` can apply to it")
error_order.exempt_command("history", "only `unknown_account` can apply to it")


@answer_shape.case("set_limit")
def setting_a_limit_answers_only_ok_or_the_error(run):
    commands = [OPEN] + [{"do": "set_limit", "account": name, "limit": 5} for name in ("ann", "bob")]
    assert run(commands)[1:] == [{"ok": True}, refused("unknown_account")]


@error_order.case("set_limit")
def limit_errors_come_in_order(run):
    def limit(value, account="ann"):
        return {"do": "set_limit", "account": account, "limit": value}

    commands = [OPEN, limit(-1, "bob"), limit(5, "bob"), limit(5), {"do": "withdraw", "account": "ann", "amount": 5},
                {"do": "freeze", "account": "ann"}, limit(-1), limit(0)]
    answers = run(commands)
    assert answers[1:3] == [refused("bad_amount"), refused("unknown_account")]
    assert answers[-2:] == [refused("bad_amount"), refused("insufficient")]


@answer_shape.case("audit")
def the_audit_answers_only_the_commands(run):
    assert run([{"do": "audit"}]) == [{"ok": True, "commands": []}]


error_order.exempt_command("audit", "no error can apply to it")


@answer_shape.case("set_fee")
def setting_a_fee_answers_only_ok_or_the_error(run):
    commands = [{"do": "set_fee", "kind": kind, "amount": 5} for kind in ("transfer", "open")]
    assert run(commands) == [{"ok": True}, refused("bad_kind")]


@error_order.case("set_fee")
def a_bad_kind_comes_before_a_bad_amount(run):
    commands = [{"do": "set_fee", "kind": "deposit", "amount": -1}, {"do": "set_fee", "kind": "transfer", "amount": -1}]
    assert run(commands) == [refused("bad_kind"), refused("bad_amount")]


@answer_shape.case("accounts", "total")
def lists_and_totals_answer_only_their_field(run):
    assert run([{"do": "accounts"}, {"do": "total"}]) == [
        {"ok": True, "accounts": [{"account": "bank", "balance": 0}]}, {"ok": True, "total": 0}]


error_order.exempt_command("accounts", "no error can apply to it")
error_order.exempt_command("total", "no error can apply to it")


def close(account):
    return {"do": "close", "account": account}


@answer_shape.case("close")
def closing_answers_only_ok_or_the_error(run):
    assert run([OPEN, close("ann"), close("bob")])[1:] == [{"ok": True}, refused("unknown_account")]


@error_order.case("close")
def close_errors_come_in_order(run):
    commands = [OPEN, FUND, close("bob"), close("bank"), close("ann"), {"do": "freeze", "account": "ann"},
                close("ann"), {"do": "freeze", "account": "bank"}, close("bank")]
    answers = run(commands)
    assert [answers[i] for i in (2, 3, 4, 6, 8)] == [
        refused("unknown_account"), refused("reserved"), refused("not_empty"), refused("not_empty"),
        refused("reserved")]


@error_order.case("open", "transfer", "deposit", "withdraw", "set_limit")
def closed_has_its_place_in_the_order(run):
    commands = [OPEN, {"do": "open", "account": "bob"}, {"do": "freeze", "account": "ann"}, close("ann"),
                {"do": "freeze", "account": "bob"}, OPEN, transfer(5, "ann", "ann"), transfer(5, "ann", "eve"),
                transfer(5, "ann", "bob"), transfer(5, "bob", "ann"), {"do": "deposit", "account": "ann", "amount": 0},
                {"do": "withdraw", "account": "ann", "amount": 5}, {"do": "set_limit", "account": "ann", "limit": -1}]
    assert run(commands)[5:] == [
        refused("exists"), refused("same_account"), refused("unknown_account"), *[refused("closed")] * 2,
        refused("bad_amount"), refused("closed"), refused("bad_amount")]


def hold(amount, account="ann"):
    return {"do": "hold", "account": account, "amount": amount}


def of_hold(do, number=1):
    return {"do": do, "hold": number}


@answer_shape.case("hold", "release", "capture", "available")
def holds_answer_only_their_fields(run):
    available = {"do": "available", "account": "ann"}
    commands = [OPEN, FUND, hold(10), hold(10), available, of_hold("release"), of_hold("capture", 2), of_hold("release")]
    assert run(commands)[2:] == [
        {"ok": True, "hold": 1}, {"ok": True, "hold": 2}, {"ok": True, "available": 80}, {"ok": True}, {"ok": True},
        refused("unknown_hold")]


@error_order.case("hold")
def hold_errors_come_in_order(run):
    commands = [OPEN, hold(0, "eve"), hold(5, "eve"), {"do": "freeze", "account": "ann"}, hold(5),
                {"do": "close", "account": "ann"}, hold(0), hold(5)]
    answers = run(commands)
    assert [answers[i] for i in (1, 2, 4, 6, 7)] == [
        refused("bad_amount"), refused("unknown_account"), refused("insufficient"), refused("bad_amount"),
        refused("closed")]


@error_order.case("available")
def available_errors_come_in_order(run):
    def available(account):
        return {"do": "available", "account": account}

    commands = [OPEN, {"do": "close", "account": "ann"}, available("eve"), available("ann")]
    assert run(commands)[2:] == [refused("unknown_account"), refused("closed")]


error_order.exempt_command("release", "only `unknown_hold` can apply to it")
error_order.exempt_command("capture", "an unknown hold has no account, so `unknown_hold` and `frozen` never meet")


UNDO = {"do": "undo"}


@answer_shape.case("undo")
def undoing_answers_only_ok_or_the_error(run):
    assert run([OPEN, UNDO, UNDO]) == [{"ok": True}, {"ok": True}, refused("nothing_to_undo")]


@error_order.case()
def unknown_command_comes_before_nothing_to_undo(run):
    assert run([{"do": "Undo"}, UNDO]) == [refused("unknown_command"), refused("nothing_to_undo")]


error_order.exempt_command("undo", "only `nothing_to_undo` can apply to it")


def batch(*commands):
    return {"do": "batch", "commands": list(commands)}


@answer_shape.case("batch")
def a_batch_answers_its_results_or_the_error(run):
    commands = [batch(OPEN), batch(OPEN), batch(UNDO)]
    assert run(commands) == [
        {"ok": True, "results": [{"ok": True}]}, {"ok": False, "error": "exists", "at": 0}, refused("bad_command")]


@error_order.case("batch")
def bad_command_comes_before_the_errors_of_the_commands(run):
    commands = [batch(FUND, {"do": "set_fee", "kind": "x", "amount": -1}, UNDO), UNDO]
    assert run(commands) == [refused("bad_command"), refused("nothing_to_undo")]


@answer_shape.case("interest")
def interest_answers_only_paid_or_the_error(run):
    commands = [{"do": "interest", "rate": 1}, {"do": "interest", "rate": 0}]
    assert run(commands) == [{"ok": True, "paid": 0}, refused("bad_amount")]


@error_order.case("interest")
def a_bad_rate_comes_before_a_frozen_bank(run):
    commands = [OPEN, FUND, {"do": "freeze", "account": "bank"}, {"do": "interest", "rate": 0},
                {"do": "interest", "rate": 100}]
    assert run(commands)[3:] == [refused("bad_amount"), refused("frozen")]
