import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from bank import Bank  # noqa: E402
from payments import Payments  # noqa: E402


def payment(source, target, day):
    return {"from": source, "to": target, "amount": 1, "day": day}


def test_due_payments_are_taken_lowest_number_first_and_only_once():
    planned = Payments()
    for day in (3, 2, 3):
        planned.add(payment("ann", "bob", day))
    assert [number for number, _ in planned.take_due(3)] == [1, 3]
    assert planned.take_due(3) == []
    assert [each["payment"] for each in planned.listed()] == [2]


def test_drop_ends_the_payments_on_either_side():
    planned = Payments()
    for source, target in (("ann", "bob"), ("bob", "ann"), ("bob", "cat")):
        planned.add(payment(source, target, 2))
    planned.drop("ann")
    assert [each["payment"] for each in planned.listed()] == [3]


def test_a_due_payment_from_an_owned_account_needs_no_permission():
    bank = Bank()
    for command in (
        {"do": "open", "account": "ann"},
        {"do": "open", "account": "bob"},
        {"do": "deposit", "account": "ann", "amount": 5},
        {"do": "schedule", "from": "ann", "to": "bob", "amount": 2, "day": 2},
        {"do": "set_owner", "account": "ann", "owner": "Ann Lee"},
    ):
        assert bank.answer(command)["ok"]
    assert bank.answer({"do": "next_day"}) == {"ok": True, "day": 2, "failed": []}
    assert bank.balances["bob"] == 2
