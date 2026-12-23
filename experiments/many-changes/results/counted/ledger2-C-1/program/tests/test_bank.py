import io
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bank import Bank  # noqa: E402
from main import serve  # noqa: E402


def test_serve_writes_one_line_per_command():
    commands = [{"do": "open", "account": "ann"}, {"do": "deposit", "account": "ann", "amount": 3}]
    target = io.StringIO()
    serve(io.StringIO("".join(json.dumps(c) + "\n" for c in commands)), target)
    assert [json.loads(line) for line in target.getvalue().splitlines()] == [{"ok": True}, {"ok": True, "balance": 3}]


def test_answer_leaves_the_request_as_it_was():
    request = {"do": "open", "account": " ann "}
    bank = Bank()
    assert bank.answer(request) == {"ok": True}
    assert request["account"] == " ann "
    assert bank.balances == {"bank": 0, "ann": 0}


def test_transfer_moves_money_between_accounts():
    bank = Bank()
    for name in ("ann", "bob"):
        bank.answer({"do": "open", "account": name})
    bank.answer({"do": "deposit", "account": "ann", "amount": 5})
    assert bank.answer({"do": "transfer", "from": "ann", "to": "bob", "amount": 2}) == {"ok": True, "left": 3}
    assert bank.balances == {"bank": 0, "ann": 3, "bob": 2}
