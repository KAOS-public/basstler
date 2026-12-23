import pytest

from test_account_lists import ACCOUNTS, TOTAL, accounts, total
from test_accounts import OK, command, last, refused, run
from test_fees import set_fee
from test_freezing import freeze
from test_transfers import ANN_AND_BOB, transfer


def close(account="ann"):
    return command("close", account)


CLOSED = (command("open"), command("open", "bob"), close())


def test_close_an_empty_account():
    assert last(command("open"), close()) == OK


@pytest.mark.parametrize(
    "before",
    [
        [command("deposit", amount=1)],
        [command("set_limit", limit=5), command("withdraw", amount=5)],
        [command("deposit", amount=1), freeze()],
    ],
)
def test_balance_must_be_zero(before):
    answers = run(command("open"), *before, close(), ACCOUNTS)
    assert answers[-2] == refused("not_empty")
    assert len(answers[-1]["accounts"]) == 2


def test_frozen_empty_account_can_be_closed():
    assert last(command("open"), freeze(), close()) == OK


@pytest.mark.parametrize(
    "before", [[], [freeze("bank")], [set_fee(), *ANN_AND_BOB, transfer()]]
)
def test_bank_cannot_be_closed(before):
    assert last(*before, close("bank")) == refused("reserved")


@pytest.mark.parametrize("account", ["eve", " ann ", ""])
def test_close_looks_the_name_up_exactly(account):
    assert last(command("open"), close(account)) == refused("unknown_account")


def test_closed_account_still_answers_balance_and_history():
    answers = run(
        *ANN_AND_BOB,
        command("withdraw", amount=300),
        close(),
        command("balance"),
        command("history"),
    )
    assert answers[-2] == {**OK, "balance": 0}
    assert [each["amount"] for each in answers[-1]["entries"]] == [300, -300]


@pytest.mark.parametrize(
    "sent, error",
    [
        (command("deposit", amount=1), "closed"),
        (command("withdraw", amount=1), "closed"),
        (transfer(amount=1), "closed"),
        (transfer("bob", "ann", 1), "closed"),
        (freeze(), "closed"),
        (command("unfreeze"), "closed"),
        (command("set_limit", limit=1), "closed"),
        (close(), "closed"),
        (command("deposit", amount=0), "bad_amount"),
        (transfer(target="eve"), "unknown_account"),
        (transfer(target="ann"), "same_account"),
        (command("open"), "exists"),
        (command("open", " ann "), "exists"),
    ],
)
def test_naming_a_closed_account_is_refused(sent, error):
    assert last(*CLOSED, sent) == refused(error)


def test_closed_comes_before_frozen():
    answer = last(command("open"), freeze(), close(), command("deposit", amount=1))
    assert answer == refused("closed")


def test_closed_account_is_not_listed():
    answers = run(*CLOSED, ACCOUNTS, {**ACCOUNTS, "first": 1}, TOTAL)
    assert answers[-3:] == [
        accounts(("bank", 0), ("bob", 0)),
        accounts(("bank", 0)),
        total(0),
    ]


def test_only_accepted_close_is_audited():
    answer = last(*CLOSED, close(), close("bank"), {"do": "audit"})
    assert answer == {**OK, "commands": ["open", "open", "close"]}
