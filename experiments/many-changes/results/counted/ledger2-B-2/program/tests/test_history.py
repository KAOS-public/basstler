import pytest

from tests.answers import ok, refused


def entry(number, kind, amount, balance):
    return {"number": number, "kind": kind, "amount": amount, "balance": balance, "day": 1}


@pytest.fixture
def busy(send):
    """A bank where ann and bob have made some changes."""
    send("open", account="ann")
    send("open", account="bob")
    send("deposit", account="ann", amount=500)
    send("deposit", account="bob", amount=30)
    send("withdraw", account="ann", amount=100)
    send("transfer", **{"from": "ann", "to": "bob", "amount": 50})
    return send


ANN = [
    entry(1, "deposit", 500, 500),
    entry(3, "withdraw", -100, 400),
    entry(4, "transfer", -50, 350),
]


def test_new_account_has_no_entries(send):
    send("open", account="ann")
    assert send("history", account="ann") == ok(entries=[])


def test_records_every_change_oldest_first_with_shared_numbers(busy):
    assert busy("history", account="ann") == ok(entries=ANN)
    assert busy("history", account="bob") == ok(
        entries=[entry(2, "deposit", 30, 30), entry(5, "transfer", 50, 80)]
    )


@pytest.mark.parametrize("do, values", [
    ("deposit", {"account": "ann", "amount": 0}),
    ("withdraw", {"account": "ann", "amount": 351}),
    ("transfer", {"from": "ann", "to": "bob", "amount": 351}),
    ("transfer", {"from": "ann", "to": "eve", "amount": 1}),
    ("transfer", {"from": "ann", "to": "ann", "amount": 1}),
    ("open", {"account": "ann"}),
])
def test_refused_command_records_nothing_and_uses_no_number(busy, do, values):
    assert busy(do, **values)["ok"] is False
    assert busy("history", account="ann") == ok(entries=ANN)
    busy("deposit", account="ann", amount=1)
    assert busy("history", account="ann") == ok(entries=ANN + [entry(6, "deposit", 1, 351)])


@pytest.mark.parametrize("first, count", [(1, 1), (2, 2), (3, 3), (4, 3), (10**100, 3)])
def test_first_shortens_the_list(busy, first, count):
    assert busy("history", account="ann", first=first) == ok(entries=ANN[:count])
    assert busy("history", account="ann") == ok(entries=ANN)


@pytest.mark.parametrize("first", [0, -1, 1.0, True, "1", None, [], {}])
@pytest.mark.parametrize("account", ["ann", "nobody"])
def test_bad_first(busy, account, first):
    assert busy("history", account=account, first=first) == refused("bad_amount")


@pytest.mark.parametrize("name", ["eve", " ann ", "Ann", ""])
def test_unknown_account(busy, name):
    assert busy("history", account=name, first=1) == refused("unknown_account")


def test_first_is_ignored_where_there_is_no_list(busy):
    assert busy("balance", account="ann", first=0) == ok(balance=350)


def test_changing_an_answer_does_not_change_the_history(busy):
    busy("history", account="ann")["entries"][0]["amount"] = 0
    assert busy("history", account="ann") == ok(entries=ANN)
