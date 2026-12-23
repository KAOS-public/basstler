import pytest

from bank import Bank
from test_bank import accepted, refused, run, transfer


def undo(bank):
    return bank.handle({"do": "undo"})


def observe(bank):
    """All that can be read, of every account the tests use."""
    reads = [{"do": do} for do in ("accounts", "total", "audit", "payments")]
    reads += [
        {"do": do, "account": account}
        for do in ("balance", "history", "holds", "available")
        for account in ("ann", "bob", "cat", "bank")
    ]
    return [bank.handle(read) for read in reads]


PAYMENT = {"do": "schedule", "from": "ann", "to": "bob", "amount": 10, "day": 2}


@pytest.fixture
def busy(two_accounts):
    """Fees, a limit, a hold and a payment are in play."""
    run(two_accounts, "set_fee", None, kind="withdraw", rate=1000)
    run(two_accounts, "set_fee", None, kind="transfer", rate=1000)
    run(two_accounts, "set_limit", limit=50)
    run(two_accounts, "hold", amount=10)
    two_accounts.handle(PAYMENT)
    return two_accounts


CHANGES = [
    {"do": "open", "account": "cat"},
    {"do": "rename", "account": "ann", "name": "cat"},
    {"do": "deposit", "account": "ann", "amount": 5},
    {"do": "withdraw", "account": "ann", "amount": 20},
    {"do": "transfer", "from": "ann", "to": "bob", "amount": 20},
    {
        "do": "split",
        "from": "ann",
        "to": [{"account": "bob", "weight": 1}],
        "amount": 9,
    },
    {"do": "freeze", "account": "ann"},
    {"do": "unfreeze", "account": "ann"},
    {"do": "set_limit", "account": "ann", "limit": 70},
    {"do": "set_owner", "account": "ann", "owner": "Ann Lee"},
    {"do": "set_minimum", "account": "ann", "amount": 5},
    {"do": "set_fee", "kind": "withdraw", "rate": 5},
    {"do": "close", "account": "bob"},
    {"do": "hold", "account": "ann", "amount": 5},
    {"do": "release", "hold": 1},
    {"do": "capture", "hold": 1},
    {"do": "interest", "rate": 500},
    {"do": "next_day"},
    PAYMENT,
    {"do": "cancel_payment", "payment": 1},
    {"do": "set_daily_limit", "account": "ann", "amount": 70},
    {"do": "batch", "commands": [{"do": "deposit", "account": "ann", "amount": 5}]},
]


@pytest.mark.parametrize("change", CHANGES, ids=lambda change: change["do"])
def test_takes_back_every_kind_of_change(busy, change):
    before = observe(busy)
    assert busy.handle(change)["ok"]
    assert undo(busy) == accepted()
    assert observe(busy) == before


def test_every_change_command_is_covered_above():
    assert {change["do"] for change in CHANGES} == set(Bank()._changes)


def test_nothing_to_undo_in_a_new_bank():
    assert undo(Bank()) == refused("nothing_to_undo")


def test_goes_back_to_the_very_start(busy):
    while undo(busy)["ok"]:
        pass
    assert observe(busy) == observe(Bank())
    assert undo(busy) == refused("nothing_to_undo")


def test_skips_reads_refusals_and_earlier_undos(bank):
    run(bank, "deposit", amount=1)
    run(bank, "deposit", amount=2)
    undo(bank)
    run(bank, "balance")
    run(bank, "withdraw", amount=1000)
    undo(bank)
    assert run(bank, "balance") == accepted(balance=100)
    assert bank.handle({"do": "audit"}) == accepted(commands=["open", "deposit"])


def test_entry_numbers_are_given_out_again(two_accounts):
    transfer(two_accounts)
    undo(two_accounts)
    run(two_accounts, "deposit", amount=1)
    entries = run(two_accounts, "history")["entries"]
    assert [entry["number"] for entry in entries] == [1, 2]


def test_hold_numbers_are_given_out_again(bank):
    run(bank, "hold", amount=1)
    undo(bank)
    assert run(bank, "hold", amount=1) == accepted(hold=1)


def test_takes_back_a_change_that_changed_nothing(bank):
    run(bank, "freeze")
    run(bank, "freeze")
    undo(bank)
    assert run(bank, "withdraw", amount=1) == refused("frozen")


def test_altering_a_given_command_does_not_alter_what_is_replayed(bank):
    command = {"do": "deposit", "account": "ann", "amount": 1}
    bank.handle(command)
    command["amount"] = 50
    run(bank, "freeze")
    undo(bank)
    assert run(bank, "balance") == accepted(balance=101)
