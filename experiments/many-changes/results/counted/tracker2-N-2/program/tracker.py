"""The work items and the commands on them. REQUIREMENTS.md says what they do.

A command method returns the fields of its answer, or raises Refused. It makes
every check before it changes anything, in the order of the error codes:
bad_value, then unknown_item, then unknown_user, then unknown_sprint, then
exists, then wrong_state.

Before all of these comes not_allowed, which needs no check in a command:
handle refuses it before the command is run. Every command is protected this
way unless its name is in READ_ONLY, so only add one there that changes
nothing.

The next code, archived, comes before wrong_state and needs no check either.
A command looks up every item it names with _find; handle refuses it when one
of these is archived, or when it has changed an archived item. Only `show`,
`journal` and `unarchive` use _item instead, which allows an archived item.
A command must therefore raise wrong_state only after all its lookups, which
include those of items it changes without naming them (see _find_all). Lists,
searches, counts and sums take their items from _unarchived_items.

The last five codes, cycle, then blocked, then open_parts, then too_much_work,
then sprint_full, need no check in a command: after every command, _run_checked
looks at what it has done and undoes it when it breaks one of these rules.
Undoing restores every attribute of the Tracker, so all that a command changes
must be kept in one of them.

Before those rules are checked, _run_checked opens again every item that was done and
now has a part that is not done. A command does nothing for that either.

The journal notes the field `by` of every command; the field names the user who
gives it, so a command must use another name for anything else.

A command that names a sprint checks it with _check_sprint, which refuses a
closed one as unknown_sprint. Only `sprint` allows a closed sprint.

A command whose name begins with `set_` changes its field through replace,
which gives the answer its field `before`. Every list of items in an answer is
made by item_rows. Every label a command carries goes through clean_label.

Every sum of hours, and every limit on hours, takes them from counted_hours,
which leaves out done items. Every percentage is made by percentage.

A command that only reads and answers with a list is registered through
with_first, which gives it the field `first`.

An archived item may keep the name of a removed user as its assignee. It is
noted in _orphaned and loses that name when it is unarchived, so a command that
brings an item back in another way must do the same. What the journal keeps
for a removed user is dropped after the rules have been checked, as the journal
is not restored by undoing.

The journal needs nothing from a command: handle compares what `show` gives for
every item before and after it. A field that `show` gives must therefore come
from _fields. The notices that `inbox` gives are made from the same entries.

`bulk` gives one command for several items, each run and checked like a command
of its own; only the journal sees them as one. Register every command that has a
field `item` among the item_commands, so that `bulk` can give it.
"""
from collections import Counter
from copy import deepcopy
from dataclasses import asdict, dataclass, field

from blocking import closes_a_waiting_item, has_cycle
from journal import Journal
from limits import count_by_assignee, raises_above_limit
from parts import part_links, with_open_parts

OPEN = "open"
DOING = "doing"
DONE = "done"
STATES = (OPEN, DOING, DONE)
PRIORITIES = range(1, 6)
DEFAULT_PRIORITY = 3
ROW_FIELDS = ("item", "title", "state", "priority")
MEMBER = "member"
GUEST = "guest"
ROLES = (MEMBER, GUEST)
READ_ONLY = ("show", "load", "list", "search", "journal", "sprint", "inbox")
GUEST_COMMANDS = ("create", "watch", "unwatch")
MAX_NAME_LENGTH = 12


class Refused(Exception):
    """A command is refused with an error code.

    `details` are further fields of the answer.
    """

    def __init__(self, code, **details):
        super().__init__(code)
        self.details = details


@dataclass
class Item:
    """One work item. `show` answers with all of these fields, by these names."""

    item: int
    title: str
    state: str = OPEN
    priority: int = DEFAULT_PRIORITY
    labels: list[str] = field(default_factory=list)
    assignee: str | None = None
    blocked_by: list[int] = field(default_factory=list)
    parent: int | None = None
    archived: bool = False
    estimate: int = 0
    sprint: str | None = None


@dataclass
class User:
    """What is kept about one user besides the name."""

    role: str = MEMBER
    limit: int | None = None  # of items in the state doing; None: no limit


def clean_title(title):
    title = title.strip()
    if not title:
        raise Refused("bad_value")
    return title


def clean_name(name):
    """A name of something a command adds, such as a label; not a title."""
    name = name.strip()
    if not name or len(name) > MAX_NAME_LENGTH:
        raise Refused("bad_value")
    return name


def clean_label(label):
    return clean_name(label.lower())


def clean_whole_number(number, least):
    """The number as an int; it must be whole and at least `least`."""
    if number < least or number % 1 != 0:
        raise Refused("bad_value")
    return int(number)


def clean_priority(priority):
    if priority not in PRIORITIES:
        raise Refused("bad_value")
    return int(priority)


def clean_role(role):
    if role not in ROLES:
        raise Refused("bad_value")
    return role


def clean_limit(limit):
    """A limit as an int; None, which means no limit, stays None."""
    return None if limit is None else clean_whole_number(limit, 0)


def replace(record, field, value):
    """Set one field of a record and answer with the value valid until then."""
    before = getattr(record, field)
    setattr(record, field, value)
    return {"before": before}


def item_rows(items):
    """The list of items as an answer shows it: priority 5 first, then number."""
    ordered = sorted(items, key=lambda item: (-item.priority, item.item))
    return [{name: getattr(item, name) for name in ROW_FIELDS}
            for item in ordered]


def counted_hours(items):
    """The sum of the estimates that count: those of items not done."""
    return sum(item.estimate for item in items if item.state != DONE)


def percentage(part, whole):
    """`part` of `whole` in percent, rounded down; 100 when `whole` is 0."""
    return 100 if whole == 0 else 100 * part // whole


def wanted_length(command):
    """The `first` of a command as an int, or None when it has none."""
    if "first" not in command:
        return None
    return clean_whole_number(command["first"], 1)


def wanted_state(command):
    """The `state` of a command, or None when it has none."""
    if "state" not in command:
        return None
    if command["state"] not in STATES:
        raise Refused("bad_value")
    return command["state"]


def title_contains(text):
    """A condition: the title has `text` in it, whatever the case."""
    wanted = text.casefold()
    return lambda item: wanted in item.title.casefold()


def has_label(label):
    return lambda item: label in item.labels


def has_state(state):
    return lambda item: item.state == state


def has_assignee(name):
    """A condition: the item is assigned to `name`; None means to nobody."""
    return lambda item: item.assignee == name


def is_in_sprint(name):
    """A condition: the item is in the sprint `name`."""
    return lambda item: item.sprint == name


def with_first(read):
    """Cut every list in the answer of `read` down to its `first` entries."""
    def run(command):
        length = wanted_length(command)
        return {
            name: value[:length] if isinstance(value, list) else value
            for name, value in read(command).items()
        }
    return run


def _waits(items):
    """Each item number with the numbers of the items it waits for."""
    return {number: fields["blocked_by"] for number, fields in items.items()}


class Tracker:
    def __init__(self):
        self._items = {}
        self._users = {}  # by name
        self._capacities = {}  # of the sprints, also closed ones, by name
        self._closed_sprints = set()  # their names
        self._watchers = {}  # names of users, by item number
        self._orphaned = set()  # numbers of items whose assignee was removed
        self._protected = False
        self._named = set()  # the items the current command looked up
        self._journal = Journal()
        item_commands = {  # those with a field `item`
            "show": self._show,
            "start": self._start,
            "close": self._close,
            "reopen": self._reopen,
            "set_priority": self._set_priority,
            "set_estimate": self._set_estimate,
            "edit": self._edit,
            "add_label": self._add_label,
            "remove_label": self._remove_label,
            "assign": self._assign,
            "plan": self._plan,
            "block": self._block,
            "unblock": self._unblock,
            "set_parent": self._set_parent,
            "archive": self._archive,
            "unarchive": self._unarchive,
            "merge": self._merge,
            "journal": with_first(self._read_journal),
            "watch": self._watch,
            "unwatch": self._unwatch,
        }
        other_commands = {
            "create": self._create,
            "add_user": self._add_user,
            "remove_user": self._remove_user,
            "add_sprint": self._add_sprint,
            "close_sprint": self._close_sprint,
            "rename_label": self._rename_label,
            "sprint": with_first(self._read_sprint),
            "set_role": self._set_role,
            "set_limit": self._set_limit,
            "protect": self._protect,
            "load": self._load,
            "list": with_first(self._list),
            "search": with_first(self._search),
            "inbox": with_first(self._read_inbox),
        }
        self._bulk_names = frozenset(item_commands) - set(READ_ONLY)
        self._commands = {**item_commands, **other_commands,
                          "bulk": self._bulk}

    def handle(self, command):
        """Carry out one command and return the answer to it."""
        try:
            run = self._commands.get(command["do"])
            if run is None:
                raise Refused("unknown_command")
            self._check_allowed(command)
            return {"ok": True, **self._run_recorded(run, command)}
        except Refused as refusal:
            return {"ok": False, "error": str(refusal), **refusal.details}

    def _check_allowed(self, command):
        """Refuse a command that protection keeps its giver from."""
        name = command["do"]
        if not self._protected or name in READ_ONLY:
            return
        user = self._users.get(command.get("by"))
        roles = ROLES if name in GUEST_COMMANDS else (MEMBER,)
        if user is None or user.role not in roles:
            raise Refused("not_allowed")

    def _run_recorded(self, run, command):
        """Run a command and enter what it has changed into the journal."""
        before = self._all_fields()
        had_users = set(self._users)
        # `bulk` is not checked as a whole: each command it gives is.
        if command["do"] == "bulk":
            answer = run(command)
        else:
            answer = self._run_checked(run, command)
        self._journal.record(before, self._all_fields(), command.get("by"),
                             self._watchers)
        for name in had_users - set(self._users):
            self._journal.forget(name)
        return answer

    def _run_checked(self, run, command):
        """Run a command and undo it when it breaks a rule."""
        before = self._all_fields()
        had_hours = self._sprint_hours()
        saved = self._save_data()
        answer = self._run_naming(run, command, before)
        self._reopen_unfinished(before)
        after = self._all_fields()
        broken = (self._broken_archive(command["do"], before, after)
                  or self._broken_rule(before, after)
                  or self._overfilled_sprint(had_hours))
        if broken:
            vars(self).update(saved)
            raise Refused(broken)
        return answer

    def _bulk(self, command):
        """Give the command `change` for each of the `items`, all or none."""
        change = command["change"]
        if change["do"] not in self._bulk_names:
            raise Refused("bad_value")
        shared = {name: value for name, value in change.items() if name != "by"}
        if "by" in command:
            shared["by"] = command["by"]
        saved = self._save_data()
        for number in command["items"]:
            try:
                self._run_checked(self._commands[change["do"]],
                                  {**shared, "item": number})
            except Refused as refusal:
                vars(self).update(saved)
                raise Refused(str(refusal), item=number) from refusal
        return {}

    def _run_naming(self, run, command, before):
        """Run a command, noting the items it names."""
        self._named = set()
        try:
            return run(command)
        except Refused as refusal:
            if str(refusal) == "wrong_state" and self._any_archived(
                    self._named, before):
                raise Refused("archived") from refusal
            raise

    def _broken_archive(self, name, before, after):
        """"archived" when the command may not do what it did, else None."""
        touched = set(self._named)
        if name != "unarchive":
            touched.update(number for number in before
                           if before[number] != after[number])
        return "archived" if self._any_archived(touched, before) else None

    def _any_archived(self, numbers, items):
        return any(items[number]["archived"] for number in numbers)

    def _save_data(self):
        """A copy of all that a command may change."""
        # The journal is only written after the rules have been checked.
        return deepcopy({name: value for name, value in vars(self).items()
                         if name not in ("_commands", "_journal")})

    def _reopen_unfinished(self, before):
        """Open the items that were done and now have a part that is not.

        Opening one can leave the item it is a part of unfinished, so this
        goes on until nothing is left to open.
        """
        while numbers := self._unfinished_since(before):
            for number in numbers:
                self._items[number].state = OPEN

    def _unfinished_since(self, before):
        """The done items of `before` that are done but have an open part."""
        return [number
                for number in with_open_parts(self._all_fields(), DONE)
                if self._items[number].state == DONE
                and before.get(number, {}).get("state") == DONE]

    def _broken_rule(self, before, after):
        """The error code of the first rule that is broken, or None."""
        if has_cycle(_waits(after)) or has_cycle(part_links(after)):
            return "cycle"
        if closes_a_waiting_item(before, after, DONE):
            return "blocked"
        # What was done before is open again by now, so this one was closed.
        if any(after[number]["state"] == DONE
               for number in with_open_parts(after, DONE)):
            return "open_parts"
        if raises_above_limit(count_by_assignee(before, DOING),
                              count_by_assignee(after, DOING), self._limits()):
            return "too_much_work"
        return None

    def _limits(self):
        return {name: user.limit for name, user in self._users.items()}

    def _overfilled_sprint(self, had_hours):
        """"sprint_full" when a sprint got more hours than it has room for."""
        full = raises_above_limit(had_hours, self._sprint_hours(),
                                  self._capacities)
        return "sprint_full" if full else None

    def _sprint_hours(self):
        """The hours in each sprint; 0 for a sprint that is not there."""
        return Counter({name: counted_hours(self._sprint_items(name))
                        for name in self._capacities})

    def _sprint_items(self, name):
        return [item for item in self._unarchived_items()
                if is_in_sprint(name)(item)]

    def _all_fields(self):
        return {number: self._fields(item)
                for number, item in self._items.items()}

    def _fields(self, item):
        """The fields of an item as `show` gives them."""
        return asdict(item)

    def _item(self, number):
        """The item with this number, archived or not."""
        if number not in self._items:
            raise Refused("unknown_item")
        return self._items[number]

    def _find(self, number):
        """The item a command names; an archived one gets it refused."""
        item = self._item(number)
        self._named.add(item.item)
        return item

    def _create(self, command):
        title = clean_title(command["title"])
        parent = self._item_number_or_none(command.get("parent"))
        number = len(self._items) + 1
        self._items[number] = Item(number, title, parent=parent)
        return {"item": number}

    def _show(self, command):
        return self._fields(self._item(command["item"]))

    def _start(self, command):
        return self._move(command["item"], (OPEN,), DOING)

    def _close(self, command):
        return self._move(command["item"], (OPEN, DOING), DONE)

    def _reopen(self, command):
        return self._move(command["item"], (DONE,), OPEN)

    def _archive(self, command):
        item = self._find(command["item"])
        if item.state != DONE:
            raise Refused("wrong_state")
        item.archived = True
        return {}

    def _unarchive(self, command):
        item = self._item(command["item"])
        if not item.archived:
            raise Refused("wrong_state")
        item.archived = False
        if item.item in self._orphaned:
            self._orphaned.remove(item.item)
            item.assignee = None
        return {}

    def _set_priority(self, command):
        priority = clean_priority(command["priority"])
        return replace(self._find(command["item"]), "priority", priority)

    def _set_estimate(self, command):
        hours = clean_whole_number(command["hours"], 0)
        return replace(self._find(command["item"]), "estimate", hours)

    def _edit(self, command):
        title = clean_title(command["title"])
        self._find(command["item"]).title = title
        return {}

    def _add_label(self, command):
        label = clean_label(command["label"])
        item = self._find(command["item"])
        item.labels = sorted({*item.labels, label})
        return {}

    def _remove_label(self, command):
        label = clean_label(command["label"])
        item = self._find(command["item"])
        item.labels = [kept for kept in item.labels if kept != label]
        return {}

    def _rename_label(self, command):
        label = clean_label(command["label"])
        new_label = clean_label(command["name"])
        for item in self._find_unarchived(has_label(label)):
            item.labels = sorted({*item.labels} - {label} | {new_label})
        return {}

    def _add_user(self, command):
        name = clean_name(command["user"])
        if name in self._users:
            raise Refused("exists")
        self._users[name] = User()
        return {}

    def _remove_user(self, command):
        name = command["user"]
        self._known_user(name)
        for item in self._find_unarchived(has_assignee(name)):
            item.assignee = None
        # Only archived items are still assigned to the user.
        self._orphaned.update(number for number, item in self._items.items()
                              if has_assignee(name)(item))
        for names in self._watchers.values():
            names.discard(name)
        del self._users[name]
        return {}

    def _set_role(self, command):
        role = clean_role(command["role"])
        return replace(self._known_user(command["user"]), "role", role)

    def _set_limit(self, command):
        limit = clean_limit(command["limit"])
        return replace(self._known_user(command["user"]), "limit", limit)

    def _protect(self, command):
        self._protected = command["on"]
        return {}

    def _assign(self, command):
        item = self._find(command["item"])
        item.assignee = self._known_user_or_nobody(command["user"])
        return {}

    def _known_user(self, name):
        """What is kept about the user with this name."""
        if name not in self._users:
            raise Refused("unknown_user")
        return self._users[name]

    def _known_user_or_nobody(self, name):
        if name is not None and name not in self._users:
            raise Refused("unknown_user")
        return name

    def _add_sprint(self, command):
        name = clean_name(command["sprint"])
        capacity = clean_whole_number(command["capacity"], 0)
        if name in self._capacities:
            raise Refused("exists")
        self._capacities[name] = capacity
        return {}

    def _plan(self, command):
        item = self._find(command["item"])
        item.sprint = self._open_sprint_or_none(command["sprint"])
        return {}

    def _close_sprint(self, command):
        name = command["sprint"]
        if name == command["into"]:
            raise Refused("bad_value")
        self._check_sprint(name)
        into = self._open_sprint_or_none(command["into"])
        for item in self._find_all(
                lambda item: is_in_sprint(name)(item) and item.state != DONE):
            item.sprint = into
        self._closed_sprints.add(name)
        return {}

    def _check_sprint(self, name):
        """Refuse a sprint that is not there or is closed."""
        if name not in self._capacities or name in self._closed_sprints:
            raise Refused("unknown_sprint")

    def _open_sprint_or_none(self, name):
        if name is not None:
            self._check_sprint(name)
        return name

    def _read_sprint(self, command):
        name = command["sprint"]
        if name not in self._capacities:  # a closed sprint can still be read
            raise Refused("unknown_sprint")
        items = self._sprint_items(name)
        done = sum(item.state == DONE for item in items)
        return {"items": item_rows(items),
                "hours": counted_hours(items),
                "progress": percentage(done, len(items))}

    def _load(self, command):
        name = self._known_user_or_nobody(command["user"])
        items = self._unarchived_items()
        own = [item for item in items if has_assignee(name)(item)]
        hours = counted_hours(own)
        return {"hours": hours,
                "count": sum(item.state != DONE for item in own),
                "share": percentage(hours, counted_hours(items))}

    def _block(self, command):
        item = self._find(command["item"])
        blocker = self._find(command["blocker"]).item
        if item.state == DONE and blocker not in item.blocked_by:
            raise Refused("wrong_state")
        item.blocked_by = sorted({*item.blocked_by, blocker})
        return {}

    def _unblock(self, command):
        item = self._find(command["item"])
        blocker = self._find(command["blocker"]).item
        item.blocked_by = [kept for kept in item.blocked_by if kept != blocker]
        return {}

    def _set_parent(self, command):
        item = self._find(command["item"])
        parent = self._item_number_or_none(command["parent"])
        return replace(item, "parent", parent)

    def _merge(self, command):
        if command["item"] == command["into"]:
            raise Refused("bad_value")
        item = self._find(command["item"])
        into = self._find(command["into"])
        # Found before wrong_state, so that an archived one comes first.
        parts = self._find_all(lambda other: other.parent == item.item)
        waiting = self._find_all(lambda other: item.item in other.blocked_by)
        if DONE in (item.state, into.state):
            raise Refused("wrong_state")
        into.labels = sorted({*into.labels, *item.labels})
        for part in parts:
            part.parent = into.item
        for other in waiting:
            other.blocked_by = sorted(
                {*other.blocked_by, into.item} - {item.item})
        item.blocked_by = []
        item.state = DONE
        return {}

    def _find_all(self, meets):
        """The items meeting a condition, each looked up as if named."""
        return [self._find(number)
                for number, item in self._items.items() if meets(item)]

    def _find_unarchived(self, meets):
        """Like _find_all, but leaving the archived items as they are."""
        return self._find_all(
            lambda item: not item.archived and meets(item))

    def _item_number_or_none(self, number):
        """The number of an existing item as an int; None stays None."""
        return None if number is None else self._find(number).item

    def _move(self, number, sources, target):
        item = self._find(number)
        if item.state not in sources:
            raise Refused("wrong_state")
        item.state = target
        return {}

    def _read_journal(self, command):
        item = self._item(command["item"])
        return {"entries": self._journal.entries(item.item)}

    def _watch(self, command):
        item = self._find(command["item"])
        self._known_user(command["user"])
        self._watchers.setdefault(item.item, set()).add(command["user"])
        return {}

    def _unwatch(self, command):
        item = self._find(command["item"])
        self._known_user(command["user"])
        self._watchers.get(item.item, set()).discard(command["user"])
        return {}

    def _read_inbox(self, command):
        self._known_user(command["user"])
        # Those of an archived item are kept, to be shown when it is back.
        return {"notices": [
            notice for notice in self._journal.notices(command["user"])
            if not self._items[notice["item"]].archived]}

    def _list(self, command):
        state = wanted_state(command)
        return self._rows_meeting(
            [] if state is None else [has_state(state)])

    def _search(self, command):
        return self._rows_meeting(self._search_conditions(command))

    def _search_conditions(self, command):
        """One condition for each that a `search` command gives."""
        conditions = []
        state = wanted_state(command)
        if state is not None:
            conditions.append(has_state(state))
        if "text" in command:
            conditions.append(title_contains(command["text"]))
        if "label" in command:
            conditions.append(has_label(clean_label(command["label"])))
        # Last, as unknown_user comes after every bad_value.
        if "assignee" in command:
            name = self._known_user_or_nobody(command["assignee"])
            conditions.append(has_assignee(name))
        return conditions

    def _rows_meeting(self, conditions):
        """The answer that lists the items meeting all the conditions."""
        return {"items": item_rows(
            item for item in self._unarchived_items()
            if all(meets(item) for meets in conditions))}

    def _unarchived_items(self):
        return [item for item in self._items.values() if not item.archived]
