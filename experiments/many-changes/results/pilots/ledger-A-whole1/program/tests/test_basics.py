import pytest


def test_open_deposit_withdraw(bank):
    assert bank("open", account="ann") == {"ok": True}
    assert bank.error("open", account="ann") == "exists"
    assert bank.ok("deposit", account="ann", amount=500) == {"balance": 500}
    assert bank.ok("withdraw", account="ann", amount=200) == {"balance": 300}
    assert bank.error("withdraw", account="ann", amount=301) == "insufficient"
    assert bank.balance("ann") == 300


@pytest.mark.parametrize("amount", [0, -1, 1.5, True, "5", None])
def test_bad_amount_comes_before_unknown_account(bank, amount):
    assert bank.error("deposit", account="no", amount=amount) == "bad_amount"


def test_unknown(bank):
    assert bank.error("balance", account="no") == "unknown_account"
    assert bank.error("dance") == "unknown_command"
    assert bank.error(["x"]) == "unknown_command"


def test_transfer(ann):
    assert ann("transfer", from_="ann", to="bob", amount=100) == {"ok": True}
    assert (ann.balance("ann"), ann.balance("bob")) == (900, 100)
    assert ann.error("transfer", from_="ann", to="ann",
                     amount=1) == "same_account"
    assert ann.error("transfer", from_="no", to="no",
                     amount=1) == "unknown_account"


def test_history_and_refusals_record_nothing(ann):
    ann.ok("transfer", from_="ann", to="bob", amount=100)
    ann.error("withdraw", account="bob", amount=101)
    assert ann.moves("ann") == [(1, "deposit", 1000), (2, "transfer", -100)]
    assert ann.ok("history", account="bob")["entries"] == [
        {"number": 3, "day": 1, "kind": "transfer", "amount": 100,
         "balance": 100}]


def test_freeze(ann):
    ann.ok("freeze", account="ann")
    ann.ok("freeze", account="ann")
    assert ann.error("withdraw", account="ann", amount=5000) == "frozen"
    assert ann.error("deposit", account="ann", amount=1) == "frozen"
    ann.ok("set_limit", account="ann", limit=5)
    ann.ok("unfreeze", account="ann")
    ann.ok("deposit", account="ann", amount=1)


def test_credit_limit(ann):
    ann.ok("set_limit", account="bob", limit=300)
    assert ann.ok("withdraw", account="bob", amount=300)["balance"] == -300
    assert ann.error("set_limit", account="bob", limit=299) == "insufficient"
    assert ann.error("set_limit", account="bob", limit=-1) == "bad_amount"


def test_audit_lists_accepted_changes_only(ann):
    ann.error("open", account="ann")
    ann.ok("balance", account="ann")
    ann.ok("audit")
    assert ann.ok("audit")["commands"] == ["open", "deposit", "open"]
