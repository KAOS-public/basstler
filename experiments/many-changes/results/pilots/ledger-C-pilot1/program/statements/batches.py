from kit import statement

OPEN = {"do": "open", "account": "ann"}
OPEN_BOB = {"do": "open", "account": "bob"}
BALANCE = {"do": "balance", "account": "ann"}
AUDIT = {"do": "audit"}
UNDO = {"do": "undo"}
OK = {"ok": True}


def money(do, amount, account="ann"):
    return {"do": do, "account": account, "amount": amount}


def batch(*commands):
    return {"do": "batch", "commands": list(commands)}


def refused(error):
    return {"ok": False, "error": error}


def refused_at(error, position):
    return {"ok": False, "error": error, "at": position}


batching = statement(
    "batching",
    "`batch` with `commands`, a list of command objects, carries them out in order, each seeing what the earlier ones "
    "did, and answers `results`: the list of their answers, each exactly as if the command had been given alone. An "
    "empty list is accepted and answers an empty list. An `audit` inside a batch does not yet list that batch.",
)


@batching.case()
def the_commands_run_in_order_and_each_answers(run):
    transfer = {"do": "transfer", "from": "ann", "to": "bob", "amount": 3}
    commands = [OPEN, batch(OPEN_BOB, money("deposit", 5), transfer, BALANCE, money("hold", 2), AUDIT), batch()]
    assert run(commands)[1:] == [
        {"ok": True, "results": [OK, {"ok": True, "balance": 5}, OK, {"ok": True, "balance": 2},
                                 {"ok": True, "hold": 1}, {"ok": True, "commands": ["open"]}]},
        {"ok": True, "results": []}]


batch_refused = statement(
    "batch_refused",
    "When a command of a `batch` is refused, the whole batch is refused and changes nothing, also none of what the "
    "earlier commands in it did: no account, balance, history, limit, fee, hold, freezing, closing, audit entry, and "
    "not the next number of an entry or a hold. The later commands are not carried out. The answer is exactly "
    "`ok` false, `error` (the code of the refused command, also `unknown_command`) and `at`, its position in "
    "`commands`, starting at 0.",
)


@batch_refused.case()
def the_first_refusal_is_answered_with_its_position(run):
    commands = [OPEN, batch(money("withdraw", 1), OPEN), batch(money("deposit", 1), {"do": "steal"}, OPEN),
                batch(BALANCE, money("deposit", 0), money("withdraw", 9)), BALANCE]
    assert run(commands)[1:] == [
        refused_at("insufficient", 0), refused_at("unknown_command", 1), refused_at("bad_amount", 1),
        {"ok": True, "balance": 0}]


@batch_refused.case()
def nothing_of_a_refused_batch_stays(run):
    setup = [OPEN, money("deposit", 10), money("hold", 1)]
    changes = [OPEN_BOB, money("deposit", 5), money("hold", 2), {"do": "release", "hold": 1},
               {"do": "set_limit", "account": "ann", "limit": 9}, {"do": "set_fee", "kind": "withdraw", "amount": 4},
               {"do": "freeze", "account": "ann"}, {"do": "close", "account": "bob"}]
    probes = [AUDIT, {"do": "accounts"}, {"do": "history", "account": "ann"}, {"do": "available", "account": "ann"},
              money("withdraw", 1), OPEN_BOB, money("hold", 1), {"do": "history", "account": "ann"}, UNDO, BALANCE]
    never = run([*setup, *probes])
    after = run([*setup, batch(*changes, {"do": "open", "account": "bank"}), *probes])
    assert after[len(setup)] == refused_at("exists", len(changes))
    assert after[len(setup) + 1:] == never[len(setup):]


one_command = statement(
    "batch_is_one_command",
    "An accepted `batch` is one command: `audit` lists it once as `batch`, and one `undo` takes all of it back. This "
    "holds for every accepted batch, also an empty one or one of commands that only read.",
)


@one_command.case()
def one_undo_takes_back_all_of_it(run):
    commands = [OPEN, batch(money("deposit", 5), money("deposit", 2)), AUDIT, UNDO, BALANCE, AUDIT]
    assert run(commands)[2:] == [
        {"ok": True, "commands": ["open", "batch"]}, OK, {"ok": True, "balance": 0}, {"ok": True, "commands": ["open"]}]


@one_command.case()
def a_batch_that_only_reads_is_listed_and_taken_back(run):
    commands = [OPEN, batch(BALANCE), batch(), AUDIT, UNDO, UNDO, BALANCE]
    assert run(commands)[3:] == [
        {"ok": True, "commands": ["open", "batch", "batch"]}, OK, OK, {"ok": True, "balance": 0}]


bad_command = statement(
    "bad_command",
    "A `batch` whose `commands` contain one with `do` `batch` or `undo`, at any position, is refused as a whole with "
    "`bad_command`, without `at`, before any command in it is looked at.",
)


@bad_command.case()
def batches_and_undos_cannot_be_inside(run):
    commands = [OPEN, batch(UNDO), batch(batch()), batch(money("deposit", 5), UNDO),
                batch(money("withdraw", 5), {"do": "steal"}, batch()), BALANCE, AUDIT]
    assert run(commands)[1:] == [
        *[refused("bad_command")] * 4, {"ok": True, "balance": 0}, {"ok": True, "commands": ["open"]}]
