from kit import standing, statement

UNDO = {"do": "undo"}
OK = {"ok": True}
NOTHING = {"ok": False, "error": "nothing_to_undo"}


def on(do, account="ann", **fields):
    return {"do": do, "account": account, **fields}


def transfer(amount):
    return {"do": "transfer", "from": "ann", "to": "bob", "amount": amount}


def set_fee(amount):
    return {"do": "set_fee", "kind": "withdraw", "amount": amount}


# every part of the state, so that any trace a command left behind shows in what follows
SETUP = [on("open"), on("open", "bob"), on("deposit", amount=100), on("set_limit", limit=10), set_fee(2),
         on("hold", amount=20)]
PROBES = [{"do": "audit"}, {"do": "accounts"}, {"do": "total"},
          *[on(do, name) for do in ("history", "balance", "available") for name in ("ann", "bob", "bank", "cid")],
          on("hold", amount=1), {"do": "release", "hold": 2}, on("withdraw", amount=1), on("deposit", "bob", amount=1),
          on("history"), on("open", "cid")]


def assert_as_never_given(run, command, before=()):
    start = [*SETUP, *before]
    never = run([*start, *PROBES])
    undone = run([*start, command, UNDO, *PROBES])
    assert undone[len(start)]["ok"], "the command to take back must be accepted"
    assert undone[len(start) + 1] == OK
    assert undone[len(start) + 2:] == never[len(start):]


undoing = statement(
    "undoing",
    "`undo`, which needs no field besides `do`, takes back the last accepted command that does not only read and has "
    "not been taken back yet, and answers `{\"ok\": true}`. Commands that only read and refused commands in between are "
    "passed over. It can be repeated to go further back, to the very start of the program. `undo` itself cannot be "
    "taken back. `session.Session` does this for every command, by giving a new bank all remaining commands again.",
)


@undoing.case()
def repeating_goes_back_to_the_very_start(run):
    commands = [on("open"), on("deposit", amount=5), on("deposit", amount=7), UNDO, on("balance"), UNDO,
                on("balance"), UNDO, on("balance"), UNDO, {"do": "accounts"}]
    assert run(commands)[3:] == [
        OK, {"ok": True, "balance": 5}, OK, {"ok": True, "balance": 0}, OK,
        {"ok": False, "error": "unknown_account"}, NOTHING, {"ok": True, "accounts": [{"account": "bank", "balance": 0}]}]


@undoing.case()
def reading_and_refused_commands_are_passed_over(run):
    commands = [on("open"), on("deposit", amount=5), on("balance"), on("withdraw", amount=50), {"do": "audit"}, UNDO,
                on("balance")]
    assert run(commands)[-2:] == [OK, {"ok": True, "balance": 0}]


@undoing.case()
def new_commands_after_an_undo_are_taken_back_first(run):
    commands = [on("open"), on("deposit", amount=5), UNDO, on("deposit", amount=3), on("deposit", amount=1), UNDO,
                on("balance"), UNDO, on("balance"), UNDO, UNDO]
    answers = run(commands)
    assert [answers[6], answers[8]] == [{"ok": True, "balance": 3}, {"ok": True, "balance": 0}]
    assert answers[-2:] == [OK, NOTHING]


nothing_to_undo = statement(
    "nothing_to_undo",
    "An `undo` when every accepted command that does not only read has been taken back, or there was none, is refused "
    "with `nothing_to_undo`.",
)


@nothing_to_undo.case()
def a_new_start_has_nothing_to_undo(run):
    commands = [UNDO, {"do": "total"}, on("balance", "bank"), on("balance"), UNDO]
    answers = run(commands)
    assert [answers[0], answers[-1]] == [NOTHING, NOTHING]


as_never_given = standing(
    "as_never_given",
    "After `undo`, everything is exactly as if the command it took back had never been given: all balances, histories, "
    "limits, fees, holds, frozen and closed accounts, the audit, all later answers and the numbers that are given out "
    "next (of entries and of holds). Commands that only read are never the ones taken back.",
)


@as_never_given.case("open")
def an_opening(run):
    assert_as_never_given(run, on("open", "cid"))


@as_never_given.case("deposit", "withdraw", "transfer")
def a_movement_of_money_with_its_fee(run):
    for command in (on("deposit", amount=5), on("withdraw", amount=5), transfer(5)):
        assert_as_never_given(run, command)


@as_never_given.case("set_limit", "set_fee")
def a_new_limit_or_fee(run):
    assert_as_never_given(run, on("set_limit", limit=500))
    assert_as_never_given(run, set_fee(9))


@as_never_given.case("freeze", "unfreeze")
def freezing_and_unfreezing_also_without_effect(run):
    freeze, unfreeze = on("freeze"), on("unfreeze")
    for command, before in ((freeze, []), (freeze, [freeze]), (unfreeze, [freeze]), (unfreeze, [])):
        assert_as_never_given(run, command, before)


@as_never_given.case("close")
def a_closing(run):
    assert_as_never_given(run, on("close", "bob"))


@as_never_given.case("hold", "release", "capture")
def making_and_ending_a_hold(run):
    for command in (on("hold", amount=5), {"do": "release", "hold": 1}, {"do": "capture", "hold": 1}):
        assert_as_never_given(run, command)


@as_never_given.case("balance", "history", "audit", "accounts", "total", "available")
def reading_is_never_what_is_taken_back(run):
    reads = [on("balance"), on("history"), {"do": "audit"}, {"do": "accounts"}, {"do": "total"}, on("available")]
    commands = [on("open"), *reads, UNDO, on("balance")]
    assert run(commands)[-2:] == [OK, {"ok": False, "error": "unknown_account"}]


@as_never_given.case("undo")
def an_undo_is_not_taken_back_by_the_next(run):
    commands = [on("open"), on("open", "bob"), UNDO, UNDO, on("balance"), on("balance", "bob")]
    assert run(commands)[2:] == [OK, OK] + [{"ok": False, "error": "unknown_account"}] * 2


@as_never_given.case("batch")
def a_whole_batch(run):
    commands = [on("open", "cid"), on("deposit", amount=5), on("hold", amount=5), {"do": "release", "hold": 1},
                set_fee(9), on("freeze")]
    assert_as_never_given(run, {"do": "batch", "commands": commands})


@as_never_given.case("interest")
def paying_interest(run):
    assert_as_never_given(run, {"do": "interest", "rate": 1000})
