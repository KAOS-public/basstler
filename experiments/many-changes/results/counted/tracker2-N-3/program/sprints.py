"""How many hours fit into a sprint.

The rule is checked by comparing the items before and after a command, so no
command checks it itself; see rules.py.
"""
from collections import Counter

from errors import Refused
from items import Item


def planned_hours(all_items):
    """The hours of these items, by sprint."""
    hours = Counter()
    for item in all_items:
        if item.sprint is not None:
            hours[item.sprint] += item.counted_hours()
    return hours


def check_capacities(items, before):
    """sprint_full if a sprint got more hours than before and is now above
    its capacity.

    An archived item is always done, so it adds no hours.
    """
    old = planned_hours(Item(**fields) for fields in before.values())
    new = planned_hours(items.including_archived())
    if any(hours > old[name] and hours > items.capacity_of(name)
           for name, hours in new.items()):
        raise Refused("sprint_full")
