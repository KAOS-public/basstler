import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from summary import day_summary  # noqa: E402


def entry(day, amount, balance, kind="deposit"):
    return {"day": day, "amount": amount, "balance": balance, "kind": kind}


ENTRIES = [entry(1, 100, 100), entry(3, -30, 70, "withdraw"), entry(3, -5, 65, "fee"), entry(3, 50, 115)]


def test_a_day_with_entries():
    assert day_summary(ENTRIES, 3) == {"start": 100, "in": 50, "out": 30, "fees": 5, "end": 115}


def test_days_without_entries_keep_the_balance():
    assert day_summary(ENTRIES, 2) == {"start": 100, "in": 0, "out": 0, "fees": 0, "end": 100}
    assert day_summary([], 1) == {"start": 0, "in": 0, "out": 0, "fees": 0, "end": 0}
