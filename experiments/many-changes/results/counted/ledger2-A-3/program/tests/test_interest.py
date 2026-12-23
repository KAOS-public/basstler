import pytest

from test_undo import new_run, ok, refused


@pytest.fixture
def run():
    run = new_run()
    for name, amount in (("cleo", 1000), ("Bob", 200), ("ann", 10_000)):
        run("open", account=name)
        run("deposit", account=name, amount=amount)
    return run


def interest(run, rate=150):
    return run("interest", rate=rate)


def balances(run, *names):
    return [run("balance", account=name)["balance"] for name in names]


def last_entry(run, name):
    entry = run("history", account=name)["entries"][-1]
    return entry["number"], entry["kind"], entry["amount"], entry["balance"]


def test_pays_every_account_out_of_the_bank(run):
    assert interest(run) == ok(paid=168)
    assert balances(run, "ann", "Bob", "cleo", "bank") == [10_150, 203, 1015, -168]


def test_bank_entry_comes_first_then_accounts_in_list_order(run):
    interest(run)
    assert last_entry(run, "bank") == (4, "interest", -168, -168)
    assert last_entry(run, "ann") == (5, "interest", 150, 10_150)
    assert last_entry(run, "Bob") == (6, "interest", 3, 203)
    assert last_entry(run, "cleo") == (7, "interest", 15, 1015)


def test_interest_is_rounded_down_and_nothing_is_not_recorded(run):
    assert interest(run, rate=49) == ok(paid=49 + 0 + 4)
    assert balances(run, "ann", "Bob", "cleo") == [10_049, 200, 1004]
    assert last_entry(run, "Bob")[1] == "deposit"


def test_no_interest_without_money_in_the_account(run):
    run("open", account="dan")
    run("open", account="eve")
    run("set_limit", account="eve", limit=500)
    run("withdraw", account="eve", amount=500)
    assert interest(run) == ok(paid=168)
    assert balances(run, "dan", "eve") == [0, -500]


def test_the_bank_gets_no_interest(run):
    run("deposit", account="bank", amount=10_000)
    assert interest(run) == ok(paid=168)
    assert balances(run, "bank") == [10_000 - 168]


def test_money_on_hold_earns_interest(run):
    run("hold", account="ann", amount=10_000)
    assert interest(run) == ok(paid=168)


def test_frozen_accounts_get_interest_and_closed_ones_are_skipped(run):
    run("freeze", account="ann")
    run("withdraw", account="Bob", amount=200)
    run("close", account="Bob")
    assert interest(run) == ok(paid=165)
    assert balances(run, "ann", "Bob", "cleo") == [10_150, 0, 1015]


def test_frozen_bank_cannot_pay(run):
    run("freeze", account="bank")
    assert interest(run) == refused("frozen")
    assert balances(run, "ann", "Bob", "cleo", "bank") == [10_000, 200, 1000, 0]


def test_frozen_bank_does_not_matter_if_nothing_is_to_pay(run):
    run("freeze", account="bank")
    for name, amount in (("ann", 10_000), ("Bob", 200), ("cleo", 1000)):
        run("withdraw", account=name, amount=amount)
    assert interest(run) == ok(paid=0)


@pytest.mark.parametrize("rate", [0, -1, 1.5, 150.0, True, "150", None])
def test_bad_rate(run, rate):
    assert interest(run, rate=rate) == refused("bad_amount")
    assert balances(run, "bank") == [0]


def test_can_be_taken_back(run):
    interest(run)
    assert run("audit")["commands"][-1] == "interest"
    assert run("undo") == ok()
    assert balances(run, "ann", "Bob", "cleo", "bank") == [10_000, 200, 1000, 0]


def test_works_in_a_batch(run):
    commands = [{"do": "interest", "rate": 150}]
    assert run("batch", commands=commands) == ok(results=[ok(paid=168)])
    assert last_entry(run, "bank")[1] == "interest"
