import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bank import Bank  # noqa: E402


def test_a_change_of_zero_is_not_recorded_and_takes_no_number():
    bank = Bank()
    bank.answer({"do": "open", "account": "ann"})
    bank._change("ann", 0)
    assert bank.histories["ann"] == []
    assert bank.last_number == 0


def test_first_does_not_shorten_the_kept_history():
    bank = Bank()
    bank.answer({"do": "open", "account": "ann"})
    for amount in (1, 2):
        bank.answer({"do": "deposit", "account": "ann", "amount": amount})
    history = {"do": "history", "account": "ann"}
    assert len(bank.answer({**history, "first": 1})["entries"]) == 1
    assert len(bank.answer(history)["entries"]) == 2
