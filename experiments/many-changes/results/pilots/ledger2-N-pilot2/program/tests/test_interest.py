import pytest
from helpers import OK, entries, refused


def interest(run, rate):
    return run("interest", rate=rate)


def paid(amount):
    return {"ok": True, "paid": amount, "left": None}


def balance(run, name):
    return run("balance", account=name)["balance"]


def funded(run, **amounts):
    for name, amount in amounts.items():
        run("open", account=name)
        run("deposit", account=name, amount=amount)


def test_bank_pays_first_then_accounts_in_list_order(run):
    funded(run, bob=1000, Cid=2000, ann=3000)
    assert interest(run, 150) == paid(90)
    assert entries(run, "bank") == [(4, "interest", -90, -90)]
    assert entries(run, "ann")[-1] == (5, "interest", 45, 3045)
    assert entries(run, "bob")[-1] == (6, "interest", 15, 1015)
    assert entries(run, "Cid")[-1] == (7, "interest", 30, 2030)


def test_each_share_is_rounded_down(run):
    funded(run, ann=199, bob=199, cid=99)
    assert interest(run, 100) == paid(2)
    assert [balance(run, n) for n in ("ann", "bob", "cid")] == [200, 200, 99]
    assert len(entries(run, "cid")) == 1


def test_only_balances_above_zero_earn(run):
    run("open", account="ann")
    run("open", account="bob")
    run("set_limit", account="bob", limit=500)
    run("withdraw", account="bob", amount=500)
    run("deposit", account="bank", amount=1000)
    assert interest(run, 10_000) == paid(0)
    assert balance(run, "bank") == 1000
    assert balance(run, "bob") == -500
    assert entries(run, "bank") == [(2, "deposit", 1000, 1000)]


def test_money_on_hold_earns_too(run):
    funded(run, ann=1000)
    run("hold", account="ann", amount=1000)
    assert interest(run, 100) == paid(10)


def test_frozen_accounts_get_interest(run):
    funded(run, ann=1000, bob=1000)
    run("freeze", account="ann")
    assert interest(run, 100) == paid(20)
    assert balance(run, "ann") == 1010
    assert balance(run, "bob") == 1010


def test_frozen_bank_cannot_pay(run):
    funded(run, ann=1000)
    run("freeze", account="bank")
    assert interest(run, 100) == refused("frozen")
    assert balance(run, "ann") == 1000
    assert entries(run, "bank") == []


def test_frozen_bank_does_not_matter_if_nothing_is_paid(run):
    run("freeze", account="bank")
    assert interest(run, 100) == paid(0)


@pytest.mark.parametrize("rate", [0, -1, 1.0, True, "1", None])
def test_bad_rate(run, rate):
    assert interest(run, rate) == refused("bad_amount")


def test_batch_audit_and_undo(run):
    funded(run, ann=1000)
    reply = run("batch", commands=[{"do": "interest", "rate": 100}])
    assert reply["results"] == [paid(10)]
    interest(run, 100)
    assert run("audit")["commands"][-2:] == ["batch", "interest"]
    assert run("undo") == OK
    assert balance(run, "ann") == 1010
