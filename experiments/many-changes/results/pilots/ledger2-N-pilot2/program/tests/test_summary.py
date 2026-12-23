import pytest
from helpers import refused, transfer


def summary(run, day, **fields):
    return run("summary", day=day, **fields)


def item(account, start, came_in, out, fees, end):
    return {
        "account": account,
        "start": start,
        "in": came_in,
        "out": out,
        "fees": fees,
        "end": end,
    }


def of(run, day, account="ann"):
    items = summary(run, day)["accounts"]
    return next(i for i in items if i["account"] == account)


def test_sums_up_a_day_with_fees(ann):
    ann("set_fee", kind="withdraw", rate=1000)
    ann("next_day")
    ann("deposit", account="ann", amount=50)
    ann("withdraw", account="ann", amount=30)
    assert summary(ann, 2) == {
        "ok": True,
        "accounts": [
            item("bank", 0, 3, 0, 0, 3),
            item("ann", 500, 50, 30, 3, 517),
            item("bob", 0, 0, 0, 0, 0),
        ],
    }


def test_earlier_days_and_quiet_days(ann):
    ann("next_day")
    ann("next_day")
    transfer(ann, "ann", "bob", 100)
    assert of(ann, 1) == item("ann", 0, 500, 0, 0, 500)
    assert of(ann, 2) == item("ann", 500, 0, 0, 0, 500)
    assert of(ann, 3) == item("ann", 500, 0, 100, 0, 400)
    assert of(ann, 1, "bob") == item("bob", 0, 0, 0, 0, 0)


def test_planned_payment_and_interest_count(ann):
    ann("schedule", **{"from": "ann", "to": "bob", "amount": 100, "day": 2})
    ann("next_day")
    ann("interest", rate=1000)
    assert of(ann, 2) == item("ann", 500, 40, 100, 0, 440)
    assert of(ann, 2, "bank") == item("bank", 0, 0, 50, 0, -50)


@pytest.mark.parametrize("day", [0, -1, 2, 1.0, True, "1", None, [1]])
def test_bad_day(ann, day):
    assert summary(ann, day) == refused("bad_day")


def test_closed_left_out_and_renamed_keeps_its_day(ann):
    ann("close", account="bob")
    ann("rename", account="ann", name="zoe")
    assert summary(ann, 1)["accounts"] == [
        item("bank", 0, 0, 0, 0, 0),
        item("zoe", 0, 500, 0, 0, 500),
    ]


def test_first_shortens_the_list(ann):
    assert summary(ann, 1, first=1)["accounts"] == [item("bank", 0, 0, 0, 0, 0)]
    assert summary(ann, 9, first=0) == refused("bad_amount")


def test_reading_is_not_audited_or_undone(ann):
    before = ann("audit")
    summary(ann, 1)
    assert ann("audit") == before
    ann("undo")
    assert of(ann, 1) == item("ann", 0, 0, 0, 0, 0)
