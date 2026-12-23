import pytest

from bank import Bank


def entry(number, kind, amount, balance, day=1):
    return {
        "number": number,
        "kind": kind,
        "amount": amount,
        "balance": balance,
        "day": day,
    }


def entries(run, account, **fields):
    reply = run("history", account=account, **fields)
    assert reply.keys() == {"ok", "entries"} and reply["ok"]
    return reply["entries"]


def test_new_account_has_no_entries(run):
    run("open", account="ann")
    assert entries(run, "ann") == []


def test_every_change_is_recorded_oldest_first(busy):
    assert entries(busy, " ann ") == [
        entry(1, "deposit", 500, 500),
        entry(2, "withdraw", -200, 300),
        entry(3, "transfer", -100, 200),
    ]
    assert entries(busy, "bob") == [entry(4, "transfer", 100, 100)]


@pytest.mark.parametrize(
    "do, fields",
    [
        ("withdraw", {"account": "ann", "amount": 201}),
        ("deposit", {"account": "eve", "amount": 1}),
        ("transfer", {"from": "ann", "to": "eve", "amount": 1}),
        ("transfer", {"from": "ann", "to": "ann", "amount": 1}),
        ("transfer", {"from": "bob", "to": "ann", "amount": 101}),
        ("open", {"account": "ann"}),
    ],
)
def test_refused_command_records_nothing_and_uses_no_number(busy, do, fields):
    before = [entries(busy, "ann"), entries(busy, "bob")]
    assert not busy(do, **fields)["ok"]
    assert [entries(busy, "ann"), entries(busy, "bob")] == before
    busy("deposit", account="bob", amount=1)
    assert entries(busy, "bob")[-1]["number"] == 5


@pytest.mark.parametrize("first, numbers", [(1, [1]), (2, [1, 2]), (10**30, [1, 2, 3])])
def test_first_shortens_the_list(busy, first, numbers):
    assert [e["number"] for e in entries(busy, "ann", first=first)] == numbers


@pytest.mark.parametrize("first", [0, -1, 1.0, True, "1", None])
@pytest.mark.parametrize("account", ["ann", "eve"])
def test_bad_first(busy, account, first):
    reply = busy("history", account=account, first=first)
    assert reply == {"ok": False, "error": "bad_amount"}


def test_history_errors(run):
    unknown = {"ok": False, "error": "unknown_account"}
    assert run("history", account="eve", first=1) == unknown
    bad_name = {"ok": False, "error": "bad_name"}
    assert run("history", account=" ", first=0) == bad_name


def test_first_is_ignored_by_commands_without_a_list(busy):
    assert busy("balance", account="ann", first=0) == {"ok": True, "balance": 200}


def test_change_of_zero_cents_is_not_recorded():
    # No command can change a balance by zero yet, so this asks the bank.
    bank = Bank()
    bank.open("ann")
    bank.deposit("ann", 0)
    assert bank.history("ann") == []
