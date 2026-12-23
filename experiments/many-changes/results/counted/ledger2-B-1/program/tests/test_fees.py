import pytest

from test_accounts import OK, command, last, refused, run
from test_history import entries, entry, history
from test_transfers import ANN_AND_BOB, UNMOVED, balances, transfer

HUGE = 10**30


def set_fee(kind="withdraw", rate=1000):
    """A rate of 1000 is ten percent."""
    return {"do": "set_fee", "kind": kind, "rate": rate}


def withdraw(amount=100, account="ann"):
    return command("withdraw", account, amount=amount)


BOTH_FEES = (set_fee("withdraw"), set_fee("transfer"))
BANK_BALANCE = command("balance", "bank")


def test_bank_exists_from_the_start():
    answers = run(BANK_BALANCE, history("bank"), command("open", " bank "))
    assert answers == [{**OK, "balance": 0}, entries(), refused("exists")]


def test_bank_goes_below_zero_without_limit():
    answers = run(
        command("open"),
        withdraw(HUGE, "bank"),
        transfer("bank", "ann", HUGE),
        command("set_limit", "bank", limit=0),
        BANK_BALANCE,
    )
    assert answers[1:] == [
        {**OK, "balance": -HUGE, "left": None},
        {**OK, "left": None},
        {**OK, "before": 0},
        {**OK, "balance": -2 * HUGE},
    ]


def test_set_fee_answers_the_rate_before_for_each_kind():
    answers = run(
        set_fee("withdraw", 50),
        set_fee("transfer", 7),
        set_fee("withdraw", 0),
        set_fee("withdraw", 0),
        set_fee("transfer", 7),
    )
    assert [each["before"] for each in answers] == [0, 0, 50, 0, 7]


@pytest.mark.parametrize("rate", [-1, 1.5, 0.0, True, False, "5", None, [1]])
def test_bad_rate_changes_nothing(rate):
    answers = run(set_fee(), set_fee(rate=rate), set_fee())
    assert answers[1:] == [refused("bad_amount"), {**OK, "before": 1000}]


@pytest.mark.parametrize("kind", ["deposit", "", " withdraw", None, ["withdraw"]])
def test_unknown_kind_comes_before_bad_rate(kind):
    assert run(set_fee(kind, -1)) == [refused("unknown_command")]


@pytest.mark.parametrize(
    "amount, rate, fee",
    [
        (100, 50, 1),
        (200, 50, 1),
        (201, 50, 2),
        (1, 1, 1),
        (100, 0, 0),
        (100, 20000, 200),
        (HUGE + 1, 10000, HUGE + 1),
    ],
)
def test_fee_is_rounded_up(amount, rate, fee):
    answer = last(
        command("open"),
        command("deposit", amount=3 * HUGE),
        set_fee(rate=rate),
        withdraw(amount),
    )
    rest = 3 * HUGE - amount - fee
    assert answer == {**OK, "balance": rest, "left": rest}


def test_each_command_has_its_own_rate():
    answers = run(*ANN_AND_BOB, set_fee("transfer"), withdraw(), transfer())
    assert answers[-2:] == [
        {**OK, "balance": 200, "left": 200},
        {**OK, "left": 90},
    ]


def test_fee_entries_follow_those_of_the_command():
    answers = run(
        *ANN_AND_BOB,
        *BOTH_FEES,
        transfer(),
        withdraw(),
        history(),
        history("bob"),
        history("bank"),
    )
    assert answers[-3:] == [
        entries(
            entry(1, "deposit", 300, 300),
            entry(2, "transfer", -100, 200),
            entry(4, "fee", -10, 190),
            entry(6, "withdraw", -100, 90),
            entry(7, "fee", -10, 80),
        ),
        entries(entry(3, "transfer", 100, 100)),
        entries(entry(5, "fee", 10, 10), entry(8, "fee", 10, 20)),
    ]


def test_transfer_to_bank_pays_the_fee_too():
    answers = run(
        *ANN_AND_BOB,
        *BOTH_FEES,
        transfer(target="bank"),
        history("bank"),
    )
    assert answers[-2:] == [
        {**OK, "left": 190},
        entries(entry(3, "transfer", 100, 100), entry(5, "fee", 10, 110)),
    ]


def test_no_fee_when_the_money_leaves_bank():
    answers = run(
        command("open"),
        *BOTH_FEES,
        withdraw(100, "bank"),
        transfer("bank", "ann"),
        history("bank"),
    )
    assert answers[-1] == entries(
        entry(1, "withdraw", -100, -100), entry(2, "transfer", -100, -200)
    )


@pytest.mark.parametrize("change", [withdraw(273), transfer(amount=273)])
def test_amount_and_fee_must_both_be_there(change):
    answers = run(*ANN_AND_BOB, *BOTH_FEES, change, *balances(), BANK_BALANCE)
    assert answers[5:] == [
        refused("insufficient"),
        *UNMOVED,
        {**OK, "balance": 0},
    ]


def test_amount_and_fee_may_use_up_all_including_the_limit():
    answer = last(
        *ANN_AND_BOB,
        set_fee(),
        command("set_limit", limit=30),
        withdraw(300),
    )
    assert answer == {**OK, "balance": -30, "left": 0}


@pytest.mark.parametrize(
    "change, bank",
    [(withdraw(), 10), (transfer(), 10), (transfer(target="bank"), 110)],
)
def test_frozen_bank_still_gets_the_fee(change, bank):
    freeze = command("freeze", "bank")
    answers = run(*ANN_AND_BOB, *BOTH_FEES, freeze, change, BANK_BALANCE)
    assert answers[-2]["ok"]
    assert answers[-1] == {**OK, "balance": bank}


def test_frozen_bank_does_not_stop_a_command_without_fee():
    answer = last(*ANN_AND_BOB, command("freeze", "bank"), withdraw())
    assert answer == {**OK, "balance": 200, "left": 200}


def test_set_fee_is_audited_if_accepted():
    answer = last(set_fee(), set_fee(rate=-1), {"do": "audit"})
    assert answer == {**OK, "commands": ["set_fee"]}
