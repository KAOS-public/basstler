"""Days, daily limits, planned payments, summaries."""

PAY = {"from": "ann", "to": "bob", "amount": 100}


def test_daily_limit(two):
    two("withdraw", account="ann", amount=60)
    answer = two("set_daily_limit", account="ann", amount=100)
    assert answer["before"] is None
    assert two.refused("withdraw", account="ann", amount=41) == (
        "over_daily_limit")
    assert two("withdraw", account="ann", amount=40)["ok"]
    two("next_day")
    assert two("withdraw", account="ann", amount=100)["ok"]
    assert two.refused("set_daily_limit", account="bank", amount=1) == (
        "reserved")


def test_fees_do_not_count_for_daily_limit(two):
    two("set_fee", kind="withdraw", rate=1000)
    two("set_daily_limit", account="ann", amount=100)
    assert two("withdraw", account="ann", amount=100)["ok"]


def test_planned_payments(two):
    assert two("schedule", **PAY, day=2)["payment"] == 1
    assert two("schedule", **{**PAY, "amount": 5000}, day=2)["payment"] == 2
    assert two("schedule", **PAY, day=3)["payment"] == 3
    listed = two("payments")["payments"]
    assert [p["payment"] for p in listed] == [3, 2, 1]
    assert two("next_day") == {
        "ok": True, "day": 2,
        "failed": [{"payment": 2, "error": "insufficient"}]}
    assert two.balance("bob") == 100
    assert two.refused("cancel_payment", payment=1) == "unknown_payment"
    assert two("cancel_payment", payment=3) == {"ok": True}


def test_bad_day(two):
    assert two.refused("schedule", **PAY, day=1) == "bad_day"
    assert two.refused("summary", day=2) == "bad_day"
    assert two.refused("summary", day=0) == "bad_day"


def test_closing_ends_payments(two):
    two("schedule", **PAY, day=2)
    two("close", account="bob")
    assert two("payments")["payments"] == []


def test_summary(two):
    two("set_fee", kind="withdraw", rate=1000)
    two("next_day")
    two("withdraw", account="ann", amount=100)
    bank_item, ann, _ = two("summary", day=2)["accounts"]
    assert ann == {"account": "ann", "start": 1000, "in": 0, "out": 100,
                   "fees": 10, "end": 890}
    assert bank_item["in"] == 10
    assert len(two("summary", day=1, first=1)["accounts"]) == 1
