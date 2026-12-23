import pytest
from helpers import OK, refused, transfer


def listed(run, **fields):
    reply = run("accounts", **fields)
    assert reply.keys() == {"ok", "accounts"} and reply["ok"]
    return reply["accounts"]


def entry(account, balance):
    return {"account": account, "balance": balance}


def test_only_bank_at_the_start(run):
    assert listed(run) == [entry("bank", 0)]
    assert run("total") == {"ok": True, "total": 0}


def test_all_accounts_with_their_balances(busy):
    assert listed(busy) == [entry("bank", 0), entry("ann", 200), entry("bob", 100)]
    assert busy("total") == {"ok": True, "total": 300}


def test_sorted_without_regard_to_case_then_as_plain_text(run):
    for name in ["bob", "ann", "Zed", "Bob", "Ann", "aNN"]:
        assert run("open", account=name) == OK
    names = [each["account"] for each in listed(run)]
    assert names == ["bank", "Ann", "aNN", "ann", "Bob", "bob", "Zed"]


def test_total_counts_bank_and_negative_balances(run):
    run("open", account="ann")
    run("open", account="bob")
    run("set_limit", account="ann", limit=500)
    run("set_fee", kind="transfer", rate=100)
    assert transfer(run, "ann", "bob", 200)["ok"]
    assert listed(run) == [entry("bank", 2), entry("ann", -202), entry("bob", 200)]
    assert run("total") == {"ok": True, "total": 0}
    run("withdraw", account="bank", amount=50)
    assert run("total") == {"ok": True, "total": -50}


def test_first_shortens_the_sorted_list(busy):
    assert listed(busy, first=2) == [entry("bank", 0), entry("ann", 200)]
    assert len(listed(busy, first=99)) == 3


@pytest.mark.parametrize("first", [0, True, "1", None])
def test_bad_first(run, first):
    assert run("accounts", first=first) == refused("bad_amount")


def test_total_ignores_first(busy):
    assert busy("total", first=0) == {"ok": True, "total": 300}


@pytest.mark.parametrize("do", ["accounts", "total"])
def test_left_out_of_the_audit(run, do):
    assert run(do)["ok"]
    assert run("audit") == {"ok": True, "commands": []}
