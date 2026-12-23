import json
import subprocess
import sys
import threading
from pathlib import Path

from kit import standing, statement

ROOT = Path(__file__).resolve().parents[1]


def fee(kind, rate):
    return {"do": "set_fee", "kind": kind, "rate": rate}


line_protocol = statement(
    "line-protocol",
    "`python3 main.py` reads one JSON object per line from standard input and writes one JSON object per line to "
    "standard output, the answer to that command. Each answer is written (and flushed) before the next line is read. "
    "The program ends when its input ends.",
)


@line_protocol.case()
def answers_while_input_stays_open(run):
    program = subprocess.Popen([sys.executable, "main.py"], cwd=ROOT, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    watchdog = threading.Timer(10, program.kill)
    watchdog.start()
    try:
        for do, answer in [("open", {"ok": True}), ("balance", {"ok": True, "balance": 0})]:
            program.stdin.write(json.dumps({"do": do, "account": "ann"}) + "\n")
            program.stdin.flush()
            assert json.loads(program.stdout.readline()) == answer
        program.stdin.close()
        assert program.wait() == 0
    finally:
        watchdog.cancel()
        program.kill()


memory = statement(
    "memory-only",
    "Everything is kept in memory: nothing is stored, and every start of the program begins with no account but "
    "`bank` (see `bank-account`).",
)


@memory.case()
def a_new_start_has_no_accounts(run):
    run([{"do": "open", "account": "ann"}])
    assert run([{"do": "balance", "account": "ann"}]) == [{"ok": False, "error": "unknown_account"}]


stdlib = statement("standard-library-only", "The program is Python 3 and uses only the standard library.")


@stdlib.case()
def imports_only_the_standard_library_and_itself(run):
    import ast

    files = [p for p in ROOT.glob("*.py")]
    own = {p.stem for p in files}
    for path in files:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            modules = [a.name for a in node.names] if isinstance(node, ast.Import) else []
            modules += [node.module] if isinstance(node, ast.ImportFrom) else []
            assert all(m.split(".")[0] in own | sys.stdlib_module_names for m in modules), path.name


unknown = statement(
    "unknown-command",
    "The field `do` names the command. Any `do` that names no command, also one that is not text, is refused with "
    "`unknown_command`, whatever the other fields hold.",
)


@unknown.case()
def other_names_are_unknown(run):
    refused = {"ok": False, "error": "unknown_command"}
    commands = [{"do": "shut"}, {"do": "OPEN", "account": ""}, {"do": 5, "amount": 0}, {"do": []}, {"do": None}]
    assert run(commands) == [refused] * len(commands)


answers = standing(
    "answer-shape",
    'An accepted command answers `{"ok": true}` plus exactly the fields its statement names and no others. A refused '
    'command answers exactly `{"ok": false, "error": "<code>"}`. The one exception is a `batch` refused because of one '
    "of its commands, which also has `at` (see `batch-all-or-nothing`).",
)


@answers.case("open", "deposit", "withdraw", "balance")
def accepted_and_refused_answers(run):
    commands = [
        {"do": "open", "account": "ann"},
        {"do": "deposit", "account": "ann", "amount": 5},
        {"do": "withdraw", "account": "ann", "amount": 2},
        {"do": "balance", "account": "ann"},
        {"do": "open", "account": "ann"},
        {"do": "withdraw", "account": "ann", "amount": 4},
    ]
    assert run(commands) == [
        {"ok": True},
        {"ok": True, "balance": 5},
        {"ok": True, "balance": 3, "left": 3},
        {"ok": True, "balance": 3},
        {"ok": False, "error": "exists"},
        {"ok": False, "error": "insufficient"},
    ]


@answers.case("freeze", "unfreeze")
def accepted_and_refused_freezing(run):
    ann = {"account": "ann"}
    commands = [{"do": "freeze", **ann}, {"do": "open", **ann}, {"do": "freeze", **ann}, {"do": "unfreeze", **ann}]
    unknown_account = {"ok": False, "error": "unknown_account"}
    assert run(commands) == [unknown_account, {"ok": True}, {"ok": True}, {"ok": True}]


@answers.case("history")
def accepted_and_refused_histories(run):
    history = {"do": "history", "account": "ann"}
    commands = [history, {"do": "open", "account": "ann"}, history]
    assert run(commands) == [{"ok": False, "error": "unknown_account"}, {"ok": True}, {"ok": True, "entries": []}]


@answers.case("transfer")
def accepted_and_refused_transfers(run):
    move = {"do": "transfer", "from": "ann", "to": "bob", "amount": 2}
    commands = [{"do": "open", "account": "ann"}, {"do": "open", "account": "bob"}, {"do": "deposit", "account": "ann", "amount": 3}]
    assert run(commands + [move, move])[3:] == [{"ok": True, "left": 1}, {"ok": False, "error": "insufficient"}]


order = standing(
    "error-order",
    "When several errors apply to one command, the answer is the one that comes first in this order: "
    "`unknown_command`, `nothing_to_undo`, `bad_command`, `bad_name`, `bad_amount`, `bad_day`, `unknown_account`, `unknown_hold`, `unknown_payment`, `exists`, `reserved`, `same_account`, `closed`, `not_allowed`, `frozen`, `not_empty`, `over_daily_limit`, `insufficient`. Later requirements say "
    "where a new error stands in this order.",
)


@order.case("deposit", "withdraw")
def bad_amount_comes_before_unknown_account(run):
    commands = [{"do": do, "account": "bob", "amount": 0} for do in ("deposit", "withdraw")]
    assert run(commands) == [{"ok": False, "error": "bad_amount"}] * 2


@order.case("transfer")
def transfer_errors_in_order(run):
    def move(source, target, amount):
        return {"do": "transfer", "from": source, "to": target, "amount": amount}

    commands = [move("bob", "bob", 0), move("bob", "bob", 1), {"do": "open", "account": "ann"}, move("ann", "ann", 1)]
    errors = [answer.get("error") for answer in run(commands)]
    assert errors == ["bad_amount", "unknown_account", None, "same_account"]


@order.case("history")
def bad_first_comes_before_unknown_account(run):
    assert run([{"do": "history", "account": "bob", "first": 0}]) == [{"ok": False, "error": "bad_amount"}]


@order.case("deposit", "withdraw")
def frozen_comes_after_bad_amount_and_before_insufficient(run):
    commands = [{"do": "open", "account": "ann"}, {"do": "freeze", "account": "ann"}]
    commands += [{"do": "deposit", "account": "ann", "amount": 0}, {"do": "withdraw", "account": "ann", "amount": 0}]
    commands += [{"do": "withdraw", "account": "ann", "amount": 1}]
    assert [answer["error"] for answer in run(commands)[2:]] == ["bad_amount", "bad_amount", "frozen"]


@order.case("transfer")
def frozen_transfers_in_order(run):
    def move(source, target, amount):
        return {"do": "transfer", "from": source, "to": target, "amount": amount}

    commands = [{"do": "open", "account": "ann"}, {"do": "open", "account": "bob"}, {"do": "freeze", "account": "ann"}]
    commands += [move("ann", "cat", 1), move("ann", "ann", 1), move("ann", "bob", 1), move("ann", "bob", 2)]
    errors = [answer["error"] for answer in run(commands)[3:]]
    assert errors == ["unknown_account", "same_account", "frozen", "frozen"]


order.exempt_command("freeze", "only unknown_account can refuse it")
order.exempt_command("unfreeze", "only unknown_account can refuse it")
order.exempt_command("open", "only bad_name and exists can refuse it, and a bad name never belongs to an account")
order.exempt_command("balance", "only unknown_account can refuse it")

unchanged = standing("refusal-changes-nothing", 
    "A refused command changes nothing at all: no balance, no account, no history entry, and it uses up no number "
    "(see `history-records-every-change`).",
)


@unchanged.case("open", "deposit", "withdraw")
def refused_commands_leave_the_balance(run):
    commands = [
        {"do": "open", "account": "ann"},
        {"do": "deposit", "account": "ann", "amount": 5},
        {"do": "open", "account": "ann"},
        {"do": "deposit", "account": "ann", "amount": -1},
        {"do": "withdraw", "account": "ann", "amount": 6},
        {"do": "balance", "account": "ann"},
    ]
    assert run(commands)[-1] == {"ok": True, "balance": 5}


@unchanged.case("transfer")
def refused_transfers_leave_both_balances(run):
    def move(target, amount):
        return {"do": "transfer", "from": "ann", "to": target, "amount": amount}

    commands = [{"do": "open", "account": "ann"}, {"do": "open", "account": "bob"}, {"do": "deposit", "account": "ann", "amount": 5}]
    commands += [move("bob", 6), move("bob", -1), move("ann", 1), move("cat", 1)]
    commands += [{"do": "balance", "account": name} for name in ("ann", "bob")]
    assert run(commands)[-2:] == [{"ok": True, "balance": 5}, {"ok": True, "balance": 0}]


@unchanged.case("open", "deposit", "withdraw", "transfer", "history")
def refused_commands_leave_history_and_numbering(run):
    ann = {"do": "history", "account": "ann"}
    commands = [
        {"do": "open", "account": "ann"},
        {"do": "open", "account": "bob"},
        {"do": "deposit", "account": "ann", "amount": 5},
        {"do": "open", "account": "ann"},
        {"do": "deposit", "account": "ann", "amount": 0},
        {"do": "withdraw", "account": "ann", "amount": 6},
        {"do": "transfer", "from": "ann", "to": "bob", "amount": 6},
        {"do": "transfer", "from": "ann", "to": "cat", "amount": 1},
        {**ann, "first": 0},
        {"do": "deposit", "account": "bob", "amount": 1},
        ann,
        {"do": "history", "account": "bob"},
    ]
    assert [answer["entries"] for answer in run(commands)[-2:]] == [
        [{"number": 1, "kind": "deposit", "amount": 5, "balance": 5, "day": 1}],
        [{"number": 2, "kind": "deposit", "amount": 1, "balance": 1, "day": 1}],
    ]


@unchanged.case("freeze", "unfreeze")
def refused_freezing_creates_no_account_and_keeps_others_frozen(run):
    commands = [{"do": "open", "account": "ann"}, {"do": "freeze", "account": "ann"}]
    commands += [{"do": "freeze", "account": "bob"}, {"do": "unfreeze", "account": " ann "}]
    commands += [{"do": "withdraw", "account": "ann", "amount": 1}, {"do": "open", "account": "bob"}]
    commands += [{"do": "deposit", "account": "bob", "amount": 1}]
    assert run(commands)[-3:] == [{"ok": False, "error": "frozen"}, {"ok": True}, {"ok": True, "balance": 1}]


unchanged.exempt_command("balance", "it only reads")

table = statement(
    "design-command-table",
    "Design: every command is one entry of `COMMANDS` in `bank.py`, which declares the names it gives, its amounts, "
    "its other whole numbers (`from_zero`: at least 0, such as a limit or a rate, refused with `bad_amount`), its whole numbers that may also be `null` (`limits_or_none`, such as a daily limit, refused with `bad_amount`), its days that must be later than today (`later_days`, refused with `bad_day`), its days that must be from day 1 up to today (`reached_days`, refused with `bad_day`), its fields that must name a command with a fee (`fee_kinds`, refused with `unknown_command`), the fields that list accounts with weights (`weighted`: an empty list is refused with `bad_command`, a weight as an amount with `bad_amount`, and each listed account is as one of the accounts that must exist and must differ from the `distinct` ones and from the others listed), the lists of commands to run as one (`batches`, refused with `bad_command` when one of them is `batch` or `undo`), the accounts that must exist, the fields that must give the number of a hold that has not ended (`live_holds`, refused with `unknown_hold`), the fields that must give the number of a payment still to come (`live_payments`, refused with `unknown_payment`), the account names that must be free, the accounts that must not be `bank` (`not_bank`, refused with `reserved` for `bank`), the fields that must name different accounts (`distinct`, refused with `same_account`), whether it answers for a closed account (`answers_closed`; without it each of its `accounts` that is closed is refused with `closed`, so a new command needs nothing for that), whether it takes back the last command (`undoes`, which refuses it with `nothing_to_undo` when there is none and keeps it out of the audit, see `undo`) and, whether it only reads (`reads`, which keeps it out of the audit and lets `undo` pass over it, see "
    "`audit-lists-changing-commands`) and, for a command that only reads and answers with a list, the field of that list (`listing`), which makes `first` work for it. `Bank._checked` tests these "
    "in the order of `error-order`; only errors that come after `closed` are raised by the command itself. It also declares its names that may be `null` (`names_or_none`) and which accounts it takes money from, sets money of aside or changes otherwise (`changes`, refused with `not_allowed`, see `owner-permission`). A new command declares "
    "its fields instead of checking them on its own.",
)


@table.case()
def the_table_holds_the_commands(run):
    sys.path.insert(0, str(ROOT))
    from bank import COMMANDS

    assert {"open", "deposit", "withdraw", "balance"} <= set(COMMANDS)


@answers.case("set_limit")
def accepted_and_refused_limits(run):
    limit = {"do": "set_limit", "account": "ann", "limit": 3}
    commands = [limit, {"do": "open", "account": "ann"}, limit]
    assert run(commands) == [{"ok": False, "error": "unknown_account"}, {"ok": True}, {"ok": True, "before": 0}]


@order.case("set_limit")
def limit_errors_in_order(run):
    def limit(account, n):
        return {"do": "set_limit", "account": account, "limit": n}

    commands = [limit("bob", -1), limit("bob", 0), {"do": "open", "account": "ann"}, limit("ann", 5)]
    commands += [{"do": "withdraw", "account": "ann", "amount": 5}, {"do": "freeze", "account": "ann"}]
    commands += [limit("ann", -1), limit("ann", 4)]
    errors = [answer.get("error") for answer in run(commands)]
    assert errors == ["bad_amount", "unknown_account", None, None, None, None, "bad_amount", "insufficient"]


@unchanged.case("set_limit")
def a_refused_limit_leaves_the_limit(run):
    def limit(n):
        return {"do": "set_limit", "account": "ann", "limit": n}

    commands = [{"do": "open", "account": "ann"}, limit(10), {"do": "withdraw", "account": "ann", "amount": 8}]
    commands += [limit(7), limit(-1), limit(10), {"do": "history", "account": "ann"}]
    answers = run(commands)
    assert answers[-2] == {"ok": True, "before": 10}
    assert [entry["number"] for entry in answers[-1]["entries"]] == [1]


@answers.case("audit")
def accepted_and_refused_audits(run):
    assert run([{"do": "audit", "first": 0}, {"do": "audit"}]) == [{"ok": False, "error": "bad_amount"}, {"ok": True, "commands": []}]


order.exempt_command("audit", "only bad_amount for its `first` can refuse it")
unchanged.exempt_command("audit", "it only reads")


@answers.case("set_fee")
def accepted_and_refused_fees(run):
    assert run([fee("withdraw", -1), fee("audit", 1), fee("withdraw", 1)]) == [
        {"ok": False, "error": "bad_amount"},
        {"ok": False, "error": "unknown_command"},
        {"ok": True, "before": 0},
    ]


@order.case("set_fee")
def an_unknown_kind_comes_before_a_bad_rate(run):
    assert run([fee("close", -1), fee("transfer", -1)]) == [{"ok": False, "error": "unknown_command"}, {"ok": False, "error": "bad_amount"}]


@unchanged.case("set_fee")
def a_refused_fee_leaves_the_rate(run):
    assert run([fee("withdraw", 9), fee("withdraw", -1), fee("withdraw", 9)])[-1] == {"ok": True, "before": 9}

@answers.case("accounts", "total")
def accepted_and_refused_account_lists(run):
    assert run([{"do": "accounts", "first": 0}, {"do": "accounts"}, {"do": "total", "first": 0}]) == [
        {"ok": False, "error": "bad_amount"},
        {"ok": True, "accounts": [{"account": "bank", "balance": 0}]},
        {"ok": True, "total": 0},
    ]

order.exempt_command("accounts", "only bad_amount for its `first` can refuse it")
order.exempt_command("total", "nothing can refuse it")

for command in ("accounts", "total"):
    unchanged.exempt_command(command, "it only reads")


@answers.case("close")
def accepted_and_refused_closing(run):
    close = {"do": "close", "account": "ann"}
    commands = [close, {"do": "open", "account": "ann"}, close]
    assert run(commands) == [{"ok": False, "error": "unknown_account"}, {"ok": True}, {"ok": True}]


@order.case("close", "transfer", "open", "deposit")
def closing_errors_in_order(run):
    def on(do, account="ann", **more):
        return {"do": do, "account": account, **more}

    def move(source, target, amount=1):
        return {"do": "transfer", "from": source, "to": target, "amount": amount}

    commands = [on("open"), on("open", "bob"), on("close"), on("freeze", "bob"), on("freeze", "bank")]
    commands += [move("ann", "ann", 0), move("ann", "cat"), on("open"), on("close", "bank"), move("ann", "ann")]
    commands += [move("bob", "ann"), on("deposit", amount=1), on("close", "bob")]
    errors = [answer.get("error") for answer in run(commands)[5:]]
    assert errors == ["bad_amount", "unknown_account", "exists", "reserved", "same_account", "closed", "closed", None]


@order.case("close")
def a_frozen_account_with_money_is_not_empty(run):
    ann = {"account": "ann"}
    commands = [{"do": "open", **ann}, {"do": "deposit", "amount": 1, **ann}, {"do": "freeze", **ann}, {"do": "close", **ann}]
    assert run(commands)[-1] == {"ok": False, "error": "not_empty"}


@unchanged.case("close")
def a_refused_closing_leaves_the_account_open(run):
    ann = {"account": "ann"}
    commands = [{"do": "open", **ann}, {"do": "deposit", "amount": 2, **ann}, {"do": "close", **ann}]
    commands += [{"do": "deposit", "amount": 1, **ann}]
    assert run(commands)[-1] == {"ok": True, "balance": 3}


@answers.case("hold", "release", "capture", "holds", "available")
def accepted_and_refused_holds(run):
    ann = {"account": "ann"}
    commands = [{"do": "open", **ann}, {"do": "deposit", "amount": 5, **ann}, {"do": "hold", "amount": 6, **ann}]
    commands += [{"do": "hold", "amount": 2, **ann}, {"do": "hold", "amount": 1, **ann}, {"do": "holds", **ann}]
    commands += [{"do": "available", **ann}, {"do": "release", "hold": 2}, {"do": "capture", "hold": 2}]
    commands += [{"do": "capture", "hold": 1}]
    assert run(commands)[2:] == [
        {"ok": False, "error": "insufficient"},
        {"ok": True, "hold": 1},
        {"ok": True, "hold": 2},
        {"ok": True, "holds": [{"hold": 2, "amount": 1}, {"hold": 1, "amount": 2}]},
        {"ok": True, "available": 2},
        {"ok": True},
        {"ok": False, "error": "unknown_hold"},
        {"ok": True, "left": 3},
    ]


@order.case("hold")
def hold_errors_in_order(run):
    def hold(account, amount):
        return {"do": "hold", "account": account, "amount": amount}

    ann = {"account": "ann"}
    commands = [hold("bob", 0), hold("bob", 1), {"do": "open", **ann}, hold("ann", 1), {"do": "close", **ann}, hold("ann", 1)]
    errors = [answer.get("error") for answer in run(commands)]
    assert errors == ["bad_amount", "unknown_account", None, "insufficient", None, "closed"]


@order.case("capture")
def a_frozen_capture_of_an_ended_hold_is_unknown(run):
    ann = {"account": "ann"}
    capture = {"do": "capture", "hold": 1}
    commands = [{"do": "open", **ann}, {"do": "deposit", "amount": 1, **ann}, {"do": "hold", "amount": 1, **ann}]
    commands += [{"do": "freeze", **ann}, capture, {"do": "release", "hold": 1}, capture]
    assert [answer.get("error") for answer in run(commands)[4:]] == ["frozen", None, "unknown_hold"]


order.exempt_command("release", "only unknown_hold can refuse it")
order.exempt_command("holds", "only bad_amount for its `first`, unknown_account and closed can refuse it, as for every command")
order.exempt_command("available", "only unknown_account and closed can refuse it")


@unchanged.case("hold", "release", "capture")
def refused_hold_commands_change_nothing(run):
    ann = {"account": "ann"}
    capture = {"do": "capture", "hold": 1}
    commands = [{"do": "open", **ann}, {"do": "deposit", "amount": 5, **ann}, {"do": "hold", "amount": 6, **ann}]
    commands += [{"do": "hold", "amount": 5, **ann}, {"do": "freeze", **ann}, capture, {"do": "release", "hold": 2}]
    commands += [{"do": "holds", **ann}, {"do": "unfreeze", **ann}, capture, {"do": "history", **ann}]
    answers = run(commands)
    assert answers[3] == {"ok": True, "hold": 1}
    assert answers[7] == {"ok": True, "holds": [{"hold": 1, "amount": 5}]}
    assert [entry["number"] for entry in answers[-1]["entries"]] == [1, 2]


for command in ("holds", "available"):
    unchanged.exempt_command(command, "it only reads")


@answers.case("undo")
def accepted_and_refused_undos(run):
    undo = {"do": "undo"}
    assert run([undo, {"do": "open", "account": "ann"}, undo]) == [{"ok": False, "error": "nothing_to_undo"}, {"ok": True}, {"ok": True}]


@order.case("undo")
def nothing_to_undo_whatever_else_is_given(run):
    given = {"do": "undo", "account": "", "amount": 0, "first": 0, "hold": 9}
    assert run([given]) == [{"ok": False, "error": "nothing_to_undo"}]


@unchanged.case("undo")
def a_refused_undo_changes_nothing(run):
    commands = [{"do": "undo"}, {"do": "open", "account": "ann"}, {"do": "deposit", "account": "ann", "amount": 1}]
    commands += [{"do": "history", "account": "ann"}, {"do": "audit"}]
    assert run(commands)[-2:] == [
        {"ok": True, "entries": [{"number": 1, "kind": "deposit", "amount": 1, "balance": 1, "day": 1}]},
        {"ok": True, "commands": ["open", "deposit"]},
    ]


def batch(*commands):
    return {"do": "batch", "commands": list(commands)}


@answers.case("batch")
def accepted_and_refused_batches(run):
    ann = {"do": "open", "account": "ann"}
    assert run([batch(ann), batch(ann), batch({"do": "undo"})]) == [
        {"ok": True, "results": [{"ok": True}]},
        {"ok": False, "error": "exists", "at": 0},
        {"ok": False, "error": "bad_command"},
    ]


@order.case("batch")
def bad_command_comes_before_what_the_commands_would_get(run):
    bad = {"do": "deposit", "account": "bob", "amount": 0}
    assert run([batch(bad, {"do": "undo"}), batch(bad)]) == [
        {"ok": False, "error": "bad_command"},
        {"ok": False, "error": "bad_amount", "at": 0},
    ]


@unchanged.case("batch")
def a_refused_batch_changes_nothing(run):
    pay = {"do": "deposit", "account": "ann", "amount": 1}
    commands = [{"do": "open", "account": "ann"}, batch(pay, {**pay, "amount": 0}), {"do": "history", "account": "ann"}]
    assert run(commands)[-1] == {"ok": True, "entries": []}


def interest(rate):
    return {"do": "interest", "rate": rate}


def paid(cents):
    return {"ok": True, "paid": cents, "left": None}


@answers.case("interest")
def accepted_and_refused_interest(run):
    assert run([interest(0), interest(1)]) == [{"ok": False, "error": "bad_amount"}, paid(0)]


@order.case("interest")
def bad_rate_comes_before_a_frozen_bank(run):
    commands = [{"do": "open", "account": "ann"}, {"do": "deposit", "account": "ann", "amount": 200}] + [{"do": "freeze", "account": "bank"}, interest(0), interest(100)]
    assert [answer["error"] for answer in run(commands)[-2:]] == ["bad_amount", "frozen"]


@unchanged.case("interest")
def refused_interest_changes_nothing(run):
    commands = [{"do": "open", "account": "ann"}, {"do": "deposit", "account": "ann", "amount": 200}] + [{"do": "freeze", "account": "bank"}, interest(100), {"do": "history", "account": "ann"}]
    assert run(commands)[-1] == {"ok": True, "entries": [{"number": 1, "kind": "deposit", "amount": 200, "balance": 200, "day": 1}]}


def daily(amount, account="ann"):
    return {"do": "set_daily_limit", "account": account, "amount": amount}


@answers.case("set_daily_limit", "next_day")
def accepted_and_refused_daily_limits_and_days(run):
    commands = [daily(1), {"do": "open", "account": "ann"}, daily(1), {"do": "next_day"}]
    commands += [{"do": "deposit", "account": "ann", "amount": 5}, {"do": "withdraw", "account": "ann", "amount": 2}]
    answers = run(commands)
    assert [answers[i] for i in (0, 2, 3, 5)] == [
        {"ok": False, "error": "unknown_account"},
        {"ok": True, "before": None},
        {"ok": True, "day": 2, "failed": []},
        {"ok": False, "error": "over_daily_limit"},
    ]


@order.case("set_daily_limit")
def daily_limit_errors_in_order(run):
    commands = [daily(-1, "bank"), daily(-1, "bob"), daily(1, "bob"), daily(1, "bank")]
    errors = [answer["error"] for answer in run(commands)]
    assert errors == ["bad_amount", "bad_amount", "unknown_account", "reserved"]


@order.case("withdraw", "transfer", "capture")
def over_daily_limit_comes_after_frozen_and_before_insufficient(run):
    ann = {"account": "ann"}
    take = {"do": "withdraw", "amount": 9, **ann}
    move = {"do": "transfer", "from": "ann", "to": "bob", "amount": 9}
    capture = {"do": "capture", "hold": 1}
    commands = [{"do": "open", **ann}, {"do": "open", "account": "bob"}, {"do": "deposit", "amount": 2, **ann}]
    commands += [{"do": "hold", "amount": 2, **ann}, daily(1), take, move, capture]
    commands += [{"do": "freeze", **ann}, take, move, capture]
    errors = [answer["error"] for answer in run(commands) if not answer["ok"]]
    assert errors == ["over_daily_limit"] * 3 + ["frozen"] * 3


order.exempt_command("next_day", "nothing can refuse it")


@unchanged.case("set_daily_limit", "capture")
def refused_daily_limit_commands_change_nothing(run):
    ann = {"account": "ann"}
    commands = [{"do": "open", **ann}, {"do": "deposit", "amount": 5, **ann}, {"do": "hold", "amount": 5, **ann}]
    commands += [daily(4), daily(-1), {"do": "capture", "hold": 1}, {"do": "holds", **ann}, daily(4), {"do": "history", **ann}]
    answers = run(commands)
    assert answers[-3] == {"ok": True, "holds": [{"hold": 1, "amount": 5}]}
    assert answers[-2] == {"ok": True, "before": 4}
    assert [entry["number"] for entry in answers[-1]["entries"]] == [1]


unchanged.exempt_command("next_day", "nothing can refuse it")


def plan(amount, source="ann", target="bob", day=2):
    return {"do": "schedule", "from": source, "to": target, "amount": amount, "day": day}


def cancel(number):
    return {"do": "cancel_payment", "payment": number}


@answers.case("schedule", "cancel_payment", "payments", "next_day")
def accepted_and_refused_payments(run):
    ann = [{"do": "open", "account": "ann"}, {"do": "open", "account": "bob"}]
    commands = ann + [plan(1, day=1), plan(1), cancel(2), {"do": "payments", "first": 0}, {"do": "payments"}]
    commands += [cancel(1), {"do": "payments"}, plan(1), {"do": "next_day"}]
    assert run(commands)[2:] == [
        {"ok": False, "error": "bad_day"},
        {"ok": True, "payment": 1},
        {"ok": False, "error": "unknown_payment"},
        {"ok": False, "error": "bad_amount"},
        {"ok": True, "payments": [{"payment": 1, "from": "ann", "to": "bob", "amount": 1, "day": 2}]},
        {"ok": True},
        {"ok": True, "payments": []},
        {"ok": True, "payment": 2},
        {"ok": True, "day": 2, "failed": [{"payment": 2, "error": "insufficient"}]},
    ]


@order.case("schedule", "cancel_payment")
def payment_errors_in_order(run):
    def on(do, account="ann"):
        return {"do": do, "account": account}

    commands = [plan(0, "cat", "cat", day=1), plan(1, "cat", "cat", day=1), plan(1, "cat", "cat"), on("open")]
    commands += [plan(1, "ann", "ann"), on("open", "bob"), on("close"), plan(1), plan(1, "ann", "ann"), cancel(1)]
    errors = [answer["error"] for answer in run(commands) if not answer["ok"]]
    assert errors == ["bad_amount", "bad_day", "unknown_account", "same_account", "closed", "same_account", "unknown_payment"]


order.exempt_command("payments", "only bad_amount for its `first` can refuse it")


@unchanged.case("schedule", "cancel_payment")
def refused_payment_commands_change_nothing(run):
    opened = [{"do": "open", "account": "ann"}, {"do": "open", "account": "bob"}]
    commands = opened + [plan(0), plan(1, day=1), plan(1, target="cat"), plan(1), cancel(2), {"do": "payments"}]
    answers = run(commands)
    assert answers[5] == {"ok": True, "payment": 1}
    assert [each["payment"] for each in answers[-1]["payments"]] == [1]


unchanged.exempt_command("payments", "it only reads")


def rename(name="anna", account="ann"):
    return {"do": "rename", "account": account, "name": name}




@answers.case("rename")
def accepted_and_refused_renaming(run):
    commands = [rename(), {"do": "open", "account": "ann"}, rename()]
    assert run(commands) == [{"ok": False, "error": "unknown_account"}, {"ok": True}, {"ok": True}]


@order.case("rename")
def renaming_errors_in_order(run):
    def on(do, account):
        return {"do": do, "account": account}

    commands = [on("open", "ann"), on("open", "cat"), on("close", "cat")]
    commands += [rename("", "bob"), rename("ann", "bob"), rename("bank", "bank"), rename("new", "bank")]
    commands += [rename("ann", "cat"), rename("cat", "cat"), rename("new", "cat")]
    errors = [answer["error"] for answer in run(commands)[3:]]
    assert errors == ["bad_name", "unknown_account", "exists", "reserved", "exists", "exists", "closed"]


@unchanged.case("rename")
def a_refused_renaming_leaves_both_accounts(run):
    commands = [{"do": "open", "account": "ann"}, {"do": "open", "account": "bob"}, {"do": "deposit", "account": "ann", "amount": 5}]
    commands += [rename("bob"), rename("ann"), rename(""), {"do": "accounts"}]
    assert run(commands)[-1]["accounts"][1:] == [{"account": "ann", "balance": 5}, {"account": "bob", "balance": 0}]


def owner_of_ann(owner, **more):
    return {"do": "set_owner", "account": "ann", "owner": owner, **more}


@answers.case("set_owner")
def accepted_and_refused_owners(run):
    commands = [owner_of_ann("Bo"), {"do": "open", "account": "ann"}, owner_of_ann("Bo"), owner_of_ann("Cy")]
    assert run(commands) == [
        {"ok": False, "error": "unknown_account"}, {"ok": True}, {"ok": True, "before": None},
        {"ok": False, "error": "not_allowed"},
    ]


@order.case("set_owner", "close", "withdraw", "transfer")
def not_allowed_comes_after_closed_and_before_the_rest(run):
    opening = [{"do": "open", "account": name} for name in ("ann", "bob")]
    take = {"do": "withdraw", "account": "ann", "amount": 1}
    move = {"do": "transfer", "from": "ann", "to": "bob", "amount": 1}
    commands = opening + [owner_of_ann("Bo"), take, {"do": "freeze", "account": "ann", "by": "Bo"}, take]
    commands += [{"do": "close", "account": "bob"}, move, owner_of_ann(""), {**take, "amount": 0}]
    errors = [answer.get("error") for answer in run(commands)[3:]]
    assert errors == ["not_allowed", None, "not_allowed", None, "closed", "bad_name", "bad_amount"]
    full = opening + [{"do": "deposit", "account": "ann", "amount": 1}, owner_of_ann("Bo"), {"do": "close", "account": "ann"}]
    assert run(full)[-1] == {"ok": False, "error": "not_allowed"}


@unchanged.case("set_owner")
def a_refused_owner_leaves_the_owner(run):
    commands = [{"do": "open", "account": "ann"}, owner_of_ann("Bo"), owner_of_ann("Cy"), owner_of_ann("", by="Bo")]
    assert run(commands + [owner_of_ann("Bo", by="Bo"), {"do": "audit"}])[-2:] == [
        {"ok": True, "before": "Bo"}, {"ok": True, "commands": ["open", "set_owner", "set_owner"]},
    ]


def minimum(amount, account="ann", **more):
    return {"do": "set_minimum", "account": account, "amount": amount, **more}


@answers.case("set_minimum")
def accepted_and_refused_minimums(run):
    answers = run([{"do": "open", "account": "ann"}, minimum(0), minimum(1)])
    assert answers[1:] == [{"ok": True, "before": 0}, {"ok": False, "error": "insufficient"}]


@order.case("set_minimum")
def minimum_errors_in_order(run):
    commands = [minimum(-1, "bob"), minimum(1, "bob"), minimum(1, "bank", by="x"), {"do": "open", "account": "ann"}, minimum(1)]
    errors = [answer.get("error") for answer in run(commands)]
    assert errors == ["bad_amount", "unknown_account", "reserved", None, "insufficient"]


@unchanged.case("set_minimum")
def a_refused_minimum_leaves_the_minimum(run):
    commands = [{"do": "open", "account": "ann"}, {"do": "deposit", "account": "ann", "amount": 5}, minimum(3), minimum(6), minimum(3)]
    assert run(commands)[-1] == {"ok": True, "before": 3}


def split(amount, *parts, source="ann", **more):
    to = [{"account": name, "weight": weight} for name, weight in parts]
    return {"do": "split", "from": source, "to": to, "amount": amount, **more}


@answers.case("split")
def accepted_and_refused_splits(run):
    commands = [{"do": "open", "account": "ann"}, {"do": "open", "account": "bob"}, {"do": "deposit", "account": "ann", "amount": 3}]
    assert run(commands + [split(2, ("bob", 1))] * 2)[3:] == [{"ok": True, "shares": [2], "left": 1}, {"ok": False, "error": "insufficient"}]


@order.case("split")
def split_errors_in_order(run):
    commands = [split(0, source="bob"), split(0, ("bob", 1)), split(1, ("bob", 0)), split(1, ("bob", 1))]
    commands += [{"do": "open", "account": "ann"}, split(1, ("ann", 1), ("cat", 1)), split(1, ("ann", 1))]
    commands += [{"do": "freeze", "account": "ann"}, {"do": "open", "account": "bob"}, split(1, ("bob", 1))]
    errors = [answer.get("error") for answer in run(commands)]
    assert errors == [
        "bad_command", "bad_amount", "bad_amount", "unknown_account", None, "unknown_account", "same_account", None, None, "frozen",
    ]


@unchanged.case("split")
def a_refused_split_pays_nobody(run):
    commands = [{"do": "open", "account": "ann"}, {"do": "open", "account": "bob"}, {"do": "deposit", "account": "ann", "amount": 5}]
    commands += [split(6, ("bob", 1)), split(1, ("bob", 1), ("cat", 1)), {"do": "balance", "account": "ann"}, {"do": "history", "account": "bob"}]
    assert run(commands)[-2:] == [{"ok": True, "balance": 5}, {"ok": True, "entries": []}]


unchanged.exempt_command("summary", "it only reads")


@answers.case("summary")
def accepted_and_refused_summaries(run):
    bank = {"account": "bank", "start": 0, "in": 0, "out": 0, "fees": 0, "end": 0}
    assert run([{"do": "summary", "day": 1}, {"do": "summary", "day": 2}]) == [
        {"ok": True, "accounts": [bank]},
        {"ok": False, "error": "bad_day"},
    ]


@order.case("summary")
def bad_amount_comes_before_bad_day(run):
    assert run([{"do": "summary", "day": 0, "first": 0}]) == [{"ok": False, "error": "bad_amount"}]
