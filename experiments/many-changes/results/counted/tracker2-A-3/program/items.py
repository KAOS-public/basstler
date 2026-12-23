"""Work items and the store that numbers them."""

from copy import copy
from dataclasses import InitVar, asdict, dataclass, field

from errors import Refused
from sprints import Sprints
from users import Users

OPEN = "open"
DOING = "doing"
DONE = "done"
STATES = (OPEN, DOING, DONE)


@dataclass
class Item:
    item: int
    title: str
    store: InitVar["Items"]  # where the other items are found
    state: str = OPEN
    priority: int = 3
    labels: list = field(default_factory=list)
    assignee: str | None = None
    blocked_by: list = field(default_factory=list)
    parent: int | None = None
    archived: bool = False
    estimate: int = 0  # in hours
    sprint: str | None = None

    def __post_init__(self, store):
        self._store = store

    def __setattr__(self, name, value):
        # Checked here so that no way of changing an item can get around it.
        if value != self.__dict__.get(name):
            self._require_allowed(name, value)
        super().__setattr__(name, value)

    def _require_allowed(self, name, value):
        if name != "archived":
            self.require_present()
        if name == "state":
            self._require_free_for(value)
        if name == "parent" and value is not None:
            self._require_may_be_part_of(self._store.get(value))
        if name in ("state", "assignee"):  # late: the other errors win
            self._require_room_after(name, value)
        if name in ("sprint", "state", "estimate"):  # last of all
            self._require_space_after(name, value)

    def _require_room_after(self, name, value):
        """Refuses if the change gives a user more work than their limit."""
        state = value if name == "state" else self.state
        assignee = value if name == "assignee" else self.assignee
        if state == DOING:
            self._store.require_room_for(assignee)

    def _require_space_after(self, name, value):
        """Refuses if the change puts more into a sprint than fits in."""
        changed = copy(self)
        vars(changed)[name] = value  # tried out on the copy, without checks
        if changed.sprint is not None:
            self._store.require_space_for(changed)

    def require_present(self):
        """Refuses an archived item."""
        if self.archived:
            raise Refused("archived")

    def require_reopenable(self):
        """Refuses if opening it, or a new open part, would hit the archive.

        Both reopen its wholes as well, so none of them may be archived.
        """
        for item in (self, *self.wholes()):
            item.require_present()

    def _require_may_be_part_of(self, whole):
        if self.state != DONE:
            whole.require_reopenable()

    def _require_free_for(self, state):
        if state == DONE and self._is_waiting():
            raise Refused("blocked")
        if state == DONE and self.has_open_parts():
            raise Refused("open_parts")
        if state != DONE:
            self.require_reopenable()

    def _is_waiting(self):
        return any(self._store.get(number).state != DONE
                   for number in self.blocked_by)

    def has_open_parts(self):
        return any(part.state != DONE for part in self._parts())

    def _parts(self):
        """Its direct parts, archived ones included."""
        return [other for other in self._store.with_archived()
                if other.parent == self.item]

    def _waiters(self):
        """The items that wait for it directly, archived ones included."""
        return [other for other in self._store.with_archived()
                if self.item in other.blocked_by]

    def wholes(self):
        """The items it is a part of, directly or over others, nearest first."""
        number = self.parent
        while number is not None:
            whole = self._store.get(number)
            yield whole
            number = whole.parent

    def fields(self):
        return asdict(self)

    def move(self, sources, target):
        if self.state not in sources:
            raise Refused("wrong_state")
        self.state = target

    def archive(self):
        self.require_present()
        if self.state != DONE:
            raise Refused("wrong_state")
        self.archived = True

    def unarchive(self):
        if not self.archived:
            raise Refused("wrong_state")
        self.archived = False

    def replace(self, name, value):
        """Sets the field `name` and returns the value it had until then."""
        before = getattr(self, name)
        setattr(self, name, value)
        return before

    def move_under(self, whole):
        """Makes it a part of `whole`, or of nothing if that is None.

        Returns the number of the item it was a part of until then.
        """
        if whole is None:
            return self.replace("parent", None)
        self._require_may_be_part_of(whole)  # archived wins over cycle
        if whole is self or self in whole.wholes():
            raise Refused("cycle")
        return self.replace("parent", whole.item)

    def add_label(self, label):
        self.labels = sorted({*self.labels, label})

    def remove_label(self, label):
        self.labels = [kept for kept in self.labels if kept != label]

    def rename_label(self, old, new):
        if old in self.labels:
            self.labels = sorted(set(self.labels) - {old} | {new})

    def add_blocker(self, blocker):
        if blocker.item in self.blocked_by:
            return
        if self.state == DONE:
            raise Refused("wrong_state")
        if blocker is self or blocker._waits_for(self.item):
            raise Refused("cycle")
        self.blocked_by = sorted([*self.blocked_by, blocker.item])

    def remove_blocker(self, blocker):
        self.blocked_by = [
            kept for kept in self.blocked_by if kept != blocker.item]

    def merge_into(self, into):
        """Hands its labels, parts and waiting items to `into`; makes it done.

        All is checked before the first change, as several items change.
        """
        parts, waiters = self._parts(), self._waiters()
        # An archived part or waiting item would have to change as well.
        for item in (self, into, *parts, *waiters):
            item.require_present()
        self._require_may_merge_into(into)
        for label in self.labels:
            into.add_label(label)
        for part in parts:
            part.move_under(into)
        for waiter in waiters:
            waiter._wait_instead(self, into)
        self.blocked_by = []
        self.state = DONE  # last: it must be free of open parts and blockers

    def _require_may_merge_into(self, into):
        if DONE in (self.state, into.state):
            raise Refused("wrong_state")
        if self in into.wholes() or into._waits_for(self.item):
            raise Refused("cycle")

    def _wait_instead(self, old, new):
        """Makes it wait for `new` where it waited for `old`."""
        kept = set(self.blocked_by) - {old.item}
        self.blocked_by = sorted(kept | {new.item})

    def _waits_for(self, number):
        """Whether it waits for `number`, directly or over other items."""
        pending = list(self.blocked_by)
        seen = set()
        while pending:
            current = pending.pop()
            if current not in seen:
                seen.add(current)
                pending.extend(self._store.get(current).blocked_by)
        return number in seen


def hours(items):
    """The estimated hours of the items; those of done items do not count."""
    return sum(item.estimate for item in items if item.state != DONE)


def listing(items):
    """What every answer with a list of items shows: the most urgent first.

    That is priority 5 before 4 and so on; equal priorities go by number.
    Archived items are left out.
    """
    present = (item for item in items if not item.archived)
    ranked = sorted(present, key=lambda item: (-item.priority, item.item))
    return [item.fields() for item in ranked]


class Items:
    def __init__(self, users=None, sprints=None):
        self._by_number = {}
        self._users = users or Users()  # who has which limit
        self._sprints = sprints or Sprints()  # which has which capacity

    def add(self, title):
        number = len(self._by_number) + 1
        self._by_number[number] = Item(number, title, self)
        return self._by_number[number]

    def get(self, number):
        if number not in self._by_number:
            raise Refused("unknown_item")
        return self._by_number[number]

    def all(self):
        """The items to list, count and sum up: those not archived."""
        return [item for item in self.with_archived() if not item.archived]

    def with_archived(self):
        return list(self._by_number.values())

    def planned(self, sprint):
        """The items in the sprint, archived ones left out."""
        return [item for item in self.all() if item.sprint == sprint]

    def require_space_for(self, changed):
        """Refuses if an item, as `changed`, overfills its sprint.

        Only a change that raises the hours of the sprint is refused.
        """
        planned = self.planned(changed.sprint)
        others = [item for item in planned if item.item != changed.item]
        after = hours([*others, changed])
        capacity = self._sprints.capacity(changed.sprint)
        if after > hours(planned) and after > capacity:
            raise Refused("sprint_full")

    def require_room_for(self, user):
        """Refuses if the user cannot be doing one more item."""
        limit = self._users.limit(user)
        if limit is not None and self._count_doing(user) >= limit:
            raise Refused("too_much_work")

    def _count_doing(self, user):
        return sum(item.assignee == user and item.state == DOING
                   for item in self.all())

    def reopen_unfinished(self):
        """Opens every done item with a part that is not done, and its wholes."""
        unfinished = [item for item in self.all()
                      if item.state == DONE and item.has_open_parts()]
        for item in unfinished:
            for reopened in (item, *item.wholes()):
                reopened.state = OPEN
