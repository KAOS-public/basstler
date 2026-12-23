"""The limits on what users and sprints can take."""
from collections import Counter


def raises_above_limit(had, has, limits):
    """Whether an amount was raised and is then above its limit.

    `limits` maps names to a number, or to None for no limit; `had` and `has`
    give the amount of each name before and after. An amount that was above the
    limit already may stay there, but not get any further.
    """
    return any(limit is not None and has[name] > max(limit, had[name])
               for name, limit in limits.items())


def count_by_assignee(items, state):
    """How many of the items in `state` each user has.

    `items` maps numbers to the fields of the item.
    """
    return Counter(fields["assignee"] for fields in items.values()
                   if fields["state"] == state)
