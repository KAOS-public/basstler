import pytest

from test_accounts import OK, command, last, refused, run
from test_fees import set_fee
from test_freezing import freeze
from test_transfers import ANN_AND_BOB, transfer


def set_minimum(amount=200, account="ann", **fields):
    return command("set_minimum", account, amount=amount, **fields)


def deposit(amount=500):
    return command("deposit", amount=amount)


FUNDED = (command("open"), deposit())


def test_before_is_the_minimum_valid_until_then():
    answers = run(*FUNDED, set_minimum(200), set_minimum(50), set_minimum(0))
    assert [each["before"] for each in answers[2:]] == [0, 200, 50]


def test_only_what_leaves_the_minimum_can_be_taken():
    answers = run(
        *FUNDED,
        set_minimum(),
        command("available"),
        command("withdraw", amount=301),
        command("withdraw", amount=300),
    )
    assert answers[3:] == [
        {**OK, "available": 300},
        refused("insufficient"),
        {**OK, "balance": 200, "left": 0},
    ]


def test_credit_limit_does_not_count_until_the_minimum_is_0_again():
    answers = run(
        *FUNDED,
        command("set_limit", limit=1000),
        set_minimum(),
        command("available"),
        command("set_limit", limit=0),
        command("set_limit", limit=1000),
        set_minimum(0),
        command("available"),
    )
    assert answers[4] == {**OK, "available": 300}
    assert answers[5] == {**OK, "before": 1000}
    assert answers[-1] == {**OK, "available": 1500}


def test_fee_must_leave_the_minimum_too():
    answers = run(
        set_fee("transfer", 1000),
        *ANN_AND_BOB,
        set_minimum(190),
        transfer(amount=101),
        transfer(amount=100),
    )
    assert answers[-2:] == [refused("insufficient"), {**OK, "left": 0}]


def test_hold_must_leave_the_minimum():
    answers = run(
        *FUNDED,
        set_minimum(),
        command("hold", amount=301),
        command("hold", amount=300),
        command("capture", hold=1),
    )
    assert answers[3] == refused("insufficient")
    assert answers[-1] == {**OK, "left": 0}


@pytest.mark.parametrize(
    "before, amount",
    [
        ([], 501),
        ([command("set_limit", limit=900)], 501),
        ([command("hold", amount=1)], 500),
    ],
)
def test_minimum_the_account_does_not_have(before, amount):
    answers = run(*FUNDED, *before, set_minimum(amount), set_minimum(0))
    assert answers[-2:] == [refused("insufficient"), {**OK, "before": 0}]


def test_minimum_of_exactly_what_is_not_held():
    answer = last(*FUNDED, command("hold", amount=100), set_minimum(400))
    assert answer == {**OK, "before": 0}


def test_0_is_accepted_below_zero():
    answer = last(
        command("open"),
        command("set_limit", limit=5),
        command("withdraw", amount=5),
        set_minimum(0),
    )
    assert answer == {**OK, "before": 0}


def test_account_with_a_minimum_cannot_be_closed():
    answer = last(*FUNDED, set_minimum(), command("close"))
    assert answer == refused("not_empty")


@pytest.mark.parametrize("amount", [-1, 1.5, 0.0, True, "5", None])
def test_bad_minimum(amount):
    assert last(set_minimum(amount)) == refused("bad_amount")


@pytest.mark.parametrize("amount", [0, 5])
def test_bank_is_reserved(amount):
    assert last(set_minimum(amount, "bank")) == refused("reserved")


def test_unknown_and_closed_account():
    assert last(set_minimum()) == refused("unknown_account")
    closed = last(command("open"), command("close"), set_minimum())
    assert closed == refused("closed")


def test_needs_the_owner():
    owned = (*FUNDED, command("set_owner", owner="eve"))
    assert last(*owned, set_minimum(900)) == refused("not_allowed")
    assert last(*owned, set_minimum(by="eve")) == {**OK, "before": 0}


def test_stays_possible_on_a_frozen_account():
    assert last(*FUNDED, freeze(), set_minimum()) == {**OK, "before": 0}


def test_minimum_goes_with_a_renamed_account():
    answers = run(
        *FUNDED,
        set_minimum(),
        command("rename", name="eve"),
        command("available", "eve"),
        command("open"),
        command("available"),
    )
    assert answers[4] == {**OK, "available": 300}
    assert answers[-1] == {**OK, "available": 0}


def test_undo_takes_the_minimum_back():
    answers = run(
        *FUNDED, set_minimum(), command("undo"), command("available")
    )
    assert answers[-1] == {**OK, "available": 500}


def test_refused_batch_sets_no_minimum():
    batch = {"do": "batch", "commands": [set_minimum(), set_minimum(900)]}
    answers = run(*FUNDED, batch, command("available"))
    assert answers[-2] == {**refused("insufficient"), "at": 1}
    assert answers[-1] == {**OK, "available": 500}


def test_payment_that_breaks_the_minimum_is_dropped():
    answer = last(
        *ANN_AND_BOB,
        command("schedule", **{"from": "ann", "to": "bob"}, amount=200, day=2),
        set_minimum(200),
        command("next_day"),
    )
    assert answer["failed"] == [{"payment": 1, "error": "insufficient"}]
