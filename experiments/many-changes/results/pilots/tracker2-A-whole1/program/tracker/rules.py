"""Rules that hold for every command, judged on the data before and after it."""
from graphlib import CycleError, TopologicalSorter

from .errors import refuse_if


def enforce(before, after, may_change_archived):
    """Reopens done items where needed, then refuses what is not allowed."""
    reopen_wholes(before, after)
    if not may_change_archived:
        refuse_if(changes_archived(before, after), "archived")
    refuse_if(has_cycle(after), "cycle")
    finished = newly_done(before, after)
    refuse_if(finishes_blocked(after, finished), "blocked")
    refuse_if(finishes_with_open_parts(after, finished), "open_parts")
    refuse_if(exceeds_limit(before, after), "too_much_work")
    refuse_if(overfills_sprint(before, after), "sprint_full")


def was_done(before, number):
    return number in before.items and before.items[number].done


def reopen_wholes(before, after):
    """A done item with a part that is not done opens again, all the way up."""
    for part in after.items.values():
        if not part.done:
            reopen_above(before, after, part)


def reopen_above(before, after, part):
    while part.parent is not None:
        whole = after.items[part.parent]
        if not (whole.done and was_done(before, whole.number)):
            return
        whole.state = "open"
        part = whole


def changes_archived(before, after):
    return any(item.archived and item.shown() != after.items[number].shown()
               for number, item in before.items.items())


def is_cyclic(graph):
    try:
        TopologicalSorter(graph).prepare()
    except CycleError:
        return True
    return False


def has_cycle(store):
    waits = {number: item.blocked_by for number, item in store.items.items()}
    wholes = {number: [item.parent] for number, item in store.items.items()
              if item.parent is not None}
    return is_cyclic(waits) or is_cyclic(wholes)


def newly_done(before, after):
    return [item for number, item in after.items.items()
            if item.done and not was_done(before, number)]


def finishes_blocked(after, finished):
    return any(not after.items[blocker].done
               for item in finished for blocker in item.blocked_by)


def finishes_with_open_parts(after, finished):
    numbers = {item.number for item in finished}
    return any(part.parent in numbers and not part.done
               for part in after.items.values())


def grew_beyond(old, new, bounds):
    """Whether a total rose and now stands above its bound (None: no bound)."""
    return any(bound is not None and new[key] > max(old[key], bound)
               for key, bound in bounds.items())


def exceeds_limit(before, after):
    limits = {name: user.limit for name, user in after.users.items()}
    return grew_beyond(before.doing_by_user(), after.doing_by_user(), limits)


def overfills_sprint(before, after):
    capacities = {name: sprint.capacity
                  for name, sprint in after.sprints.items()}
    return grew_beyond(before.hours_by_sprint(), after.hours_by_sprint(),
                       capacities)
