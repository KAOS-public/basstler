"""Work items kept in memory and the commands that act on them.

`execute` first refuses a command that does not exist (unknown_command) and then,
while protection is on, one that its `by` does not permit (not_allowed). A command
counts as changing something unless it is listed in READING_COMMANDS.

A command handler returns the fields of its answer, or raises Refused before it
changes anything. To answer with the right error when several apply, handlers
check in this order: values, existence of the item (unknown_item), existence of
the user (unknown_user), existence of the sprint (unknown_sprint), name already in
use (exists), state of the item (wrong_state). Handlers do not check for archived items (archived): `execute`
does it for every command, directly before wrong_state. It refuses a command that
looked up an archived item with `_find`, so handlers use that for every item a
command names, and a command that would change one. Lists, searches, counts and
sums take their items from `_active_items`, which leaves out the archived ones.
A closed sprint is an unknown_sprint: handlers check every sprint a command names
with `_check_sprint_is_open`. Only `sprint` still answers for a closed one, and
`add_sprint` still counts its name as in use.
The rules on waiting, on parts, on limits of work and on capacities of sprints
come after all of these, first cycle, then blocked, then open_parts, then
too_much_work, then sprint_full. Handlers do not
check them: `execute` does it for every command and takes back what a command did
if it breaks one. It also reopens, for every command, what a part that is not done
no longer lets be done.

Handlers do not write the journal: `execute` compares what `show` gives before
and after each command, so every change is recorded, with the `by` of the command.
Nor do they tell watchers: after a whole command, `bulk` included, `execute` puts
what was written to the journals into the inboxes, by item number. A refused
command therefore leaves no notices.

`bulk` carries out its change for one item after the other, each like a command of
its own, and takes all of them back if one is refused. It accepts every command
that is in neither READING_COMMANDS nor COMMANDS_WITHOUT_ITEM, so a new command
without a field `item` has to be listed in the latter.

`remove_user` leaves archived items as they are, so they may still name the removed
user. `unarchive` then assigns such an item to nobody, so that a new user of the
same name does not get it.
"""

from collections import Counter
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import asdict, dataclass, field

OPEN = "open"
DOING = "doing"
DONE = "done"
STATES = (OPEN, DOING, DONE)
PRIORITIES = range(1, 6)  # 1 is the most urgent
DEFAULT_PRIORITY = 3
# The commands that may name an archived item.
ALLOWED_ON_ARCHIVED = ("show", "journal", "unarchive")
GUEST = "guest"
MEMBER = "member"
ROLES = (GUEST, MEMBER)
# The commands that only read; protection never refuses them.
READING_COMMANDS = ("show", "journal", "list", "search", "load", "sprint",
                    "inbox")
# The commands that protection lets guests use as well as members.
GUEST_COMMANDS = ("create",)
# The commands that have no field `item`; `bulk` cannot give them.
COMMANDS_WITHOUT_ITEM = ("create", "list", "search", "add_user", "load",
                         "set_role", "protect", "set_limit", "add_sprint",
                         "sprint", "close_sprint", "bulk", "inbox",
                         "remove_user", "rename_label")


class Refused(Exception):
    """A command that is not accepted; its message is the error code.

    `details` are further fields of the answer.
    """

    def __init__(self, error, **details):
        super().__init__(error)
        self.details = details


@dataclass
class Item:
    """One work item; every field here is shown by `show` and journaled."""

    item: int
    title: str
    state: str = OPEN
    priority: int = DEFAULT_PRIORITY
    labels: list = field(default_factory=list)  # kept in alphabetical order
    assignee: str | None = None  # name of a user; None means nobody
    blocked_by: list = field(default_factory=list)  # item numbers, smallest first
    parent: int | None = None  # number of the item this is a part of
    archived: bool = False  # put away; only a done item can be
    estimate: int = 0  # hours
    sprint: str | None = None  # name of a sprint; None means none


def clean_text(text):
    """Drop surrounding white space; nothing left is a bad value."""
    text = text.strip()
    if not text:
        raise Refused("bad_value")
    return text


def clean_label(label):
    """The form of a label in every command that carries one."""
    return clean_text(label).lower()


def check_state(state):
    if state not in STATES:
        raise Refused("bad_value")
    return state


def check_priority(priority):
    # The type test keeps out true and 2.0, which compare equal to whole numbers.
    if type(priority) is not int or priority not in PRIORITIES:
        raise Refused("bad_value")
    return priority


def check_whole_number(number):
    """A whole number of at least 0, as estimates, limits and capacities are."""
    # The type test keeps out true and 2.0, as for priorities.
    if type(number) is not int or number < 0:
        raise Refused("bad_value")
    return number


def check_limit(limit):
    """A limit is a whole number of at least 0, or None, which means no limit."""
    return None if limit is None else check_whole_number(limit)


def check_sprint_name(name):
    """None cannot name a sprint: as the sprint of an item it means none."""
    if name is None:
        raise Refused("bad_value")
    return name


def check_role(role):
    if role not in ROLES:
        raise Refused("bad_value")
    return role


def check_switch(on):
    # The type test keeps out 1 and 0, which compare equal to true and false.
    if type(on) is not bool:
        raise Refused("bad_value")
    return on


def check_list(values):
    if not isinstance(values, list):
        raise Refused("bad_value")
    return values


def command_name(change):
    """The `do` of the change a bulk command carries, or None if it has none."""
    do = change.get("do") if isinstance(change, dict) else None
    return do if isinstance(do, str) else None


def is_for_guests(command):
    """Whether guests may give the command; a bulk command counts as its change."""
    do = command["do"]
    if do == "bulk":
        do = command_name(command.get("change"))
    return do in GUEST_COMMANDS


def with_added(values, added):
    """The form of labels and blockers: each value once, in ascending order."""
    return sorted({*values, *added})


def without(values, removed):
    """Labels or blockers without the given one, in the same order."""
    return [value for value in values if value != removed]


def summary(item):
    """The fields of an item that are shown in a list."""
    return {"item": item.item, "title": item.title, "state": item.state,
            "priority": item.priority}


def item_list(items):
    """The form of every list of items in an answer: by priority, then number."""
    ordered = sorted(items, key=lambda item: (item.priority, item.item))
    return [summary(item) for item in ordered]


def has_state(state):
    """The condition that an item is in the given state."""
    check_state(state)
    return lambda item: item.state == state


def has_label(label):
    """The condition that an item carries the given label."""
    label = clean_label(label)
    return lambda item: label in item.labels


def title_contains(text):
    """The condition that a title contains the text, whatever the case of both."""
    wanted = text.casefold()
    return lambda item: wanted in item.title.casefold()


def shown(item):
    """The fields of an item as `show` gives them, copied from the item."""
    return asdict(item)


def changes(before, after, by):
    """The journal entries for one item, in the alphabetical order of the fields."""
    return [{"field": field, "from": before[field], "to": after[field], "by": by}
            for field in sorted(after) if before[field] != after[field]]


def blockers(item):
    return item.blocked_by


def parents(item):
    return [] if item.parent is None else [item.parent]


def reachable(items, number, links):
    """The numbers an item leads to over `links`, directly or over other items."""
    found = set()
    todo = list(links(items[number]))
    while todo:
        next_number = todo.pop()
        if next_number not in found:
            found.add(next_number)
            todo.extend(links(items[next_number]))
    return found


def is_blocked(items, item):
    return any(items[number].state != DONE for number in item.blocked_by)


def has_open_part(items, number):
    return any(part.parent == number and part.state != DONE
               for part in items.values())


def entered(before, item, *states):
    """Whether the command brought the item into one of the states."""
    old_state = before.get(item.item, {}).get("state")
    return item.state != old_state and item.state in states


def reopen_unfinished(before, items):
    """Reopen done items that now have an open part, and all they are parts of.

    An item that the command itself closed is left as it is: `check_rules`
    refuses the command for it.
    """
    for number, item in items.items():
        stayed_done = item.state == DONE and not entered(before, item, DONE)
        if stayed_done and has_open_part(items, number):
            for affected in {number} | reachable(items, number, parents):
                if not entered(before, items[affected], DONE):
                    items[affected].state = OPEN


def closes_a_cycle(before, items, field_name, links):
    """Whether a changed link field made an item lead back to itself."""
    return any(
        getattr(item, field_name) != before.get(number, {}).get(field_name)
        and number in reachable(items, number, links)
        for number, item in items.items())


def check_archived_unchanged(before, items):
    """Refuse the items as a command left them if it changed an archived one."""
    if any(old["archived"] and shown(items[number]) != old
           for number, old in before.items()):
        raise Refused("archived")


def work_in_progress(shown_items):
    """How many items each assignee has in doing; archived ones do not count."""
    return Counter(item["assignee"] for item in shown_items
                   if item["state"] == DOING and not item["archived"])


def planned_hours(shown_items):
    """The sum of the estimates in each sprint; archived items do not count."""
    hours = Counter()
    for item in shown_items:
        if item["sprint"] is not None and not item["archived"]:
            hours[item["sprint"]] += item["estimate"]
    return hours


def raises_above(total, before, items, maxima):
    """Whether a total of the items grew and is now above its maximum.

    `total` gives a number for each name from what `show` gives for the items;
    `maxima` maps names to the most they should have.
    """
    old = total(before.values())
    new = total(map(shown, items.values()))
    return any(new[name] > max(maximum, old[name])
               for name, maximum in maxima.items())


def check_rules(before, items, limits, capacities):
    """Refuse the items as a command left them if they break a rule.

    `before` holds what `show` gave for each item that existed before the command.
    """
    if (closes_a_cycle(before, items, "blocked_by", blockers)
            or closes_a_cycle(before, items, "parent", parents)):
        raise Refused("cycle")
    for item in items.values():
        if entered(before, item, DOING, DONE) and is_blocked(items, item):
            raise Refused("blocked")
    for number, item in items.items():
        if entered(before, item, DONE) and has_open_part(items, number):
            raise Refused("open_parts")
    if raises_above(work_in_progress, before, items, limits):
        raise Refused("too_much_work")
    if raises_above(planned_hours, before, items, capacities):
        raise Refused("sprint_full")


class Tracker:
    def __init__(self):
        self._items = {}
        self._journals = {}  # item number -> entries, oldest first
        self._watchers = {}  # item number -> names of the users watching it
        self._inboxes = {}  # user name -> notices, oldest first
        self._roles = {}  # user name -> role
        self._limits = {}  # user name -> limit on doing; no entry means none
        # Numbers of archived items whose assignee has been removed.
        self._left_by_removed = set()
        self._capacities = {}  # sprint name -> hours it has room for
        self._closed_sprints = set()  # names; they keep their capacity
        self._protected = False
        self._named = set()  # item numbers the current command looked up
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
            "add_sprint": self._add_sprint,
            "plan": self._plan,
            "sprint": self._sprint,
            "close_sprint": self._close_sprint,
            "merge": self._merge,
            "bulk": self._bulk,
            "watch": self._watch,
            "unwatch": self._unwatch,
            "inbox": self._inbox,
        }

    def execute(self, command):
        """Carry out one command and return the answer to it."""
        try:
            handler = self._commands.get(command["do"])
            if handler is None:
                raise Refused("unknown_command")
            self._check_allowed(command)
            journal_lengths = self._journal_lengths()
            if command["do"] == "bulk":
                # Not journaled as a whole: each of its changes is on its own.
                answer = handler(command)
            else:
                answer = self._journaled(handler, command)
            self._send_notices(journal_lengths)
            return {"ok": True, **answer}
        except Refused as refusal:
            return {"ok": False, "error": str(refusal), **refusal.details}

    def _check_allowed(self, command):
        """While protection is on, refuse a change its `by` may not make."""
        if not self._protected or command["do"] in READING_COMMANDS:
            return
        roles = ROLES if is_for_guests(command) else (MEMBER,)
        if self._role_of(command.get("by")) not in roles:
            raise Refused("not_allowed")

    def _role_of(self, name):
        """The role of the user with this name, or None if it names no user."""
        # Names are strings; the type test also keeps out a missing `by`.
        return self._roles.get(name) if isinstance(name, str) else None

    def _journaled(self, handler, command):
        """Run a handler and record what it changed in the items that existed."""
        before = {number: shown(item) for number, item in self._items.items()}
        answer = self._guarded(handler, command, before)
        for number, old in before.items():
            new = shown(self._items[number])
            self._journals[number].extend(changes(old, new, command.get("by")))
        return answer

    def _journal_lengths(self):
        return {number: len(entries)
                for number, entries in self._journals.items()}

    def _send_notices(self, old_lengths):
        """Tell watchers of the journal entries written beyond `old_lengths`.

        Items created since then are not in it; they have no entries yet.
        """
        for number, length in sorted(old_lengths.items()):
            for entry in self._journals[number][length:]:
                self._notify_watchers(number, entry)

    def _notify_watchers(self, number, entry):
        """Put a notice of the entry in the inbox of all who did not cause it."""
        for name in self._watchers.get(number, ()):
            if name != entry["by"]:
                notice = {"item": number, "field": entry["field"]}
                self._inboxes.setdefault(name, []).append(notice)

    def _guarded(self, handler, command, before):
        """Run a handler and reopen what follows; undo all if a rule is broken."""
        with self._all_or_nothing():
            answer = self._handle(handler, command, before)
            reopen_unfinished(before, self._items)
            if command["do"] not in ALLOWED_ON_ARCHIVED:
                check_archived_unchanged(before, self._items)
            check_rules(before, self._items, self._limits,
                        self._capacities)
        return answer

    @contextmanager
    def _all_or_nothing(self):
        """Take back every change made inside if a refusal comes out of it."""
        # Journal entries are never altered, so copies of the lists will do.
        journals = {number: list(entries)
                    for number, entries in self._journals.items()}
        saved = (deepcopy(self._items), journals, dict(self._roles),
                 dict(self._limits), dict(self._capacities),
                 set(self._closed_sprints), self._protected,
                 deepcopy(self._watchers), set(self._left_by_removed))
        try:
            yield
        except Refused:
            (self._items, self._journals, self._roles, self._limits,
             self._capacities, self._closed_sprints, self._protected,
             self._watchers, self._left_by_removed) = saved
            raise

    def _handle(self, handler, command, before):
        """Run a handler; naming an archived item comes before wrong_state."""
        self._named = set()
        try:
            answer = handler(command)
        except Refused as refusal:
            if str(refusal) == "wrong_state":
                self._check_named_not_archived(command["do"], before)
            raise
        self._check_named_not_archived(command["do"], before)
        return answer

    def _check_named_not_archived(self, do, before):
        """Refuse a command that names an item which was archived before it."""
        if do not in ALLOWED_ON_ARCHIVED and any(
                before[number]["archived"]
                for number in self._named if number in before):
            raise Refused("archived")

    def _find(self, number):
        """The item a command names; it is noted for the check on archived ones."""
        if number not in self._items:
            raise Refused("unknown_item")
        item = self._items[number]
        self._named.add(item.item)
        return item

    def _active_items(self):
        """The items that lists, searches, counts and sums are made of."""
        return (item for item in self._items.values() if not item.archived)

    def _find_parent(self, number):
        """The number to store as a parent; None stays None."""
        return None if number is None else self._find(number).item

    def _check_user_exists(self, name):
        if name not in self._roles:
            raise Refused("unknown_user")

    def _check_assignee(self, name):
        """An assignee is a user or None, which means nobody."""
        if name is not None:
            self._check_user_exists(name)

    def _check_name_is_free(self, name):
        if name in self._roles:
            raise Refused("exists")

    def _check_sprint_was_added(self, name):
        """Closed sprints pass; only `sprint` should accept those."""
        if name not in self._capacities:
            raise Refused("unknown_sprint")

    def _check_sprint_is_open(self, name):
        self._check_sprint_was_added(name)
        if name in self._closed_sprints:
            raise Refused("unknown_sprint")

    def _create(self, command):
        title = clean_text(command["title"])
        parent = self._find_parent(command.get("parent"))
        number = len(self._items) + 1
        self._items[number] = Item(number, title, parent=parent)
        self._journals[number] = []
        return {"item": number}

    def _show(self, command):
        return shown(self._find(command["item"]))

    def _journal(self, command):
        number = self._find(command["item"]).item
        return {"entries": list(self._journals[number])}

    def _start(self, command):
        return self._change_state(command["item"], (OPEN,), DOING)

    def _close(self, command):
        return self._change_state(command["item"], (OPEN, DOING), DONE)

    def _reopen(self, command):
        return self._change_state(command["item"], (DONE,), OPEN)

    def _change_state(self, number, allowed, new):
        item = self._find(number)
        if item.state not in allowed:
            raise Refused("wrong_state")
        item.state = new
        return {}

    def _archive(self, command):
        item = self._find(command["item"])
        if item.state != DONE:
            raise Refused("wrong_state")
        item.archived = True
        return {}

    def _unarchive(self, command):
        item = self._find(command["item"])
        if not item.archived:
            raise Refused("wrong_state")
        item.archived = False
        if item.item in self._left_by_removed:
            self._left_by_removed.remove(item.item)
            item.assignee = None
        return {}

    def _set_priority(self, command):
        priority = check_priority(command["priority"])
        self._find(command["item"]).priority = priority
        return {}

    def _set_estimate(self, command):
        hours = check_whole_number(command["hours"])
        self._find(command["item"]).estimate = hours
        return {}

    def _edit(self, command):
        title = clean_text(command["title"])
        self._find(command["item"]).title = title
        return {}

    def _add_label(self, command):
        label = clean_label(command["label"])
        item = self._find(command["item"])
        item.labels = with_added(item.labels, [label])
        return {}

    def _remove_label(self, command):
        label = clean_label(command["label"])
        item = self._find(command["item"])
        item.labels = without(item.labels, label)
        return {}

    def _rename_label(self, command):
        old = clean_label(command["label"])
        new = clean_label(command["name"])
        for item in filter(has_label(old), self._active_items()):
            item.labels = with_added(without(item.labels, old), [new])
        return {}

    def _add_user(self, command):
        name = command["user"]
        self._check_name_is_free(name)
        self._roles[name] = MEMBER
        return {}

    def _remove_user(self, command):
        name = command["user"]
        self._check_user_exists(name)
        self._unassign_all(name)
        self._forget_user(name)
        return {}

    def _unassign_all(self, name):
        """Assign the items of a user to nobody; archived ones are only noted."""
        for item in self._items.values():
            if item.assignee != name:
                continue
            if item.archived:
                self._left_by_removed.add(item.item)
            else:
                item.assignee = None

    def _forget_user(self, name):
        """Drop everything that is kept under the name of a user."""
        del self._roles[name]
        self._limits.pop(name, None)
        self._inboxes.pop(name, None)
        for watchers in self._watchers.values():
            watchers.discard(name)

    def _set_role(self, command):
        role = check_role(command["role"])
        name = command["user"]
        self._check_user_exists(name)
        self._roles[name] = role
        return {}

    def _set_limit(self, command):
        limit = check_limit(command["limit"])
        name = command["user"]
        self._check_user_exists(name)
        if limit is None:
            self._limits.pop(name, None)
        else:
            self._limits[name] = limit
        return {}

    def _add_sprint(self, command):
        name = check_sprint_name(command["sprint"])
        capacity = check_whole_number(command["capacity"])
        if name in self._capacities:
            raise Refused("exists")
        self._capacities[name] = capacity
        return {}

    def _plan(self, command):
        name = command["sprint"]
        item = self._find(command["item"])
        if name is not None:
            self._check_sprint_is_open(name)
        item.sprint = name
        return {}

    def _sprint(self, command):
        name = command["sprint"]
        self._check_sprint_was_added(name)
        items = [item for item in self._active_items() if item.sprint == name]
        return {"items": item_list(items),
                "hours": sum(item.estimate for item in items)}

    def _close_sprint(self, command):
        name = command["sprint"]
        into = command["into"]
        if name is not None and name == into:
            raise Refused("bad_value")
        self._check_sprint_is_open(name)
        if into is not None:
            self._check_sprint_is_open(into)
        self._move_unfinished(name, into)
        self._closed_sprints.add(name)
        return {}

    def _protect(self, command):
        self._protected = check_switch(command["on"])
        return {}

    def _assign(self, command):
        name = command["user"]
        item = self._find(command["item"])
        self._check_assignee(name)
        item.assignee = name
        return {}

    def _block(self, command):
        item = self._find(command["item"])
        blocker = self._find(command["blocker"]).item
        if blocker not in item.blocked_by:
            if item.state == DONE:
                raise Refused("wrong_state")
            item.blocked_by = with_added(item.blocked_by, [blocker])
        return {}

    def _unblock(self, command):
        item = self._find(command["item"])
        blocker = self._find(command["blocker"]).item
        item.blocked_by = without(item.blocked_by, blocker)
        return {}

    def _set_parent(self, command):
        item = self._find(command["item"])
        item.parent = self._find_parent(command["parent"])
        return {}

    def _merge(self, command):
        if command["item"] == command["into"]:
            raise Refused("bad_value")
        duplicate = self._find(command["item"])
        kept = self._find(command["into"])
        if DONE in (duplicate.state, kept.state):
            raise Refused("wrong_state")
        kept.labels = with_added(kept.labels, duplicate.labels)
        self._move_parts(duplicate.item, kept.item)
        self._move_waiting(duplicate.item, kept.item)
        duplicate.blocked_by = []
        duplicate.state = DONE
        return {}

    def _watch(self, command):
        number, name = self._item_and_user(command)
        self._watchers.setdefault(number, set()).add(name)
        return {}

    def _unwatch(self, command):
        number, name = self._item_and_user(command)
        self._watchers.get(number, set()).discard(name)
        return {}

    def _item_and_user(self, command):
        """The number of the item and the name of the user a command names."""
        name = command["user"]
        number = self._find(command["item"]).item
        self._check_user_exists(name)
        return number, name

    def _inbox(self, command):
        name = command["user"]
        self._check_user_exists(name)
        return {"notices": list(self._inboxes.get(name, []))}

    def _bulk(self, command):
        change = command["change"]
        handler = self._item_changing_handler(change)
        numbers = check_list(command["items"])
        with self._all_or_nothing():
            for number in numbers:
                self._change_one(handler, {**change, "item": number,
                                           "by": command.get("by")})
        return {}

    def _item_changing_handler(self, change):
        """The handler of a change that `bulk` may give for its items."""
        do = command_name(change)
        if (do not in self._commands or do in READING_COMMANDS
                or do in COMMANDS_WITHOUT_ITEM):
            raise Refused("bad_value")
        return self._commands[do]

    def _change_one(self, handler, command):
        """Carry out a change for one item; a refusal tells which item it was."""
        try:
            self._check_allowed(command)
            self._journaled(handler, command)
        except Refused as refusal:
            raise Refused(str(refusal), item=command["item"]) from None

    def _move_parts(self, old, new):
        """Make the parts of item `old` parts of item `new`."""
        for part in self._items.values():
            if part.parent == old:
                part.parent = new

    def _move_waiting(self, old, new):
        """Make the items that wait for item `old` wait for item `new` instead."""
        for item in self._items.values():
            if old in item.blocked_by:
                others = without(item.blocked_by, old)
                item.blocked_by = with_added(others, [new])

    def _move_unfinished(self, old, new):
        """Move the items of sprint `old` that are not done to `new`."""
        for item in self._items.values():
            if item.sprint == old and item.state != DONE:
                item.sprint = new

    def _assigned_to(self, name):
        """The condition that an item has the given assignee."""
        self._check_assignee(name)
        return lambda item: item.assignee == name

    def _load(self, command):
        name = command["user"]
        self._check_user_exists(name)  # here nobody (None) is not a user
        is_theirs = self._assigned_to(name)
        estimates = [item.estimate for item in self._active_items()
                     if is_theirs(item) and item.state != DONE]
        return {"hours": sum(estimates), "count": len(estimates)}

    def _list(self, command):
        return self._items_meeting(command, {"state": has_state})

    def _search(self, command):
        # Those that check only a value come first: bad_value before unknown_user.
        return self._items_meeting(command, {
            "text": title_contains,
            "label": has_label,
            "state": has_state,
            "assignee": self._assigned_to,
        })

    def _items_meeting(self, command, filters):
        """The list of the items that meet each filter the command has a field for."""
        conditions = [condition(command[name])
                      for name, condition in filters.items() if name in command]
        return {"items": item_list(
            item for item in self._active_items()
            if all(meets(item) for meets in conditions))}
