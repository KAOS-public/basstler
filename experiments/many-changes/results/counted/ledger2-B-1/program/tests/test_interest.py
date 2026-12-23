import pytest

from commands import answer
from journal import Journal


@pytest.fixture
def journal():
    return Journal()


def do(journal, name, **fields):
    return answer(journal, {"do": name, **fields})


def funded(journal, **balances):
    for name, amount in balances.items():
        do(journal, "open", account=name)
        if amount:
            do(journal, "deposit", account=name, amount=amount)


def balance(journal, name):
    return do(journal, "balance", account=name)["balance"]


def entries(journal, name):
    return do(journal, "history", account=name)["entries"]


def interest(journal, rate=150):
    return do(journal, "interest", rate=rate)


def paid(amount):
    return {"ok": True, "paid": amount, "left": None}


def test_pays_positive_balances_out_of_bank_rounded_down(journal):
    funded(journal, ann=1000, bob=199, cid=0)
    assert interest(journal) == paid(15 + 2)
    assert balance(journal, "ann") == 1015
    assert balance(journal, "bob") == 201
    assert balance(journal, "cid") == 0
    assert balance(journal, "bank") == -17


def test_negative_balance_and_bank_get_nothing(journal):
    funded(journal, ann=0)
    do(journal, "set_limit", account="ann", limit=500)
    do(journal, "withdraw", account="ann", amount=500)
    do(journal, "deposit", account="bank", amount=1000)
    assert interest(journal) == paid(0)
    assert balance(journal, "ann") == -500
    assert balance(journal, "bank") == 1000


def test_entries_bank_first_then_accounts_by_name(journal):
    funded(journal, bob=10000, Ann=10000, tiny=1)
    interest(journal)
    assert entries(journal, "bank") == [
        {"number": 4, "kind": "interest", "amount": -300, "balance": -300, "day": 1}
    ]
    assert entries(journal, "Ann")[-1]["number"] == 5
    assert entries(journal, "bob")[-1] == {
        "number": 6, "kind": "interest", "amount": 150, "balance": 10150, "day": 1
    }
    assert len(entries(journal, "tiny")) == 1


def test_holds_do_not_lower_interest_and_no_fee_is_taken(journal):
    funded(journal, ann=10000)
    do(journal, "hold", account="ann", amount=10000)
    do(journal, "set_fee", kind="transfer", rate=100)
    assert interest(journal) == paid(150)


def test_frozen_account_gets_interest(journal):
    funded(journal, ann=1000, bob=1000)
    do(journal, "freeze", account="ann")
    assert interest(journal) == paid(30)
    assert balance(journal, "ann") == 1015


def test_frozen_bank_refuses_and_changes_nothing(journal):
    funded(journal, ann=1000)
    do(journal, "freeze", account="bank")
    assert interest(journal) == {"ok": False, "error": "frozen"}
    assert balance(journal, "ann") == 1000
    assert entries(journal, "bank") == []


def test_frozen_bank_is_accepted_when_nothing_is_paid(journal):
    funded(journal, ann=1)
    do(journal, "freeze", account="bank")
    assert interest(journal) == paid(0)


@pytest.mark.parametrize("rate", [0, -1, 1.0, "150", True, None])
def test_bad_rate(journal, rate):
    do(journal, "freeze", account="bank")
    assert interest(journal, rate) == {"ok": False, "error": "bad_amount"}


def test_exact_for_huge_balances(journal):
    funded(journal, ann=10**30 + 9999)
    assert interest(journal, 1) == paid(10**26)


def test_audited_and_undone(journal):
    funded(journal, ann=1000)
    interest(journal)
    assert do(journal, "audit")["commands"][-1] == "interest"
    do(journal, "undo")
    assert balance(journal, "ann") == 1000
    assert balance(journal, "bank") == 0
    assert "interest" not in do(journal, "audit")["commands"]


def test_in_a_batch(journal):
    funded(journal, ann=1000)
    reply = do(journal, "batch", commands=[{"do": "interest", "rate": 150}])
    assert reply == {"ok": True, "results": [paid(15)]}
