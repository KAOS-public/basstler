import pytest

from test_interest import funded, run  # noqa: F401 (run: fixture)


def summary(run, day, **fields):
    return run("summary", day=day, **fields)["accounts"]


def item(account, start=0, received=0, out=0, fees=0, end=0):
    return {"account": account, "start": start, "in": received, "out": out,
            "fees": fees, "end": end}


def test_in_out_and_fees_of_a_day(run):
    funded(run, ann=100, bob=0)
    run("set_fee", kind="transfer", rate=1000)
    run("next_day")
    run("deposit", account="ann", amount=50)
    run("transfer", **{"from": "ann", "to": "bob", "amount": 30})
    assert run("summary", day=2) == {"ok": True, "accounts": [
        item("bank", received=3, end=3),
        item("ann", start=100, received=50, out=30, fees=3, end=117),
        item("bob", received=30, end=30),
    ]}


def test_earlier_and_quiet_days(run):
    funded(run, ann=100)
    run("next_day")
    run("next_day")
    run("withdraw", account="ann", amount=40)
    assert summary(run, 1)[1] == item("ann", received=100, end=100)
    assert summary(run, 2)[1] == item("ann", start=100, end=100)
    assert summary(run, 3)[1] == item("ann", start=100, out=40, end=60)


def test_account_opened_later_and_negative_balance(run):
    run("next_day")
    funded(run, ann=0)
    run("set_limit", account="ann", limit=10)
    run("withdraw", account="ann", amount=10)
    assert summary(run, 1)[1] == item("ann")
    assert summary(run, 2)[1] == item("ann", out=10, end=-10)


def test_list_order_closed_left_out_renamed_and_first(run):
    funded(run, cy=0, Bob=5, ann=0, gone=0)
    run("close", account="gone")
    run("rename", account="Bob", name="bea")
    names = [each["account"] for each in summary(run, 1)]
    assert names == ["bank", "ann", "bea", "cy"]
    assert summary(run, 1)[2] == item("bea", received=5, end=5)
    assert summary(run, 1, first=2) == summary(run, 1)[:2]


@pytest.mark.parametrize("day", [0, -1, 2, 1.0, "1", True, None])
def test_bad_day(run, day):
    assert run("summary", day=day) == {"ok": False, "error": "bad_day"}


def test_bad_first_comes_before_bad_day(run):
    answer = run("summary", day=0, first=0)
    assert answer == {"ok": False, "error": "bad_amount"}


def test_only_reads(run):
    funded(run, ann=1)
    run("summary", day=1)
    assert run("audit")["commands"] == ["open", "deposit"]
    run("undo")
    assert summary(run, 1)[1] == item("ann")


def test_in_batch(run):
    funded(run, ann=1)
    commands = [{"do": "next_day"}, {"do": "summary", "day": 2}]
    result = run("batch", commands=commands)["results"][1]
    assert result["accounts"][1] == item("ann", start=1, end=1)
