"""Which items are parts of which, and what that does to their states.

Both rules are applied by comparing the items before and after a command, so no
command applies them itself; see rules.py.
"""
from errors import Refused
from items import DONE, OPEN


def is_within(items, number, other):
    """Whether item `number` is `other` or a part of it, maybe over others.

    `number` may be None, for no item.
    """
    while number is not None:
        if number == other:
            return True
        number = items.peek(number).parent
    return False


def parts_of(items, number):
    """The direct parts of item `number`, archived ones too."""
    return [item for item in items.including_archived()
            if item.parent == number]


def with_open_parts(items):
    """The numbers of the items that have a part which is not done."""
    return {item.parent for item in items.including_archived()
            if item.parent is not None and item.state != DONE}


def is_newly_done(item, before):
    return (item.state == DONE
            and before.get(item.item, {}).get("state") != DONE)


def done_to_reopen(items, before):
    """The items that were done already and now have an open part."""
    unfinished = with_open_parts(items)
    return [item for item in items.including_archived()
            if item.item in unfinished and item.state == DONE
            and not is_newly_done(item, before)]


def reopen_unfinished(items, before):
    """Open those items again, and so on all the way up.

    An item that got done since `before` is left for check_closing to refuse.
    """
    while reopened := done_to_reopen(items, before):
        for item in reopened:
            item.state = OPEN


def check_closing(items, before):
    """open_parts if an item with an open part got done since `before`."""
    unfinished = with_open_parts(items)
    if any(item.item in unfinished and is_newly_done(item, before)
           for item in items.including_archived()):
        raise Refused("open_parts")
