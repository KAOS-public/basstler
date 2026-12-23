import sys

import pytest

from test_accounts import MAIN, OK, command, last, refused, run
from test_transfers import ANN_AND_BOB, transfer

sys.path.insert(0, str(MAIN.parent))

from bank import Bank  # noqa: E402


def history(account="ann", **fields):
    return command("history", account, **fields)


def entry(number, kind, amount, balance):
    return {
        "number": number,
        "kind": kind,
        "amount": amount,
        "balance": balance,
        "day": 1,
    }


def entries(*expected):
    return {**OK, "entries": list(expected)}


def test_new_account_has_no_entries():
    assert last(command("open"), history()) == entries()


def test_changes_are_recorded_oldest_first_and_numbered_over_all_accounts():
    answers = run(
        *ANN_AND_BOB,
        command("deposit", "bob", amount=50),
        command("withdraw", amount=100),
        transfer(amount=200),
        history(),
        history("bob"),
    )
    assert answers[-2:] == [
        entries(
            entry(1, "deposit", 300, 300),
            entry(3, "withdraw", -100, 200),
            entry(4, "transfer", -200, 0),
        ),
        entries(
            entry(2, "deposit", 50, 50),
            entry(5, "transfer", 200, 250),
        ),
    ]


def test_refused_commands_write_no_entry_and_use_no_number():
    answers = run(
        *ANN_AND_BOB,
        command("withdraw", amount=301),
        transfer(amount=301),
        transfer(target="ann"),
        command("deposit", amount=0),
        command("open"),
        command("deposit", amount=1),
        history(),
    )
    assert answers[-1] == entries(
        entry(1, "deposit", 300, 300), entry(2, "deposit", 1, 301)
    )


@pytest.mark.parametrize("first, count", [(1, 1), (2, 2), (3, 3), (10**30, 3)])
def test_first_keeps_the_oldest_entries(first, count):
    deposits = [command("deposit", amount=1)] * 3
    answer = last(command("open"), *deposits, history(first=first))
    kept = [entry(n, "deposit", 1, n) for n in range(1, count + 1)]
    assert answer == entries(*kept)


@pytest.mark.parametrize("first", [0, -1, 1.5, 2.0, True, False, "1", None, [1]])
def test_bad_first(first):
    assert last(command("open"), history(first=first)) == refused("bad_amount")


def test_bad_first_comes_before_unknown_account():
    assert run(history(first=0)) == [refused("bad_amount")]


def test_first_is_not_looked_at_by_commands_without_a_list():
    answers = run(command("open", first=0), command("balance", first=0))
    assert answers == [OK, {**OK, "balance": 0}]


def test_change_of_zero_is_not_recorded():
    bank = Bank()
    bank.open("ann")
    bank.deposit("ann", 0, kind="deposit")
    bank.deposit("ann", 5, kind="deposit")
    assert bank.history("ann") == [entry(1, "deposit", 5, 5)]
