import pytest

from test_accounts import OK, command, last, refused, run
from test_fees import HUGE, set_fee, withdraw
from test_transfers import ANN_AND_BOB, transfer

ACCOUNTS = {"do": "accounts"}
TOTAL = {"do": "total"}


def accounts(*pairs):
    listed = [{"account": name, "balance": balance} for name, balance in pairs]
    return {**OK, "accounts": listed}


def total(amount):
    return {**OK, "total": amount}


def test_only_bank_at_the_start():
    assert run(ACCOUNTS, TOTAL) == [accounts(("bank", 0)), total(0)]


def test_accounts_answers_every_balance():
    answer = last(*ANN_AND_BOB, transfer(), command("freeze"), ACCOUNTS)
    assert answer == accounts(("bank", 0), ("ann", 200), ("bob", 100))


def test_bank_first_then_without_regard_to_case_then_by_plain_text():
    names = ["carl", "ann", "Bob", "Ann", "ANN", "Zed", "bank2", "Bank"]
    answer = last(*[command("open", name) for name in names], ACCOUNTS)
    listed = [each["account"] for each in answer["accounts"]]
    assert listed == ["bank", "ANN", "Ann", "ann", "Bank", "bank2", "Bob", "carl", "Zed"]


def test_total_adds_all_balances_including_bank_and_negative_ones():
    answers = run(
        *ANN_AND_BOB,
        set_fee(),
        withdraw(),
        command("set_limit", "bob", limit=50),
        withdraw(40, "bob"),
        TOTAL,
    )
    assert answers[-1] == total(300 - 100 - 40)


def test_total_stays_exact_with_huge_amounts():
    deposit = command("deposit", amount=HUGE + 1)
    assert last(command("open"), deposit, deposit, TOTAL) == total(2 * HUGE + 2)


def test_first_keeps_the_first_accounts_in_order():
    answers = run(*ANN_AND_BOB, {**ACCOUNTS, "first": 2}, {**ACCOUNTS, "first": 9})
    assert answers[-2:] == [
        accounts(("bank", 0), ("ann", 300)),
        accounts(("bank", 0), ("ann", 300), ("bob", 0)),
    ]


@pytest.mark.parametrize("first", [0, 1.5, True, "1", None])
def test_bad_first(first):
    assert run({**ACCOUNTS, "first": first}) == [refused("bad_amount")]


def test_total_does_not_look_at_first():
    assert run({**TOTAL, "first": 0}) == [total(0)]


def test_neither_is_audited():
    assert last(ACCOUNTS, TOTAL, {"do": "audit"}) == {**OK, "commands": []}
