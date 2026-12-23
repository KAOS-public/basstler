import pytest

from bank import Bank
from commands import execute
from test_batch import ANN, OK, new_bank, refused
from test_holds import run


def rename(bank, account, name):
    return run(bank, "rename", account=account, name=name)


@pytest.fixture
def bank():
    return new_bank(ANN, {"do": "open", "account": "bob"})


def history_of(name):
    """Give an account everything that can belong to one."""
    return [
        {"do": "open", "account": name},
        {"do": "open", "account": "zed"},
        {"do": "deposit", "account": name, "amount": 1000},
        {"do": "set_limit", "account": name, "limit": 50},
        {"do": "set_daily_limit", "account": name, "amount": 300},
        {"do": "withdraw", "account": name, "amount": 100},
        {"do": "hold", "account": name, "amount": 40},
        {"do": "schedule", "from": name, "to": "zed", "amount": 5, "day": 2},
        {"do": "schedule", "from": "zed", "to": name, "amount": 1, "day": 3},
        {"do": "freeze", "account": name},
    ]


def probes(name):
    return [
        {"do": "accounts"}, {"do": "total"}, {"do": "payments"},
        *({"do": do, "account": name}
          for do in ("balance", "history", "holds", "available")),
        {"do": "withdraw", "account": name, "amount": 1},  # frozen
        {"do": "unfreeze", "account": name},
        {"do": "withdraw", "account": name, "amount": 201},  # daily limit
        {"do": "set_daily_limit", "account": name, "amount": 300},
        {"do": "set_limit", "account": name, "limit": 50},
        {"do": "next_day"},
        {"do": "next_day"},
        {"do": "history", "account": name},
        {"do": "history", "account": "zed"},
    ]


def answers(bank, requests):
    return [execute(bank, request) for request in requests]


def test_everything_goes_with_the_account():
    renamed, fresh = Bank(), Bank()
    answers(renamed, history_of("ann"))
    assert rename(renamed, "ann", "anna") == OK
    answers(fresh, history_of("anna"))
    assert answers(renamed, probes("anna")) == answers(fresh, probes("anna"))


def test_old_name_is_as_if_never_used():
    renamed = Bank()
    answers(renamed, history_of("ann"))
    rename(renamed, "ann", "anna")
    assert run(renamed, "balance", account="ann") == refused("unknown_account")
    assert run(renamed, "open", account="ann") == OK
    fresh = Bank()
    run(fresh, "open", account="ann")
    for do in ("balance", "history", "holds", "available"):
        assert run(renamed, do, account="ann") == run(fresh, do, account="ann")
    assert run(renamed, "set_limit", account="ann", limit=0)["before"] == 0
    assert run(renamed, "set_daily_limit", account="ann",
               amount=None)["before"] is None
    run(renamed, "deposit", account="ann", amount=500)
    assert run(renamed, "withdraw", account="ann", amount=500)["ok"]


def test_new_name_is_trimmed_and_may_differ_in_case(bank):
    assert rename(bank, "ann", "  Ann ") == OK
    assert run(bank, "balance", account="Ann")["ok"]


@pytest.mark.parametrize("name", ["", "  ", "a" * 13])
def test_bad_name_comes_first(bank, name):
    assert rename(bank, "nobody", name) == refused("bad_name")


@pytest.mark.parametrize("account", ["nobody", " ann ", ""])
def test_account_is_looked_up_as_it_is(bank, account):
    assert rename(bank, account, "bob") == refused("unknown_account")


@pytest.mark.parametrize("account, name", [
    ("ann", "bob"), ("ann", " ann "), ("ann", "bank"),
    ("bank", "bank"), ("bank", "bob"),
])
def test_taken_name(bank, account, name):
    assert rename(bank, account, name) == refused("exists")


def test_bank_is_reserved(bank):
    assert rename(bank, "bank", "vault") == refused("reserved")
    assert run(bank, "balance", account="vault") == refused("unknown_account")


def test_closed_account(bank):
    run(bank, "close", account="ann")
    assert rename(bank, "ann", "bob") == refused("exists")
    assert rename(bank, "ann", "anna") == refused("closed")
    assert rename(bank, "bob", "ann") == refused("exists")


def test_recorded_undone_and_refused_batch(bank):
    batch = [
        {"do": "rename", "account": "ann", "name": "anna"},
        {"do": "balance", "account": "ann"},
    ]
    assert run(bank, "batch", commands=batch) == {
        "ok": False, "error": "unknown_account", "at": 1}
    assert run(bank, "balance", account="ann")["ok"]
    rename(bank, "ann", "anna")
    assert run(bank, "audit")["commands"][-1] == "rename"
    assert run(bank, "undo") == OK
    assert run(bank, "balance", account="ann")["ok"]
    assert run(bank, "balance", account="anna") == refused("unknown_account")
