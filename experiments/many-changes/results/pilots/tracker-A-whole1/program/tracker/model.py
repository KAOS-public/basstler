"""The data the tracker keeps, and questions about it."""

import copy
from dataclasses import dataclass, field, fields

from tracker.errors import Refused, require


def hidden(**options):
    """A field of an item that `show` does not give and the journal ignores."""
    return field(metadata={"hidden": True}, **options)


@dataclass
class Item:
    item: int
    title: str
    state: str = "open"
    priority: int = 3
    labels: list = field(default_factory=list)
    assignee: str | None = None
    blocked_by: list = field(default_factory=list)
    parent: int | None = None
    archived: bool = False
    estimate: int = 0
    sprint: str | None = None
    # True when `assignee` names a removed user, not a newer one of that name.
    assignee_removed: bool = hidden(default=False)
    journal: list = hidden(default_factory=list)

    def shown_fields(self):
        return {f.name: copy.copy(getattr(self, f.name))
                for f in fields(self) if not f.metadata.get("hidden")}

    def summary(self):
        return {"item": self.item, "title": self.title,
                "state": self.state, "priority": self.priority}

    def is_done(self):
        return self.state == "done"

    def assigned_to(self, user):
        return self.assignee == user and not self.assignee_removed

    def assign(self, user):
        self.assignee = user
        self.assignee_removed = False


def summaries(items):
    """The form of every list of items in an answer."""
    ordered = sorted(items, key=lambda item: (item.priority, item.item))
    return [item.summary() for item in ordered]


@dataclass
class User:
    role: str = "member"
    limit: int | None = None
    watching: set = field(default_factory=set)
    inbox: list = field(default_factory=list)


@dataclass
class Sprint:
    capacity: int
    closed: bool = False


@dataclass
class Workspace:
    items: dict = field(default_factory=dict)
    users: dict = field(default_factory=dict)
    sprints: dict = field(default_factory=dict)
    protected: bool = False

    def draft(self):
        """A copy to change freely. Journals and inboxes are shared, as they
        are written only once a command has been accepted."""
        histories = [item.journal for item in self.items.values()]
        histories += [user.inbox for user in self.users.values()]
        return copy.deepcopy(self, {id(history): history for history in histories})

    def item(self, number):
        require(number in self.items, "unknown_item")
        return self.items[number]

    def user(self, name):
        require(name in self.users, "unknown_user")
        return self.users[name]

    def sprint(self, name):
        """Any sprint, also a closed one."""
        require(name in self.sprints, "unknown_sprint")
        return self.sprints[name]

    def open_sprint(self, name):
        sprint = self.sprint(name)
        require(not sprint.closed, "unknown_sprint")
        return sprint

    def active_items(self):
        """The items that appear in lists, searches, counts and sums."""
        return [item for item in self.items.values() if not item.archived]

    def assigned_items(self, user):
        return [item for item in self.active_items() if item.assigned_to(user)]

    def sprint_items(self, sprint):
        return [item for item in self.active_items() if item.sprint == sprint]

    def parts_of(self, number):
        return [item for item in self.items.values() if item.parent == number]

    def waiting_for(self, number):
        return [item for item in self.items.values() if number in item.blocked_by]

    def has_open_parts(self, item):
        return any(not part.is_done() for part in self.parts_of(item.item))

    def is_blocked(self, item):
        return any(not self.items[n].is_done() for n in item.blocked_by)

    def blockers_of(self, number):
        return self.items[number].blocked_by

    def parents_of(self, number):
        parent = self.items[number].parent
        return [] if parent is None else [parent]


def require_active(*items):
    if any(item.archived for item in items):
        raise Refused("archived")


def reaches(start, target, neighbours):
    """Whether `target` can be reached from `start` in one or more steps."""
    seen = set()
    waiting = list(neighbours(start))
    while waiting:
        number = waiting.pop()
        if number == target:
            return True
        if number not in seen:
            seen.add(number)
            waiting.extend(neighbours(number))
    return False
