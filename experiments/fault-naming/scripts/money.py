"""What the model calls cost so far, and the hard stop."""

import json
import os
import pathlib
import threading

BOOK = pathlib.Path(__file__).parents[1] / os.environ.get("MONEY_BOOK", "money.jsonl")
STOP = float(os.environ.get("MONEY_STOP", "35"))
"""Dollars. $35 for the pilot and the gate; the control has its own book and stop."""
lock, promised = threading.Lock(), {}


class StopReached(Exception):
    """The next call could take the sum above the hard stop."""


def spent():
    """The sum of all calls so far, in dollars."""
    return sum(json.loads(line)["dollars"] for line in BOOK.read_text().splitlines()) if BOOK.exists() else 0.0


def paid(what, most, call):
    """Make a call only if its highest price still fits under the stop, and write down its real price."""
    with lock:
        if spent() + sum(promised.values()) + most > STOP:
            raise StopReached(f"{what}: {spent():.2f} spent")
        promised[what] = most
    outcome = None
    try:
        outcome = call()
        return outcome
    finally:
        with lock:
            del promised[what]
            cost = ((outcome or {}).get("result") or {}).get("total_cost_usd")
            with open(BOOK, "a") as book:
                # a call that ends without telling its price is booked at its highest
                book.write(json.dumps({"what": what, "dollars": round(most if cost is None else cost, 4)}) + "\n")
