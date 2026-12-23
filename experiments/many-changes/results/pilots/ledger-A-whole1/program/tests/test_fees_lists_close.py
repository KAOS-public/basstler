def test_fees(ann):
    ann.ok("set_fee", kind="withdraw", amount=25)
    ann.ok("set_fee", kind="transfer", amount=10)
    assert ann.ok("withdraw", account="ann", amount=100)["balance"] == 875
    assert ann.error("withdraw", account="ann", amount=851) == "insufficient"
    ann.ok("transfer", from_="ann", to="bob", amount=100)
    assert ann.moves("ann")[-2:] == [(5, "transfer", -100), (7, "fee", -10)]
    assert ann.moves("bank") == [(4, "fee", 25), (8, "fee", 10)]


def test_bank_has_no_limit_and_pays_no_fee(ann):
    ann.ok("set_fee", kind="withdraw", amount=25)
    assert ann.ok("withdraw", account="bank", amount=9)["balance"] == -9
    ann.ok("set_limit", account="bank", limit=0)
    assert ann.error("open", account="bank") == "exists"


def test_frozen_bank_blocks_only_real_fees(ann):
    ann.ok("freeze", account="bank")
    ann.ok("withdraw", account="ann", amount=1)
    ann.ok("set_fee", kind="withdraw", amount=1)
    assert ann.error("withdraw", account="ann", amount=1) == "frozen"


def test_lists_are_sorted_without_case(bank):
    for name in ["cid", "ann", "Bob", "Ann"]:
        bank.fund(name, 1)
    names = [a["account"] for a in bank.ok("accounts")["accounts"]]
    assert names == ["Ann", "ann", "bank", "Bob", "cid"]
    assert bank.ok("total") == {"total": 4}


def test_close(ann):
    assert ann.error("close", account="ann") == "not_empty"
    assert ann.error("close", account="bank") == "reserved"
    ann.ok("freeze", account="bob")
    ann.ok("close", account="bob")
    assert ann.balance("bob") == 0
    assert ann.moves("bob") == []
    assert ann.error("open", account="bob") == "exists"
    for do in ["deposit", "withdraw", "hold"]:
        assert ann.error(do, account="bob", amount=1) == "closed"
    assert ann.error("transfer", from_="ann", to="bob", amount=1) == "closed"
    assert ann.error("available", account="bob") == "closed"
    assert [a["account"] for a in ann.ok("accounts")["accounts"]] == [
        "ann", "bank"]
