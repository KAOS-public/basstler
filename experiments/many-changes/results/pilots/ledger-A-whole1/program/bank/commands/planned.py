"""Days and planned payments."""

from bank.checks import (find_numbered, require_not_closed, require_permission,
                         require_whole)
from bank.commands.money import find_parties, move_money
from bank.errors import Refused
from bank.model import Payment
from bank.registry import command


@command("schedule")
def schedule(state, cmd):
    require_whole(cmd["amount"], 1)
    require_whole(cmd["day"], state.day + 1, "bad_day")
    source, [target] = find_parties(state, cmd["from"], [cmd["to"]])
    require_permission(source, cmd)
    number = next(state.payment_numbers)
    state.payments[number] = Payment(
        number, source, target, cmd["amount"], cmd["day"])
    return {"payment": number}


@command("cancel_payment")
def cancel_payment(state, cmd):
    payment = find_numbered(state.payments, cmd["payment"], "unknown_payment")
    require_permission(payment.source, cmd)
    del state.payments[payment.number]
    return {}


@command("payments", reads_only=True)
def payments(state, cmd):
    pending = sorted(state.payments.values(), key=lambda p: (p.day, p.number))
    return {"payments": [
        {"payment": p.number, "from": p.source.name, "to": p.target.name,
         "amount": p.amount, "day": p.day}
        for p in pending
    ]}


def run_payment(state, payment):
    """A transfer on the day it is due, which needs no permission."""
    require_not_closed(payment.source, payment.target)
    move_money(state, payment.source, payment.target, payment.amount)


@command("next_day")
def next_day(state, cmd):
    state.day += 1
    failed = []
    due = [n for n, p in state.payments.items() if p.day == state.day]
    for number in sorted(due):
        try:
            run_payment(state, state.payments.pop(number))
        except Refused as refusal:
            failed.append({"payment": number, "error": refusal.code})
    return {"day": state.day, "failed": failed}
