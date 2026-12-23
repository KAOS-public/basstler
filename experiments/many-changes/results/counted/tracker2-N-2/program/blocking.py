"""The rules on items that wait for other items.

`closes_a_waiting_item` takes the items as maps of numbers to the fields of the
item.
"""
from graphlib import CycleError, TopologicalSorter


def has_cycle(links):
    """Whether an item leads to itself, directly or over other items.

    `links` maps each item number to the numbers it directly leads to.
    """
    try:
        TopologicalSorter(links).prepare()
    except CycleError:
        return True
    return False


def closes_a_waiting_item(before, after, done_state):
    """Whether an item that still has to wait became done."""
    return any(
        fields["state"] == done_state
        and before.get(number, {}).get("state") != done_state
        and any(after[other]["state"] != done_state
                for other in fields["blocked_by"])
        for number, fields in after.items())
