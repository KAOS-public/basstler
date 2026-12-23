import pytest

from .answers import ok, refused


def funded(send, **balances):
    for account, amount in balances.items():
        send("open", account=account)
        if amount:
            send("deposit", account=account, amount=amount)


def balances(send):
    return {each["account"]: each["balance"] for each in send("accounts")["accounts"]}


def paid(amount):
    return ok(paid=amount, left=None)


def test_pays_every_account_out_of_the_bank(send):
    funded(send, ann=1000, bob=200)
    assert send("interest", rate=150) == paid(18)
    assert balances(send) == {"ann": 1015, "bank": -18, "bob": 203}


def test_rounds_each_account_down(send):
    funded(send, ann=199, bob=199, cid=99)
    assert send("interest", rate=100) == paid(2)
    assert balances(send) == {"ann": 200, "bank": -2, "bob": 200, "cid": 99}
    assert len(send("history", account="cid")["entries"]) == 1


def test_works_exactly_with_huge_numbers(send):
    funded(send, ann=10**30 + 1)
    assert send("interest", rate=10**20) == paid((10**30 + 1) * 10**20 // 10_000)


def test_balances_of_zero_or_below_earn_nothing(send):
    funded(send, ann=0, bob=0)
    send("set_limit", account="bob", limit=500)
    send("withdraw", account="bob", amount=500)
    assert send("interest", rate=10_000) == paid(0)
    assert balances(send) == {"ann": 0, "bank": 0, "bob": -500}
    assert send("history", account="bank") == ok(entries=[])
    assert send("audit", first=9)["commands"][-1] == "interest"


def test_the_bank_earns_nothing_on_its_own_money(send):
    send("deposit", account="bank", amount=1000)
    assert send("interest", rate=150) == paid(0)
    assert balances(send) == {"bank": 1000}


def test_held_money_and_closed_accounts(send):
    funded(send, ann=1000, bob=0)
    send("hold", account="ann", amount=1000)
    send("close", account="bob")
    assert send("interest", rate=100) == paid(10)


def test_entries_bank_first_then_in_name_order(send):
    funded(send, bob=100, Cid=100, ann=100)
    send("interest", rate=100)

    def last(account):
        return send("history", account=account)["entries"][-1]

    assert last("bank") == {"number": 4, "kind": "interest", "amount": -3, "balance": -3, "day": 1}
    assert [last(name)["number"] for name in ("ann", "bob", "Cid")] == [5, 6, 7]
    assert last("ann") == {"number": 5, "kind": "interest", "amount": 1, "balance": 101, "day": 1}


def test_pays_frozen_accounts(send):
    funded(send, ann=1000, bob=1000)
    send("freeze", account="ann")
    assert send("interest", rate=100) == paid(20)
    assert balances(send) == {"ann": 1010, "bank": -20, "bob": 1010}


def test_frozen_bank_cannot_pay_a_frozen_account(send):
    funded(send, ann=1000)
    send("freeze", account="ann")
    send("freeze", account="bank")
    assert send("interest", rate=100) == refused("frozen")


def test_frozen_bank_cannot_pay(send):
    funded(send, ann=1000)
    send("freeze", account="bank")
    assert send("interest", rate=100) == refused("frozen")
    assert balances(send) == {"ann": 1000, "bank": 0}
    assert send("interest", rate=10) == refused("frozen")


def test_frozen_bank_does_not_matter_when_nothing_is_paid(send):
    funded(send, ann=1)
    send("freeze", account="bank")
    assert send("interest", rate=1) == paid(0)


@pytest.mark.parametrize("rate", [0, -1, 1.5, 150.0, True, "150", None])
def test_bad_rate(send, rate):
    funded(send, ann=1000)
    send("freeze", account="bank")
    assert send("interest", rate=rate) == refused("bad_amount")
    assert balances(send) == {"ann": 1000, "bank": 0}


def test_in_a_batch_and_undone(send):
    funded(send, ann=1000)
    commands = [{"do": "interest", "rate": 100}]
    failing = commands + [{"do": "open", "account": "ann"}]
    assert send("batch", commands=failing) == {"ok": False, "error": "exists", "at": 1}
    assert balances(send) == {"ann": 1000, "bank": 0}
    assert send("batch", commands=commands) == ok(results=[paid(10)])
    assert send("undo") == ok()
    assert balances(send) == {"ann": 1000, "bank": 0}
