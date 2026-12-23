import pytest

from test_accounts import OK, Bank, bank, command, refused  # noqa: F401
from test_transfers import funded, transfer  # noqa: F401


def audit(bank, **fields):
    return bank.handle({"do": "audit", **fields})


def commands(*expected):
    return {"ok": True, "commands": list(expected)}


def test_nothing_accepted_yet():
    assert audit(Bank()) == commands()


def test_every_accepted_command_oldest_first(funded):  # noqa: F811
    funded.handle(command("withdraw", amount=50))
    transfer(funded)
    funded.handle(command("set_limit", limit=10))
    funded.handle(command("freeze"))
    # Accepted although it changes nothing.
    funded.handle(command("freeze"))
    funded.handle(command("unfreeze"))
    assert audit(funded) == commands(
        "open",
        "open",
        "deposit",
        "withdraw",
        "transfer",
        "set_limit",
        "freeze",
        "freeze",
        "unfreeze",
    )


@pytest.mark.parametrize("do", ["balance", "history", "audit", "accounts", "total"])
def test_commands_that_only_read_are_left_out(bank, do):  # noqa: F811
    assert bank.handle(command(do))["ok"] is True
    assert audit(bank) == commands("open")


@pytest.mark.parametrize(
    "refused_command",
    [
        command("open"),
        command("deposit", amount=0),
        command("withdraw", amount=1),
        command("freeze", "eve"),
        command("fly"),
        command(["open"]),
    ],
)
def test_refused_commands_are_left_out(bank, refused_command):  # noqa: F811
    assert bank.handle(refused_command)["ok"] is False
    assert audit(bank) == commands("open")


@pytest.mark.parametrize(
    "first, count", [(1, 1), (2, 2), (3, 2), (10**30, 2)]
)
def test_first_cuts_the_list_short(bank, first, count):  # noqa: F811
    assert bank.handle(command("freeze")) == OK
    assert audit(bank, first=first) == commands(*["open", "freeze"][:count])
    assert audit(bank) == commands("open", "freeze")


@pytest.mark.parametrize("first", [0, -1, 1.5, True, "1", None])
def test_bad_first(bank, first):  # noqa: F811
    assert audit(bank, first=first) == refused("bad_amount")
