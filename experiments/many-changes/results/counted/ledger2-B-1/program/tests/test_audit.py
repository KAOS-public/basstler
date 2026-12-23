import pytest

from test_accounts import OK, command, last, refused, run
from test_transfers import ANN_AND_BOB, transfer


def audit(**fields):
    return {"do": "audit", **fields}


def commands(*names):
    return {**OK, "commands": list(names)}


def test_audit_of_nothing_is_empty():
    assert run(audit()) == [commands()]


def test_accepted_commands_are_listed_oldest_first():
    answer = last(
        *ANN_AND_BOB,
        command("withdraw", amount=1),
        transfer(amount=1),
        command("freeze"),
        command("freeze"),
        command("unfreeze"),
        command("set_limit", limit=0),
        audit(),
    )
    assert answer == commands(
        "open",
        "open",
        "deposit",
        "withdraw",
        "transfer",
        "freeze",
        "freeze",
        "unfreeze",
        "set_limit",
    )


def test_commands_that_only_read_are_not_listed():
    reads = [command("balance"), command("history"), audit(), audit()]
    assert last(command("open"), *reads, audit()) == commands("open")


@pytest.mark.parametrize(
    "refusal",
    [
        {"do": "nothing"},
        command("open"),
        command("open", " "),
        command("deposit", amount=0),
        command("deposit", "eve", amount=1),
        command("withdraw", amount=1),
        transfer(target="ann"),
        command("set_limit", limit=-1),
    ],
)
def test_refused_commands_are_not_listed(refusal):
    assert last(command("open"), refusal, audit()) == commands("open")


@pytest.mark.parametrize(
    "first, names",
    [(1, ["open"]), (2, ["open", "open"]), (10, ["open", "open", "deposit"])],
)
def test_first_keeps_the_oldest_commands(first, names):
    assert last(*ANN_AND_BOB, audit(first=first)) == commands(*names)


@pytest.mark.parametrize("first", [0, 1.5, True, "1", None])
def test_bad_first(first):
    assert run(audit(first=first)) == [refused("bad_amount")]
