import pytest

from test_accounts import OK, command, last, refused, run
from test_transfers import ANN_AND_BOB, UNMOVED, balances, transfer


def freeze(account="ann"):
    return command("freeze", account)


def unfreeze(account="ann"):
    return command("unfreeze", account)


def test_freeze_and_unfreeze_are_accepted_also_when_repeated():
    answers = run(command("open"), unfreeze(), freeze(), freeze(), unfreeze())
    assert answers == [OK] * 5


def test_one_unfreeze_ends_repeated_freezing():
    answer = last(
        command("open"),
        freeze(),
        freeze(),
        unfreeze(),
        command("deposit", amount=1),
    )
    assert answer == {**OK, "balance": 1}


@pytest.mark.parametrize(
    "frozen, change",
    [
        ("ann", command("withdraw", amount=1)),
        ("ann", command("withdraw", amount=301)),
        ("ann", transfer()),
        ("ann", transfer(amount=301)),
    ],
)
def test_money_cannot_be_taken_out_of_a_frozen_account(frozen, change):
    answers = run(*ANN_AND_BOB, freeze(frozen), change, *balances())
    assert answers[4:] == [refused("frozen"), *UNMOVED]


@pytest.mark.parametrize(
    "frozen, change, after",
    [
        ("ann", command("deposit", amount=1), (301, 0)),
        ("bob", transfer(), (200, 100)),
        ("ann", transfer("bob", "ann", 1), (300, 0)),
    ],
)
def test_money_can_reach_a_frozen_account(frozen, change, after):
    fund = command("deposit", "bob", amount=1)
    answers = run(*ANN_AND_BOB, fund, freeze(frozen), change, *balances())
    assert answers[5]["ok"]
    ann, bob = after
    moved_from_bob = 1 if change.get("from") == "bob" else 0
    assert answers[6:] == [
        {**OK, "balance": ann + moved_from_bob},
        {**OK, "balance": bob + 1 - moved_from_bob},
    ]


def test_frozen_source_is_refused_before_insufficient_but_target_is_not():
    too_much = transfer(amount=301)
    assert last(*ANN_AND_BOB, freeze("bob"), too_much) == refused("insufficient")


def test_refused_as_frozen_writes_no_entry_and_uses_no_number():
    answer = last(
        *ANN_AND_BOB,
        freeze(),
        transfer(),
        command("deposit", amount=1),
        command("history"),
    )
    assert [each["number"] for each in answer["entries"]] == [1, 2]


def test_other_accounts_and_reading_stay_possible():
    answers = run(
        *ANN_AND_BOB,
        freeze(),
        command("deposit", "bob", amount=5),
        command("balance"),
        command("history", first=1),
        command("open"),
    )
    assert answers[4:6] == [{**OK, "balance": 5}, {**OK, "balance": 300}]
    assert len(answers[6]["entries"]) == 1
    assert answers[7] == refused("exists")


@pytest.mark.parametrize(
    "change, code",
    [
        (command("deposit", amount=0), "bad_amount"),
        (transfer(target="eve"), "unknown_account"),
        (transfer(target="ann"), "same_account"),
    ],
)
def test_earlier_errors_come_before_frozen(change, code):
    assert last(*ANN_AND_BOB, freeze(), change) == refused(code)


@pytest.mark.parametrize("do", ["freeze", "unfreeze"])
@pytest.mark.parametrize("account", ["bob", "", " ann "])
def test_freezing_a_missing_account(do, account):
    answer = last(command("open"), command(do, account))
    assert answer == refused("unknown_account")


def test_frozen_bank_receives_but_gives_nothing():
    answers = run(
        command("open"),
        freeze("bank"),
        command("deposit", "bank", amount=5),
        command("withdraw", "bank", amount=1),
        transfer("bank", "ann", 1),
        command("balance", "bank"),
    )
    assert answers[2:] == [
        {**OK, "balance": 5},
        refused("frozen"),
        refused("frozen"),
        {**OK, "balance": 5},
    ]


def test_capture_stays_refused_after_money_reached_the_account():
    answers = run(
        *ANN_AND_BOB,
        command("hold", amount=10),
        freeze(),
        command("deposit", amount=1),
        {"do": "capture", "hold": 1},
    )
    assert answers[-1] == refused("frozen")
