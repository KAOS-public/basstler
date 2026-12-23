import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bank import Bank  # noqa: E402


def test_undo_replays_a_batch_as_it_was_accepted():
    bank = Bank()
    request = {"do": "batch", "commands": [{"do": "open", "account": "ann"}]}
    bank.answer(request)
    bank.answer({"do": "open", "account": "bob"})
    request["commands"][0]["account"] = "cat"
    assert bank.answer({"do": "undo"}) == {"ok": True}
    assert bank.balances == {"bank": 0, "ann": 0}
