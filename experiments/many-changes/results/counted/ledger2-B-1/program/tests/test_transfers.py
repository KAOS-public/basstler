import pytest

from test_accounts import OK, command, last, refused, run


def transfer(source="ann", target="bob", amount=100):
    return {"do": "transfer", "from": source, "to": target, "amount": amount}


ANN_AND_BOB = (
    command("open"),
    command("open", "bob"),
    command("deposit", amount=300),
)


def balances():
    return command("balance"), command("balance", "bob")


# What `balances` answers after ANN_AND_BOB if nothing has moved since.
UNMOVED = [{**OK, "balance": 300}, {**OK, "balance": 0}]


def test_transfer_moves_money_and_answers_what_is_left():
    answers = run(*ANN_AND_BOB, transfer(), *balances())
    assert answers[3:] == [
        {**OK, "left": 200},
        {**OK, "balance": 200},
        {**OK, "balance": 100},
    ]


def test_transfer_of_the_whole_balance():
    assert last(*ANN_AND_BOB, transfer(amount=300)) == {**OK, "left": 0}


def test_withdraw_answers_balance_and_left():
    answer = last(*ANN_AND_BOB, command("withdraw", amount=100))
    assert answer == {**OK, "balance": 200, "left": 200}


@pytest.mark.parametrize(
    "refusal, code",
    [
        (transfer(amount=301), "insufficient"),
        (transfer(target="ann"), "same_account"),
        (transfer(target="ann", amount=301), "same_account"),
        (transfer(amount=0), "bad_amount"),
        (transfer(source="eve"), "unknown_account"),
        (transfer(target="eve"), "unknown_account"),
        (transfer(target="eve", amount=301), "unknown_account"),
        (transfer(target=" bob "), "unknown_account"),
        (transfer(target=" ann "), "unknown_account"),
        (transfer("eve", "eve"), "unknown_account"),
        (transfer("eve", "eve", 0), "bad_amount"),
    ],
)
def test_refused_transfer_changes_nothing(refusal, code):
    answers = run(*ANN_AND_BOB, refusal, *balances())
    assert answers[3:] == [refused(code), *UNMOVED]


@pytest.mark.parametrize("amount", [-1, 1.5, 2.0, True, False, "5", None, [1]])
def test_transfer_bad_amount(amount):
    assert last(*ANN_AND_BOB, transfer(amount=amount)) == refused("bad_amount")


def test_transfer_keeps_large_amounts_exact():
    big = 10**30 + 1
    answers = run(
        command("open"),
        command("open", "bob"),
        command("deposit", amount=big + 1),
        transfer(amount=big),
        command("balance", "bob"),
    )
    assert answers[3:] == [{**OK, "left": 1}, {**OK, "balance": big}]
