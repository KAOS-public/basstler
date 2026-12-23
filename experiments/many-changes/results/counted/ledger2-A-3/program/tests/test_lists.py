import pytest

from bank import Bank
from commands import answer


def ok(**fields):
    return {"ok": True, **fields}


@pytest.fixture
def run():
    bank = Bank()
    return lambda do, **fields: answer(bank, {"do": do, **fields})


def entry(name, balance=0):
    return {"account": name, "balance": balance}


def names(reply):
    return [item["account"] for item in reply["accounts"]]


def test_a_new_bank_lists_its_own_account(run):
    assert run("accounts") == ok(accounts=[entry("bank")])
    assert run("total") == ok(total=0)


def test_accounts_with_balances(run):
    run("open", account="ann")
    run("deposit", account="ann", amount=500)
    assert run("accounts") == ok(accounts=[entry("bank"), entry("ann", 500)])


def test_sorted_without_regard_to_case_then_as_plain_text(run):
    for name in ["bob", "ann", "Zed", "Ann", "Émil", "émil", "ANN"]:
        run("open", account=name)
    expected = ["bank", "ANN", "Ann", "ann", "bob", "Zed", "Émil", "émil"]
    assert names(run("accounts")) == expected


def test_the_bank_stands_first_but_a_name_like_it_does_not(run):
    for name in ["Bank", "Al"]:
        run("open", account=name)
    assert names(run("accounts")) == ["bank", "Al", "Bank"]


def test_total_sums_all_balances_including_fees_and_credit(run):
    run("open", account="ann")
    run("open", account="bob")
    run("deposit", account="ann", amount=500)
    run("set_fee", kind="withdraw", rate=1000)
    run("withdraw", account="ann", amount=100)
    run("set_limit", account="bob", limit=50)
    run("withdraw", account="bob", amount=20)
    assert run("accounts") == ok(
        accounts=[entry("bank", 12), entry("ann", 390), entry("bob", -22)]
    )
    assert run("total") == ok(total=380)


def test_first_shortens_the_sorted_list(run):
    run("open", account="zoe")
    run("open", account="Al")
    assert names(run("accounts", first=2)) == ["bank", "Al"]
    assert run("accounts", first=0) == {"ok": False, "error": "bad_amount"}


def test_listing_and_totalling_stay_out_of_the_audit_list(run):
    run("accounts")
    run("total")
    assert run("audit") == ok(commands=[])
