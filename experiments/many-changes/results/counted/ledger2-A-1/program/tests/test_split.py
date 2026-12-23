import pytest

from test_accounts import OK, balance, bank, command, refused  # noqa: F401
from test_audit import audit, commands
from test_fees import set_fee
from test_history import entries, entry, history
from test_transfers import funded  # noqa: F401


def to(*weighted):
    return [{"account": account, "weight": weight} for account, weight in weighted]


def split(bank, receivers=None, amount=100, source="ann"):
    if receivers is None:
        receivers = to(("bob", 2), ("cid", 1))
    return bank.handle(
        {"do": "split", "from": source, "to": receivers, "amount": amount}
    )


def done(shares, left):
    return {"ok": True, "shares": shares, "left": left}


@pytest.fixture
def three(funded):  # noqa: F811
    """ann has 300; bob, cid and dee have nothing."""
    for name in ("cid", "dee"):
        assert funded.handle(command("open", name)) == OK
    return funded


def balances(bank):
    return [balance(bank, name)["balance"] for name in ("ann", "bob", "cid", "dee")]


def test_divides_by_weight(three):
    assert split(three) == done([67, 33], 200)
    assert balances(three) == [200, 67, 33, 0]
    assert audit(three)["commands"][-1] == "split"


@pytest.mark.parametrize(
    "amount, weights, shares",
    [
        (90, [1, 1, 1], [30, 30, 30]),
        # All lost the same: the earlier ones get the cents.
        (100, [1, 1, 1], [34, 33, 33]),
        (101, [1, 1, 1], [34, 34, 33]),
        # The later share lost more.
        (100, [1, 2], [33, 67]),
        # Lost in sixths: 4, 4 and 4 of 6; then 1, 2 and 3 of 6.
        (10, [1, 1, 4], [2, 2, 6]),
        (7, [1, 2, 3], [1, 2, 4]),
        (1, [1, 5, 5], [0, 1, 0]),
        (5, [7], [5]),
    ],
)
def test_rounding(three, amount, weights, shares):
    receivers = to(*zip(("bob", "cid", "dee"), weights))
    assert split(three, receivers, amount) == done(shares, 300 - amount)
    assert balances(three)[1 : 1 + len(shares)] == shares


def test_large_amounts_are_exact(three):
    amount = 10**30 + 1
    answer = split(three, to(("bob", 1), ("cid", 1)), amount, "bank")
    assert answer == done([5 * 10**29 + 1, 5 * 10**29], None)


def test_entries_come_in_the_order_of_to(three):
    split(three, to(("cid", 1), ("bob", 2)))
    assert history(three)["entries"][1:] == [entry(2, "split", -100, 200)]
    assert history(three, "cid") == entries(entry(3, "split", 33, 33))
    assert history(three, "bob") == entries(entry(4, "split", 67, 67))


def test_a_share_of_nothing_has_no_entry(three):
    assert split(three, amount=1) == done([1, 0], 299)
    assert history(three, "cid") == entries()


def test_costs_one_transfer_fee_on_the_whole_amount(three):
    set_fee(three, "transfer", 1000)
    set_fee(three, "withdraw", 5000)
    # A fee for each of the three shares of 35 would be 12, not 11.
    receivers = to(("bob", 1), ("cid", 1), ("dee", 1))
    assert split(three, receivers, 105) == done([35, 35, 35], 184)
    assert history(three, "bank") == entries(entry(7, "fee", 11, 11))


def test_split_has_no_fee_rate_of_its_own(three):
    assert set_fee(three, "split", 1) == refused("unknown_command")


def test_bank_may_receive(three):
    assert split(three, to(("bank", 1), ("bob", 1))) == done([50, 50], 200)
    assert balance(three, "bank")["balance"] == 50


def test_fee_must_be_covered_too(three):
    set_fee(three, "transfer", 1000)
    assert split(three, amount=300) == refused("insufficient")
    assert balances(three) == [300, 0, 0, 0]


def test_daily_limit_counts_the_whole_amount(three):
    three.handle(command("set_daily_limit", amount=99))
    assert split(three) == refused("over_daily_limit")
    assert split(three, amount=99) == done([66, 33], 0)


def test_frozen_accounts(three):
    three.handle(command("freeze", "bob"))
    assert split(three)["ok"] is True
    three.handle(command("freeze"))
    assert split(three) == refused("frozen")


@pytest.mark.parametrize("amount", [100, 1])
def test_closed_receiver_is_refused_even_for_nothing(three, amount):
    three.handle(command("close", "cid"))
    assert split(three, amount=amount) == refused("closed")
    assert balances(three)[:2] == [300, 0]


@pytest.mark.parametrize("weight", [0, -1, 1.5, 1.0, True, "1", None])
def test_bad_weight_comes_before_unknown_account(three, weight):
    receivers = to(("eve", 1), ("ann", weight))
    assert split(three, receivers, source="eve") == refused("bad_amount")


@pytest.mark.parametrize("amount", [0, -1, 1.5, True, None])
def test_bad_amount(three, amount):
    assert split(three, amount=amount) == refused("bad_amount")


@pytest.mark.parametrize(
    "source, receivers",
    [
        ("eve", to(("bob", 1))),
        ("ann", to(("bob", 1), ("eve", 1))),
        ("ann", to(("ann", 1), ("eve", 1))),
    ],
)
def test_unknown_account(three, source, receivers):
    assert split(three, receivers, source=source) == refused("unknown_account")


@pytest.mark.parametrize(
    "receivers",
    [to(("bob", 1), ("bob", 2)), to(("bob", 1), ("ann", 1)), to(("ann", 1))],
)
def test_same_account(three, receivers):
    assert split(three, receivers, amount=1000) == refused("same_account")
    assert balances(three) == [300, 0, 0, 0]


def test_no_receivers(three):
    assert split(three, []) == refused("bad_command")
