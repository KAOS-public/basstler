"""The items, users, sprints and who watches what, kept in memory."""
from collections import defaultdict
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import asdict, dataclass, field

from tracker.errors import Refused
from tracker.journal import Journal

OPEN = "open"
DOING = "doing"
DONE = "done"
STATES = (OPEN, DOING, DONE)

GUEST = "guest"
MEMBER = "member"
ROLES = (GUEST, MEMBER)


@dataclass
class Item:
    """One work item. `show` answers with all of these fields, by these names."""

    item: int
    title: str
    state: str = OPEN
    priority: int = 3  # 1 to 5 (most urgent)
    labels: list = field(default_factory=list)  # in alphabetical order
    assignee: str | None = None  # the name of a user
    blocked_by: list = field(default_factory=list)  # item numbers, ascending
    parent: int | None = None  # the number of the item this is a part of
    archived: bool = False  # put away: only a done item can be
    estimate: int = 0  # in hours; to add up or limit hours use `counted_hours`
    sprint: str | None = None  # the name of a sprint

    @property
    def counted_hours(self):
        """The hours that count in sums and limits: none once it is done."""
        return 0 if self.state == DONE else self.estimate

    def shown(self):
        """What `show` answers, as a copy; the journal records its changes."""
        return asdict(self)


def total_hours(items):
    """The hours of these items, as every sum of hours is made."""
    return sum(item.counted_hours for item in items)


def in_sprint(items, name):
    """Those of these items that are in the sprint."""
    return [item for item in items if item.sprint == name]


class Store:
    def __init__(self):
        self._items = {}
        self._users = {}  # name to role
        self._limits = {}  # name to limit of items doing; absent or None: none
        self._capacities = {}  # sprint name to hours it has room for
        self._closed_sprints = set()  # their names; they stay in _capacities
        self._watchers = defaultdict(set)  # item number to names of users
        self.protected = False  # whether protection is on
        # Numbers of archived items whose assignee has been removed since.
        self.assigned_to_removed = set()
        self.named = set()  # the numbers of the items the command has named
        self.journal = Journal()

    @contextmanager
    def undone_if_refused(self):
        """Takes back all changes made inside if Refused is raised there.

        The journal is left out: it only writes what has been accepted.
        """
        saved = deepcopy({
            name: value for name, value in vars(self).items()
            if name != "journal"
        })
        try:
            yield
        except Refused:
            vars(self).update(saved)
            raise

    def add(self, title):
        item = Item(item=len(self._items) + 1, title=title)
        self._items[item.item] = item
        return item

    def find(self, number):
        """The item a command names or changes; `named` remembers that it did.

        To follow a link from one item to another, use `get`.
        """
        item = self.get(number)
        self.named.add(item.item)
        return item

    def get(self, number):
        if number not in self._items:
            raise Refused("unknown_item")
        return self._items[number]

    def unarchived(self):
        """The items to list, search, count or sum, oldest first."""
        return [item for item in self.with_archived() if not item.archived]

    def with_archived(self):
        """All items, oldest first: for the rules, the journal and changes."""
        return list(self._items.values())

    def add_user(self, name):
        if name in self._users:
            raise Refused("exists")
        self._users[name] = MEMBER

    def remove_user(self, name):
        """Forgets an existing user; the items are left to the caller.

        The inbox is in the journal, which `undone_if_refused` leaves out: the
        rules must have no reason to refuse the command that removes a user.
        """
        self.check_user(name)
        del self._users[name]
        self._limits.pop(name, None)
        for watchers in self._watchers.values():
            watchers.discard(name)
        self.journal.forget_notices(name)

    def check_user(self, name):
        if name not in self._users:
            raise Refused("unknown_user")

    def role_of(self, name):
        """The role of the user, or None if there is no such user."""
        return self._users.get(name)

    def set_role(self, name, role):
        """Gives an existing user the role; answers the one held until then."""
        self.check_user(name)
        before, self._users[name] = self._users[name], role
        return before

    def set_limit(self, name, limit):
        """Limits the items doing of an existing user; answers the old limit."""
        self.check_user(name)
        before = self.limit_of(name)
        self._limits[name] = limit
        return before

    def limit_of(self, name):
        """How many items of the user may be doing, or None for no limit."""
        return self._limits.get(name)

    def watch(self, number, name):
        self._watchers[number].add(name)

    def unwatch(self, number, name):
        self._watchers[number].discard(name)

    def watchers_of(self, number):
        """The names of the users who watch the item."""
        return set(self._watchers.get(number, ()))

    def add_sprint(self, name, capacity):
        if name in self._capacities:
            raise Refused("exists")
        self._capacities[name] = capacity

    def check_sprint(self, name, allow_closed=False):
        """A closed sprint is unknown, except with `allow_closed`."""
        closed = name in self._closed_sprints and not allow_closed
        if name not in self._capacities or closed:
            raise Refused("unknown_sprint")

    def close_sprint(self, name):
        self._closed_sprints.add(name)

    def capacity_of(self, name):
        """The hours a sprint, open or closed, has room for."""
        return self._capacities[name]

    def sprint_names(self):
        """The names of all sprints, also the closed ones."""
        return list(self._capacities)
