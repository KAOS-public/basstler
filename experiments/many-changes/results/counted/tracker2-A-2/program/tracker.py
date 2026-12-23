"""The work items and the commands that act on them.

Rules for every command, including any added later:
- A title in a command is read with `read_title`, a label with `read_label`,
  a user's name with `read_user`, a sprint's name with `read_sprint`.
- A sprint a command names is checked with `Tracker._check_sprint_is_known`,
  to which a closed sprint is unknown; only `sprint` answers for one.
- A command named `set_...` answers with `before`, the value valid until then.
- A percentage in an answer is a whole number, rounded down; it is 100 when
  there is nothing of which it could be a part. It is made with `percentage`.
- Every sum of hours and every limit on hours takes an item's hours from
  `Item.counted_hours`, never from `estimate`: a done item's count nowhere.
- A list of items in an answer is made with `item_list`, which leaves out
  archived items. A count or a sum runs over `unarchived` items only.
- An item a command names is looked up with `Tracker._find`, under whatever key.
- Archived items are guarded by `Tracker.handle` alone: it refuses any command
  that names or changes one, unless it is in `ALLOWED_ON_ARCHIVED`; no command
  has to check this itself.
- A list of things that happened begins with what the last command did.
- The journal is written by `Tracker.handle` alone, from what `Item.details`
  gives before and after a command; no command writes to it itself.
- Watchers are notified by `Tracker.handle` alone, once per command (`bulk`
  included), of what was written to the journal; no command does this itself.
- Blocked items are guarded by `Tracker.handle` alone: it takes back any
  command that moves a waiting item to `done`; no command has to check this
  itself.
- A done item with a part that is not done is opened again by `Tracker.handle`
  alone, together with all items it is a part of; no command has to do this
  itself. Refusing to close such an item is the job of `close`.
- Protection is guarded by `Tracker.handle` alone; no command has to check it.
  A command counts as changing something unless it is in `READ_ONLY`.
- Limits on work are guarded by `Tracker.handle` alone: it takes back any
  command that raises the number of a user's `doing` items above the user's
  limit; no command has to check this itself.
- Room in sprints is guarded by `Tracker.handle` alone: it takes back any
  command that raises a sprint's hours when they are then above its capacity;
  no command has to check this itself.
- `bulk` gives a command for each of several items through the same guards and
  journal as a single one. It takes every command that is neither in
  `READ_ONLY` nor in `CHANGES_WITHOUT_ITEM`, so a new command that changes
  something but has no field `item` must be put in the latter.
- Whatever is kept under a user's name is dropped by `remove_user`.
"""

from collections import Counter, defaultdict
from copy import deepcopy
from dataclasses import dataclass, field
from functools import wraps
from math import inf
from operator import itemgetter

OPEN = "open"
DOING = "doing"
DONE = "done"
STATES = (OPEN, DOING, DONE)
PRIORITIES = range(1, 6)
DEFAULT_PRIORITY = 3
MEMBER = "member"
GUEST = "guest"
ROLES = (MEMBER, GUEST)
# The commands that only read; protection lets anyone use them.
READ_ONLY = ("show", "list", "journal", "search", "load", "sprint", "inbox")
# The commands that guests, too, may use while protection is on.
OPEN_TO_GUESTS = ("create", "watch", "unwatch")
ALLOWED_ON_ARCHIVED = ("show", "journal", "unarchive")
# The commands that change something but have no field `item`.
CHANGES_WITHOUT_ITEM = ("create", "add_user", "set_role", "protect",
                        "set_limit", "add_sprint", "close_sprint",
                        "remove_user", "rename_label")
# The errors that come before `archived`; every other one comes after it.
ERRORS_BEFORE_ARCHIVED = ("bad_value", "unknown_item", "unknown_user",
                          "unknown_sprint", "exists")


class Refused(Exception):
    """A command that cannot be carried out; its text is the error code.

    `details` are the further fields of the answer.
    """

    def __init__(self, code, **details):
        super().__init__(code)
        self.details = details


def read_text(command, key):
    """The text a command carries under `key`, trimmed and not empty."""
    text = command.get(key)
    if not isinstance(text, str) or not text.strip():
        raise Refused("bad_value")
    return text.strip()


def read_title(command):
    return read_text(command, "title")


def read_label(command, key="label"):
    return read_text(command, key).lower()


def read_user(command, key="user"):
    return read_text(command, key)


def read_sprint(command, key="sprint"):
    return read_text(command, key)


def is_null(command, key):
    """Whether the command has an explicit null under `key`, to mean none."""
    return key in command and command[key] is None


def read_user_or_nobody(command, key="user"):
    """The user's name under `key`, or None for nobody.

    Only an explicit null means nobody; a missing name is a bad value.
    """
    if is_null(command, key):
        return None
    return read_user(command, key)


def read_sprint_or_none(command, key="sprint"):
    """The sprint's name under `key`, or None for no sprint.

    Only an explicit null means none; a missing name is a bad value.
    """
    if is_null(command, key):
        return None
    return read_sprint(command, key)


def read_by(command):
    """The name of the user who gives the command, or None if it has none."""
    if command.get("by") is None:
        return None
    return read_user(command, "by")


def read_role(command):
    role = command.get("role")
    if role not in ROLES:
        raise Refused("bad_value")
    return role


def read_switch(command, key):
    """The true or false under `key`."""
    switch = command.get(key)
    if not isinstance(switch, bool):
        raise Refused("bad_value")
    return switch


def read_state(command):
    state = command.get("state")
    if state not in STATES:
        raise Refused("bad_value")
    return state


def read_whole(command, key, least, most=inf):
    """The whole number under `key`, from `least` to `most`."""
    number = command.get(key)
    # type() rather than isinstance(), as true is not a number here.
    if type(number) is not int or not least <= number <= most:
        raise Refused("bad_value")
    return number


def read_whole_or_none(command, key, least):
    """The whole number under `key`, at least `least`, or None for none.

    Only an explicit null means none; a missing number is a bad value.
    """
    if is_null(command, key):
        return None
    return read_whole(command, key, least)


def read_numbers(command, key):
    """The list of whole numbers under `key`."""
    numbers = command.get(key)
    if (not isinstance(numbers, list)
            or any(type(number) is not int for number in numbers)):
        raise Refused("bad_value")
    return numbers


def takes_first(query):
    """Let a command obey `first`, which cuts the lists in its answer short.

    For every command that only reads and whose answer has a list.
    """
    @wraps(query)
    def run(tracker, command):
        count = (read_whole(command, "first", 1)
                 if "first" in command else None)
        answer = query(tracker, command)
        return {key: value[:count] if isinstance(value, list) else value
                for key, value in answer.items()}
    return run


@dataclass
class Item:
    number: int
    title: str
    state: str = OPEN
    priority: int = DEFAULT_PRIORITY
    labels: set = field(default_factory=set)
    journal: list = field(default_factory=list)
    assignee: str | None = None
    blocked_by: set = field(default_factory=set)
    parent: int | None = None
    archived: bool = False
    estimate: int = 0
    sprint: str | None = None
    # The names of the users watching; not a detail, so never journaled.
    watchers: set = field(default_factory=set)
    # Whether the assignee of this archived item has been removed, so that a
    # new user of the same name does not get it; not a detail either.
    assignee_removed: bool = False

    @property
    def counted_hours(self):
        """The hours that count in sums and towards limits."""
        return 0 if self.state == DONE else self.estimate

    def summary(self):
        """The fields of the item as every list of items shows them."""
        return {"item": self.number, "title": self.title, "state": self.state,
                "priority": self.priority}

    def details(self):
        """Every field of the item, as `show` answers them."""
        return {**self.summary(), "labels": sorted(self.labels),
                "assignee": self.assignee,
                "blocked_by": sorted(self.blocked_by),
                "parent": self.parent,
                "archived": self.archived,
                "estimate": self.estimate,
                "sprint": self.sprint}

    def forget_user(self, user):
        """Drop what ties the item to a removed user.

        An archived item stays as it is until it is unarchived.
        """
        self.watchers.discard(user)
        if self.assignee != user:
            return
        if self.archived:
            self.assignee_removed = True
        else:
            self.assignee = None

    def unarchive(self):
        """Bring the item back, without an assignee who has been removed."""
        self.archived = False
        if self.assignee_removed:
            self.assignee = None
            self.assignee_removed = False

    def record_changes(self, before, by):
        """Put what differs from the details `before` at the journal's start.

        `by` is the user whose command made the changes, or None. The
        entries of one call stand in the order of their field names; they
        are also returned.
        """
        after = self.details()
        entries = [
            {"field": name, "from": before.get(name), "to": after.get(name),
             "by": by}
            for name in sorted(before.keys() | after.keys())
            if before.get(name) != after.get(name)]
        self.journal[:0] = entries
        return entries


def unarchived(items):
    """The items that lists, counts and sums are made of."""
    return (item for item in items if not item.archived)


def item_list(items):
    """The items as an answer lists them.

    The most urgent, of the highest priority, come first; equals by number.
    """
    ordered = sorted(unarchived(items),
                     key=lambda item: (-item.priority, item.number))
    return [item.summary() for item in ordered]


def doing_counts(items):
    """How many of the items each user, by name, is `doing`."""
    return Counter(item.assignee for item in unarchived(items)
                   if item.state == DOING)


def sprint_hours(items):
    """The hours of the items in each sprint, by the sprint's name."""
    hours = Counter()
    for item in unarchived(items):
        hours[item.sprint] += item.counted_hours
    return hours


def grew_beyond(limits, before, after):
    """Whether an amount rose and is now above its limit.

    `before` and `after` are Counters with the keys of `limits`, in which
    None stands for no limit.
    """
    return any(limit is not None and after[key] > max(before[key], limit)
               for key, limit in limits.items())


def percentage(part, whole):
    """`part` of `whole` in percent, rounded down; 100 if `whole` is 0."""
    return 100 * part // whole if whole else 100


class Tracker:
    """Keeps the items in memory and answers one command at a time.

    Each command checks its values first, then that the item exists, then
    that a user or sprint it names exists or a new name is free, then the item's state,
    then that no item would wait for or be a part of itself, and changes
    nothing before these checks have passed. Whether an archived item is named
    or changed, whether a waiting item was closed, then whether a user got too
    much work, and then whether a sprint got too full, is checked after the
    command, which is then taken back;
    `close` therefore leaves a waiting item to that check before it looks at
    the parts. This gives the required order of errors.
    """

    def __init__(self):
        self._items = {}
        # The role of each user, by name.
        self._users = {}
        # How many items a user may be `doing`, by name; None for no limit.
        self._limits = {}
        self._protected = False
        # The hours each sprint has room for, by name.
        self._sprints = {}
        # The names of the sprints that have been closed.
        self._closed_sprints = set()
        # The notices for each user, by name, the latest command's first.
        self._inboxes = defaultdict(list)
        # The numbers of the items the running command has looked up.
        self._named = set()
        self._commands = {
            "create": self._create,
            "show": self._show,
            "start": self._start,
            "close": self._close,
            "reopen": self._reopen,
            "list": self._list,
            "set_priority": self._set_priority,
            "journal": self._journal,
            "edit": self._edit,
            "add_label": self._add_label,
            "remove_label": self._remove_label,
            "rename_label": self._rename_label,
            "add_user": self._add_user,
            "remove_user": self._remove_user,
            "assign": self._assign,
            "block": self._block,
            "unblock": self._unblock,
            "set_parent": self._set_parent,
            "search": self._search,
            "archive": self._archive,
            "unarchive": self._unarchive,
            "set_estimate": self._set_estimate,
            "load": self._load,
            "set_role": self._set_role,
            "protect": self._protect,
            "set_limit": self._set_limit,
            "merge": self._merge,
            "add_sprint": self._add_sprint,
            "plan": self._plan,
            "sprint": self._sprint,
            "close_sprint": self._close_sprint,
            "watch": self._watch,
            "unwatch": self._unwatch,
            "inbox": self._inbox,
        }

    def handle(self, command):
        """Carry out a command and return the answer to it."""
        try:
            return {"ok": True, **self._carry_out(command)}
        except Refused as refusal:
            return {"ok": False, "error": str(refusal), **refusal.details}

    def _carry_out(self, command):
        """What the answer to a command holds besides `ok`."""
        # `bulk` is not in `_commands`: its changes are journaled one by one.
        is_bulk = command["do"] == "bulk"
        run = self._commands.get(command["do"])
        if run is None and not is_bulk:
            raise Refused("unknown_command")
        self._check_allowed(command)
        if is_bulk:
            return self._bulk(command)
        answer, written = self._run_journaled(run, command)
        self._notify_watchers(written, read_by(command))
        return answer

    def _bulk(self, command):
        """Give a change for each item; take all back if one is refused."""
        by = read_by(command)
        numbers = read_numbers(command, "items")
        run, change = self._read_change(command)
        saved = self._snapshot()
        written = []
        for number in numbers:
            try:
                _, latest = self._run_journaled(
                    run, {**change, "item": number, "by": by})
                written = latest + written
            except Refused as refusal:
                self._restore(saved)
                raise Refused(str(refusal), item=number) from refusal
        self._notify_watchers(written, by)
        return {}

    def _read_change(self, command):
        """The command that `bulk` is to give, and how to run it."""
        change = command.get("change")
        name = change.get("do") if isinstance(change, dict) else None
        if (not isinstance(name, str) or name not in self._commands
                or name in READ_ONLY + CHANGES_WITHOUT_ITEM):
            raise Refused("bad_value")
        return self._commands[name], change

    def _snapshot(self):
        """A copy of everything that commands can change."""
        return deepcopy((self._items, self._users, self._limits,
                         self._protected, self._sprints,
                         self._closed_sprints, self._inboxes))

    def _restore(self, saved):
        (self._items, self._users, self._limits,
         self._protected, self._sprints,
         self._closed_sprints, self._inboxes) = saved

    def _check_allowed(self, command):
        """Refuse a change that protection does not let the user make."""
        if not self._protected or command["do"] in READ_ONLY:
            return
        roles = ROLES if command["do"] in OPEN_TO_GUESTS else (MEMBER,)
        if self._role_of_giver(command) not in roles:
            raise Refused("not_allowed")

    def _role_of_giver(self, command):
        """The role of the user named in `by`, or None if it names no user."""
        try:
            return self._users.get(read_by(command))
        except Refused:
            return None

    def _run_journaled(self, run, command):
        """Run a command and journal what it changed in any item.

        Returns the answer, and each entry written with its item's number.
        """
        by = read_by(command)
        # A copy, so that a value changed in place still differs afterwards.
        before = {number: deepcopy(item.details())
                  for number, item in self._items.items()}
        answer = self._run_guarded(run, command)
        written = [
            (number, entry)
            for number, details in before.items()
            for entry in self._items[number].record_changes(details, by)]
        return answer, written

    def _notify_watchers(self, written, by):
        """Tell all who watch, except `by`, of the entries one command wrote.

        The notices stand by item number; those of one item keep their order.
        """
        notices = defaultdict(list)
        for number, entry in sorted(written, key=itemgetter(0)):
            for user in self._items[number].watchers - {by}:
                notices[user].append({"item": number, "field": entry["field"]})
        for user, latest in notices.items():
            self._inboxes[user][:0] = latest

    def _run_guarded(self, run, command):
        """Run a command, but take it back if it is refused afterwards.

        Waiting items are checked before unfinished items are opened again,
        which would hide a closing, and after it, which can make an item
        wait.
        """
        saved = self._snapshot()
        saved_items = saved[0]
        self._named = set()
        try:
            answer = run(command)
            blocked = self._closed_any_waiting(saved_items)
            self._open_unfinished()
            self._refuse_archived(command, saved_items)
            if blocked or self._closed_any_waiting(saved_items):
                raise Refused("blocked")
            if self._overloaded_anyone(saved_items):
                raise Refused("too_much_work")
            if self._overfilled_any_sprint(saved_items):
                raise Refused("sprint_full")
        except Refused as refusal:
            self._restore(saved)
            if str(refusal) not in ERRORS_BEFORE_ARCHIVED:
                self._refuse_archived(command, saved_items)
            raise
        return answer

    def _refuse_archived(self, command, saved_items):
        """Refuse if the command named or changed an archived item."""
        if command["do"] in ALLOWED_ON_ARCHIVED:
            return
        # Details only: a removed user's watching ends on archived items too.
        if any(old.archived
               and (number in self._named
                    or old.details() != self._items[number].details())
               for number, old in saved_items.items()):
            raise Refused("archived")

    def _closed_any_waiting(self, saved_items):
        """Whether a waiting item was closed since `saved_items`."""
        return any(self._closed_while_waiting(item, saved_items.get(number))
                   for number, item in self._items.items())

    def _overloaded_anyone(self, saved_items):
        """Whether a user's work grew beyond the limit since `saved_items`."""
        return grew_beyond(self._limits, doing_counts(saved_items.values()),
                           doing_counts(self._items.values()))

    def _overfilled_any_sprint(self, saved_items):
        """Whether a sprint's hours grew beyond its room since `saved_items`."""
        return grew_beyond(self._sprints, sprint_hours(saved_items.values()),
                           sprint_hours(self._items.values()))

    def _open_unfinished(self):
        """Open each done item that has an open part, and all above it."""
        for item in self._items.values():
            if item.state == DONE and self._has_open_parts(item):
                for whole in self._item_and_wholes(item.number):
                    whole.state = OPEN

    def _closed_while_waiting(self, item, old_item):
        """Whether `item` got to `done` though it has to wait."""
        closed = item.state == DONE and (old_item is None
                                         or old_item.state != DONE)
        return closed and self._is_waiting(item)

    def _is_waiting(self, item):
        return any(self._items[number].state != DONE
                   for number in item.blocked_by)

    def _has_open_parts(self, item):
        return any(part.state != DONE for part in self._parts_of(item))

    def _parts_of(self, item):
        """The items that are directly a part of `item`."""
        return [part for part in self._items.values()
                if part.parent == item.number]

    def _waiting_for(self, blocker):
        """The items that `blocker` is a blocker of."""
        return [item for item in self._items.values()
                if blocker.number in item.blocked_by]

    def _item_and_wholes(self, number):
        """The item `number` and every item it is a part of, going up."""
        while number is not None:
            item = self._items[number]
            yield item
            number = item.parent

    def _create(self, command):
        title = read_title(command)
        parent = self._find_parent(command)
        number = len(self._items) + 1
        self._items[number] = Item(number, title, parent=parent)
        return {"item": number}

    def _show(self, command):
        return self._find(command).details()

    def _start(self, command):
        return self._move(command, (OPEN,), DOING)

    def _close(self, command):
        item = self._find(command)
        # A done item has no open parts, so `wrong_state` stays first.
        if self._has_open_parts(item) and not self._is_waiting(item):
            raise Refused("open_parts")
        return self._move(command, (OPEN, DOING), DONE)

    def _reopen(self, command):
        return self._move(command, (DONE,), OPEN)

    @takes_first
    def _list(self, command):
        state = read_state(command) if "state" in command else None
        return {"items": item_list(
            item for item in self._items.values()
            if state in (None, item.state))}

    @takes_first
    def _search(self, command):
        conditions = self._read_conditions(command)
        return {"items": item_list(
            item for item in self._items.values()
            if all(meets(item) for meets in conditions))}

    def _read_conditions(self, command):
        """One test of an item for each condition a search gives."""
        conditions = []
        if "text" in command:
            text = read_text(command, "text").casefold()
            conditions.append(lambda item: text in item.title.casefold())
        if "label" in command:
            label = read_label(command)
            conditions.append(lambda item: label in item.labels)
        if "state" in command:
            state = read_state(command)
            conditions.append(lambda item: item.state == state)
        # Read last: an unknown user comes after every bad value.
        if "assignee" in command:
            user = read_user_or_nobody(command, "assignee")
            self._check_user_is_known(user)
            conditions.append(lambda item: item.assignee == user)
        return conditions

    def _archive(self, command):
        item = self._find(command)
        if item.state != DONE:
            raise Refused("wrong_state")
        item.archived = True
        return {}

    def _unarchive(self, command):
        item = self._find(command)
        if not item.archived:
            raise Refused("wrong_state")
        item.unarchive()
        return {}

    def _set_priority(self, command):
        priority = read_whole(command, "priority",
                              PRIORITIES[0], PRIORITIES[-1])
        item = self._find(command)
        before, item.priority = item.priority, priority
        return {"before": before}

    def _set_estimate(self, command):
        hours = read_whole(command, "hours", 0)
        item = self._find(command)
        before, item.estimate = item.estimate, hours
        return {"before": before}

    def _load(self, command):
        user = read_user(command)
        self._check_user_is_known(user)
        items = list(unarchived(self._items.values()))
        own = [item for item in items if item.assignee == user]
        hours = sum(item.counted_hours for item in own)
        total = sum(item.counted_hours for item in items)
        return {"hours": hours,
                "count": sum(item.state != DONE for item in own),
                "share": percentage(hours, total)}

    @takes_first
    def _journal(self, command):
        return {"entries": self._find(command).journal}

    def _edit(self, command):
        title = read_title(command)
        self._find(command).title = title
        return {}

    def _add_label(self, command):
        label = read_label(command)
        self._find(command).labels.add(label)
        return {}

    def _remove_label(self, command):
        label = read_label(command)
        self._find(command).labels.discard(label)
        return {}

    def _rename_label(self, command):
        label, name = read_label(command), read_label(command, "name")
        for item in unarchived(self._items.values()):
            if label in item.labels:
                item.labels.remove(label)
                item.labels.add(name)
        return {}

    def _add_user(self, command):
        user = read_user(command)
        if user in self._users:
            raise Refused("exists")
        self._users[user] = MEMBER
        return {}

    def _remove_user(self, command):
        user = read_user(command)
        self._check_user_is_known(user)
        del self._users[user]
        self._limits.pop(user, None)
        self._inboxes.pop(user, None)
        for item in self._items.values():
            item.forget_user(user)
        return {}

    def _set_role(self, command):
        user, role = read_user(command), read_role(command)
        self._check_user_is_known(user)
        before, self._users[user] = self._users[user], role
        return {"before": before}

    def _protect(self, command):
        self._protected = read_switch(command, "on")
        return {}

    def _set_limit(self, command):
        user = read_user(command)
        limit = read_whole_or_none(command, "limit", 0)
        self._check_user_is_known(user)
        before = self._limits.get(user)
        self._limits[user] = limit
        return {"before": before}

    def _add_sprint(self, command):
        sprint = read_sprint(command)
        capacity = read_whole(command, "capacity", 0)
        if sprint in self._sprints:
            raise Refused("exists")
        self._sprints[sprint] = capacity
        return {}

    def _plan(self, command):
        sprint = read_sprint_or_none(command)
        item = self._find(command)
        self._check_sprint_is_known(sprint)
        item.sprint = sprint
        return {}

    @takes_first
    def _sprint(self, command):
        sprint = read_sprint(command)
        # Not `_check_sprint_is_known`: a closed sprint still answers here.
        if sprint not in self._sprints:
            raise Refused("unknown_sprint")
        items = [item for item in unarchived(self._items.values())
                 if item.sprint == sprint]
        done = sum(item.state == DONE for item in items)
        return {"items": item_list(items),
                "hours": sprint_hours(items)[sprint],
                "progress": percentage(done, len(items))}

    def _close_sprint(self, command):
        sprint = read_sprint(command)
        into = read_sprint_or_none(command, "into")
        if sprint == into:
            raise Refused("bad_value")
        self._check_sprint_is_known(sprint)
        self._check_sprint_is_known(into)
        for item in self._items.values():
            if item.sprint == sprint and item.state != DONE:
                item.sprint = into
        self._closed_sprints.add(sprint)
        return {}

    def _check_sprint_is_known(self, sprint):
        """Refuse a name no open sprint has; None, for no sprint, passes."""
        if sprint is not None and (sprint not in self._sprints
                                   or sprint in self._closed_sprints):
            raise Refused("unknown_sprint")

    def _watch(self, command):
        item, user = self._read_watching(command)
        item.watchers.add(user)
        return {}

    def _unwatch(self, command):
        item, user = self._read_watching(command)
        item.watchers.discard(user)
        return {}

    def _read_watching(self, command):
        """The item and the known user that `watch` or `unwatch` names."""
        user = read_user(command)
        item = self._find(command)
        self._check_user_is_known(user)
        return item, user

    @takes_first
    def _inbox(self, command):
        user = read_user(command)
        self._check_user_is_known(user)
        return {"notices": self._inboxes.get(user, [])}

    def _assign(self, command):
        user = read_user_or_nobody(command)
        item = self._find(command)
        self._check_user_is_known(user)
        item.assignee = user
        return {}

    def _check_user_is_known(self, user):
        """Refuse a name no user has; None, for nobody, passes."""
        if user is not None and user not in self._users:
            raise Refused("unknown_user")

    def _block(self, command):
        item, blocker = self._find(command), self._find(command, "blocker")
        if blocker.number in item.blocked_by:
            return {}
        if item.state == DONE:
            raise Refused("wrong_state")
        if self._is_or_waits_for(blocker.number, item.number):
            raise Refused("cycle")
        item.blocked_by.add(blocker.number)
        return {}

    def _unblock(self, command):
        item, blocker = self._find(command), self._find(command, "blocker")
        item.blocked_by.discard(blocker.number)
        return {}

    def _set_parent(self, command):
        # As with `assign`, only an explicit null means none.
        if "parent" not in command:
            raise Refused("bad_value")
        item = self._find(command)
        parent = self._find_parent(command)
        if any(whole is item for whole in self._item_and_wholes(parent)):
            raise Refused("cycle")
        before, item.parent = item.parent, parent
        return {"before": before}

    def _merge(self, command):
        if command["item"] == command["into"]:
            raise Refused("bad_value")
        item, into = self._find(command), self._find(command, "into")
        if DONE in (item.state, into.state):
            raise Refused("wrong_state")
        # Named before the check: `archived` comes before `cycle`.
        parts = self._name(self._parts_of(item))
        waiting = self._name(self._waiting_for(item))
        self._check_merge_makes_no_cycle(item, into, waiting)
        into.labels |= item.labels
        for part in parts:
            part.parent = into.number
        for waiter in waiting:
            waiter.blocked_by -= {item.number}
            waiter.blocked_by.add(into.number)
        item.blocked_by.clear()
        item.state = DONE
        return {}

    def _check_merge_makes_no_cycle(self, item, into, waiting):
        """Refuse if `into` would wait for itself or be a part of itself."""
        if (any(self._is_or_waits_for(into.number, waiter.number)
                for waiter in waiting)
                or any(whole is item
                       for whole in self._item_and_wholes(into.number))):
            raise Refused("cycle")

    def _find_parent(self, command):
        """The number of the parent the command names, or None."""
        if command.get("parent") is None:
            return None
        return self._find(command, "parent").number

    def _is_or_waits_for(self, start, sought):
        """Whether `start` is `sought` or waits for it, maybe over others."""
        pending, seen = [start], set()
        while pending:
            number = pending.pop()
            if number == sought:
                return True
            if number not in seen:
                seen.add(number)
                pending.extend(self._items[number].blocked_by)
        return False

    def _find(self, command, key="item"):
        """The item whose number the command carries under `key`."""
        item = self._items.get(command[key])
        if item is None:
            raise Refused("unknown_item")
        self._name([item])
        return item

    def _name(self, items):
        """Count the items as named by the running command; return them."""
        self._named.update(item.number for item in items)
        return items

    def _move(self, command, sources, target):
        item = self._find(command)
        if item.state not in sources:
            raise Refused("wrong_state")
        item.state = target
        return {}
