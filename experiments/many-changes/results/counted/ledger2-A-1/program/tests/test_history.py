import pytest

from test_accounts import OK, bank, command, refused  # noqa: F401
from test_transfers import funded, transfer  # noqa: F401


def history(bank, account="ann", **fields):
    return bank.handle(command("history", account, **fields))


def entry(number, kind, amount, balance, day=1):
    return {
        "number": number,
        "kind": kind,
        "amount": amount,
        "balance": balance,
        "day": day,
    }


def entries(*expected):
    return {"ok": True, "entries": list(expected)}


def test_new_account_has_no_history(bank):  # noqa: F811
    assert history(bank) == entries()


def test_every_change_is_recorded_oldest_first(funded):  # noqa: F811
    funded.handle(command("withdraw", amount=50))
    transfer(funded, amount=100)
    transfer(funded, source="bob", target="ann", amount=30)
    assert history(funded) == entries(
        entry(1, "deposit", 300, 300),
        entry(2, "withdraw", -50, 250),
        entry(3, "transfer", -100, 150),
        entry(6, "transfer", 30, 180),
    )
    # The account the money leaves gets the lower number.
    assert history(funded, "bob") == entries(
        entry(4, "transfer", 100, 100),
        entry(5, "transfer", -30, 70),
    )


@pytest.mark.parametrize(
    "refused_command",
    [
        command("withdraw", amount=301),
        command("deposit", amount=0),
        command("open"),
        {"do": "transfer", "from": "ann", "to": "bob", "amount": 301},
        {"do": "transfer", "from": "ann", "to": "eve", "amount": 1},
        {"do": "transfer", "from": "ann", "to": "ann", "amount": 1},
    ],
)
def test_refused_command_changes_nothing(funded, refused_command):  # noqa: F811
    assert funded.handle(refused_command)["ok"] is False
    assert history(funded) == entries(entry(1, "deposit", 300, 300))
    assert history(funded, "bob") == entries()
    # No entry number was used up either.
    funded.handle(command("deposit", "bob", amount=1))
    assert history(funded, "bob") == entries(entry(2, "deposit", 1, 1))


def test_change_of_zero_cents_is_not_recorded(bank):  # noqa: F811
    # No command can ask for zero cents yet, so the recording is called directly.
    bank._change("deposit", {"ann": 0})
    assert history(bank) == entries()
    bank.handle(command("deposit", amount=1))
    assert history(bank) == entries(entry(1, "deposit", 1, 1))


@pytest.mark.parametrize("first, count", [(1, 1), (2, 2), (3, 2), (10**30, 2)])
def test_first_cuts_the_list_short(funded, first, count):  # noqa: F811
    funded.handle(command("withdraw", amount=100))
    both = [entry(1, "deposit", 300, 300), entry(2, "withdraw", -100, 200)]
    assert history(funded, first=first) == entries(*both[:count])
    assert history(funded) == entries(*both)


@pytest.mark.parametrize("first", [0, -1, 1.5, 2.0, True, "1", None])
@pytest.mark.parametrize("account", ["ann", "eve"])
def test_bad_first(bank, account, first):  # noqa: F811
    assert history(bank, account, first=first) == refused("bad_amount")


@pytest.mark.parametrize("name", ["eve", "", " ann "])
def test_history_of_a_missing_account(bank, name):  # noqa: F811
    assert history(bank, name) == refused("unknown_account")


def test_opening_records_nothing(bank):  # noqa: F811
    assert bank.handle(command("open", "bob")) == OK
    assert history(bank, "bob") == entries()
