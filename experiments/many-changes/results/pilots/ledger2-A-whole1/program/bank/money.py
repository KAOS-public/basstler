"""The rules of money: what can be spent, fees, and recording changes."""
from .errors import require
from .state import Entry

PARTS = 10_000  # rates are in hundredths of a percent


def part_to_get(amount, rate):
    return amount * rate // PARTS


def part_to_pay(amount, rate):
    return -(-amount * rate // PARTS)


def held(state, account):
    return sum(h.amount for h in state.holds.values() if h.account is account)


def spendable(state, account):
    """What can still be taken out; None for the bank, which has no end."""
    if account.is_bank:
        return None
    free = account.balance - held(state, account)
    if account.minimum > 0:
        return free - account.minimum
    return free + account.limit


def require_funds(state, account, amount):
    available = spendable(state, account)
    require(available is None or amount <= available, "insufficient")


def _sum_left(entries, fees):
    """What left in `entries`, either as fees or otherwise."""
    return -sum(e.amount for e in entries
                if e.amount < 0 and (e.kind == "fee") == fees)


def day_totals(account, day):
    """The start, in, out, fees and end of an account on one day."""
    earlier = [e.balance for e in account.entries if e.day < day]
    start = earlier[-1] if earlier else 0
    entries = [e for e in account.entries if e.day == day]
    return {
        "start": start,
        "in": sum(e.amount for e in entries if e.amount > 0),
        "out": _sum_left(entries, fees=False),
        "fees": _sum_left(entries, fees=True),
        "end": entries[-1].balance if entries else start,
    }


def require_may_leave(state, account, amount):
    """The checks for money leaving, apart from whether it is there."""
    require(not account.frozen, "frozen")
    if account.daily_limit is not None:
        total = day_totals(account, state.day)["out"] + amount
        require(total <= account.daily_limit, "over_daily_limit")


def book(state, kind, changes):
    """Changes balances and records them, in the order of `changes`."""
    for account, amount in changes:
        if amount:
            account.balance += amount
            state.last_entry += 1
            account.entries.append(Entry(
                state.last_entry, kind, amount, account.balance, state.day))


def pay_out(state, kind, source, amount, receivers, fee_kind):
    """Takes money and its fee out of `source`, or refuses."""
    rate = 0 if source.is_bank else state.fees[fee_kind]
    fee = part_to_pay(amount, rate)
    require_may_leave(state, source, amount)
    require_funds(state, source, amount + fee)
    book(state, kind, [(source, -amount), *receivers])
    book(state, "fee", [(source, -fee), (state.bank, fee)])


def transfer(state, sender, receiver, amount):
    pay_out(state, "transfer", sender, amount, [(receiver, amount)],
            "transfer")


def shares(amount, weights):
    """Divides `amount` by weight, giving left over cents to the biggest
    losers of rounding, the earlier one first."""
    total = sum(weights)
    result = [amount * weight // total for weight in weights]
    by_loss = sorted(range(len(weights)),
                     key=lambda i: -(amount * weights[i] % total))
    for i in by_loss[:amount - sum(result)]:
        result[i] += 1
    return result
