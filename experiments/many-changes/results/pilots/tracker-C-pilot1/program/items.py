"""The work items and the users, kept in memory."""

from dataclasses import asdict, dataclass, field

from errors import Refused

OPEN = "open"
DOING = "doing"
DONE = "done"
STATES = (OPEN, DOING, DONE)
PRIORITIES = range(1, 6)
DEFAULT_PRIORITY = 3
MEMBER = "member"
GUEST = "guest"
ROLES = (GUEST, MEMBER)


@dataclass
class Item:
    """One work item. Every field here is shown by `show`."""

    item: int
    title: str
    state: str = OPEN
    priority: int = DEFAULT_PRIORITY
    labels: list = field(default_factory=list)  # in alphabetical order, each once
    assignee: str | None = None  # the name of a user; None means nobody
    blocked_by: list = field(default_factory=list)  # numbers of the items it waits for, smallest first, each once
    parent: int | None = None  # the number of the item it is a part of; None means none
    archived: bool = False  # put away: in no list, and no command but `unarchive` may change it
    estimate: int = 0  # hours of work, at least 0


class Items:
    def __init__(self):
        self._by_number = {}
        # Kept beside the items, not in `Item`, so that `show` does not give it.
        self._journals = {}
        self._users = {}  # the role of each user, by name
        self.protected = False  # whether only some users may change things

    def add(self, title):
        number = len(self._by_number) + 1
        self._by_number[number] = Item(number, title)
        self._journals[number] = []
        return number

    def get(self, number):
        if number not in self._by_number:
            raise Refused("unknown_item")
        return self._by_number[number]

    def all(self):
        """All items that are not archived, in the order of their numbers: what lists, counts and sums are made of."""
        return [item for item in self._by_number.values() if not item.archived]

    def changeable(self, number):
        """The item of this number, for a command that may not name an archived one."""
        item = self.get(number)
        self.require_unarchived(item)
        return item

    def require_unarchived(self, *items):
        if any(item.archived for item in items):
            raise Refused("archived")

    def require_reopenable(self, number):
        """Refuse what would open an archived item, when an item that is not done becomes a part of item `number`."""
        self.require_unarchived(*self._done_from(number))

    def is_waiting(self, item):
        """Whether the item waits for an item that is not done."""
        return any(self._by_number[number].state != DONE for number in item.blocked_by)

    def reaches(self, start, target):
        """Whether item `start` is item `target` or waits for it, directly or over other items."""
        seen, todo = set(), [start]
        while todo:
            number = todo.pop()
            if number == target:
                return True
            if number not in seen:
                seen.add(number)
                todo.extend(self._by_number[number].blocked_by)
        return False

    def is_part(self, start, target):
        """Whether item `start` is item `target` or a part of it, directly or over other items."""
        number = start
        while number is not None and number != target:
            number = self._by_number[number].parent
        return number == target

    def has_open_parts(self, item):
        """Whether one of the parts of the item is not done."""
        return any(part.parent == item.item and part.state != DONE for part in self.all())

    def reopen_incomplete(self):
        """Open every done item that has a part that is not done, and so on upwards."""
        for item in self.all():
            if item.state != DONE:
                self._reopen_from(item.parent)

    def _reopen_from(self, number):
        """Open item `number` and the items it is a part of, as far as they are done without a break."""
        for item in self._done_from(number):
            item.state = OPEN

    def _done_from(self, number):
        """Item `number` and the items it is a part of, upwards, as far as they are done without a break."""
        done = []
        while number is not None and self._by_number[number].state == DONE:
            done.append(self._by_number[number])
            number = self._by_number[number].parent
        return done

    def journal(self, number):
        """The changes of one item, oldest first."""
        self.get(number)
        return self._journals[number]

    def add_user(self, name):
        if name in self._users:
            raise Refused("exists")
        self._users[name] = MEMBER

    def require_user(self, name):
        if name not in self._users:
            raise Refused("unknown_user")

    def set_role(self, name, role):
        self.require_user(name)
        self._users[name] = role

    def role_of(self, name):
        """The role of the user of this name, or None when there is no such user."""
        return self._users.get(name)

    def snapshot(self):
        """The fields of all items by number, as they are now."""
        return {number: asdict(item) for number, item in self._by_number.items()}

    def record_changes(self, before, by):
        """Write into the journals what differs from the snapshot `before`. Items created since then are not in it.

        Each entry names `by`, who gave the command.
        """
        now = self.snapshot()
        for number, old in before.items():
            self._journals[number].extend(_changes(old, now[number], by))


def _changes(old, new, by):
    """One journal entry for each field with another value, in the alphabetical order of the field names."""
    changed = [name for name in sorted(new) if old[name] != new[name]]
    return [{"field": name, "from": old[name], "to": new[name], "by": by} for name in changed]
