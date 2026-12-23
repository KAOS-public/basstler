import pytest

# `run` is a fixture: `ann` holds 1000 cents, `bob` nothing.
from test_fees import ok, refused, run, set_fee, transfer, withdraw


def summary(run, day, **fields):
    return run("summary", day=day, **fields)


def item(account, start=0, received=0, out=0, fees=0, end=0):
    return {
        "account": account,
        "start": start,
        "in": received,
        "out": out,
        "fees": fees,
        "end": end,
    }


def of(run, name, day):
    entries = summary(run, day)["accounts"]
    return next(entry for entry in entries if entry["account"] == name)


def test_sums_up_money_and_fees_of_the_day(run):
    set_fee(run, 1000)
    set_fee(run, 1000, "transfer")
    run("next_day")
    run("deposit", account="ann", amount=50)
    withdraw(run, 100)
    transfer(run, 200)
    assert summary(run, 2) == ok(
        accounts=[
            item("bank", received=30, end=30),
            item("ann", start=1000, received=50, out=300, fees=30, end=720),
            item("bob", received=200, end=200),
        ]
    )


def test_an_earlier_day_ignores_later_entries(run):
    run("next_day")
    withdraw(run, 100)
    assert of(run, "ann", 1) == item("ann", received=1000, end=1000)


def test_a_day_without_entries_keeps_the_balance(run):
    run("next_day")
    run("next_day")
    withdraw(run, 100)
    assert of(run, "ann", 2) == item("ann", start=1000, end=1000)
    assert of(run, "bob", 2) == item("bob")


def test_interest_paid_by_the_bank_is_out(run):
    run("next_day")
    run("interest", rate=100)
    assert of(run, "bank", 2) == item("bank", out=10, end=-10)
    assert of(run, "ann", 2) == item("ann", start=1000, received=10, end=1010)


def test_scheduled_payments_count_on_the_day_they_run(run):
    set_fee(run, 1000, "transfer")
    run("schedule", amount=100, to="bob", day=2, **{"from": "ann"})
    run("next_day")
    assert of(run, "ann", 2) == item("ann", start=1000, out=100, fees=10, end=890)


def test_capture_is_out_and_holding_is_not(run):
    run("hold", account="ann", amount=40)
    run("hold", account="ann", amount=60)
    run("capture", hold=1)
    assert of(run, "ann", 1) == item("ann", received=1000, out=40, end=960)


def test_renamed_accounts_keep_their_days_and_closed_ones_are_left_out(run):
    run("rename", account="ann", name="zoe")
    run("close", account="bob")
    assert summary(run, 1) == ok(
        accounts=[item("bank"), item("zoe", received=1000, end=1000)]
    )


@pytest.mark.parametrize("day", [0, -1, 3, 1.0, True, "1", None, []])
def test_bad_day(run, day):
    run("next_day")
    assert summary(run, day) == refused("bad_day")


def test_first_shortens_the_list_and_is_checked_before_the_day(run):
    assert summary(run, 1, first=1) == ok(accounts=[item("bank")])
    assert summary(run, 9, first=0) == refused("bad_amount")


def test_only_reads(run):
    before = run("audit")
    summary(run, 1)
    assert run("audit") == before
