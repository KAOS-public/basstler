import pytest

from test_accounts import OK, Bank, command, refused
from test_audit import audit, commands


def rename(bank, account="ann", name="anna"):
    return bank.handle(command("rename", account, name=name))


def prepared(*steps):
    bank = Bank()
    for each in [command("open"), command("open", "bob"), *steps]:
        assert bank.handle(each)["ok"] is True
    return bank


def payment(source, target, amount=10, day=2):
    return {
        "do": "schedule",
        "from": source,
        "to": target,
        "amount": amount,
        "day": day,
    }


def read(bank, do, account="anna"):
    return bank.handle(command(do, account))


def test_money_and_history_stay():
    bank = prepared(command("deposit", amount=100))
    history = read(bank, "history", "ann")
    assert rename(bank) == OK
    assert read(bank, "history") == history
    assert read(bank, "balance") == {"ok": True, "balance": 100}
    assert bank.handle(command("accounts"))["accounts"] == [
        {"account": "bank", "balance": 0},
        {"account": "anna", "balance": 100},
        {"account": "bob", "balance": 0},
    ]


def test_holds_and_limit_stay():
    bank = prepared(command("set_limit", limit=50), command("hold", amount=20))
    assert rename(bank) == OK
    assert read(bank, "holds")["holds"] == [{"hold": 1, "amount": 20}]
    assert read(bank, "available") == {"ok": True, "available": 30}
    assert bank.handle(command("capture", hold=1)) == {"ok": True, "left": 30}
    assert read(bank, "balance") == {"ok": True, "balance": -20}


def test_daily_limit_and_what_has_left_today_stay():
    bank = prepared(
        command("deposit", amount=100),
        command("set_daily_limit", amount=30),
        command("withdraw", amount=20),
    )
    assert rename(bank) == OK
    assert read(bank, "available") == {"ok": True, "available": 10}


def test_stays_frozen():
    bank = prepared(command("deposit", amount=100), command("freeze"))
    assert rename(bank) == OK
    withdrawal = command("withdraw", "anna", amount=1)
    assert bank.handle(withdrawal) == refused("frozen")
    assert bank.handle(command("unfreeze", "anna")) == OK
    assert bank.handle(withdrawal)["ok"] is True


def test_planned_payments_use_the_new_name():
    bank = prepared(
        command("deposit", amount=100),
        command("deposit", "bob", amount=100),
        payment("ann", "bob"),
        payment("bob", "ann", amount=3),
    )
    assert rename(bank) == OK
    planned = bank.handle(command("payments"))["payments"]
    assert [(each["from"], each["to"]) for each in planned] == [
        ("bob", "anna"),
        ("anna", "bob"),
    ]
    assert bank.handle(command("next_day"))["failed"] == []
    assert read(bank, "balance") == {"ok": True, "balance": 93}


def test_old_name_is_as_if_never_used():
    bank = prepared(
        command("deposit", amount=100),
        command("set_limit", limit=50),
        command("set_daily_limit", amount=30),
        command("withdraw", amount=30),
        command("hold", amount=5),
        command("freeze"),
    )
    assert rename(bank) == OK
    assert read(bank, "balance", "ann") == refused("unknown_account")
    assert bank.handle(command("open")) == OK
    assert read(bank, "balance", "ann") == {"ok": True, "balance": 0}
    assert read(bank, "history", "ann") == {"ok": True, "entries": []}
    assert read(bank, "holds", "ann") == {"ok": True, "holds": []}
    assert read(bank, "available", "ann") == {"ok": True, "available": 0}
    assert bank.handle(command("deposit", amount=40)) == {
        "ok": True,
        "balance": 40,
    }
    assert read(bank, "available", "ann") == {"ok": True, "available": 40}


def test_new_name_loses_surrounding_blanks():
    bank = prepared()
    assert rename(bank, name="  anna ") == OK
    assert read(bank, "balance") == {"ok": True, "balance": 0}


@pytest.mark.parametrize(
    "account, name, error",
    [
        ("ann", " ", "bad_name"),
        ("eve", "x" * 13, "bad_name"),
        ("eve", "bob", "unknown_account"),
        (" ann", "anna", "unknown_account"),
        ("ann", "bob", "exists"),
        ("ann", "ann", "exists"),
        ("ann", " ann ", "exists"),
        ("ann", "bank", "exists"),
        ("bank", "bank", "exists"),
        ("bank", "vault", "reserved"),
    ],
)
def test_refused(account, name, error):
    bank = prepared()
    assert rename(bank, account, name) == refused(error)
    assert audit(bank) == commands("open", "open")


def test_closed_account():
    bank = prepared(command("close"))
    assert rename(bank) == refused("closed")
    assert rename(bank, name="bob") == refused("exists")


def test_name_of_a_closed_account_is_taken():
    bank = prepared(command("close"))
    assert rename(bank, "bob", "ann") == refused("exists")


def test_undo_keeps_an_earlier_rename():
    bank = prepared(command("deposit", amount=5))
    assert rename(bank) == OK
    assert bank.handle(command("deposit", "anna", amount=7))["ok"] is True
    assert bank.handle({"do": "undo"}) == OK
    assert read(bank, "balance") == {"ok": True, "balance": 5}
    assert read(bank, "balance", "ann") == refused("unknown_account")


def test_refused_batch_takes_the_rename_back():
    bank = prepared()
    batch = {
        "do": "batch",
        "commands": [
            command("rename", name="anna"),
            command("withdraw", "anna", amount=1),
        ],
    }
    assert bank.handle(batch) == {**refused("insufficient"), "at": 1}
    assert read(bank, "balance", "ann") == {"ok": True, "balance": 0}
    assert read(bank, "balance") == refused("unknown_account")
