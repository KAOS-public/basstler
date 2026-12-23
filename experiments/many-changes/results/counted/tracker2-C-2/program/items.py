"""The work items, the users and what they have and watch, the sprints and whether protection is on, kept in memory."""

from contextlib import contextmanager
from copy import deepcopy
from dataclasses import asdict, dataclass, field

from refusal import Refused


@dataclass
class User:
    role: str = "member"
    limit: int | None = None


@dataclass
class Item:
    """One work item. `show` answers with every field, under the name it has here (see `shown`)."""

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


def shown(item):
    """What `show` gives of an item. Every change of one of these values is written to the item's journal."""
    return asdict(item)


def counted_hours(items):
    """The hours of these items that count: those of a done item count nowhere. Every sum of estimates and every
    limit on them takes its hours from here."""
    return sum(item.estimate for item in items if item.state != "done")


class Items:
    def __init__(self):
        self._by_number = {}
        self._journals = {}
        self._users = {}
        # The numbers of the items whose `assignee` is the name of a user who has been removed.
        self._left_behind = set()
        self._watchers = {}
        self._notices = {}
        self._capacities = {}
        self._closed_sprints = set()
        self.protected = False

    @contextmanager
    def all_or_nothing(self):
        """When a refusal leaves this block, put back everything as it was before it."""
        before = deepcopy(vars(self))
        try:
            yield
        except Refused:
            vars(self).update(before)
            raise

    def add(self, title):
        number = len(self._by_number) + 1
        self._by_number[number] = Item(number, title)
        self._journals[number] = []
        self._watchers[number] = set()
        return number

    def get(self, number):
        if number not in self._by_number:
            raise Refused("unknown_item")
        return self._by_number[number]

    def get_in_use(self, number, *others):
        """The item with `number`, for a command that names or changes it. `others` are the numbers of the further
        items that the command names. All must exist, and then none may be archived."""
        named = [self.get(each) for each in (number, *others)]
        self.check_in_use(*named)
        return named[0]

    def check_in_use(self, *items):
        if any(item.archived for item in items):
            raise Refused("archived")

    def check_new_open_part(self, parent):
        """Refuse to put an item that is not done under `parent` (a number or None) when that would reopen an
        archived item, or `parent` is archived."""
        self.check_in_use(*self.chain_up(parent))

    def waits_for_open_item(self, item):
        return any(self.get(number).state != "done" for number in item.blocked_by)

    def leads_to(self, start, goal):
        """Whether `start` is `goal` or waits for it, directly or over other items."""
        seen, pending = set(), [start]
        while pending:
            number = pending.pop()
            if number not in seen:
                seen.add(number)
                pending.extend(self.get(number).blocked_by)
        return goal in seen

    def chain_up(self, number):
        """The item with this number and every item it is a part of, directly or over other items; none for None."""
        while number is not None:
            item = self.get(number)
            yield item
            number = item.parent

    def has_open_part(self, item):
        return any(part.parent == item.item and part.state != "done" for part in self.in_use())

    def parts_of(self, number):
        """The items that are directly a part of the item with this number, also the archived ones."""
        return [item for item in self.with_archived() if item.parent == number]

    def waiting_for(self, number):
        """The items that directly wait for the item with this number, also the archived ones."""
        return [item for item in self.with_archived() if number in item.blocked_by]

    def reopen_over_open_parts(self):
        """A done item with a part that is not done opens again, and so does every item it is a part of."""
        for part in self.in_use():
            if part.state != "done" and part.parent is not None and self.get(part.parent).state == "done":
                for whole in self.chain_up(part.parent):
                    whole.state = "open"

    def add_user(self, name):
        if name in self._users:
            raise Refused("exists")
        self._users[name] = User()
        self._notices[name] = []

    def remove_user(self, name):
        """Take away the user with this name and everything that is theirs."""
        self.check_user(name)
        for item in self.with_archived():
            if self.holder_of(item) == name:
                self._let_go(item)
        for watchers in self._watchers.values():
            watchers.discard(name)
        del self._users[name]
        del self._notices[name]

    def _let_go(self, item):
        """Take an item from its user, who is being removed. An archived item stays as it is."""
        if item.archived:
            self._left_behind.add(item.item)
        else:
            item.assignee = None

    def holder_of(self, item):
        """The name of the user who has this item; None when nobody has it, also when `assignee` still carries the
        name of a removed user. Ask this, not `assignee`, for what a user has."""
        return None if item.item in self._left_behind else item.assignee

    def assign(self, item, name):
        """Give the item to the user with this name, or to nobody for None."""
        item.assignee = name
        self._left_behind.discard(item.item)

    def check_user(self, name):
        if name not in self._users:
            raise Refused("unknown_user")

    def get_user(self, name):
        self.check_user(name)
        return self._users[name]

    def role_of(self, name):
        """The role of the user with this name; None when `name`, whatever its type, is no user's name."""
        user = self._users.get(name) if isinstance(name, str) else None
        return user.role if user else None

    def check_more_work(self, name):
        """Refuse to give the user with this name (None for nobody) one more item that is doing, when the number of
        theirs would then be above their limit."""
        if name is None:
            return
        limit = self.get_user(name).limit
        doing = sum(self.holder_of(item) == name and item.state == "doing" for item in self.in_use())
        if limit is not None and doing + 1 > limit:
            raise Refused("too_much_work")

    def add_sprint(self, name, capacity):
        if name in self._capacities:
            raise Refused("exists")
        self._capacities[name] = capacity

    def check_added_sprint(self, name):
        """Only for `sprint`, which also answers for a closed sprint. Every other command uses `check_sprint`."""
        if name not in self._capacities:
            raise Refused("unknown_sprint")

    def check_sprint(self, name):
        """A closed sprint is unknown, though its name stays taken."""
        self.check_added_sprint(name)
        if name in self._closed_sprints:
            raise Refused("unknown_sprint")

    def close_sprint(self, name, into):
        """Close the sprint with this name. Its items that are not done go to `into` (a name, or None)."""
        for item in self.in_sprint(name):
            if item.state != "done":
                item.sprint = into
        self._closed_sprints.add(name)

    def in_sprint(self, name):
        """The items of the sprint with this name that are not archived."""
        return [item for item in self.in_use() if item.sprint == name]

    def sprint_hours(self):
        """The hours that count in each sprint, under its name."""
        return {name: counted_hours(self.in_sprint(name)) for name in self._capacities}

    def check_room_in_sprints(self, before):
        """Refuse what has raised the hours of a sprint above its capacity. `before` is what `sprint_hours` gave
        until then."""
        for name, hours in self.sprint_hours().items():
            if hours > self._capacities[name] and hours > before.get(name, 0):
                raise Refused("sprint_full")

    def journal(self, number):
        """What happened to an item: the entries of the last command first."""
        self.get(number)
        return list(self._journals[number])

    def record(self, written, giver):
        """Put the entries of one command in front of the journals, and tell those who watch. `written` has the
        entries under the number of their item, in the order of the numbers."""
        for number, entries in written.items():
            self._journals[number][:0] = entries
        self._notify(written, giver)

    def _notify(self, written, giver):
        """One notice for each entry to everybody who watches its item, except the giver of the command."""
        for name, notices in self._notices.items():
            if name != giver:
                notices[:0] = [{"item": number, "field": entry["field"]}
                               for number, entries in written.items() if name in self._watchers[number]
                               for entry in entries]

    def watchers(self, number):
        """The names of the users who watch the item with this number, to be changed in place."""
        return self._watchers[number]

    def notices(self, name):
        """What the user with this name was told: the notices of the last command first."""
        return list(self._notices[name])

    def in_use(self):
        """The items that are not archived, in the order of their numbers: what every list, search, count and sum
        is made of."""
        return [item for item in self.with_archived() if not item.archived]

    def with_archived(self):
        """All items in the order of their numbers, also the archived ones."""
        return list(self._by_number.values())
