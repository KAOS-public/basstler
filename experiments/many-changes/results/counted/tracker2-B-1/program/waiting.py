"""The rules on what a command made of the items, whichever command it is.

Archived items stay as they are. Users have limits on the items they are
doing, sprints on the hours in them. The other rules are on waiting.

An item waits for its blockers (`blocked_by`) and for its parts (the items
that name it as their `parent`).
"""
from collections import Counter
from graphlib import CycleError, TopologicalSorter


def settle(before, after, limits, capacities):
    """Apply the rules to what a command made of the items.

    `before` and `after` map item numbers to items, `limits` maps user names
    to their limit or None, `capacities` sprint names to their hours. Done
    items with a part that is not done are opened again in `after`. The answer
    is the error code if the command is not allowed, else None.
    """
    # Taken before reopening, which would hide that the command closed an item.
    moved = new_states(before, after)
    reopen_unfinished(after)
    if changes_archived(before, after):
        return "archived"
    if has_cycle(waits_for(after)) or has_cycle(part_of(after)):
        return "cycle"
    if any(is_blocked(after[number], state, after)
           for number, state in moved.items()):
        return "blocked"
    if "done" in (moved.get(number) for number in unfinished_wholes(after)):
        return "open_parts"
    if exceeds_limit(before, after, limits):
        return "too_much_work"
    if overfills_sprint(before, after, capacities):
        return "sprint_full"
    return None


def changes_archived(before, after):
    """Whether an archived item was changed other than by unarchiving it."""
    return any(item["archived"]
               and after[number] not in (item, *unarchived_forms(item))
               for number, item in before.items())


def unarchived_forms(item):
    """What unarchiving may make of an item: it may also lose its assignee."""
    back = {**item, "archived": False}
    return back, {**back, "assignee": None}


def exceeds_limit(before, after, limits):
    """Whether a user got more items doing and is now above the limit."""
    old = doing_counts(before)
    return any(limits.get(user) is not None
               and number > max(old[user], limits[user])
               for user, number in doing_counts(after).items())


def overfills_sprint(before, after, capacities):
    """Whether a sprint got more hours and is now above its capacity."""
    return any(
        sprint_hours(after, sprint)
        > max(sprint_hours(before, sprint), capacity)
        for sprint, capacity in capacities.items())


def sprint_hours(items, sprint):
    return counted_hours(in_sprint(items.values(), sprint))


def in_sprint(items, sprint):
    return [item for item in items if item["sprint"] == sprint]


def unfinished(items):
    return [item for item in items if item["state"] != "done"]


def counted_hours(items):
    """The estimated hours that count in sums and limits: none of done items."""
    return sum(item["estimate"] for item in unfinished(items))


def doing_counts(items):
    """How many items each assignee is doing."""
    return Counter(item["assignee"] for item in items.values()
                   if item["state"] == "doing")


def waits_for(items):
    return {number: item["blocked_by"] for number, item in items.items()}


def part_of(items):
    return {number: [item["parent"]]
            for number, item in items.items() if item["parent"] is not None}


def has_cycle(graph):
    """Whether a number leads to itself, directly or over other numbers."""
    try:
        TopologicalSorter(graph).prepare()
    except CycleError:
        return True
    return False


def new_states(before, after):
    """The states of the items whose state changed or that are new."""
    return {number: item["state"] for number, item in after.items()
            if number not in before
            or before[number]["state"] != item["state"]}


def is_blocked(item, state, items):
    """Whether `item` may not get `state` because a blocker is not done."""
    return (state == "done"
            and any(items[blocker]["state"] != "done"
                    for blocker in item["blocked_by"]))


def unfinished_wholes(items):
    """The numbers of the items that have a part that is not done."""
    return {item["parent"] for item in items.values()
            if item["parent"] is not None and item["state"] != "done"}


def reopen_unfinished(items):
    """Open each done item with an unfinished part, and all it is part of."""
    for number in unfinished_wholes(items):
        if items[number]["state"] == "done":
            reopen_upwards(number, items)


def reopen_upwards(number, items):
    # The parts may form a cycle here; it is refused only afterwards.
    seen = set()
    while number is not None and number not in seen:
        seen.add(number)
        items[number]["state"] = "open"
        number = items[number]["parent"]
