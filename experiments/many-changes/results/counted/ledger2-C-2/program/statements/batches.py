from kit import standing, statement

OPEN = {"do": "open", "account": "ann"}
BOB = {"do": "open", "account": "bob"}
DEPOSIT = {"do": "deposit", "account": "ann", "amount": 500}
WITHDRAW = {"do": "withdraw", "account": "ann", "amount": 200}
MOVE = {"do": "transfer", "from": "ann", "to": "bob", "amount": 100}
HOLD = {"do": "hold", "account": "ann", "amount": 100}
BALANCE = {"do": "balance", "account": "ann"}
HISTORY = {"do": "history", "account": "ann"}
AUDIT = {"do": "audit"}
UNDO = {"do": "undo"}
DONE = {"ok": True}
BAD = {"ok": False, "error": "bad_command"}


def batch(*commands):
    return {"do": "batch", "commands": list(commands)}


batching = statement(
    "batch",
    "`batch` runs the commands in the list `commands`, each an object as it would be given alone, one after the other, "
    "each seeing what those before it did, and answers `results`, the list of their answers in the same order, each "
    "exactly as that command answers alone (with `ok` true). When one of them is refused, the whole batch is refused and "
    "changes nothing (no balance, entry, setting or number given out), the later ones are not run, and the answer is "
    "exactly `ok` false, `error`, the code of that command, and `at`, its position in `commands`, counted from 0. A "
    "batch is one command: `audit` lists it once as `batch` and none of the commands in it (an `audit` inside it does "
    "not yet see the batch), and one `undo` takes all of it back. This holds for every accepted batch, also an empty "
    "one and one whose commands only read. The entries of the history are those of the commands in it, with their "
    "kinds and numbers as if they had been given alone. Design: `commands.Session` carries it out and, to refuse it, "
    "builds the bank anew from the commands accepted before.",
)


@batching.case()
def answers_the_answers_in_order(run):
    got = run([batch(OPEN, BOB, DEPOSIT, MOVE, BALANCE), batch()])
    assert got == [{"ok": True, "results": [DONE, DONE, {"ok": True, "balance": 500}, {"ok": True, "left": 400},
                                            {"ok": True, "balance": 400}]},
                   {"ok": True, "results": []}]


@batching.case()
def one_refusal_refuses_all_and_says_where(run):
    fee = {"do": "set_fee", "kind": "withdraw", "rate": 1000}
    failing = batch(BOB, DEPOSIT, HOLD, fee, {**WITHDRAW, "amount": 10**6}, {"do": "steal"})
    got = run([OPEN, failing, BALANCE, HISTORY, AUDIT, BOB, HOLD, DEPOSIT, HOLD, fee, HISTORY])
    assert got[1] == {"ok": False, "error": "insufficient", "at": 4}
    assert got[2:6] == [{"ok": True, "balance": 0}, {"ok": True, "entries": []},
                        {"ok": True, "commands": ["open"]}, DONE]
    assert got[6] == {"ok": False, "error": "insufficient"}
    assert got[8:10] == [{"ok": True, "hold": 1}, {"ok": True, "before": 0}]
    assert got[10]["entries"] == [{"number": 1, "kind": "deposit", "amount": 500, "balance": 500, "day": 1}]


@batching.case()
def the_first_command_is_at_zero(run):
    assert run([batch({"do": "steal"})]) == [{"ok": False, "error": "unknown_command", "at": 0}]
    assert run([batch(BALANCE, OPEN)]) == [{"ok": False, "error": "unknown_account", "at": 0}]


@batching.case()
def it_is_one_command_for_audit_and_undo(run):
    got = run([OPEN, batch(BOB, DEPOSIT, MOVE, AUDIT), HISTORY, AUDIT, UNDO, AUDIT, BALANCE, HISTORY,
               batch(BALANCE), batch(), AUDIT])
    assert got[1]["results"][3] == {"ok": True, "commands": ["open"]}
    assert [e["kind"] for e in got[2]["entries"]] == ["deposit", "transfer"]
    assert got[3] == {"ok": True, "commands": ["open", "batch"]}
    assert got[4:8] == [DONE, {"ok": True, "commands": ["open"]}, {"ok": True, "balance": 0},
                        {"ok": True, "entries": []}]
    assert got[10] == {"ok": True, "commands": ["open", "batch", "batch"]}


@batching.case()
def a_refused_batch_leaves_earlier_batches(run):
    got = run([batch(OPEN, DEPOSIT), batch(WITHDRAW, OPEN), BALANCE, UNDO, BALANCE])
    assert got[1:] == [{"ok": False, "error": "exists", "at": 1}, {"ok": True, "balance": 500}, DONE,
                       {"ok": False, "error": "unknown_account"}]


nesting = statement(
    "bad_command",
    "A batch whose `commands` contain a `batch` or an `undo`, at any position, is refused as a whole with "
    "`bad_command`, without `at`: none of its commands is run or judged, so it does not matter whether one before "
    "would be refused or whether there is anything to undo. It changes nothing.",
)


@nesting.case()
def batch_and_undo_cannot_be_inside(run):
    got = run([batch(UNDO), batch(batch()), OPEN, batch(DEPOSIT, UNDO), batch(BALANCE, {"do": "steal"}, batch(OPEN)),
               BALANCE, AUDIT])
    assert [got[0], got[1], got[3], got[4]] == [BAD] * 4
    assert got[5:] == [{"ok": True, "balance": 0}, {"ok": True, "commands": ["open"]}]


batchable = standing(
    "batchable",
    "Every command but `batch` and `undo` can be given in a `batch`, and does there what it does alone; a refused batch "
    "takes back all it did (see `batch`). A command added later can be given in a batch too, unless it concerns other "
    "commands as these two do: those are listed in `commands.NOT_IN_A_BATCH`.",
)


def same_in_a_batch(run, command, *before):
    look = [{"do": "accounts"}, AUDIT, BALANCE, HISTORY]
    alone = run([*before, command, BALANCE, HISTORY])
    got = run([*before, batch(command), BALANCE, HISTORY])
    assert alone[len(before)]["ok"]
    assert got[len(before)] == {"ok": True, "results": [alone[len(before)]]}
    assert got[len(before) + 1:] == alone[len(before) + 1:]
    failed = run([*before, batch(command, {"do": "steal"}), *look])
    assert failed[len(before)] == {"ok": False, "error": "unknown_command", "at": 1}
    assert failed[len(before) + 1:] == run([*before, *look])[len(before):]


@batchable.case("open")
def open_in_a_batch(run):
    same_in_a_batch(run, BOB, OPEN)


@batchable.case("deposit", "withdraw", "transfer", "close")
def money_commands_in_a_batch(run):
    same_in_a_batch(run, DEPOSIT, OPEN)
    same_in_a_batch(run, WITHDRAW, OPEN, DEPOSIT)
    same_in_a_batch(run, MOVE, OPEN, BOB, DEPOSIT)
    same_in_a_batch(run, {"do": "close", "account": "ann"}, OPEN)


@batchable.case("freeze", "unfreeze", "set_limit", "set_fee")
def settings_in_a_batch(run):
    for command in [{"do": "freeze", "account": "ann"}, {"do": "unfreeze", "account": "ann"},
                    {"do": "set_limit", "account": "ann", "limit": 5},
                    {"do": "set_fee", "kind": "withdraw", "rate": 5}]:
        same_in_a_batch(run, command, OPEN)


@batchable.case("hold", "release", "capture")
def hold_changes_in_a_batch(run):
    same_in_a_batch(run, HOLD, OPEN, DEPOSIT)
    for do in ["release", "capture"]:
        same_in_a_batch(run, {"do": do, "hold": 1}, OPEN, DEPOSIT, HOLD)


@batchable.case("balance", "history", "holds", "available", "accounts", "total", "audit")
def reading_in_a_batch(run):
    for do in ["balance", "history", "holds", "available", "accounts", "total", "audit"]:
        same_in_a_batch(run, {"do": do, "account": "ann"}, OPEN, DEPOSIT, HOLD)


batchable.exempt_command("batch", "a batch cannot contain a batch (see `bad_command`)")
batchable.exempt_command("undo", "a batch cannot contain it (see `bad_command`)")


@batchable.case("interest")
def interest_in_a_batch(run):
    same_in_a_batch(run, {"do": "interest", "rate": 1000}, OPEN, DEPOSIT)


@batchable.case("next_day", "set_daily_limit")
def days_and_daily_limits_in_a_batch(run):
    same_in_a_batch(run, {"do": "next_day"}, OPEN, DEPOSIT)
    same_in_a_batch(run, {"do": "set_daily_limit", "account": "ann", "amount": 5}, OPEN)


@batchable.case("schedule", "cancel_payment", "payments", "next_day")
def payments_in_a_batch(run):
    plan = {"do": "schedule", "from": "ann", "to": "bob", "amount": 100, "day": 2}
    same_in_a_batch(run, plan, OPEN, BOB, DEPOSIT)
    same_in_a_batch(run, {"do": "cancel_payment", "payment": 1}, OPEN, BOB, DEPOSIT, plan)
    same_in_a_batch(run, {"do": "payments"}, OPEN, BOB, DEPOSIT, plan)
    same_in_a_batch(run, {"do": "next_day"}, OPEN, BOB, DEPOSIT, plan, {**plan, "amount": 1000})


@batchable.case("rename")
def rename_in_a_batch(run):
    same_in_a_batch(run, {"do": "rename", "account": "ann", "name": "anna"}, OPEN, DEPOSIT)


@batchable.case("set_owner")
def set_owner_in_a_batch(run):
    same_in_a_batch(run, {"do": "set_owner", "account": "ann", "owner": "Cy"}, OPEN)


@batchable.case("set_minimum")
def set_minimum_in_a_batch(run):
    same_in_a_batch(run, {"do": "set_minimum", "account": "ann", "amount": 5}, OPEN, DEPOSIT)


SPLIT = {"do": "split", "from": "ann", "to": [{"account": "bob", "weight": 1}], "amount": 100}


@batchable.case("split")
def split_in_a_batch(run):
    same_in_a_batch(run, SPLIT, OPEN, BOB, DEPOSIT)


@batchable.case("summary", "batch")
def summary_in_a_batch_sees_what_was_done_before_it(run):
    ask = {"do": "summary", "day": 1}
    give = [{"do": "open", "account": "ann"}, {"do": "deposit", "account": "ann", "amount": 5}]
    alone = run([*give, ask])[-1]
    assert run([{"do": "batch", "commands": [*give, ask]}])[-1]["results"][-1] == alone
