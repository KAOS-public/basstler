import pytest


@pytest.mark.parametrize("balance, paid", [
    (50, 0), (150, 2), (250, 2), (251, 3), (149, 1)])
def test_interest_rounds_half_to_even(bank, balance, paid):
    bank.fund("ann", balance)
    assert bank.ok("interest", rate=100) == {"paid": paid}


def test_interest_entries(bank):
    for name in ["bob", "Ann", "cid"]:
        bank.fund(name, 1000)
    bank.ok("freeze", account="cid")
    assert bank.ok("interest", rate=150) == {"paid": 30}
    assert bank.moves("bank") == [(4, "interest", -30)]
    assert bank.moves("Ann")[-1] == (5, "interest", 15)
    assert bank.moves("bob")[-1] == (6, "interest", 15)
    assert bank.error("interest", rate=0) == "bad_amount"
    bank.ok("freeze", account="bank")
    assert bank.error("interest", rate=150) == "frozen"


def test_daily_limit(ann):
    ann.ok("set_fee", kind="withdraw", amount=50)
    ann.ok("withdraw", account="ann", amount=60)
    ann.ok("set_daily_limit", account="ann", amount=100)
    assert ann.error("withdraw", account="ann",
                     amount=41) == "over_daily_limit"
    assert ann.error("transfer", from_="ann", to="bob",
                     amount=5000) == "over_daily_limit"
    ann.ok("withdraw", account="ann", amount=40)
    assert ann.ok("next_day") == {"day": 2, "failed": []}
    ann.ok("withdraw", account="ann", amount=100)
    ann.ok("set_daily_limit", account="ann", amount=None)
    ann.ok("withdraw", account="ann", amount=100)
    assert ann.error("set_daily_limit", account="bank", amount=1) == "reserved"


def test_planned_payments(ann):
    def plan(amount, day):
        return ann.ok("schedule", from_="ann", to="bob", amount=amount,
                      day=day)["payment"]

    assert [plan(5000, 2), plan(100, 3), plan(100, 2)] == [1, 2, 3]
    assert [p["payment"] for p in ann.ok("payments")["payments"]] == [1, 3, 2]
    assert ann.error("schedule", from_="no", to="no", amount=1,
                     day=1) == "bad_day"
    assert ann.ok("next_day") == {
        "day": 2, "failed": [{"payment": 1, "error": "insufficient"}]}
    assert ann.balance("bob") == 100
    assert ann.error("cancel_payment", payment=3) == "unknown_payment"
    ann.ok("cancel_payment", payment=2)
    assert ann.ok("payments") == {"payments": []}
    ann.ok("undo")
    ann.ok("undo")
    assert len(ann.ok("payments")["payments"]) == 3
    assert ann.balance("bob") == 0
