import pytest

from bank import Bank
from commands import execute


@pytest.fixture
def run():
    bank = Bank()
    return lambda do, **fields: execute(bank, {"do": do, **fields})


def funded(run, **balances):
    for name, amount in balances.items():
        run("open", account=name)
        if amount:
            run("deposit", account=name, amount=amount)


def balance(run, name):
    return run("balance", account=name)["balance"]


def entries(run, name):
    return run("history", account=name)["entries"]


def test_pays_rounded_down_out_of_bank(run):
    funded(run, ann=1000, bob=199)
    answer = run("interest", rate=150)
    assert answer == {"ok": True, "paid": 17, "left": None}
    assert balance(run, "ann") == 1015
    assert balance(run, "bob") == 201
    assert balance(run, "bank") == -17


def test_entries_bank_first_then_accounts_in_list_order(run):
    funded(run, cy=100, Bob=100, ann=100)
    run("interest", rate=100)
    written = [entries(run, name)[-1] for name in ("bank", "ann", "Bob", "cy")]
    assert [entry["number"] for entry in written] == [4, 5, 6, 7]
    assert [entry["amount"] for entry in written] == [-3, 1, 1, 1]
    assert {entry["kind"] for entry in written} == {"interest"}


def test_skips_empty_negative_closed_and_bank_but_not_frozen(run):
    funded(run, zero=0, neg=0, ice=1000, gone=0, ann=1000)
    run("set_limit", account="neg", limit=500)
    run("withdraw", account="neg", amount=500)
    run("freeze", account="ice")
    run("close", account="gone")
    run("deposit", account="bank", amount=1000)
    assert run("interest", rate=100)["paid"] == 20
    assert balance(run, "bank") == 980
    assert [balance(run, n) for n in ("zero", "neg", "ice")] == [0, -500, 1010]
    assert entries(run, "gone") == []


def test_money_on_hold_earns_and_no_fee_is_taken(run):
    funded(run, ann=1000)
    run("hold", account="ann", amount=1000)
    run("set_fee", kind="transfer", rate=100)
    assert run("interest", rate=100)["paid"] == 10
    assert balance(run, "ann") == 1010
    assert len(entries(run, "bank")) == 1


def test_nothing_to_pay_is_accepted_and_writes_nothing(run):
    funded(run, ann=1)
    run("freeze", account="bank")
    assert run("interest", rate=1) == {"ok": True, "paid": 0, "left": None}
    assert entries(run, "bank") == []
    assert run("audit")["commands"][-1] == "interest"


def test_frozen_bank_refuses_and_changes_nothing(run):
    funded(run, ann=1000)
    run("freeze", account="bank")
    assert run("interest", rate=100) == {"ok": False, "error": "frozen"}
    assert balance(run, "ann") == 1000
    assert run("audit")["commands"][-1] == "freeze"


@pytest.mark.parametrize("rate", [0, -1, 1.5, 100.0, "100", True, None])
def test_bad_rate(run, rate):
    assert run("interest", rate=rate) == {"ok": False, "error": "bad_amount"}


def test_huge_values_stay_exact(run):
    funded(run, ann=10**30 + 1)
    assert run("interest", rate=10_000)["paid"] == 10**30 + 1


def test_undo(run):
    funded(run, ann=1000)
    run("interest", rate=100)
    run("undo")
    assert balance(run, "ann") == 1000
    assert balance(run, "bank") == 0
    assert entries(run, "bank") == []


def test_in_batch_and_taken_back_when_refused(run):
    funded(run, ann=1000)
    pay = {"do": "interest", "rate": 100}
    bad = {"do": "interest", "rate": 0}
    refused = run("batch", commands=[pay, bad])
    assert refused == {"ok": False, "error": "bad_amount", "at": 1}
    assert balance(run, "ann") == 1000
    assert run("batch", commands=[pay, pay])["results"][1]["paid"] == 10
    assert balance(run, "ann") == 1020
