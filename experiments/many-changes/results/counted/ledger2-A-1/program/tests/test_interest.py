import pytest

from test_accounts import OK, Bank, balance, bank, command, refused  # noqa: F401
from test_history import entries, entry, history
from test_transfers import balances, funded  # noqa: F401


def interest(bank, rate=150):
    return bank.handle({"do": "interest", "rate": rate})


def paid(amount):
    return {"ok": True, "paid": amount, "left": None}


def opened(**deposits):
    new = Bank()
    for name, amount in deposits.items():
        new.handle(command("open", name))
        new.handle(command("deposit", name, amount=amount))
    return new


def test_interest_is_paid_out_of_bank_in_list_order():
    new = opened(cid=1000, Bob=200, ann=10_000)
    assert interest(new) == paid(168)
    # Deposits took the numbers 1 to 3.
    assert history(new, "bank") == entries(entry(4, "interest", -168, -168))
    assert history(new, "ann")["entries"][1:] == [entry(5, "interest", 150, 10_150)]
    assert history(new, "Bob")["entries"][1:] == [entry(6, "interest", 3, 203)]
    assert history(new, "cid")["entries"][1:] == [entry(7, "interest", 15, 1015)]


def test_each_interest_is_rounded_down():
    new = opened(ann=199, bob=199, cid=66)
    assert interest(new) == paid(4)
    assert [balance(new, name)["balance"] for name in ("ann", "bob", "cid")] == [
        201,
        201,
        66,
    ]
    assert len(history(new, "cid")["entries"]) == 1


def test_interest_of_a_large_balance_is_exact():
    assert interest(opened(ann=10**30 + 9999), 1) == paid(10**26)


@pytest.mark.parametrize("balance_of_ann", [0, -100])
def test_only_balances_above_zero_get_interest(balance_of_ann):
    new = opened()
    new.handle(command("open"))
    new.handle({"do": "set_limit", "account": "ann", "limit": 100})
    if balance_of_ann:
        new.handle(command("withdraw", amount=-balance_of_ann))
    assert interest(new, 10_000) == paid(0)
    assert balance(new)["balance"] == balance_of_ann
    assert history(new, "bank") == entries()


def test_bank_gets_no_interest():
    new = opened()
    new.handle(command("deposit", "bank", amount=1000))
    assert interest(new) == paid(0)
    assert balance(new, "bank")["balance"] == 1000


def test_holds_do_not_lower_interest(funded):  # noqa: F811
    funded.handle(command("hold", amount=300))
    assert interest(funded, 100) == paid(3)


def test_frozen_accounts_get_interest(funded):  # noqa: F811
    funded.handle(command("freeze", "ann"))
    assert interest(funded, 100) == paid(3)
    assert balances(funded) == [303, 0]


def test_closed_accounts_are_skipped(funded):  # noqa: F811
    funded.handle(command("close", "bob"))
    assert interest(funded, 100) == paid(3)
    assert history(funded, "bob") == entries()


def test_frozen_bank_cannot_pay(funded):  # noqa: F811
    funded.handle(command("freeze", "bank"))
    assert interest(funded) == refused("frozen")
    assert balances(funded) == [300, 0]


@pytest.mark.parametrize("rate", [0, -1, 1.5, 1.0, True, "5", None])
def test_bad_rate(funded, rate):  # noqa: F811
    assert interest(funded, rate) == refused("bad_amount")
    assert balances(funded) == [300, 0]


def test_interest_has_no_fee(funded):  # noqa: F811
    for kind in ("withdraw", "transfer"):
        funded.handle({"do": "set_fee", "kind": kind, "rate": 1000})
    assert interest(funded, 100) == paid(3)
    assert balances(funded) == [303, 0]


def test_interest_is_audited_and_can_be_undone(funded):  # noqa: F811
    interest(funded)
    assert funded.handle({"do": "audit"})["commands"][-1] == "interest"
    assert funded.handle({"do": "undo"}) == OK
    assert balances(funded) == [300, 0]


def test_interest_in_a_refused_batch_is_taken_back(funded):  # noqa: F811
    commands = [{"do": "interest", "rate": 100}, command("withdraw", amount=999)]
    answer = funded.handle({"do": "batch", "commands": commands})
    assert answer == {**refused("insufficient"), "at": 1}
    assert balances(funded) == [300, 0]
