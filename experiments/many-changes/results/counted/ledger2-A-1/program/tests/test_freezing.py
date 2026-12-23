import pytest

from test_accounts import OK, balance, bank, command, refused  # noqa: F401
from test_history import entries, entry, history
from test_transfers import balances, funded, transfer  # noqa: F401


def transfer_command(source, target, amount):
    return {"do": "transfer", "from": source, "to": target, "amount": amount}


@pytest.fixture
def frozen(funded):  # noqa: F811
    assert funded.handle(command("freeze")) == OK
    return funded


def assert_untouched(bank):
    assert balances(bank) == [300, 0]
    assert history(bank) == entries(entry(1, "deposit", 300, 300))
    assert history(bank, "bob") == entries()


@pytest.mark.parametrize("do", ["freeze", "unfreeze"])
def test_repeating_is_accepted(bank, do):  # noqa: F811
    assert bank.handle(command(do)) == OK
    assert bank.handle(command(do)) == OK


@pytest.mark.parametrize("name", ["eve", "", " ann "])
@pytest.mark.parametrize("do", ["freeze", "unfreeze"])
def test_missing_account(bank, do, name):  # noqa: F811
    assert bank.handle(command(do, name)) == refused("unknown_account")


@pytest.mark.parametrize("amount", [1, 301])
def test_no_withdrawal_from_a_frozen_account(frozen, amount):
    assert frozen.handle(command("withdraw", amount=amount)) == refused("frozen")
    assert_untouched(frozen)


@pytest.mark.parametrize(
    "source, target, amount",
    [
        ("ann", "bob", 1),
        ("ann", "bob", 301),
    ],
)
def test_no_transfer_from_a_frozen_account(frozen, source, target, amount):
    assert transfer(frozen, source, target, amount) == refused("frozen")
    assert_untouched(frozen)


def test_deposit_reaches_a_frozen_account(frozen):
    answer = frozen.handle(command("deposit", amount=5))
    assert answer == {"ok": True, "balance": 305}
    assert frozen.handle(command("available")) == {"ok": True, "available": 0}


def test_transfer_reaches_a_frozen_account(frozen):
    frozen.handle(command("deposit", "bob", amount=50))
    assert transfer(frozen, "bob", "ann", 50) == {"ok": True, "left": 0}
    assert balances(frozen) == [350, 0]


def test_transfer_to_a_frozen_account_still_needs_money(frozen):
    assert transfer(frozen, "bob", "ann", 1) == refused("insufficient")
    assert_untouched(frozen)


def test_planned_payment_and_capture_reach_a_frozen_account(funded):  # noqa: F811
    funded.handle(command("deposit", "bob", amount=10))
    funded.handle({**transfer_command("bob", "ann", 10), "do": "schedule", "day": 2})
    funded.handle(command("hold", "bank", amount=7))
    funded.handle(command("freeze"))
    funded.handle(command("freeze", "bank"))
    assert funded.handle({"do": "next_day"}) == {"ok": True, "day": 2, "failed": []}
    assert balances(funded) == [310, 0]
    assert funded.handle({"do": "capture", "hold": 1}) == refused("frozen")


def test_earlier_errors_come_before_frozen(frozen):
    assert frozen.handle(command("deposit", amount=0)) == refused("bad_amount")
    assert transfer(frozen, target="eve") == refused("unknown_account")
    assert transfer(frozen, target="ann") == refused("same_account")
    assert frozen.handle(command("open")) == refused("exists")


def test_everything_else_stays_possible(frozen):
    assert balance(frozen) == {"ok": True, "balance": 300}
    assert history(frozen) == entries(entry(1, "deposit", 300, 300))
    assert frozen.handle(command("deposit", "bob", amount=5))["ok"] is True
    assert frozen.handle(command("withdraw", "bob", amount=5))["ok"] is True


def test_unfreeze_lifts_repeated_freezing_at_once(frozen):
    assert frozen.handle(command("freeze")) == OK
    assert frozen.handle(command("unfreeze")) == OK
    assert transfer(frozen) == {"ok": True, "left": 200}


def test_nothing_can_be_taken_out_of_a_frozen_account(frozen):
    assert frozen.handle(command("available")) == {"ok": True, "available": 0}


def test_change_of_zero_cents_is_no_change(frozen):
    # No command can ask for zero cents yet, so the change is made directly.
    frozen._change("deposit", {"ann": 0})
    assert_untouched(frozen)
