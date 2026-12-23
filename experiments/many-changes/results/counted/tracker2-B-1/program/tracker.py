"""The work items and the commands on them, all kept in memory.

A command checks in the order of the error codes: values (bad_value), then
existence (unknown_item, unknown_user, unknown_sprint, exists), then state
(wrong_state). It changes nothing before
its last check has passed. Some errors are not checked by the commands: `Tracker`
checks what a command named and did, and undoes it. These are archived and the errors
that come last (cycle, blocked, open_parts,
too_much_work, sprint_full). `Tracker` also checks the user in `by`,
for every command (not_allowed, bad_value, unknown_user).

`bulk` gives another command for several items, each like a command of its own.
"""
import contextlib
import copy

from journal import Journal
from waiting import counted_hours, in_sprint, settle, unfinished

OPEN = "open"
DOING = "doing"
DONE = "done"
STATES = (OPEN, DOING, DONE)

LEAST_URGENT = 1
MOST_URGENT = 5
DEFAULT_PRIORITY = 3

LONGEST_NAME = 12

MEMBER = "member"
GUEST = "guest"
ROLES = (GUEST, MEMBER)

# While protection is on, anyone may give these; every other command, also a
# new one, needs a member in `by`, unless more roles are named for it here.
ONLY_READING = (
    "show", "list", "journal", "search", "load", "sprint", "inbox")
ALLOWED_ROLES = {
    name: (MEMBER, GUEST) for name in ("create", "watch", "unwatch")}

# The commands without a field `item`. With the reading ones, they are those
# that `bulk` cannot give; a new command without `item` belongs here.
WITHOUT_ITEM = (
    "create", "add_user", "remove_user", "set_role", "protect", "set_limit",
    "add_sprint", "close_sprint", "rename_label", "bulk")

# The errors that a command raises itself and that come before unknown_user.
BEFORE_UNKNOWN_USER = ("bad_value", "unknown_item")

# The only commands that may name an archived item.
TAKE_ARCHIVED = ("show", "journal", "unarchive")


class Refused(Exception):
    def __init__(self, code, **details):
        super().__init__(code)
        self.code = code
        # Further fields of the answer.
        self.details = details


def clean_title(raw):
    title = raw.strip()
    if not title:
        raise Refused("bad_value")
    return title


def clean_name(raw):
    """The name of something a command adds, such as a label."""
    name = raw.strip()
    if not name or len(name) > LONGEST_NAME:
        raise Refused("bad_value")
    return name


def clean_label(raw):
    """Every command that carries a label reads it with this."""
    return clean_name(raw.lower())


def read_whole(value, low, high=float("inf")):
    """The value as an int, if it is a whole number from low to high."""
    whole = type(value) is int or (type(value) is float and value.is_integer())
    if not whole or not low <= value <= high:
        raise Refused("bad_value")
    return int(value)


def read_first(command):
    """How many list entries `first` asks for; None, meaning all, without it."""
    if "first" not in command:
        return None
    return read_whole(command["first"], low=1)


def read_name_or_none(raw):
    """A name that may be left open; None, meaning none, for null."""
    return None if raw is None else clean_name(raw)


def read_role(raw):
    if raw not in ROLES:
        raise Refused("bad_value")
    return raw


def read_limit(raw):
    """A limit on a number of items; None, meaning no limit, for null."""
    return None if raw is None else read_whole(raw, low=0)


def read_state(raw):
    """The state that `list` and `search` ask for."""
    if raw not in STATES:
        raise Refused("bad_value")
    return raw


def title_contains(item, text):
    return text.casefold() in item["title"].casefold()


def has_state(item, state):
    return item["state"] == state


def has_label(item, label):
    return label in item["labels"]


def has_assignee(item, user):
    return item["assignee"] == user


# The conditions a command can set on the items it lists, by the name of the
# field: how its value is read, and whether an item meets it.
CONDITIONS = {
    "text": (str, title_contains),
    "label": (clean_label, has_label),
    "state": (read_state, has_state),
    "assignee": (read_name_or_none, has_assignee),
}


def read_conditions(command, names):
    """The values of those of the named conditions that the command sets."""
    return {name: CONDITIONS[name][0](command[name])
            for name in names if name in command}


def meets_all(item, conditions):
    return all(CONDITIONS[name][1](item, value)
               for name, value in conditions.items())


class Tracker:
    def __init__(self):
        self._items = {}
        # User name to role.
        self._users = {}
        # User name to how many items may be doing; none or None: no limit.
        self._limits = {}
        # Sprint name to its capacity in hours.
        self._sprints = {}
        # The names of the sprints that are closed; they stay in `_sprints`.
        self._closed = set()
        self._protected = False
        # The numbers of the archived items whose assignee has been removed.
        self._left_behind = set()
        # Item number to the names of the users watching it.
        self._watchers = {}
        # The numbers of the items that the current command has looked up.
        self._named = set()
        self._journal = Journal()
        self._commands = {
            "create": self._create,
            "show": self._show,
            "start": self._start,
            "close": self._close,
            "reopen": self._reopen,
            "list": self._list,
            "set_priority": self._set_priority,
            "journal": self._read_journal,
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
            "sprint": self._report_sprint,
            "close_sprint": self._close_sprint,
            "bulk": self._bulk,
            "watch": self._watch,
            "unwatch": self._unwatch,
            "inbox": self._inbox,
        }
        # Commands that only read and answer lists, each with the names of
        # those lists. All of them, and only they, take `first`.
        self._list_names = {
            "show": ("labels", "blocked_by"),
            "list": ("items",),
            "journal": ("entries",),
            "search": ("items",),
            "sprint": ("items",),
            "inbox": ("notices",),
        }

    def handle(self, command):
        """Carry out one command and return its answer."""
        try:
            fields = self._run(command)
        except Refused as refusal:
            return {"ok": False, "error": refusal.code, **refusal.details}
        return {"ok": True, **fields}

    def _run(self, command):
        name = command["do"]
        action = self._commands.get(name)
        if action is None:
            raise Refused("unknown_command")
        self._check_allowed(name, command.get("by"))
        by = read_name_or_none(command.get("by"))
        # Comparing all items around every command puts each change in the
        # journal, whichever command makes it and whichever item it hits.
        before = self._shown_items()
        users_before = set(self._users)
        if name == "bulk":
            # Its steps are each checked as a command; the whole is not again.
            answer = action(command)
        else:
            answer = self._perform_allowed(name, action, command, by)
        self._journal.record(
            before, self._shown_items(), by, self._watchers)
        # The inbox is no part of what a refusal undoes, so it is only
        # dropped here, when the command has been accepted.
        for user in users_before - self._users.keys():
            self._journal.forget(user)
        return answer

    def _check_allowed(self, name, by):
        """Refuse a command that protection does not let `by` give."""
        if not self._protected or name in ONLY_READING:
            return
        role = None if by is None else self._users.get(by.strip())
        if role not in ALLOWED_ROLES.get(name, (MEMBER,)):
            raise Refused("not_allowed")

    def _perform_allowed(self, name, action, command, by):
        """Perform the command; apply the rules on its result, or undo it."""
        with self._undone_on_refusal() as items_before:
            answer = self._perform_unarchived(
                name, action, command, by, items_before)
            code = settle(
                items_before, self._items, self._limits, self._sprints)
            if code is not None:
                raise Refused(code)
        return answer

    @contextlib.contextmanager
    def _undone_on_refusal(self):
        """Undo all changes of a refusal; gives the items as they were."""
        saved = copy.deepcopy(
            (self._items, self._users, self._limits, self._sprints,
             self._closed, self._protected, self._watchers,
             self._left_behind))
        try:
            yield saved[0]
        except Refused:
            (self._items, self._users, self._limits, self._sprints,
             self._closed, self._protected, self._watchers,
             self._left_behind) = saved
            raise

    def _perform_unarchived(self, name, action, command, by, before):
        """Perform the command, unless it names an archived item.

        That refusal stands directly before wrong_state, so it replaces
        wrong_state and success, and none of the errors before those.
        """
        self._named = set()
        try:
            answer = self._perform_by_user(name, action, command, by)
        except Refused as refusal:
            if refusal.code == "wrong_state":
                self._refuse_archived(name, before)
            raise
        self._refuse_archived(name, before)
        return answer

    def _refuse_archived(self, name, before):
        """Refuse if an item named by the command was archived before it."""
        if name not in TAKE_ARCHIVED and any(
                before[number]["archived"]
                for number in self._named if number in before):
            raise Refused("archived")

    def _perform_by_user(self, name, action, command, by):
        """Perform the command, unless `by` names no user."""
        # Asked first, as the command may add the user.
        known = by is None or by in self._users
        try:
            answer = self._perform(name, action, command)
        except Refused as refusal:
            if known or refusal.code in BEFORE_UNKNOWN_USER:
                raise
            raise Refused("unknown_user")
        if not known:
            raise Refused("unknown_user")
        return answer

    def _perform(self, name, action, command):
        if name in self._list_names:
            return self._cut(action, command, self._list_names[name])
        return action(command)

    def _shown_items(self):
        """Every item as `show` gives it, by number."""
        return {
            number: self._show({"item": number}) for number in self._items
        }

    def _cut(self, action, command, list_names):
        # `first` is a value, so it is checked before the command can
        # refuse with unknown_item or wrong_state.
        first = read_first(command)
        answer = action(command)
        for list_name in list_names:
            answer[list_name] = answer[list_name][:first]
        return answer

    def _find(self, number):
        if number not in self._items:
            raise Refused("unknown_item")
        self._named.add(number)
        return self._items[number]

    def _check_user(self, name):
        if name not in self._users:
            raise Refused("unknown_user")

    def _check_sprint(self, name):
        """For reading a sprint, which may be closed."""
        if name not in self._sprints:
            raise Refused("unknown_sprint")

    def _check_open_sprint(self, name):
        """For every other use: a closed sprint counts as unknown."""
        self._check_sprint(name)
        if name in self._closed:
            raise Refused("unknown_sprint")

    def _bulk(self, command):
        name = self._read_bulk_name(command["change"]["do"])
        by = read_name_or_none(command.get("by"))
        change = {**command["change"], "by": by}
        with self._undone_on_refusal():
            for number in command["items"]:
                self._perform_for_item(name, {**change, "item": number}, by)
        # A step has refused an unknown `by` already, but there may be none.
        if by is not None:
            self._check_user(by)
        return {}

    def _read_bulk_name(self, name):
        """The name of the command in `change`, if `bulk` can give it."""
        if name not in self._commands or name in ONLY_READING + WITHOUT_ITEM:
            raise Refused("bad_value")
        return name

    def _perform_for_item(self, name, command, by):
        """One step of `bulk`; a refusal tells the item it was for."""
        try:
            self._perform_allowed(name, self._commands[name], command, by)
        except Refused as refusal:
            raise Refused(refusal.code, item=command["item"])

    def _create(self, command):
        title = clean_title(command["title"])
        parent = self._find_parent(command.get("parent"))
        number = len(self._items) + 1
        self._items[number] = {
            "item": number, "title": title, "state": OPEN,
            "priority": DEFAULT_PRIORITY, "labels": [], "assignee": None,
            "blocked_by": [], "parent": parent, "archived": False,
            "estimate": 0, "sprint": None,
        }
        return {"item": number}

    def _show(self, command):
        return copy.deepcopy(self._find(command["item"]))

    def _start(self, command):
        return self._move(command, (OPEN,), DOING)

    def _close(self, command):
        return self._move(command, (OPEN, DOING), DONE)

    def _reopen(self, command):
        return self._move(command, (DONE,), OPEN)

    def _move(self, command, sources, target):
        self._find_in_state(command, sources)["state"] = target
        return {}

    def _find_in_state(self, command, states):
        """The item of `item`, which must be in one of the states."""
        item = self._find(command["item"])
        if item["state"] not in states:
            raise Refused("wrong_state")
        return item

    def _archive(self, command):
        self._find_in_state(command, (DONE,))["archived"] = True
        return {}

    def _unarchive(self, command):
        item = self._find(command["item"])
        if not item["archived"]:
            raise Refused("wrong_state")
        item["archived"] = False
        if item["item"] in self._left_behind:
            self._left_behind.remove(item["item"])
            item["assignee"] = None
        return {}

    def _edit(self, command):
        title = clean_title(command["title"])
        self._find(command["item"])["title"] = title
        return {}

    def _add_label(self, command):
        return self._relabel(command, set.union)

    def _remove_label(self, command):
        return self._relabel(command, set.difference)

    def _relabel(self, command, combine):
        label = clean_label(command["label"])
        item = self._find(command["item"])
        return self._combine(item, "labels", combine, {label})

    def _rename_label(self, command):
        old = clean_label(command["label"])
        new = clean_label(command["name"])
        for item in self._unarchived_items():
            if has_label(item, old):
                self._replace(item, "labels", old, new)
        return {}

    def _block(self, command):
        item, blocker = self._find_pair(command)
        if item["state"] == DONE and blocker not in item["blocked_by"]:
            raise Refused("wrong_state")
        return self._combine(item, "blocked_by", set.union, {blocker})

    def _unblock(self, command):
        item, blocker = self._find_pair(command)
        return self._combine(item, "blocked_by", set.difference, {blocker})

    def _find_pair(self, command):
        """The item of `item` and the number of the item of `blocker`."""
        item = self._find(command["item"])
        return item, self._find(command["blocker"])["item"]

    def _combine(self, item, field, combine, values):
        """Set a sorted list to what `combine` makes of it and the values."""
        item[field] = sorted(combine(set(item[field]), set(values)))
        return {}

    def _replace(self, item, field, old, new):
        """Put `new` in the place of `old` in a sorted list; once only."""
        self._combine(item, field, set.difference, {old})
        self._combine(item, field, set.union, {new})

    def _merge(self, command):
        if command["item"] == command["into"]:
            raise Refused("bad_value")
        item = self._find(command["item"])
        into = self._find(command["into"])
        # Looked up before the state check, as `archived` comes before it.
        dependents = self._find_dependents(item["item"])
        if DONE in (item["state"], into["state"]):
            raise Refused("wrong_state")
        self._combine(into, "labels", set.union, item["labels"])
        self._hand_over(dependents, item["item"], into["item"])
        item["blocked_by"] = []
        item["state"] = DONE
        return {}

    def _find_dependents(self, number):
        """The parts of the item and the items that wait for it."""
        return [self._find(other["item"]) for other in self._items.values()
                if other["parent"] == number or number in other["blocked_by"]]

    def _hand_over(self, dependents, old, new):
        """Give the parts of `old`, and the items waiting for it, to `new`."""
        for other in dependents:
            if other["parent"] == old:
                other["parent"] = new
            if old in other["blocked_by"]:
                self._replace(other, "blocked_by", old, new)

    def _add_user(self, command):
        user = clean_name(command["user"])
        if user in self._users:
            raise Refused("exists")
        self._users[user] = MEMBER
        return {}

    def _remove_user(self, command):
        user = clean_name(command["user"])
        self._check_user(user)
        del self._users[user]
        self._limits.pop(user, None)
        for watchers in self._watchers.values():
            watchers.discard(user)
        self._unassign(user)
        return {}

    def _unassign(self, user):
        """Assign the items of a removed user to nobody, archived ones later.

        An archived item stays as it is until it is unarchived.
        """
        for item in self._items.values():
            if not has_assignee(item, user):
                continue
            if item["archived"]:
                self._left_behind.add(item["item"])
            else:
                item["assignee"] = None

    def _set_role(self, command):
        user = clean_name(command["user"])
        role = read_role(command["role"])
        self._check_user(user)
        before = self._users[user]
        self._users[user] = role
        return {"before": before}

    def _set_limit(self, command):
        user = clean_name(command["user"])
        limit = read_limit(command["limit"])
        self._check_user(user)
        before = self._limits.get(user)
        self._limits[user] = limit
        return {"before": before}

    def _protect(self, command):
        self._protected = command["on"]
        return {}

    def _add_sprint(self, command):
        sprint = clean_name(command["sprint"])
        capacity = read_whole(command["capacity"], low=0)
        if sprint in self._sprints:
            raise Refused("exists")
        self._sprints[sprint] = capacity
        return {}

    def _close_sprint(self, command):
        sprint = clean_name(command["sprint"])
        into = read_name_or_none(command["into"])
        if sprint == into:
            raise Refused("bad_value")
        self._check_open_sprint(sprint)
        if into is not None:
            self._check_open_sprint(into)
        # Archived items are done, so none of them is moved.
        for item in unfinished(in_sprint(self._items.values(), sprint)):
            item["sprint"] = into
        self._closed.add(sprint)
        return {}

    def _assign(self, command):
        return self._put_under_name(
            command, "user", "assignee", self._check_user)

    def _plan(self, command):
        return self._put_under_name(
            command, "sprint", "sprint", self._check_open_sprint)

    def _put_under_name(self, command, key, field, check):
        """Set a field of an item to the name in `key`, or None for null."""
        name = read_name_or_none(command[key])
        item = self._find(command["item"])
        if name is not None:
            check(name)
        item[field] = name
        return {}

    def _watch(self, command):
        return self._change_watchers(command, set.add)

    def _unwatch(self, command):
        return self._change_watchers(command, set.discard)

    def _change_watchers(self, command, change):
        user = clean_name(command["user"])
        number = self._find(command["item"])["item"]
        self._check_user(user)
        change(self._watchers.setdefault(number, set()), user)
        return {}

    def _inbox(self, command):
        user = clean_name(command["user"])
        self._check_user(user)
        return {"notices": self._journal.notices(user)}

    def _set_priority(self, command):
        priority = read_whole(
            command["priority"], LEAST_URGENT, MOST_URGENT)
        return self._set(command, "priority", priority)

    def _set_estimate(self, command):
        hours = read_whole(command["hours"], low=0)
        return self._set(command, "estimate", hours)

    def _set_parent(self, command):
        parent = self._find_parent(command["parent"])
        return self._set(command, "parent", parent)

    def _find_parent(self, number):
        """The number of the item of `parent`; None, meaning none, for null."""
        return None if number is None else self._find(number)["item"]

    def _set(self, command, field, value):
        """Change one field of an item, for the `set_` commands."""
        item = self._find(command["item"])
        before = item[field]
        item[field] = value
        return {"before": before}

    def _read_journal(self, command):
        number = self._find(command["item"])["item"]
        return {"entries": self._journal.entries(number)}

    def _list(self, command):
        return self._matching(read_conditions(command, ("state",)))

    def _search(self, command):
        conditions = read_conditions(command, CONDITIONS)
        # null asks for items without an assignee and names no user.
        if conditions.get("assignee") is not None:
            self._check_user(conditions["assignee"])
        return self._matching(conditions)

    def _load(self, command):
        user = clean_name(command["user"])
        self._check_user(user)
        items = self._unarchived_items()
        own = [item for item in items if has_assignee(item, user)]
        hours = counted_hours(own)
        return {"hours": hours, "count": len(unfinished(own)),
                "share": percentage(hours, counted_hours(items))}

    def _report_sprint(self, command):
        sprint = clean_name(command["sprint"])
        self._check_sprint(sprint)
        items = in_sprint(self._unarchived_items(), sprint)
        done = len(items) - len(unfinished(items))
        return {"items": item_list(items), "hours": counted_hours(items),
                "progress": percentage(done, len(items))}

    def _matching(self, conditions):
        """The answer listing the items that meet all the conditions."""
        return {"items": item_list(
            item for item in self._unarchived_items()
            if meets_all(item, conditions))}

    def _unarchived_items(self):
        """The items that are not archived.

        Lists, searches, counts and sums are made of them.
        """
        return [item for item in self._items.values() if not item["archived"]]


def percentage(part, whole):
    """Rounded down; 100 when there is nothing to be a part of."""
    return 100 if whole == 0 else part * 100 // whole


def item_list(items):
    """Items as every answer lists them: most urgent first, then by number."""
    ordered = sorted(items, key=lambda item: (-item["priority"], item["item"]))
    fields = ("item", "title", "state", "priority")
    return [{key: item[key] for key in fields} for item in ordered]
