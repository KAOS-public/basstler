"""Rules that hold for every command, whatever it does.

`enforce` compares the workspace before and after one command.
"""

from tracker.errors import require


def enforce(before, after):
    reopen_items_with_open_parts(before, after)
    check_archived_unchanged(before, after)
    finishing = newly_in_states(before, after, ("done",))
    started = newly_in_states(before, after, ("doing", "done"))
    require(not any(after.is_blocked(item) for item in started), "blocked")
    require(not any(after.has_open_parts(item) for item in finishing), "open_parts")
    check_work_limits(before, after)
    check_sprint_capacities(before, after)


def reopen_items_with_open_parts(before, after):
    """Items that were done and now have an open part become open, and so on up.
    Items that only now become done are refused instead."""
    stayed_done = [item for number, item in after.items.items()
                   if item.is_done() and number in before.items
                   and before.items[number].is_done()]
    changed = True
    while changed:
        changed = False
        for item in stayed_done:
            if item.is_done() and after.has_open_parts(item):
                item.state = "open"
                changed = True


def check_archived_unchanged(before, after):
    for number, old in before.items.items():
        new = after.items[number]
        if old.archived and new.archived:
            require(old.shown_fields() == new.shown_fields(), "archived")


def newly_in_states(before, after, states):
    """The items whose state the command changed to one of `states`."""
    return [item for number, item in after.items.items()
            if item.state in states and number in before.items
            and before.items[number].state != item.state]


def check_work_limits(before, after):
    for name, user in after.users.items():
        if user.limit is not None:
            require_not_raised_above(
                doing_count(before, name), doing_count(after, name),
                user.limit, "too_much_work")


def check_sprint_capacities(before, after):
    for name, sprint in after.sprints.items():
        require_not_raised_above(
            sprint_hours(before, name), sprint_hours(after, name),
            sprint.capacity, "sprint_full")


def require_not_raised_above(old, new, maximum, code):
    require(new <= old or new <= maximum, code)


def doing_count(workspace, user):
    return sum(item.state == "doing" for item in workspace.assigned_items(user))


def sprint_hours(workspace, sprint):
    return sum(item.estimate for item in workspace.sprint_items(sprint))
