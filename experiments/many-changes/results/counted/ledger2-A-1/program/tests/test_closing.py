import pytest

from test_accounts import OK, balance, bank, command, refused  # noqa: F401
from test_audit import audit, commands
from test_history import entries, entry, history
from test_lists import accounts, listed, total
from test_transfers import balances, funded, transfer  # noqa: F401


def close(bank, account="ann"):
    return bank.handle(command("close", account))


@pytest.fixture
def closed(funded):  # noqa: F811
    """ann had 300, gave it all to bob and is closed."""
    assert transfer(funded, amount=300)["ok"] is True
    assert close(funded) == OK
    return funded


def test_close_is_audited(bank):  # noqa: F811
    assert close(bank) == OK
    assert audit(bank) == commands("open", "close")


@pytest.mark.parametrize("name", ["eve", "", " ann "])
def test_missing_account(bank, name):  # noqa: F811
    assert close(bank, name) == refused("unknown_account")


@pytest.mark.parametrize("amount", [300, -5])
def test_balance_must_be_zero(bank, amount):  # noqa: F811
    bank.handle(command("set_limit", limit=10))
    do = "deposit" if amount > 0 else "withdraw"
    assert bank.handle(command(do, amount=abs(amount)))["ok"] is True
    assert close(bank) == refused("not_empty")
    assert accounts(bank) == listed(("bank", 0), ("ann", amount))


def test_frozen_comes_before_not_empty(funded):  # noqa: F811
    funded.handle(command("freeze"))
    funded.handle(command("freeze", "bob"))
    assert close(funded) == refused("frozen")
    assert close(funded, "bob") == refused("frozen")


def test_bank_cannot_be_closed(bank):  # noqa: F811
    assert close(bank, "bank") == refused("reserved")
    bank.handle(command("freeze", "bank"))
    bank.handle(command("withdraw", "ann", amount=1))
    assert close(bank, "bank") == refused("reserved")


def test_closed_account_still_answers_balance_and_history(closed):
    assert balance(closed) == {"ok": True, "balance": 0}
    assert history(closed) == entries(
        entry(1, "deposit", 300, 300), entry(2, "transfer", -300, 0)
    )


@pytest.mark.parametrize(
    "refused_command",
    [
        command("close"),
        command("freeze"),
        command("unfreeze"),
        command("deposit", amount=1),
        command("withdraw", amount=1),
        command("set_limit", limit=10),
        {"do": "transfer", "from": "ann", "to": "bob", "amount": 1},
        {"do": "transfer", "from": "bob", "to": "ann", "amount": 1},
        # More than bob has: closed comes before insufficient.
        {"do": "transfer", "from": "bob", "to": "ann", "amount": 301},
    ],
)
def test_other_commands_are_refused(closed, refused_command):
    assert closed.handle(refused_command) == refused("closed")
    assert balances(closed) == [0, 300]
    assert len(history(closed)["entries"]) == 2


def test_closed_comes_before_frozen(closed):
    closed.handle(command("freeze", "bob"))
    assert transfer(closed, "bob", "ann", 1) == refused("closed")


def test_earlier_errors_come_before_closed(closed):
    assert closed.handle(command("deposit", amount=0)) == refused("bad_amount")
    assert transfer(closed, target="eve") == refused("unknown_account")
    assert transfer(closed, target="ann") == refused("same_account")


def test_change_of_zero_cents_is_refused_too(closed):
    # No command can ask for zero cents yet, so the change is made directly.
    with pytest.raises(Exception, match="closed"):
        closed._change("deposit", {"ann": 0})


def test_name_stays_taken(closed):
    assert closed.handle(command("open", " ann ")) == refused("exists")


def test_left_out_of_the_accounts(closed):
    assert accounts(closed) == listed(("bank", 0), ("bob", 300))
    assert accounts(closed, first=1) == listed(("bank", 0))
    assert total(closed) == {"ok": True, "total": 300}
