import pytest

from tests.answers import ok, refused


def row(account, balance=0):
    return {"account": account, "balance": balance}


def test_new_bank_has_only_the_bank_account(send):
    assert send("accounts") == ok(accounts=[row("bank")])
    assert send("total") == ok(total=0)


def test_lists_every_account_with_its_balance(send):
    send("open", account="ann")
    send("deposit", account="ann", amount=500)
    send("freeze", account="ann")
    assert send("accounts") == ok(accounts=[row("bank"), row("ann", 500)])


def test_sorted_by_name_regardless_of_case_then_as_plain_text(send):
    for name in ["bob", "ann", "Zed", "Ann", "Bob", "carl", "Bank"]:
        send("open", account=name)
    names = [entry["account"] for entry in send("accounts")["accounts"]]
    assert names == ["bank", "Ann", "ann", "Bank", "Bob", "bob", "carl", "Zed"]


@pytest.mark.parametrize("first, names", [(1, ["bank"]), (2, ["bank", "ann"]), (9, ["bank", "ann", "cy"])])
def test_first_takes_from_the_sorted_list(send, first, names):
    send("open", account="cy")
    send("open", account="ann")
    assert send("accounts", first=first) == ok(accounts=[row(name) for name in names])


@pytest.mark.parametrize("first", [0, -1, 1.0, True, "1", None])
def test_bad_first(send, first):
    assert send("accounts", first=first) == refused("bad_amount")


def test_total_counts_all_balances_also_negative_ones(send):
    send("open", account="ann")
    send("set_limit", account="ann", limit=100)
    send("withdraw", account="ann", amount=70)
    send("withdraw", account="bank", amount=50)
    assert send("total") == ok(total=-120)


def test_fees_stay_in_the_total(send):
    send("open", account="ann")
    send("deposit", account="ann", amount=1000)
    send("set_fee", kind="withdraw", rate=1000)
    send("withdraw", account="ann", amount=100)
    assert send("accounts") == ok(accounts=[row("bank", 10), row("ann", 890)])
    assert send("total") == ok(total=900)


def test_other_fields_are_ignored(send):
    assert send("accounts", account="eve", amount=0) == ok(accounts=[row("bank")])
    assert send("total", account="eve", first=0) == ok(total=0)
