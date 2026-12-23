import pytest

from bank import Bank
from commands import HANDLERS, answer, only_reads


def ok(**fields):
    return {"ok": True, **fields}


def refused(code):
    return {"ok": False, "error": code}


def new_run():
    bank = Bank()
    return lambda do, **fields: answer(bank, {"do": do, **fields})


@pytest.fixture
def run():
    return new_run()


# Every command that changes something, undo aside, has to appear here.
SCRIPT = [
    {"do": "open", "account": " ann "},
    {"do": "open", "account": "bob"},
    {"do": "deposit", "account": "ann", "amount": 500},
    {"do": "set_fee", "kind": "withdraw", "rate": 100},
    {"do": "set_fee", "kind": "transfer", "rate": 200},
    {"do": "set_limit", "account": "bob", "limit": 50},
    {"do": "withdraw", "account": "ann", "amount": 100},
    {"do": "transfer", "from": "ann", "to": "bob", "amount": 100},
    {
        "do": "split",
        "from": "ann",
        "to": [{"account": "bob", "weight": 2}, {"account": "bank", "weight": 1}],
        "amount": 10,
    },
    {"do": "hold", "account": "ann", "amount": 30},
    {"do": "hold", "account": "ann", "amount": 40},
    {"do": "capture", "hold": 1},
    {"do": "release", "hold": 2},
    {"do": "interest", "rate": 150},
    {"do": "freeze", "account": "bob"},
    {"do": "unfreeze", "account": "bob"},
    {"do": "set_daily_limit", "account": "ann", "amount": 100_000},
    {"do": "set_minimum", "account": "ann", "amount": 50},
    {"do": "schedule", "from": "ann", "to": "bob", "amount": 15, "day": 2},
    {"do": "schedule", "from": "ann", "to": "bob", "amount": 25, "day": 9},
    {"do": "schedule", "from": "bob", "to": "ann", "amount": 35, "day": 9},
    {"do": "cancel_payment", "payment": 2},
    {"do": "next_day"},
    {"do": "open", "account": "eve"},
    {"do": "close", "account": "eve"},
    {
        "do": "batch",
        "commands": [
            {"do": "deposit", "account": "ann", "amount": 10},
            {"do": "hold", "account": "ann", "amount": 5},
            {"do": "transfer", "from": "ann", "to": "bob", "amount": 20},
        ],
    },
    {"do": "rename", "account": "ann", "name": "anna"},
    {"do": "open", "account": "ann"},
    {"do": "set_owner", "account": "anna", "owner": "Ann Lee"},
]


def everything_seen(run):
    """Return the answers to all reading commands, about every account."""
    answers = [run(do) for do in ("audit", "accounts", "total", "payments")]
    for name in ("ann", "anna", "bob", "eve", "bank"):
        for do in ("balance", "history", "holds", "available"):
            answers.append(run(do, account=name))
    return answers


def next_numbers_and_settings(run):
    """Give commands whose answers show what is not to be seen by reading."""
    return [
        run("deposit", account="bank", amount=1),
        run("history", account="bank"),
        run("hold", account="bank", amount=1),
        run("set_fee", kind="withdraw", rate=0),
        run("set_fee", kind="transfer", rate=0),
        run("set_limit", account="bob", limit=1000),
        run("withdraw", account="bob", amount=1),  # refused while frozen
        run("open", account="eve"),
        run("set_daily_limit", account="ann", amount=1),
        run("withdraw", account="ann", amount=1),  # shows what has left today
        run("next_day"),
        run("set_owner", account="anna", owner=None, by="Ann Lee"),
        run("schedule", amount=1, day=99, to="bank", **{"from": "bob"}),
    ]


def after(commands):
    run = new_run()
    for command in commands:
        assert run(**command)["ok"], command
    return run


def test_the_script_has_every_changing_command():
    changing = {do for do, handler in HANDLERS.items() if not only_reads(handler)}
    assert {command["do"] for command in SCRIPT} == changing - {"undo"}


@pytest.mark.parametrize("kept", range(len(SCRIPT)))
def test_undone_commands_were_never_given(kept):
    run = after(SCRIPT)
    for _ in SCRIPT[kept:]:
        assert run("undo") == ok()
    never = after(SCRIPT[:kept])
    assert everything_seen(run) == everything_seen(never)
    assert next_numbers_and_settings(run) == next_numbers_and_settings(never)


def test_nothing_to_undo_at_the_start(run):
    assert run("undo") == refused("nothing_to_undo")


def test_undo_goes_back_to_the_very_start_and_no_further(run):
    run("open", account="ann")
    assert run("undo") == ok()
    assert run("undo") == refused("nothing_to_undo")
    assert run("balance", account="ann") == refused("unknown_account")
    assert run("audit") == ok(commands=[])


def test_reading_and_refused_commands_are_skipped(run):
    run("open", account="ann")
    run("deposit", account="ann", amount=5)
    run("balance", account="ann")
    run("audit")
    run("withdraw", account="ann", amount=6)
    run("nothing")
    assert run("undo") == ok()
    assert run("balance", account="ann") == ok(balance=0)
    assert run("audit") == ok(commands=["open"])


def test_commands_after_an_undo_can_be_undone(run):
    run("open", account="ann")
    run("deposit", account="ann", amount=5)
    run("undo")
    run("deposit", account="ann", amount=7)
    assert run("audit") == ok(commands=["open", "deposit"])
    run("undo")
    assert run("balance", account="ann") == ok(balance=0)


def test_changing_the_given_object_later_does_not_change_the_past():
    bank = Bank()
    command = {"do": "open", "account": "ann"}
    answer(bank, command)
    command["account"] = "bob"
    answer(bank, command)
    command["account"] = "eve"
    answer(bank, command)
    answer(bank, {"do": "undo"})
    assert bank.names() == ["bank", "ann", "bob"]
