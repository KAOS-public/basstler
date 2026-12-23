import pytest

from test_bank import accepted, refused, run


def rename(bank, account="ann", name="anna"):
    return bank.handle({"do": "rename", "account": account, "name": name})


def schedule(bank, source, target, day=2):
    command = {"do": "schedule", "from": source, "to": target}
    return bank.handle({**command, "amount": 10, "day": day})


def test_balance_and_history_move_to_the_new_name(bank):
    history = run(bank, "history")
    assert rename(bank) == accepted()
    assert run(bank, "balance", "anna") == accepted(balance=100)
    assert run(bank, "history", "anna") == history
    assert run(bank, "balance") == refused("unknown_account")


def test_lists_use_the_new_name(two_accounts):
    rename(two_accounts, name="zoe")
    listed = two_accounts.handle({"do": "accounts"})["accounts"]
    assert [entry["account"] for entry in listed] == ["bank", "bob", "zoe"]


def test_old_name_opens_a_new_account_with_nothing_of_the_old(bank):
    run(bank, "set_limit", limit=50)
    run(bank, "set_daily_limit", amount=30)
    run(bank, "withdraw", amount=30)
    run(bank, "hold", amount=5)
    run(bank, "freeze")
    rename(bank)
    assert run(bank, "open") == accepted()
    assert run(bank, "history") == accepted(entries=[])
    assert run(bank, "holds") == accepted(holds=[])
    assert run(bank, "available") == accepted(available=0)
    assert run(bank, "set_limit", limit=50) == accepted(before=0)
    assert run(bank, "set_daily_limit", amount=30) == accepted(before=None)
    assert run(bank, "withdraw", amount=30) == accepted(balance=-30, left=20)


def test_settings_stay_with_the_account(bank):
    run(bank, "set_limit", limit=50)
    run(bank, "set_daily_limit", amount=30)
    run(bank, "withdraw", amount=20)
    rename(bank)
    assert run(bank, "withdraw", "anna", amount=11) == refused("over_daily_limit")
    assert run(bank, "set_limit", "anna", limit=50) == accepted(before=50)
    assert run(bank, "set_daily_limit", "anna", amount=30) == accepted(before=30)


def test_frozen_account_can_be_renamed_and_stays_frozen(bank):
    run(bank, "freeze")
    assert rename(bank) == accepted()
    assert run(bank, "withdraw", "anna", amount=1) == refused("frozen")


def test_holds_move_along(bank):
    run(bank, "hold", amount=40)
    rename(bank)
    assert run(bank, "holds", "anna") == accepted(holds=[{"hold": 1, "amount": 40}])
    assert run(bank, "available", "anna") == accepted(available=60)
    assert bank.handle({"do": "capture", "hold": 1}) == accepted(left=60)
    assert run(bank, "balance", "anna") == accepted(balance=60)


def test_payments_from_and_to_the_account_use_the_new_name(two_accounts):
    run(two_accounts, "deposit", "bob", amount=10)
    schedule(two_accounts, "ann", "bob")
    schedule(two_accounts, "bob", "ann", day=3)
    rename(two_accounts)
    payments = two_accounts.handle({"do": "payments"})["payments"]
    assert [(p["payment"], p["from"], p["to"]) for p in payments] == [
        (2, "bob", "anna"),
        (1, "anna", "bob"),
    ]
    run(two_accounts, "open")
    for day in (2, 3):
        answer = two_accounts.handle({"do": "next_day"})
        assert answer == accepted(day=day, failed=[])
    assert run(two_accounts, "balance", "anna") == accepted(balance=100)
    assert run(two_accounts, "balance") == accepted(balance=0)


def test_new_name_loses_its_blanks(bank):
    rename(bank, name="  anna ")
    assert run(bank, "balance", "anna") == accepted(balance=100)


@pytest.mark.parametrize("name", ["", "   ", "a" * 13])
def test_bad_name_comes_first(bank, name):
    assert rename(bank, "nobody", name) == refused("bad_name")


def test_unknown_account_comes_before_exists(bank):
    assert rename(bank, "nobody", "ann") == refused("unknown_account")
    assert rename(bank, " ann ") == refused("unknown_account")


@pytest.mark.parametrize("name", ["ann", " ann ", "bob", "bank"])
def test_taken_name(two_accounts, name):
    assert rename(two_accounts, name=name) == refused("exists")


def test_name_of_a_closed_account_is_taken(two_accounts):
    run(two_accounts, "close", "bob")
    assert rename(two_accounts, name="bob") == refused("exists")


def test_bank_cannot_be_renamed(bank):
    assert rename(bank, "bank") == refused("reserved")
    assert rename(bank, "bank", "bank") == refused("exists")
    assert rename(bank, "bank", "ann") == refused("exists")


def test_closed_account_cannot_be_renamed(two_accounts):
    run(two_accounts, "close", "bob")
    assert rename(two_accounts, "bob", "cat") == refused("closed")
    assert rename(two_accounts, "bob", "ann") == refused("exists")


def test_audit_lists_it_and_undo_takes_it_back(bank):
    rename(bank)
    assert bank.handle({"do": "audit"})["commands"][-1] == "rename"
    bank.handle({"do": "undo"})
    assert run(bank, "balance") == accepted(balance=100)
    assert run(bank, "balance", "anna") == refused("unknown_account")


def test_refused_batch_takes_the_rename_back(bank):
    commands = [
        {"do": "rename", "account": "ann", "name": "anna"},
        {"do": "balance", "account": "ann"},
    ]
    answer = bank.handle({"do": "batch", "commands": commands})
    assert answer == {**refused("unknown_account"), "at": 1}
    assert run(bank, "balance") == accepted(balance=100)
