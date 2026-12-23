import pytest

from test_accounts import OK, command, refused, run

NEXT = {"do": "next_day"}
UNDO = {"do": "undo"}


def daily(amount, account="ann"):
    return command("set_daily_limit", account, amount=amount)


def withdraw(amount):
    return command("withdraw", amount=amount)


def transfer(amount, source="ann", target="bob"):
    return {"do": "transfer", "from": source, "to": target, "amount": amount}


OVER = refused("over_daily_limit")
START = (command("open"), command("open", "bob"), command("deposit", amount=1000))


def after_start(*requests):
    return run(*START, *requests)[len(START) :]


def test_next_day_counts_from_day_one():
    assert run(NEXT, NEXT) == [
        {**OK, "day": 2, "failed": []},
        {**OK, "day": 3, "failed": []},
    ]


def test_entries_carry_their_day():
    answers = after_start(NEXT, withdraw(1), command("history"))
    assert [entry["day"] for entry in answers[-1]["entries"]] == [1, 2]


def test_set_daily_limit_answers_before():
    answers = after_start(daily(5), daily(0), daily(None), daily(7))
    assert [a["before"] for a in answers] == [None, 5, 0, None]


@pytest.mark.parametrize("amount", [-1, 1.0, True, "1"])
def test_bad_daily_limit(amount):
    assert run(daily(amount)) == [refused("bad_amount")]


def test_daily_limit_refusals():
    assert run(daily(1)) == [refused("unknown_account")]
    assert run(daily(None, "bank")) == [refused("reserved")]
    answers = run(command("open"), command("close"), daily(1))
    assert answers[-1] == refused("closed")


def test_limit_is_reached_exactly_and_starts_anew_each_day():
    answers = after_start(daily(100), withdraw(60), transfer(40), withdraw(1))
    assert [a["ok"] for a in answers] == [True, True, True, False]
    assert answers[-1] == OVER
    assert after_start(daily(100), withdraw(100), NEXT, withdraw(100))[-1]["ok"]


def test_money_taken_before_the_limit_was_set_counts():
    deposit = command("deposit", amount=9)
    answers = after_start(withdraw(60), daily(50), withdraw(1), deposit)
    assert answers[-2] == OVER
    assert answers[-1]["ok"]


def test_fees_do_not_count():
    fee = {"do": "set_fee", "kind": "withdraw", "rate": 1000}
    answers = after_start(fee, daily(100), withdraw(100), command("balance"))
    assert answers[-1] == {**OK, "balance": 890}


def test_over_daily_limit_comes_before_insufficient_and_after_frozen():
    assert after_start(daily(10), withdraw(5000))[-1] == OVER
    answers = after_start(daily(10), command("freeze"), withdraw(50))
    assert answers[-1] == refused("frozen")


def test_capture_counts_on_its_day_and_keeps_the_hold_when_refused():
    hold = command("hold", amount=80)
    capture = {"do": "capture", "hold": 1}
    answers = after_start(daily(50), hold, capture, command("holds"))
    assert answers[-2] == OVER
    assert answers[-1]["holds"] == [{"hold": 1, "amount": 80}]
    answers = after_start(hold, NEXT, capture, daily(80), withdraw(1))
    assert answers[-1] == OVER


def test_bank_has_no_daily_limit():
    assert after_start(transfer(5000, source="bank"))[-1]["ok"]


def test_undo_gives_back_day_and_count():
    answers = after_start(daily(10), withdraw(10), NEXT, UNDO, withdraw(1))
    assert answers[-1] == OVER
    answers = after_start(daily(10), withdraw(10), UNDO, withdraw(10))
    assert answers[-1]["ok"]


def test_batch_counts_earlier_commands_and_a_refused_one_counts_nothing():
    batch = {"do": "batch", "commands": [NEXT, withdraw(6), withdraw(6)]}
    answers = after_start(daily(10), batch, NEXT, withdraw(10))
    assert answers[1] == {**OVER, "at": 2}
    assert answers[2] == {**OK, "day": 2, "failed": []}
    assert answers[3]["ok"]
