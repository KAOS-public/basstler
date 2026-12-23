"""Days and planned payments."""
from ..errors import Refused, require
from ..fields import name, plain, whole
from ..money import transfer
from ..registry import command
from ..rules import require_allowed, transfer_parties
from ..state import Payment


@command("schedule", name("from"), name("to"), whole("amount", 1),
         plain("day"))
def schedule(state, args):
    day = args["day"]
    require(type(day) is int and day > state.day, "bad_day")
    sender, receiver = transfer_parties(state, args)
    state.last_payment += 1
    state.payments[state.last_payment] = Payment(
        sender, receiver, args["amount"], day)
    return {"payment": state.last_payment}


@command("cancel_payment", plain("payment"))
def cancel_payment(state, args):
    number = args["payment"]
    require(type(number) is int and number in state.payments,
            "unknown_payment")
    require_allowed(state.payments[number].sender, args["by"])
    del state.payments[number]
    return {}


@command("payments", reads=True, listing="payments")
def payments(state, args):
    return {"payments": [
        {"payment": number, "from": p.sender.name, "to": p.receiver.name,
         "amount": p.amount, "day": p.day}
        for number, p in sorted(state.payments.items(), reverse=True)
    ]}


@command("next_day")
def next_day(state, args):
    state.day += 1
    due = sorted(n for n, p in state.payments.items() if p.day == state.day)
    failed = []
    for number in due:
        payment = state.payments.pop(number)
        try:
            transfer(state, payment.sender, payment.receiver, payment.amount)
        except Refused as refusal:
            failed.append({"payment": number, "error": refusal.code})
    return {"day": state.day, "failed": failed}
