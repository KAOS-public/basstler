"""Work items, and the store of the items, users and protection."""

from collections import Counter
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import asdict, dataclass, field, replace

from refusal import Refusal

OPEN = "open"
DOING = "doing"
DONE = "done"
STATES = (OPEN, DOING, DONE)

PRIORITIES = range(1, 6)
DEFAULT_PRIORITY = 3

MEMBER = "member"
GUEST = "guest"
ROLES = (MEMBER, GUEST)


@dataclass
class Item:
    """One work item. Every field here is shown by `show` and journaled."""

    item: int
    title: str
    state: str = OPEN
    priority: int = DEFAULT_PRIORITY
    labels: list = field(default_factory=list)  # kept in alphabetical order
    assignee: str | None = None  # a user's name; None means nobody
    blocked_by: list = field(default_factory=list)  # numbers, ascending
    parent: int | None = None  # the item this is a part of
    archived: bool = False  # put away: in no list, and not to be changed
    estimate: int = 0  # hours of work

    def shown(self):
        """A copy of every field `show` gives, under its name."""
        return asdict(self)


def changes(before, after, by):
    """The journal entries that lead from one shown() of an item to another.

    `by` is the user who gave the command that made the changes, or None.
    """
    return [{"field": name, "from": before[name], "to": after[name], "by": by}
            for name in sorted(before) if before[name] != after[name]]


def blocker_links(item):
    """The numbers of the items an item waits for."""
    return item.blocked_by


def parent_links(item):
    """The number of the item an item is a part of, as a list."""
    return [] if item.parent is None else [item.parent]


def new_links(before, after, links):
    """What `links` was given for each item, where it was given any.

    `before` and `after` are items by number; `before` may lack items of
    `after`.
    """
    gained = {}
    for number, item in after.items():
        old = links(before[number]) if number in before else []
        added = set(links(item)) - set(old)
        if added:
            gained[number] = added
    return gained


def reached(items, number, links):
    """The numbers `links` leads to from an item, directly or over others."""
    found = set()
    todo = list(links(items[number]))
    while todo:
        other = todo.pop()
        if other not in found:
            found.add(other)
            todo += links(items[other])
    return found


def closes_cycle(before, after, links):
    return any(number in reached(after, number, links)
               for number in new_links(before, after, links))


def was_done(before, number):
    return number in before and before[number].state == DONE


def is_blocked(items, item):
    return any(items[number].state != DONE for number in item.blocked_by)


def has_open_parts(items, item):
    return any(part.parent == item.item and part.state != DONE
               for part in items.values())


def entered(before, item, states):
    """Whether the state of the item has been changed to one of `states`."""
    old = before.get(item.item)
    return item.state in states and (old is None or old.state != item.state)


def refuse_changed_archived(before, after):
    """Refuse any change to an archived item but taking it out of the archive."""
    if any(old.archived
           and after[number] not in (old, replace(old, archived=False))
           for number, old in before.items()):
        raise Refusal("archived")


def refuse_forbidden_links(before, after):
    """Refuse new blockers or parents that must not be."""
    if any(was_done(before, number)
           for number in new_links(before, after, blocker_links)):
        raise Refusal("wrong_state")
    if any(closes_cycle(before, after, links)
           for links in (blocker_links, parent_links)):
        raise Refusal("cycle")


def reopen_done_above(before, items, part):
    """Open the items above a part that stayed done through the command."""
    number = part.parent
    while (number is not None and was_done(before, number)
           and items[number].state == DONE):
        items[number].state = OPEN
        number = items[number].parent


def reopen_unfinished(before, after):
    """Open every item that was done and now has a part that is not done."""
    for part in after.values():
        if part.state != DONE:
            reopen_done_above(before, after, part)


def refuse_forbidden_states(before, after):
    """Refuse a change of state that must not be."""
    if any(entered(before, item, (DOING, DONE)) and is_blocked(after, item)
           for item in after.values()):
        raise Refusal("blocked")
    if any(entered(before, item, (DONE,)) and has_open_parts(after, item)
           for item in after.values()):
        raise Refusal("open_parts")


def doing_counts(items):
    """How many items in state doing each assignee has."""
    return Counter(item.assignee for item in items.values()
                   if item.state == DOING)


def refuse_too_much_work(before, after, limits):
    """Refuse to give a user more items in doing than the limit allows."""
    counts = doing_counts(after)
    raised = counts - doing_counts(before)  # keeps only those that grew
    if any(user in limits and counts[user] > limits[user] for user in raised):
        raise Refusal("too_much_work")


def apply_rules(before, after, limits):
    """Apply the rules to a command that led from `before` to `after`.

    These rules hold for every command, so they are applied here and not in
    the commands. The refusals stand in the order of the errors. Items of
    `after` may be reopened. `limits` holds the limit of each user who has one.
    """
    reopen_unfinished(before, after)
    refuse_changed_archived(before, after)
    refuse_forbidden_links(before, after)
    refuse_forbidden_states(before, after)
    refuse_too_much_work(before, after, limits)


class Store:
    """All users, limits, items, journals and the protection, kept in memory.

    Items are in order of number.
    """

    def __init__(self):
        self._items = {}
        self._journals = {}
        self._roles = {}  # the role of every user, by name
        self._limits = {}  # by user name; no entry means no limit
        self.protected = False

    def add_user(self, name):
        if name in self._roles:
            raise Refusal("exists")
        self._roles[name] = MEMBER

    def require_user(self, name):
        if name not in self._roles:
            raise Refusal("unknown_user")

    def role(self, name):
        """The role of the user of that name; None if there is no such user."""
        return self._roles.get(name)

    def set_role(self, name, role):
        self.require_user(name)
        self._roles[name] = role

    def set_limit(self, name, limit):
        """Set how many items of a user may be doing; None means no limit."""
        self.require_user(name)
        if limit is None:
            self._limits.pop(name, None)
        else:
            self._limits[name] = limit

    def add(self, title):
        number = len(self._items) + 1
        self._items[number] = Item(number, title)
        self._journals[number] = []
        return self._items[number]

    def get(self, number):
        if number not in self._items:
            raise Refusal("unknown_item")
        return self._items[number]

    def parts_of(self, number):
        """The items that are a part of an item, archived ones included."""
        return [item for item in self._items.values() if item.parent == number]

    def waiting_for(self, number):
        """The items that wait for an item, archived ones included."""
        return [item for item in self._items.values()
                if number in item.blocked_by]

    def unarchived(self):
        """The items that lists, searches, counts and sums are made of."""
        return [item for item in self._items.values() if not item.archived]

    def journal(self, number):
        """The journal entries of an item, oldest first."""
        return list(self._journals[self.get(number).item])

    @contextmanager
    def transaction(self, by):
        """Run one command: all of what the block does, or nothing of it.

        What the block changed is undone if the block is refused or the
        change is forbidden. Otherwise it is completed (see apply_rules) and
        journaled, as done by the user `by`, for the items that existed before.
        """
        items = deepcopy(self._items)
        roles, limits = dict(self._roles), dict(self._limits)
        protected = self.protected
        try:
            yield
            apply_rules(items, self._items, self._limits)
        except Refusal:
            self._items, self._roles = items, roles
            self._limits, self.protected = limits, protected
            raise
        self._journal_changes(items, by)

    def _journal_changes(self, before, by):
        for number, item in before.items():
            self._journals[number] += changes(
                item.shown(), self._items[number].shown(), by)
