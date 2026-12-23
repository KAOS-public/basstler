"""Which items wait for which, and what waiting forbids.

The rule that a waiting item cannot become done is checked by
comparing the items before and after a command, so no command checks it itself;
see rules.py.
"""
from errors import Refused
from items import DONE


def waits_for(items, number, other):
    """Whether item `number` is `other` or waits for it, maybe over others."""
    seen = set()
    pending = [number]
    while pending:
        current = pending.pop()
        if current == other:
            return True
        if current not in seen:
            seen.add(current)
            pending.extend(items.peek(current).blocked_by)
    return False


def waiting_for(items, number):
    """The items that wait for item `number` directly, archived ones too."""
    return [item for item in items.including_archived()
            if number in item.blocked_by]


def is_waiting(items, item):
    return any(items.peek(number).state != DONE for number in item.blocked_by)


def check_state_changes(items, before):
    """blocked if a waiting item got done since `before`."""
    for item in items.including_archived():
        old_state = before.get(item.item, {}).get("state")
        if (item.state == DONE and old_state != DONE
                and is_waiting(items, item)):
            raise Refused("blocked")
