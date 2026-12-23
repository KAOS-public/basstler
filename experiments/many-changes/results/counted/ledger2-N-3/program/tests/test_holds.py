import pytest

from test_accounts import ask, balance_of, refused, transfer

from bank import Bank


def hold(bank, amount=100, account="ann"):
    return ask(bank, "hold", account, amount=amount)


def end(bank, do, number=1):
    return bank.answer({"do": do, "hold": number})


def numbered(number):
    return {"ok": True, "hold": number}


def holds(*pairs):
    entries = [{"hold": number, "amount": amount} for number, amount in pairs]
    return {"ok": True, "holds": entries}


def available(amount):
    return {"ok": True, "available": amount}


@pytest.fixture
def bank():
    """ann and bob are open with 500 each."""
    bank = Bank()
    ask(bank, "open")
    ask(bank, "open", "bob")
    ask(bank, "deposit", amount=500)
    ask(bank, "deposit", "bob", amount=500)
    return bank


def test_holds_are_numbered_over_all_accounts_and_listed_highest_first(bank):
    assert hold(bank, 10) == numbered(1)
    assert hold(bank, 20, "bob") == numbered(2)
    assert hold(bank, 1000) == refused("insufficient")
    assert hold(bank, 30) == numbered(3)
    assert ask(bank, "holds") == holds((3, 30), (1, 10))
    assert ask(bank, "holds", first=1) == holds((3, 30))


def test_hold_changes_no_balance_and_records_no_entry(bank):
    before = ask(bank, "history")
    hold(bank)
    assert ask(bank, "balance") == balance_of(500)
    assert ask(bank, "history") == before
    assert ask(bank, "available") == available(400)


def test_available_counts_balance_limit_and_holds(bank):
    ask(bank, "set_limit", limit=50)
    hold(bank, 100)
    hold(bank, 200)
    assert ask(bank, "available") == available(250)


def test_held_money_cannot_be_used(bank):
    hold(bank, 400)
    assert ask(bank, "withdraw", amount=101) == refused("insufficient")
    assert transfer(bank, amount=101) == refused("insufficient")
    assert hold(bank, 101) == refused("insufficient")
    assert transfer(bank, amount=40) == {"ok": True, "left": 60}
    assert ask(bank, "withdraw", amount=60) == {
        "ok": True,
        "balance": 400,
        "left": 0,
    }


def test_fee_needs_money_that_is_not_held(bank):
    bank.answer({"do": "set_fee", "kind": "withdraw", "rate": 1000})
    hold(bank, 400)
    assert ask(bank, "withdraw", amount=100) == refused("insufficient")


def test_limit_cannot_be_lowered_under_the_holds(bank):
    ask(bank, "set_limit", limit=100)
    hold(bank, 600)
    assert ask(bank, "set_limit", limit=99) == refused("insufficient")
    assert ask(bank, "set_limit", limit=100) == {"ok": True, "before": 100}


def test_release_frees_the_money(bank):
    hold(bank)
    assert end(bank, "release") == {"ok": True}
    assert ask(bank, "holds") == holds()
    assert ask(bank, "available") == available(500)
    assert hold(bank) == numbered(2)


def test_capture_takes_the_money_without_a_fee(bank):
    bank.answer({"do": "set_fee", "kind": "withdraw", "rate": 1000})
    hold(bank, 500)
    assert end(bank, "capture") == {"ok": True, "left": 0}
    assert ask(bank, "balance") == balance_of(0)
    assert ask(bank, "balance", "bank") == balance_of(0)
    assert ask(bank, "holds") == holds()
    last = ask(bank, "history")["entries"][-1]
    assert (last["kind"], last["amount"], last["balance"]) == ("capture", -500, 0)


def test_capture_leaves_other_holds(bank):
    hold(bank, 100)
    hold(bank, 200)
    assert end(bank, "capture") == {"ok": True, "left": 200}
    assert ask(bank, "holds") == holds((2, 200))


def test_frozen_account_can_hold_and_release_but_not_capture(bank):
    ask(bank, "freeze")
    assert hold(bank) == numbered(1)
    assert end(bank, "capture") == refused("frozen")
    assert ask(bank, "holds") == holds((1, 100))
    assert end(bank, "release") == {"ok": True}


@pytest.mark.parametrize("do", ["release", "capture"])
@pytest.mark.parametrize("ended_by", ["release", "capture"])
def test_ended_hold_is_unknown(bank, do, ended_by):
    hold(bank)
    end(bank, ended_by)
    assert end(bank, do) == refused("unknown_hold")


@pytest.mark.parametrize("do", ["release", "capture"])
@pytest.mark.parametrize("number", [0, 2, True, 1.0, "1", None, [1]])
def test_no_such_hold(bank, do, number):
    hold(bank)
    assert end(bank, do, number) == refused("unknown_hold")
    assert ask(bank, "holds") == holds((1, 100))


def test_account_with_a_hold_cannot_be_closed():
    bank = Bank()
    ask(bank, "open")
    ask(bank, "set_limit", limit=100)
    hold(bank)
    assert ask(bank, "close") == refused("not_empty")
    end(bank, "release")
    assert ask(bank, "close") == {"ok": True}


@pytest.mark.parametrize(
    "command",
    [
        {"do": "hold", "account": "ann", "amount": 1},
        {"do": "holds", "account": "ann"},
        {"do": "available", "account": "ann"},
    ],
)
def test_unknown_and_closed_accounts(command):
    bank = Bank()
    assert bank.answer(command) == refused("unknown_account")
    ask(bank, "open")
    ask(bank, "close")
    assert bank.answer(command) == refused("closed")


def test_bad_amount_wins(bank):
    assert hold(bank, 0, "eve") == refused("bad_amount")
    assert ask(bank, "holds", "eve", first=0) == refused("bad_amount")


def test_bank_always_has_enough(bank):
    assert hold(bank, 1000, "bank") == numbered(1)
    assert ask(bank, "available", "bank") == available(None)
    assert end(bank, "capture") == {"ok": True, "left": None}
    assert ask(bank, "balance", "bank") == balance_of(-1000)


def test_audit_lists_only_the_changes(bank):
    hold(bank)
    ask(bank, "holds")
    ask(bank, "available")
    end(bank, "release")
    hold(bank)
    end(bank, "capture", 2)
    commands = bank.answer({"do": "audit"})["commands"]
    assert commands[-4:] == ["hold", "release", "hold", "capture"]
