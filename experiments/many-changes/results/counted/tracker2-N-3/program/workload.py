"""How many items a user may work on at the same time.

The rule is checked by comparing the items before and after a command, so no
command checks it itself; see rules.py.
"""
from collections import Counter

from errors import Refused
from items import DOING


def doing_counts(all_fields):
    """How many of the items with these fields are `doing`, by assignee."""
    return Counter(
        fields["assignee"] for fields in all_fields
        if fields["state"] == DOING and fields["assignee"] is not None)


def is_above(count, limit):
    """Whether the count is above the limit; None is no limit."""
    return limit is not None and count > limit


def check_limits(items, before):
    """too_much_work if a user got more `doing` items than before and is now
    above the limit.

    An archived item is always done, so none of them is counted.
    """
    old = doing_counts(before.values())
    new = doing_counts(
        item.shown_fields() for item in items.including_archived())
    if any(count > old[user] and is_above(count, items.limit_of(user))
           for user, count in new.items()):
        raise Refused("too_much_work")
