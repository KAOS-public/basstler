"""The data: items, users, sprints and the store that holds them."""
from collections import Counter
from dataclasses import dataclass, field

from .history import History

STATES = ("open", "doing", "done")


@dataclass
class Item:
    number: int
    title: str
    state: str = "open"
    priority: int = 3
    labels: set = field(default_factory=set)
    assignee: str = None
    blocked_by: set = field(default_factory=set)
    parent: int = None
    estimate: int = 0
    archived: bool = False
    sprint: str = None
    # Not shown: the assignee was removed while the item was archived.
    assignee_removed: bool = False

    @property
    def done(self):
        return self.state == "done"

    def shown(self):
        """Every field of the item; each change of one is journalled."""
        return {
            "item": self.number,
            "title": self.title,
            "state": self.state,
            "priority": self.priority,
            "labels": sorted(self.labels),
            "assignee": self.assignee,
            "blocked_by": sorted(self.blocked_by),
            "parent": self.parent,
            "estimate": self.estimate,
            "archived": self.archived,
            "sprint": self.sprint,
        }

    def summary(self):
        """How the item stands in a list of items."""
        shown = self.shown()
        return {key: shown[key] for key in ("item", "title", "state", "priority")}


@dataclass
class User:
    role: str = "member"
    limit: int = None
    watching: set = field(default_factory=set)


@dataclass
class Sprint:
    capacity: int
    closed: bool = False


@dataclass
class Store:
    items: dict = field(default_factory=dict)
    users: dict = field(default_factory=dict)
    sprints: dict = field(default_factory=dict)
    protected: bool = False
    history: History = field(default_factory=History)

    def active_items(self):
        """The items that appear in lists, searches, counts and sums."""
        return [item for item in self.items.values() if not item.archived]

    def unfinished_items(self):
        """The active items that are not done: only their hours count."""
        return [item for item in self.active_items() if not item.done]

    def doing_by_user(self):
        return Counter(item.assignee for item in self.active_items()
                       if item.state == "doing")

    def hours_by_sprint(self):
        hours = Counter()
        for item in self.unfinished_items():
            hours[item.sprint] += item.estimate
        return hours

    def parts_of(self, number):
        return [item for item in self.items.values() if item.parent == number]

    def waiting_for(self, number):
        return [item for item in self.items.values() if number in item.blocked_by]


def summaries(items):
    """A list of items as every answer gives it: most urgent first."""
    ordered = sorted(items, key=lambda item: (-item.priority, item.number))
    return [item.summary() for item in ordered]


def percentage(part, whole):
    return 100 if whole == 0 else part * 100 // whole
