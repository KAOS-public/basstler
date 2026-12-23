import pytest

from tests.answers import ok, refused


@pytest.fixture
def busy(send):
    """A bank where every kind of command has been accepted once."""
    send("open", account="ann")
    send("open", account="bob")
    send("deposit", account="ann", amount=500)
    send("withdraw", account="ann", amount=100)
    send("transfer", **{"from": "ann", "to": "bob", "amount": 50})
    send("freeze", account="bob")
    send("unfreeze", account="bob")
    send("set_limit", account="ann", limit=10)
    return send


DONE = [
    "open", "open", "deposit", "withdraw", "transfer", "freeze", "unfreeze", "set_limit",
]


def test_nothing_accepted_yet(send):
    assert send("audit") == ok(commands=[])


def test_lists_accepted_commands_oldest_first(busy):
    assert busy("audit") == ok(commands=DONE)


@pytest.mark.parametrize("do, values", [
    ("balance", {"account": "ann"}),
    ("history", {"account": "ann"}),
    ("audit", {}),
    ("accounts", {}),
    ("total", {}),
])
def test_reading_commands_are_left_out(busy, do, values):
    assert busy(do, **values)["ok"] is True
    assert busy("audit") == ok(commands=DONE)


@pytest.mark.parametrize("do, values", [
    ("nope", {}),
    ("open", {"account": "ann"}),
    ("open", {"account": " "}),
    ("deposit", {"account": "ann", "amount": 0}),
    ("withdraw", {"account": "ann", "amount": 1000}),
    ("transfer", {"from": "ann", "to": "ann", "amount": 1}),
    ("freeze", {"account": "eve"}),
    ("set_limit", {"account": "ann", "limit": -1}),
])
def test_refused_commands_are_left_out(busy, do, values):
    assert busy(do, **values)["ok"] is False
    assert busy("audit") == ok(commands=DONE)


def test_accepted_command_that_changes_nothing_is_listed(busy):
    busy("unfreeze", account="ann")
    busy("set_limit", account="ann", limit=10)
    assert busy("audit") == ok(commands=DONE + ["unfreeze", "set_limit"])


@pytest.mark.parametrize("first", [1, 3, 8, 10**100])
def test_first_gives_the_oldest(busy, first):
    assert busy("audit", first=first) == ok(commands=DONE[:first])


@pytest.mark.parametrize("first", [0, -1, 1.0, True, "1", None])
def test_bad_first(busy, first):
    assert busy("audit", first=first) == refused("bad_amount")


def test_other_fields_are_ignored(busy):
    assert busy("audit", account="eve", amount=0, limit=-1) == ok(commands=DONE)


def test_changing_an_answer_does_not_change_the_audit(busy):
    busy("audit")["commands"].clear()
    assert busy("audit") == ok(commands=DONE)
