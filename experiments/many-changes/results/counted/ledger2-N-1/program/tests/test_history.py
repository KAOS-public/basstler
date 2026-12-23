import pytest

from ledger import Ledger
from test_bank import accepted, refused, run, transfer


def entry(number, kind, amount, balance, day=1):
    fields = {"number": number, "kind": kind, "amount": amount, "balance": balance}
    return {**fields, "day": day}


def history(bank, account="ann", **fields):
    return run(bank, "history", account, **fields)


def test_new_account_has_no_entries(bank):
    run(bank, "open", "bob")
    assert history(bank, "bob") == accepted(entries=[])


def test_entries_are_oldest_first_and_numbered_over_all_accounts(bank):
    run(bank, "open", "bob")
    run(bank, "deposit", "bob", amount=50)
    run(bank, "withdraw", amount=30)
    assert history(bank) == accepted(
        entries=[entry(1, "deposit", 100, 100), entry(3, "withdraw", -30, 70)]
    )
    assert history(bank, "bob") == accepted(entries=[entry(2, "deposit", 50, 50)])


def test_transfer_records_the_source_before_the_target(bank):
    run(bank, "open", "bob")
    transfer(bank, amount=40)
    assert history(bank)["entries"][-1] == entry(2, "transfer", -40, 60)
    assert history(bank, "bob") == accepted(entries=[entry(3, "transfer", 40, 40)])


def test_refused_commands_record_nothing_and_use_no_number(bank):
    run(bank, "open", "bob")
    run(bank, "withdraw", amount=101)
    transfer(bank, amount=101)
    transfer(bank, target="ann")
    run(bank, "deposit", amount=0)
    run(bank, "deposit", amount=1)
    assert history(bank)["entries"] == [
        entry(1, "deposit", 100, 100),
        entry(2, "deposit", 1, 101),
    ]
    assert history(bank, "bob") == accepted(entries=[])


def test_change_of_zero_cents_is_not_recorded():
    ledger = Ledger()
    ledger.open("ann")
    ledger.change("ann", 0, "interest")
    assert ledger.history("ann") == []
    ledger.change("ann", 5, "deposit")
    assert ledger.history("ann") == [entry(1, "deposit", 5, 5)]


@pytest.mark.parametrize("first, count", [(1, 1), (2, 2), (3, 2), (10**30, 2)])
def test_first_keeps_only_the_first_entries(bank, first, count):
    run(bank, "deposit", amount=1)
    everything = history(bank)["entries"]
    assert history(bank, first=first) == accepted(entries=everything[:count])


@pytest.mark.parametrize("first", [0, -1, 1.0, True, "1", None])
@pytest.mark.parametrize("account", ["ann", "bob"])
def test_bad_first_wins_over_unknown_account(bank, first, account):
    assert history(bank, account, first=first) == refused("bad_amount")


def test_history_of_missing_account(bank):
    assert history(bank, "bob", first=1) == refused("unknown_account")


def test_answer_cannot_be_used_to_alter_the_history(bank):
    history(bank)["entries"][0]["amount"] = 7
    assert history(bank)["entries"] == [entry(1, "deposit", 100, 100)]
