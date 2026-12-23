import pytest

from commands import COMMANDS
from tests.answers import ok, refused

ACCOUNTS = ("ann", "anna", "bob", "cid", "new", "bank")


def seen(send):
    """Everything that can be read from the program."""
    reads = [send("accounts"), send("total"), send("audit"), send("payments")]
    for name in ACCOUNTS:
        for do in ("balance", "history", "holds", "available"):
            reads.append(send(do, account=name))
    return reads


def hidden(send):
    """What only shows in later answers: fee rates, limits, minimums, the next numbers and freezing."""
    answers = [send("set_fee", kind=kind, rate=0) for kind in ("withdraw", "transfer")]
    for name in ACCOUNTS:
        answers.append(send("set_minimum", account=name, amount=0))
        answers.append(send("set_limit", account=name, limit=10_000))
        answers.append(send("deposit", account=name, amount=1))
        answers.append(send("history", account=name))
        answers.append(send("hold", account=name, amount=1))
        answers.append(send("set_daily_limit", account=name, amount=100))
        answers.append(send("withdraw", account=name, amount=100))
    answers.append(send("schedule", **{"from": "ann", "to": "bank", "amount": 1, "day": 99}))
    answers.append(send("next_day"))
    return answers


def prepare(send):
    """Some of everything: money, fees, a limit, holds, a frozen and an empty account."""
    for name in ("ann", "bob", "cid"):
        send("open", account=name)
    send("set_fee", kind="withdraw", rate=100)
    send("set_fee", kind="transfer", rate=200)
    send("deposit", account="ann", amount=1000)
    send("set_limit", account="ann", limit=50)
    send("hold", account="ann", amount=30)
    send("hold", account="ann", amount=40)
    send("set_minimum", account="ann", amount=20)
    send("deposit", account="bob", amount=10)
    send("freeze", account="bob")
    send("set_daily_limit", account="ann", amount=900)
    send("next_day")
    send("withdraw", account="ann", amount=1)
    send("schedule", **{"from": "ann", "to": "cid", "amount": 3, "day": 3})


CHANGES = [
    ("open", {"account": " new "}),
    ("rename", {"account": "ann", "name": "anna"}),
    ("deposit", {"account": "ann", "amount": 5}),
    ("withdraw", {"account": "ann", "amount": 200}),
    ("transfer", {"from": "ann", "to": "cid", "amount": 200}),
    ("split", {"from": "ann", "amount": 200, "to": [
        {"account": "bob", "weight": 2}, {"account": "cid", "weight": 1},
    ]}),
    ("freeze", {"account": "ann"}),
    ("freeze", {"account": "bob"}),
    ("unfreeze", {"account": "bob"}),
    ("close", {"account": "cid"}),
    ("hold", {"account": "ann", "amount": 7}),
    ("release", {"hold": 1}),
    ("capture", {"hold": 2}),
    ("set_limit", {"account": "ann", "limit": 500}),
    ("set_fee", {"kind": "withdraw", "rate": 900}),
    ("set_owner", {"account": "ann", "owner": "Ann Lee"}),
    ("set_daily_limit", {"account": "ann", "amount": 500}),
    ("set_daily_limit", {"account": "ann", "amount": None}),
    ("set_minimum", {"account": "ann", "amount": 100}),
    ("next_day", {}),
    ("schedule", {"from": "ann", "to": "cid", "amount": 5, "day": 9}),
    ("cancel_payment", {"payment": 1}),
    ("interest", {"rate": 900}),
    ("batch", {"commands": [
        {"do": "open", "account": "new"},
        {"do": "transfer", "from": "ann", "to": "new", "amount": 200},
        {"do": "release", "hold": 1},
        {"do": "set_fee", "kind": "withdraw", "rate": 900},
    ]}),
]


def test_every_changing_command_is_tried():
    changing = {
        name for name, command in COMMANDS.items()
        if not (command.reads_only or command.takes_back)
    }
    assert {do for do, _ in CHANGES} == changing


@pytest.mark.parametrize("look", [seen, hidden])
@pytest.mark.parametrize("do, values", CHANGES)
def test_as_if_never_given(send, look, do, values):
    prepare(send)
    before = seen(send) if look is seen else None
    assert send(do, **values)["ok"] is True
    assert send("undo") == ok()
    after = look(send)

    while send("undo") == ok():
        pass
    prepare(send)
    assert after == look(send)
    if before:
        assert after == before


def test_nothing_to_undo(send):
    assert send("undo") == refused("nothing_to_undo")


def test_goes_back_to_the_very_start(send):
    start = seen(send)
    prepare(send)
    for _ in send("audit")["commands"]:
        assert send("undo") == ok()
    assert seen(send) == start
    assert send("undo") == refused("nothing_to_undo")


def test_reading_and_refused_commands_are_passed_over(send):
    send("open", account="ann")
    send("balance", account="ann")
    send("audit")
    send("open", account="ann")
    send("nope")
    assert send("undo") == ok()
    assert send("balance", account="ann") == refused("unknown_account")


def test_undo_is_not_listed_and_is_not_undone(send):
    send("open", account="ann")
    send("open", account="bob")
    send("undo")
    assert send("audit") == ok(commands=["open"])
    send("undo")
    assert send("audit") == ok(commands=[])
    assert send("accounts") == ok(accounts=[{"account": "bank", "balance": 0}])


def test_commands_after_an_undo_can_be_undone(send):
    send("open", account="ann")
    send("deposit", account="ann", amount=1)
    send("undo")
    send("deposit", account="ann", amount=2)
    send("deposit", account="ann", amount=3)
    send("undo")
    assert send("balance", account="ann") == ok(balance=2)
    assert send("audit") == ok(commands=["open", "deposit"])


def test_other_fields_are_ignored(send):
    send("open", account="ann")
    assert send("undo", account="eve", amount=0, limit=-1, rate=-1, hold=9, first=0) == ok()
