import pytest

from test_accounts import OK, balance, bank, command, refused  # noqa: F401


def transfer(bank, source="ann", target="bob", amount=100):
    return bank.handle(
        {"do": "transfer", "from": source, "to": target, "amount": amount}
    )


@pytest.fixture
def funded(bank):  # noqa: F811
    assert bank.handle(command("open", "bob")) == OK
    bank.handle(command("deposit", amount=300))
    return bank


def balances(bank):
    return [balance(bank, name)["balance"] for name in ("ann", "bob")]


def test_transfer_moves_money_and_answers_what_is_left(funded):
    assert transfer(funded) == {"ok": True, "left": 200}
    assert balances(funded) == [200, 100]


def test_transfer_of_everything(funded):
    assert transfer(funded, amount=300) == {"ok": True, "left": 0}
    assert balances(funded) == [0, 300]


def test_transfer_of_more_than_the_balance(funded):
    assert transfer(funded, amount=301) == refused("insufficient")
    assert balances(funded) == [300, 0]


@pytest.mark.parametrize("amount", [100, 301])
def test_same_account_comes_before_insufficient(funded, amount):
    assert transfer(funded, target="ann", amount=amount) == refused("same_account")
    assert balances(funded) == [300, 0]


@pytest.mark.parametrize(
    "source, target",
    [("eve", "bob"), ("ann", "eve"), ("eve", "eve"), ("ann", " bob ")],
)
def test_transfer_with_a_missing_account(funded, source, target):
    assert transfer(funded, source, target) == refused("unknown_account")
    assert balances(funded) == [300, 0]


@pytest.mark.parametrize("amount", [0, -1, 1.5, True, "5", None])
def test_bad_amount_comes_first(funded, amount):
    assert transfer(funded, "eve", "eve", amount) == refused("bad_amount")
    assert balances(funded) == [300, 0]
