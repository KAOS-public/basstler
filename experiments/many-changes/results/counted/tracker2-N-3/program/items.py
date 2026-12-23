"""Work items, and the in-memory store of them, the users and the sprints."""
from copy import deepcopy
from dataclasses import asdict, dataclass, field

from errors import Refused

OPEN = "open"
DOING = "doing"
DONE = "done"
STATES = (OPEN, DOING, DONE)

MEMBER = "member"
GUEST = "guest"
ROLES = (MEMBER, GUEST)


@dataclass
class Item:
    """Every attribute is a field that `show` answers with, under this name."""

    item: int
    title: str
    state: str = OPEN
    priority: int = 3
    labels: list = field(default_factory=list)
    assignee: str | None = None
    blocked_by: list = field(default_factory=list)
    parent: int | None = None
    archived: bool = False
    estimate: int = 0
    sprint: str | None = None

    def shown_fields(self):
        """What `show` answers with, as a copy."""
        return asdict(self)

    def counted_hours(self):
        """The hours to use in every sum and limit: none once it is done."""
        return 0 if self.state == DONE else self.estimate


class Items:
    """All items, journals, watchers, inboxes, users, sprints and protection.

    Numbers count up from 1.

    A command looks up the items it names with `get`, which notes them in
    `named`; other code uses `peek`. `all` leaves out the archived items, so
    that they appear in no list, count or sum.
    """

    def __init__(self):
        self._by_number = {}
        self._journals = {}
        self._watchers = {}  # names of users, by item number
        self._inboxes = {}  # notices, by the name of the user
        self._roles = {}  # by the name of the user
        self._limits = {}  # by the name of the user; none without entry
        self._capacities = {}  # by the name of the sprint
        self._closed_sprints = set()  # names; they stay in _capacities
        # Numbers of archived items whose assignee has been removed.
        self._left_behind = set()
        self.protected = False
        self.named = set()

    def checkpoint(self):
        """A copy of all that a command may change.

        That is not the journals or the note of the named items. Commands add
        and remove whole inboxes but never write into one, so the inboxes
        themselves are not copied.
        """
        checkpoint = {
            name: deepcopy(value) for name, value in vars(self).items()
            if name not in ("_journals", "_inboxes", "named")}
        checkpoint["_inboxes"] = dict(self._inboxes)
        return checkpoint

    def restore(self, checkpoint):
        vars(self).update(checkpoint)

    def add(self, title):
        item = Item(item=len(self._by_number) + 1, title=title)
        self._by_number[item.item] = item
        self._journals[item.item] = []
        self._watchers[item.item] = set()
        return item

    def get(self, number):
        """The item with a number that the command names."""
        item = self.peek(number)
        self.named.add(item.item)
        return item

    def peek(self, number):
        """The item with that number, without counting it as named."""
        if number not in self._by_number:
            raise Refused("unknown_item")
        return self._by_number[number]

    def all(self):
        """The items that are not archived."""
        return [item for item in self.including_archived()
                if not item.archived]

    def including_archived(self):
        """All items, also the archived ones; never for an answer."""
        return list(self._by_number.values())

    def add_user(self, name):
        if self.has_user(name):
            raise Refused("exists")
        self._roles[name] = MEMBER
        self._inboxes[name] = []

    def remove_user(self, name):
        """Forget the user; archived items keep the name as their assignee."""
        self.require_user(name)
        del self._roles[name]
        del self._inboxes[name]
        self._limits.pop(name, None)
        for watchers in self._watchers.values():
            watchers.discard(name)
        self._unassign(name)

    def _unassign(self, name):
        for item in self.including_archived():
            if item.assignee != name:
                continue
            if item.archived:
                self._left_behind.add(item.item)
            else:
                item.assignee = None

    def release_removed_assignee(self, item):
        """Assign the item to nobody if its assignee has been removed.

        This is for an item that comes back from the archive. A new user with
        the old name does not get it.
        """
        if item.item in self._left_behind:
            self._left_behind.remove(item.item)
            item.assignee = None

    def has_user(self, name):
        return name in self._roles

    def require_user(self, name):
        """unknown_user unless it is a user's name, or None for nobody."""
        if name is not None and not self.has_user(name):
            raise Refused("unknown_user")

    def role_of(self, name):
        """The role of a user, or None when there is no such user."""
        return self._roles.get(name)

    def set_role(self, name, role):
        """Give a user another role and return the one until then."""
        self.require_user(name)
        before, self._roles[name] = self._roles[name], role
        return before

    def limit_of(self, name):
        """How many items of the user may be `doing`; None is no limit."""
        return self._limits.get(name)

    def set_limit(self, name, limit):
        """Give a user another limit and return the one until then."""
        self.require_user(name)
        before, self._limits[name] = self.limit_of(name), limit
        return before

    def add_sprint(self, name, capacity):
        if name in self._capacities:
            raise Refused("exists")
        self._capacities[name] = capacity

    def require_sprint(self, name):
        """unknown_sprint unless it is an open sprint's name, or None for none.

        This is the check for every command but `sprint`.
        """
        if name in self._closed_sprints:
            raise Refused("unknown_sprint")
        self.require_added_sprint(name)

    def require_added_sprint(self, name):
        """Like require_sprint, but a closed sprint passes too."""
        if name is not None and name not in self._capacities:
            raise Refused("unknown_sprint")

    def close_sprint(self, name):
        self._closed_sprints.add(name)

    def capacity_of(self, name):
        """For how many hours the sprint has room."""
        return self._capacities[name]

    def journal(self, number):
        """The entries of an item, those of the last command first."""
        self.get(number)
        return list(self._journals[number])

    def add_to_journal(self, number, entries):
        """Put the entries of one command before all earlier ones."""
        self._journals[number][:0] = entries

    def watchers_of(self, number):
        """The names of the users watching the item; change it in place."""
        return self._watchers[number]

    def inbox(self, name):
        """The notices of a user, those of the last command first."""
        self.require_user(name)
        return list(self._inboxes[name])

    def notify(self, written, by):
        """Tell the watchers, except `by`, what one command has written.

        `written` holds an (item number, field) for each journal entry, in the
        order in which the notices are to stand.
        """
        for name, inbox in self._inboxes.items():
            if name != by:
                inbox[:0] = [
                    {"item": number, "field": changed}
                    for number, changed in written
                    if name in self._watchers[number]]
