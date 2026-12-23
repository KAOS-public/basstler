"""What must hold after every command, whichever command it is.

Commands do not check these rules themselves: what a command has done is looked
at afterwards and taken back if it breaks one, or, for a done item that no
longer has all its parts done, followed up by reopening. So a new command needs
nothing here.

That archived items are left alone is checked here too. It relies on commands
looking up the items they name with `store.find`, and no others.
"""
from collections import Counter
from contextlib import contextmanager
from graphlib import CycleError, TopologicalSorter

from tracker.errors import Refused
from tracker.store import DOING, DONE, OPEN, in_sprint, total_hours


@contextmanager
def enforced(store, spares_archived):
    """Applies the rules to the outcome of the one command run inside.

    With `spares_archived` the command may neither name nor change an item that
    was archived before it.
    """
    with store.undone_if_refused():
        old = {item.item: item.shown() for item in store.with_archived()}
        old_states = {number: shown["state"] for number, shown in old.items()}
        spared = {
            number: shown for number, shown in old.items()
            if spares_archived and shown["archived"]
        }
        old_hours = _sprint_hours(store)
        store.named.clear()
        with _archived_before_wrong_state(store, spared):
            yield
        _check_not_named(store, spared)
        closed = _closed_numbers(store, old_states)
        # Reopening comes first: it can make a blocker or a part not done, and
        # it can change an archived item.
        _reopen_incomplete(store, closed)
        _check_unchanged(store, spared)
        _check_no_cycles(store)
        _check_not_blocked(store, old_states)
        _check_no_open_parts(store, closed)
        _check_not_too_much_work(store, old.values())
        _check_sprints_not_full(store, old_hours)


@contextmanager
def _archived_before_wrong_state(store, spared):
    """Lets `archived` win over a `wrong_state` raised by the command."""
    try:
        yield
    except Refused as refusal:
        if str(refusal) == "wrong_state":
            _check_not_named(store, spared)
        raise


def _check_not_named(store, spared):
    if store.named & spared.keys():
        raise Refused("archived")


def _check_unchanged(store, spared):
    """`spared` maps item numbers to what `show` gave for them before."""
    if any(store.get(n).shown() != shown for n, shown in spared.items()):
        raise Refused("archived")


def _check_no_cycles(store):
    """No item may, directly or over others, wait for or be part of itself."""
    items = store.with_archived()
    _check_acyclic({item.item: item.blocked_by for item in items})
    _check_acyclic({
        item.item: [] if item.parent is None else [item.parent]
        for item in items
    })


def _check_acyclic(graph):
    """`graph` maps each item number to the numbers it leads to."""
    try:
        TopologicalSorter(graph).prepare()
    except CycleError:
        raise Refused("cycle") from None


def _closed_numbers(store, old_states):
    """The numbers of the items the command has made done."""
    return {
        item.item for item in store.with_archived()
        if item.state == DONE and old_states.get(item.item) != DONE
    }


def _reopen_incomplete(store, closed):
    """Opens each done item that has a part not done, and all items above it.

    Items the command itself has closed are left done, so that closing them is
    refused instead of silently taken back.
    """
    for number in _done_with_open_parts(store) - closed:
        for item in _with_all_above(store, number):
            if item.item not in closed:
                item.state = OPEN


def _done_with_open_parts(store):
    """The numbers of the done items that have a part not done."""
    return {
        part.parent for part in store.with_archived()
        if part.state != DONE
        and part.parent is not None
        and store.get(part.parent).state == DONE
    }


def _with_all_above(store, number):
    """The item and every item it is, directly or over others, a part of."""
    seen = set()  # the parts can form a cycle that is not yet refused
    while number is not None and number not in seen:
        seen.add(number)
        item = store.get(number)
        yield item
        number = item.parent


def _check_no_open_parts(store, closed):
    """An item cannot be closed while one of its parts is not done."""
    if closed & _done_with_open_parts(store):
        raise Refused("open_parts")


def _check_not_too_much_work(store, old_shown):
    """No user's number of items doing may rise to above the user's limit.

    `old_shown` is what `show` gave for every item before the command.
    """
    _check_not_raised_above(
        _doing_counts(old_shown),
        _doing_counts(item.shown() for item in store.with_archived()),
        store.limit_of,
        "too_much_work",
    )


def _doing_counts(shown_items):
    """How many of these items are doing, for each assignee."""
    return Counter(
        shown["assignee"] for shown in shown_items if shown["state"] == DOING
    )


def _check_sprints_not_full(store, old_hours):
    """No sprint's hours may rise to above its capacity.

    `old_hours` is what `_sprint_hours` gave before the command.
    """
    _check_not_raised_above(
        old_hours, _sprint_hours(store), store.capacity_of, "sprint_full"
    )


def _sprint_hours(store):
    """The hours in each sprint; 0 for a sprint there is none of."""
    items = store.with_archived()
    return Counter({
        name: total_hours(in_sprint(items, name))
        for name in store.sprint_names()
    })


def _check_not_raised_above(before, after, limit_of, error):
    """Refuses if an amount has risen and is then above its limit.

    `before` and `after` map names to amounts; `limit_of` gives the limit for a
    name, or None for no limit.
    """
    for name, amount in after.items():
        limit = limit_of(name)
        if limit is not None and amount > max(limit, before[name]):
            raise Refused(error)


def _check_not_blocked(store, old_states):
    """A waiting item may not change its state to done."""
    for item in store.with_archived():
        moved = item.state != old_states.get(item.item)
        if moved and item.state == DONE and _is_waiting(store, item):
            raise Refused("blocked")


def _is_waiting(store, item):
    return any(store.get(number).state != DONE for number in item.blocked_by)
