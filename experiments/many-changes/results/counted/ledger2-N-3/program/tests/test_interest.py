import pytest

from test_accounts import ask, balance_of, refused
from test_history import entry, history, listed
from test_undo import OK, probe, undo

from bank import Bank


def interest(bank, rate=150):
    return bank.answer({"do": "interest", "rate": rate})


def paid(amount):
    return {"ok": True, "paid": amount, "left": None}


def bank_with(**balances):
    bank = Bank()
    for name, amount in balances.items():
        ask(bank, "open", name)
        if amount:
            ask(bank, "deposit", name, amount=amount)
    return bank


def test_interest_is_paid_out_of_bank():
    bank = bank_with(ann=1000, bob=200)
    assert interest(bank) == paid(18)
    assert ask(bank, "balance", "ann") == balance_of(1015)
    assert ask(bank, "balance", "bob") == balance_of(203)
    assert ask(bank, "balance", "bank") == balance_of(-18)


def test_entries_are_bank_first_then_accounts_in_list_order():
    bank = bank_with(bob=100, Cy=100, ann=100)
    interest(bank, 1000)
    assert history(bank, "bank") == listed(entry(4, "interest", -30, -30))
    for number, name in enumerate(["ann", "bob", "Cy"], start=5):
        assert history(bank, name)["entries"][-1] == entry(
            number, "interest", 10, 110
        )


def test_each_interest_is_rounded_down():
    bank = bank_with(ann=199, bob=199, cy=99)
    assert interest(bank, 100) == paid(2)
    assert ask(bank, "balance", "cy") == balance_of(99)
    assert len(history(bank, "cy")["entries"]) == 1


def test_only_balances_above_zero_get_interest():
    bank = bank_with(ann=0, bob=0)
    ask(bank, "set_limit", "bob", limit=500)
    ask(bank, "withdraw", "bob", amount=500)
    ask(bank, "deposit", "bank", amount=1000)
    assert interest(bank, 10000) == paid(0)
    assert ask(bank, "balance", "bob") == balance_of(-500)
    assert ask(bank, "balance", "bank") == balance_of(1000)


def test_holds_do_not_lower_the_interest():
    bank = bank_with(ann=1000)
    ask(bank, "hold", amount=1000)
    assert interest(bank) == paid(15)


def test_frozen_accounts_get_interest_and_closed_ones_are_skipped():
    bank = bank_with(ann=1000, bob=1000, cy=0)
    ask(bank, "freeze", "bob")
    ask(bank, "close", "cy")
    assert interest(bank) == paid(30)
    assert ask(bank, "balance", "bob") == balance_of(1015)
    assert history(bank, "cy") == listed()


def test_frozen_bank_cannot_pay():
    bank = bank_with(ann=1000)
    ask(bank, "freeze", "bank")
    assert interest(bank) == refused("frozen")
    assert ask(bank, "balance", "ann") == balance_of(1000)
    assert history(bank, "bank") == listed()


def test_frozen_bank_with_nothing_to_pay():
    bank = bank_with(ann=1)
    ask(bank, "freeze", "bank")
    assert interest(bank) == paid(0)


@pytest.mark.parametrize("rate", [0, -1, 1.5, True, "5", None])
def test_bad_rate(rate):
    bank = bank_with(ann=1000)
    ask(bank, "freeze", "bank")
    assert interest(bank, rate) == refused("bad_amount")


def test_interest_is_audited_and_undone():
    bank = bank_with(ann=1000)
    interest(bank)
    assert bank.answer({"do": "audit"})["commands"][-1] == "interest"
    assert undo(bank) == OK
    assert probe(bank) == probe(bank_with(ann=1000))


def test_refused_batch_takes_interest_back():
    bank = bank_with(ann=1000)
    commands = [
        {"do": "interest", "rate": 150},
        {"do": "withdraw", "account": "ann", "amount": 5000},
    ]
    answer = bank.answer({"do": "batch", "commands": commands})
    assert answer == {"ok": False, "error": "insufficient", "at": 1}
    assert probe(bank) == probe(bank_with(ann=1000))
