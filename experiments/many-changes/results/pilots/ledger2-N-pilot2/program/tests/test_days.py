import pytest
from helpers import OK, refused, transfer


def limit(run, amount, account="ann"):
    return run("set_daily_limit", account=account, amount=amount)


def withdraw(run, amount):
    return run("withdraw", account="ann", amount=amount)


OVER = refused("over_daily_limit")


def test_next_day_answers_with_the_number(run):
    assert run("next_day") == {"ok": True, "day": 2, "failed": []}
    assert run("next_day") == {"ok": True, "day": 3, "failed": []}


def test_entries_carry_the_day_they_were_written(ann):
    ann("next_day")
    transfer(ann, "ann", "bob", 1)
    assert [e["day"] for e in ann("history", account="ann")["entries"]] == [1, 2]
    assert [e["day"] for e in ann("history", account="bob")["entries"]] == [2]


def test_answers_with_the_limit_valid_until_then(ann):
    assert limit(ann, 100) == {"ok": True, "before": None}
    assert limit(ann, 0, " ann ") == {"ok": True, "before": 100}
    assert limit(ann, None) == {"ok": True, "before": 0}
    assert withdraw(ann, 500)["ok"]


@pytest.mark.parametrize("amount", [-1, 1.0, True, "1", [1]])
@pytest.mark.parametrize("account", ["ann", "bank", "eve"])
def test_bad_amount(ann, account, amount):
    assert limit(ann, amount, account) == refused("bad_amount")


@pytest.mark.parametrize(
    "account, code",
    [(" ", "bad_name"), ("eve", "unknown_account"), ("bank", "reserved")],
)
def test_account_errors(run, account, code):
    assert limit(run, 1, account) == refused(code)
    assert limit(run, None, account) == refused(code)


def test_closed_account(ann):
    ann("close", account="bob")
    assert limit(ann, 1, "bob") == refused("closed")


def test_all_money_leaving_in_a_day_counts(ann):
    ann("hold", account="ann", amount=30)
    withdraw(ann, 10)
    transfer(ann, "ann", "bob", 20)
    ann("capture", hold=1)
    limit(ann, 100)
    assert withdraw(ann, 41) == OVER
    assert transfer(ann, "ann", "bob", 41) == OVER
    assert withdraw(ann, 40)["ok"]
    assert withdraw(ann, 1) == OVER


def test_money_coming_in_does_not_make_up_for_it(ann):
    limit(ann, 10)
    withdraw(ann, 10)
    ann("deposit", account="ann", amount=10)
    assert withdraw(ann, 1) == OVER


def test_a_new_day_starts_from_nothing(ann):
    limit(ann, 10)
    withdraw(ann, 10)
    ann("next_day")
    assert withdraw(ann, 10)["ok"]
    assert withdraw(ann, 1) == OVER


def test_fees_do_not_count_and_left_ignores_the_limit(ann):
    ann("set_fee", kind="withdraw", rate=1000)
    limit(ann, 100)
    assert withdraw(ann, 50) == {"ok": True, "balance": 445, "left": 445}
    assert withdraw(ann, 50)["ok"]


def test_refused_capture_keeps_the_hold(ann):
    ann("hold", account="ann", amount=20)
    limit(ann, 19)
    before = ann("history", account="ann")
    assert ann("capture", hold=1) == OVER
    assert ann("history", account="ann") == before
    assert ann("holds", account="ann")["holds"] == [{"hold": 1, "amount": 20}]
    ann("next_day")
    assert ann("capture", hold=1) == OVER
    limit(ann, 20)
    assert ann("capture", hold=1)["ok"]


def test_holding_is_not_limited(ann):
    limit(ann, 0)
    assert ann("hold", account="ann", amount=20)["ok"]


def test_comes_before_insufficient_and_after_frozen(ann):
    limit(ann, 10)
    assert withdraw(ann, 501) == OVER
    assert transfer(ann, "ann", "bob", 501) == OVER
    ann("freeze", account="ann")
    assert withdraw(ann, 501) == refused("frozen")
    assert limit(ann, 5) == {"ok": True, "before": 10}


def test_bank_has_no_daily_limit(run):
    assert run("withdraw", account="bank", amount=1000)["ok"]


def test_undo_takes_back_the_day_the_limit_and_what_left(ann):
    limit(ann, 10)
    withdraw(ann, 10)
    ann("next_day")
    assert ann("undo") == OK
    assert withdraw(ann, 1) == OVER
    assert ann("next_day") == {"ok": True, "day": 2, "failed": []}
    ann("undo")
    ann("undo")
    assert withdraw(ann, 10)["ok"]
    ann("undo")
    ann("undo")
    assert withdraw(ann, 500)["ok"]


def test_refused_batch_takes_back_the_day_and_what_left(ann):
    limit(ann, 10)
    commands = [
        {"do": "next_day"},
        {"do": "withdraw", "account": "ann", "amount": 10},
        {"do": "withdraw", "account": "ann", "amount": 1},
    ]
    reply = ann("batch", commands=commands)
    assert reply == {"ok": False, "error": "over_daily_limit", "at": 2}
    assert withdraw(ann, 10)["ok"]
    assert ann("next_day") == {"ok": True, "day": 2, "failed": []}
