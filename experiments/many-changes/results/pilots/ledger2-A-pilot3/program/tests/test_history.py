import pytest

from helpers import pay
from history import History


@pytest.fixture
def send(ask):
    ask("open", account="ann")
    ask("open", account="bob")
    return ask


def entry(number, kind, amount, balance, day=1):
    return {
        "number": number,
        "day": day,
        "kind": kind,
        "amount": amount,
        "balance": balance,
    }


def history(send, account="ann", **fields):
    return send("history", account=account, **fields)


def listed(*entries):
    return {"ok": True, "entries": list(entries)}


def test_new_account_has_no_entries(send):
    assert history(send) == listed()


def test_every_change_is_recorded_and_numbered_over_all_accounts(send):
    send("deposit", account="ann", amount=500)
    send("deposit", account="bob", amount=20)
    send("withdraw", account="ann", amount=100)
    pay(send, 50)
    assert history(send) == listed(
        entry(1, "deposit", 500, 500),
        entry(3, "withdraw", -100, 400),
        entry(4, "transfer", -50, 350),
    )
    assert history(send, "bob") == listed(
        entry(2, "deposit", 20, 20), entry(5, "transfer", 50, 70)
    )


def test_refused_commands_and_reads_record_nothing(send):
    send("deposit", account="ann", amount=10)
    send("withdraw", account="ann", amount=11)
    pay(send, 11)
    pay(send, 1, target="eve")
    send("deposit", account="ann", amount=0)
    send("open", account="ann")
    send("balance", account="ann")
    history(send)
    send("deposit", account="bob", amount=1)
    assert history(send) == listed(entry(1, "deposit", 10, 10))
    assert history(send, "bob") == listed(entry(2, "deposit", 1, 1))


def test_change_of_zero_is_not_recorded_and_takes_no_number():
    records = History()
    records.record(1, "ann", "deposit", 0, 0)
    records.record(1, "ann", "deposit", 5, 5)
    assert records.entries_of("ann") == [entry(1, "deposit", 5, 5)]


@pytest.mark.parametrize("first, count", [(1, 1), (2, 2), (3, 3), (99, 3)])
def test_first_keeps_only_the_oldest_entries(send, first, count):
    for _ in range(3):
        send("deposit", account="ann", amount=1)
    every = history(send)["entries"]
    assert history(send, first=first) == listed(*every[:count])
    assert history(send) == listed(*every)


@pytest.mark.parametrize("first", [0, -1, 1.5, True, "1", None, [1]])
def test_bad_first(send, first):
    assert history(send, first=first) == {"ok": False, "error": "bad_amount"}


@pytest.mark.parametrize(
    "account, first, code",
    [("", 0, "bad_name"), ("eve", 0, "bad_amount"), ("eve", 1, "unknown_account")],
)
def test_order_of_errors(send, account, first, code):
    assert history(send, account, first=first) == {"ok": False, "error": code}


def test_first_is_ignored_where_there_is_no_list(send):
    assert send("balance", account="ann", first=0) == {"ok": True, "balance": 0}
    assert send("deposit", account="ann", amount=2, first=0) == {
        "ok": True,
        "balance": 2,
    }
