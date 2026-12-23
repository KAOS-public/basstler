"""Fees, lists of accounts, closing, holds, interest."""


def test_fees(two):
    assert two("set_fee", kind="transfer", rate=50)["before"] == 0
    answer = two("transfer", **{"from": "ann", "to": "bob"}, amount=101)
    assert answer["left"] == 898  # the fee of 0.505 cents is rounded up
    assert two.balance("bank") == 1
    entries = two("history", account="ann")["entries"]
    assert [e["kind"] for e in entries] == ["deposit", "transfer", "fee"]


def test_fee_must_be_covered(two):
    two("set_fee", kind="withdraw", rate=100)
    assert two.refused("withdraw", account="ann", amount=1000) == (
        "insufficient")


def test_bank_has_no_end_and_no_fee(two):
    two("set_fee", kind="transfer", rate=100)
    answer = two("transfer", **{"from": "bank", "to": "bob"}, amount=500)
    assert answer["left"] is None
    assert two.balance("bank") == -500
    assert two("available", account="bank")["available"] is None


def test_list_order_and_total(bank):
    for name in ("bob", "ann", "Ann", "Zed"):
        bank("open", account=name)
    listed = [a["account"] for a in bank("accounts")["accounts"]]
    assert listed == ["bank", "Ann", "ann", "bob", "Zed"]
    assert bank("total")["total"] == 0


def test_closing(two):
    assert two.refused("close", account="ann") == "not_empty"
    assert two.refused("close", account="bank") == "reserved"
    assert two("close", account="bob") == {"ok": True}
    assert two.balance("bob") == 0
    assert two("history", account="bob")["ok"]
    assert two.refused("open", account="bob") == "exists"
    assert two.refused("deposit", account="bob", amount=1) == "closed"
    assert two.refused("holds", account="bob") == "closed"
    assert len(two("accounts")["accounts"]) == 2


def test_holds(two):
    assert two("hold", account="ann", amount=600)["hold"] == 1
    assert two("hold", account="ann", amount=100)["hold"] == 2
    assert [h["hold"] for h in two("holds", account="ann")["holds"]] == [2, 1]
    assert two("available", account="ann")["available"] == 300
    assert two.refused("withdraw", account="ann", amount=301) == (
        "insufficient")


def test_ending_holds(two):
    two("hold", account="ann", amount=600)
    two("hold", account="ann", amount=100)
    assert two("capture", hold=1) == {"ok": True, "left": 300}
    assert two("release", hold=2) == {"ok": True}
    assert two.refused("release", hold=2) == "unknown_hold"
    assert two.refused("capture", hold=True) == "unknown_hold"
    assert two.balance("ann") == 400


def test_hold_blocks_lower_limit_and_closing(two):
    two("set_limit", account="bob", limit=100)
    two("hold", account="bob", amount=100)
    assert two.refused("set_limit", account="bob", limit=99) == "insufficient"
    assert two.refused("close", account="bob") == "not_empty"


def test_interest(two):
    two("freeze", account="ann")
    assert two("interest", rate=150) == {"ok": True, "paid": 15, "left": None}
    assert two.balance("ann") == 1015
    assert two.balance("bank") == -15
    assert two.refused("interest", rate=0) == "bad_amount"


def test_frozen_bank_pays_no_interest(two):
    two("freeze", account="bank")
    assert two.refused("interest", rate=100) == "frozen"
