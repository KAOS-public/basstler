"""Work items in memory and the commands that act on them.

While protection is on, `handle` refuses every command of a user who may not
give it. A handler counts as changing something unless it is decorated with
`reading` (or `listing`), so a command that only reads must be decorated.

A command handler checks in the order in which errors take precedence
(see REQUIREMENTS.md) and changes nothing until every check has passed.

Every command that changes an item's state does so through `_change_state`,
which keeps an item that is waiting for another one from being closed, and an item with a part that is not done from being closed.

After every command, `handle` opens the done items that have got a part that is
not done, so a handler never has to.

`bulk` gives a command once for each of several items, each time with all that
`handle` does after a command, except for the journal, which sees `bulk` as one
command. It accepts the commands in `item_commands` that change something, so a
command with a field `item` must be listed there.

The journal is written in `handle`, by comparing what `show` gives before and
after a command, so a handler never writes to it itself. The journal also
notes for the watchers of an item what it writes there. Who watches an item is
not a field of it: `show` does not give it, and changing it writes nothing.

An archived item is protected in two ways. A command that names items must pass
them through `_find_to_change` or `_refuse_archived`, so that it is refused even
if it would change nothing. A command that would change an archived item without
naming it is undone and refused by `handle`. Lists, searches, counts and sums
must take their items from `_active_items`.

The limit of a user on items being worked on is kept by `handle`, which undoes
and refuses a command that raises their number above it, so a handler never has
to check it. The capacity of a sprint is kept in the same way.

The hours of a done item count nowhere. Every sum of hours, and every check of
hours against a limit, must add them up with `counted_hours`.

A closed sprint is kept apart from the open ones, so that `_find_sprint` and
`_sprints` do not know it. Only what `_all_sprints` is needed for does: `sprint`,
keeping its name taken, and keeping its capacity.

Whatever is kept under the name of a user must be dropped by `_remove_user`, so
that a new user of that name has none of it. Only archived items and the journal
entries keep the name. `_orphaned` notes the archived items whose assignee was
removed; `_unarchive` assigns them to nobody.
"""
import bisect
import collections
import contextlib
import copy

from journal import Journal

OPEN = "open"
DOING = "doing"
DONE = "done"
STATES = (OPEN, DOING, DONE)
PRIORITIES = range(1, 6)
DEFAULT_PRIORITY = 3
LIST_FIELDS = ("item", "title", "state", "priority")
MAX_NAME_LENGTH = 12
MEMBER = "member"
GUEST = "guest"
ROLES = (MEMBER, GUEST)
# The commands that change something and that guests may give nevertheless.
OPEN_TO_GUESTS = ("create", "watch", "unwatch")


class Refused(Exception):
    """A command is refused with an error code.

    Further arguments by name become further fields of the answer.
    """

    def __init__(self, code, **fields):
        super().__init__(code)
        self.fields = fields


def clean_text(text):
    """Return a title or name without surrounding white space, not empty."""
    text = text.strip()
    if not text:
        raise Refused("bad_value")
    return text


def limit_length(name):
    """Refuse a name that is too long to add something under it."""
    if len(name) > MAX_NAME_LENGTH:
        raise Refused("bad_value")
    return name


def clean_label(label):
    """Return a label in the form in which it is stored and compared.

    Every label that a command carries must pass through this.
    """
    return clean_text(label).lower()


def clean_new_label(label):
    """Like `clean_label`, for a command that adds the label."""
    return limit_length(clean_label(label))


def clean_by(name):
    """Return the name of the user who gives a command; None means unnamed."""
    return None if name is None else name.strip()


def insert_once(values, value):
    """Add a value to a sorted list unless it is there already."""
    if value not in values:
        bisect.insort(values, value)


def discard(values, value):
    """Remove a value from a list if it is there."""
    if value in values:
        values.remove(value)


def whole_number(value, minimum):
    """Return a number as an integer if it is whole and not below a minimum."""
    if value < minimum or value % 1:
        raise Refused("bad_value")
    return int(value)


def stored_name(names, name, error):
    """Return the stored form of a name that must be among the names."""
    name = name.strip()
    if name not in names:
        raise Refused(error)
    return name


def new_name(names, name):
    """Return the stored form of a name under which something is added."""
    name = limit_length(clean_text(name))
    if name in names:
        raise Refused("exists")
    return name


def raised_above(bounds, before, after):
    """Tell whether a total was raised and is then above its bound.

    `bounds` maps names to bounds, None meaning no bound; `before` and `after`
    are counters of the totals under these names.
    """
    return any(bound is not None and after[name] > max(bound, before[name])
               for name, bound in bounds.items())


def counted_hours(items):
    """Return the sum of the estimates of those items that are not done."""
    return sum(item["estimate"] for item in items if item["state"] != DONE)


def percentage(part, whole):
    """Return a percentage the way every answer gives it."""
    return 100 * part // whole if whole else 100


def item_list(items):
    """Return items the way every list of items in an answer shows them.

    Every such list must be built with this.
    """
    # The most urgent priority is the highest number.
    ranked = sorted(items, key=lambda item: (-item["priority"], item["item"]))
    return [{field: item[field] for field in LIST_FIELDS} for item in ranked]


def in_state(wanted):
    """Return the test for items in a state; None means any state.

    Every command that carries a state to select items must use this.
    """
    if wanted is not None and wanted not in STATES:
        raise Refused("bad_value")
    return lambda item: wanted is None or item["state"] == wanted


def with_text(text):
    """Return the test for items with a text in the title, in any case."""
    wanted = text.casefold()
    return lambda item: wanted in item["title"].casefold()


def with_label(label):
    """Return the test for items with a label."""
    wanted = clean_label(label)
    return lambda item: wanted in item["labels"]


def only_reads(handler):
    """Tell whether a handler is marked as one that only reads."""
    return getattr(handler, "only_reads", False)


def reading(handler):
    """Mark a command that only reads, which protection does not restrict."""
    handler.only_reads = True
    return handler


def listing(handler):
    """Let a command that only reads and answers with a list carry `first`.

    Every such command must be decorated with this.
    """
    def limited(tracker, command):
        first = command.get("first")
        if first is not None:
            first = whole_number(first, 1)
        answer = handler(tracker, command)
        if first is None:
            return answer
        return {name: value[:first] if isinstance(value, list) else value
                for name, value in answer.items()}
    return reading(limited)


class Tracker:
    def __init__(self):
        self._items = {}
        self._users = {}  # name -> role
        self._limits = {}  # name -> limit; no entry or None means no limit
        self._sprints = {}  # open sprints: name -> capacity in hours
        self._closed_sprints = {}  # the same for the closed ones
        self._protected = False
        self._watchers = {}  # item number -> names of the users watching it
        self._orphaned = set()  # archived items of users since removed
        self._journal = Journal()
        # The commands that have a field `item`; `bulk` relies on this.
        self._item_commands = {
            "show": self._show,
            "start": self._start,
            "close": self._close,
            "reopen": self._reopen,
            "set_priority": self._set_priority,
            "journal": self._show_journal,
            "edit": self._edit,
            "add_label": self._add_label,
            "remove_label": self._remove_label,
            "assign": self._assign,
            "block": self._block,
            "unblock": self._unblock,
            "set_parent": self._set_parent,
            "archive": self._archive,
            "unarchive": self._unarchive,
            "set_estimate": self._set_estimate,
            "merge": self._merge,
            "plan": self._plan,
            "watch": self._watch,
            "unwatch": self._unwatch,
        }
        self._commands = {
            **self._item_commands,
            "create": self._create,
            "list": self._list,
            "search": self._search,
            "add_user": self._add_user,
            "remove_user": self._remove_user,
            "load": self._load,
            "set_role": self._set_role,
            "protect": self._protect,
            "set_limit": self._set_limit,
            "bulk": self._bulk,
            "add_sprint": self._add_sprint,
            "sprint": self._show_sprint,
            "close_sprint": self._close_sprint,
            "inbox": self._inbox,
            "rename_label": self._rename_label,
        }

    def handle(self, command):
        """Carry out one command and return its answer."""
        try:
            handler = self._commands.get(command["do"])
            if handler is None:
                raise Refused("unknown_command")
            by = clean_by(command.get("by"))
            self._refuse_not_allowed(command["do"], handler, by)
            before = self._view_all()
            # What `bulk` gives is carried out and checked command by command.
            if command["do"] == "bulk":
                answer = handler(command)
            else:
                answer = self._carry_out(handler, command)
        except Refused as refusal:
            return {"ok": False, "error": str(refusal), **refusal.fields}
        self._journal.record(before, self._view_all(), by, self._watchers)
        return {"ok": True, **answer}

    def _refuse_not_allowed(self, do, handler, by):
        """Refuse a command that protection keeps its user from giving."""
        if not self._protected or only_reads(handler):
            return
        allowed = ROLES if do in OPEN_TO_GUESTS else (MEMBER,)
        if self._users.get(by) not in allowed:
            raise Refused("not_allowed")

    def _carry_out(self, handler, command):
        """Run a handler and all that follows from it, or nothing of it."""
        before = self._view_all()
        doing_before = self._count_doing()
        hours_before = self._sum_sprint_hours()
        with self._all_or_nothing():
            answer = handler(command)
            self._reopen_unfinished()
            self._check_outcome(command["do"], before, doing_before,
                                hours_before)
        return answer

    @contextlib.contextmanager
    def _all_or_nothing(self):
        """Undo all changes made inside if a command is refused there.

        Whatever a handler can change must be saved and restored here.
        """
        saved = copy.deepcopy((self._items, self._users, self._limits,
                               self._sprints, self._closed_sprints,
                               self._protected, self._watchers,
                               self._orphaned))
        notices = self._journal.save_notices()
        try:
            yield
        except Refused:
            (self._items, self._users, self._limits,
             self._sprints, self._closed_sprints,
             self._protected, self._watchers, self._orphaned) = saved
            self._journal.restore_notices(notices)
            raise

    def _bulk(self, command):
        change = command["change"]
        handler = self._find_bulk_change(change["do"])
        with self._all_or_nothing():
            for number in command["items"]:
                self._carry_out_for(number, handler, change)
        return {}

    def _find_bulk_change(self, do):
        """Return the handler of a command that `bulk` can give."""
        handler = self._item_commands.get(do)
        if handler is None or only_reads(handler):
            raise Refused("bad_value")
        return handler

    def _carry_out_for(self, number, handler, change):
        """Carry out a command for one item; a refusal names that item."""
        try:
            self._carry_out(handler, {**change, "item": number})
        except Refused as refusal:
            raise Refused(str(refusal), item=number) from refusal

    def _check_outcome(self, do, before, doing_before, hours_before):
        """Refuse what a command has led to if it breaks a rule.

        The checks stand in the order in which their errors take precedence.
        """
        if do != "unarchive" and self._changes_archived(before):
            raise Refused("archived")
        if raised_above(self._limits, doing_before, self._count_doing()):
            raise Refused("too_much_work")
        if raised_above(self._all_sprints(), hours_before,
                        self._sum_sprint_hours()):
            raise Refused("sprint_full")

    def _count_doing(self):
        """Return for each assignee the number of items being worked on."""
        return collections.Counter(item["assignee"]
                                   for item in self._active_items()
                                   if item["state"] == DOING)

    def _sum_sprint_hours(self):
        """Return for each sprint the hours that count in it."""
        return collections.Counter({
            name: counted_hours(self._items_in(name))
            for name in self._all_sprints()
        })

    def _changes_archived(self, before):
        """Tell whether an item that was archived is not as it was."""
        return any(view["archived"] and self._view(number) != view
                   for number, view in before.items())

    def _view(self, number):
        """Return a copy of what `show` gives for an existing item.

        Every field that `show` gives must come from here, or changes to it
        are missing in the journal.
        """
        return copy.deepcopy(self._items[number])

    def _view_all(self):
        return {number: self._view(number) for number in self._items}

    def _find(self, number):
        if number not in self._items:
            raise Refused("unknown_item")
        return self._items[number]

    def _find_to_change(self, number):
        """Return an item that a command names in order to change it."""
        item = self._find(number)
        self._refuse_archived(item["item"])
        return item

    def _refuse_archived(self, *numbers):
        """Refuse if an existing item is archived; None stands for no item.

        Call this after the checks that take precedence over `archived`.
        """
        if any(number is not None and self._items[number]["archived"]
               for number in numbers):
            raise Refused("archived")

    def _active_items(self):
        """Return the items that are not archived."""
        return (item for item in self._items.values() if not item["archived"])

    def _find_user(self, name):
        """Return the stored name of an existing user."""
        return stored_name(self._users, name, "unknown_user")

    def _find_sprint(self, name):
        """Return the stored name of an open sprint."""
        return stored_name(self._sprints, name, "unknown_sprint")

    def _all_sprints(self):
        """Return the open and the closed sprints with their capacities."""
        return {**self._sprints, **self._closed_sprints}

    def _items_in(self, sprint):
        """Return the items in a sprint that are not archived."""
        return [item for item in self._active_items()
                if item["sprint"] == sprint]

    def _create(self, command):
        title = clean_text(command["title"])
        parent = self._find_parent(command.get("parent"))
        self._refuse_archived(parent)
        number = len(self._items) + 1
        self._items[number] = {"item": number, "title": title, "state": OPEN,
                               "priority": DEFAULT_PRIORITY, "labels": [],
                               "assignee": None, "blocked_by": [],
                               "parent": parent, "archived": False,
                               "estimate": 0, "sprint": None}
        return {"item": number}

    @reading
    def _show(self, command):
        return self._view(self._find(command["item"])["item"])

    @listing
    def _show_journal(self, command):
        number = self._find(command["item"])["item"]
        return {"entries": self._journal.entries(number)}

    def _start(self, command):
        return self._change_state(command["item"], (OPEN,), DOING)

    def _close(self, command):
        return self._change_state(command["item"], (OPEN, DOING), DONE)

    def _reopen(self, command):
        return self._change_state(command["item"], (DONE,), OPEN)

    def _change_state(self, number, allowed, new):
        """Change the state of an item; no command may do so in another way."""
        item = self._find_to_change(number)
        if item["state"] not in allowed:
            raise Refused("wrong_state")
        if new == DONE and self._is_waiting(item):
            raise Refused("blocked")
        if new == DONE and self._has_open_parts(item):
            raise Refused("open_parts")
        item["state"] = new
        return {}

    def _archive(self, command):
        item = self._find_to_change(command["item"])
        if item["state"] != DONE:
            raise Refused("wrong_state")
        item["archived"] = True
        return {}

    def _unarchive(self, command):
        item = self._find(command["item"])
        if not item["archived"]:
            raise Refused("wrong_state")
        item["archived"] = False
        if item["item"] in self._orphaned:
            self._orphaned.remove(item["item"])
            item["assignee"] = None
        return {}

    def _is_waiting(self, item):
        """Tell whether an item waits for an item that is not done."""
        return any(self._items[number]["state"] != DONE
                   for number in item["blocked_by"])

    def _has_open_parts(self, item):
        """Tell whether one of the parts of an item is not done."""
        return any(part["state"] != DONE
                   for part in self._parts_of(item["item"]))

    def _parts_of(self, number):
        """Return the items that are directly a part of an item."""
        return [item for item in self._items.values()
                if item["parent"] == number]

    def _waiting_for(self, number):
        """Return the items that directly wait for an item."""
        return [item for item in self._items.values()
                if number in item["blocked_by"]]

    def _reopen_unfinished(self):
        """Open each done item with a part that is not done, and all above it.

        The items above are opened whether they are done or being worked on.
        """
        for part in self._items.values():
            parent = part["parent"]
            if (part["state"] != DONE and parent is not None
                    and self._items[parent]["state"] == DONE):
                for number in self._with_all_parents(parent):
                    self._items[number]["state"] = OPEN

    def _find_parent(self, number):
        """Return the stored number of a parent; None means no parent."""
        return None if number is None else self._find(number)["item"]

    def _with_all_parents(self, number):
        """Return an item and all it is a part of, directly or over others."""
        found = []
        while number is not None:
            found.append(number)
            number = self._items[number]["parent"]
        return found

    def _set_parent(self, command):
        number = self._find(command["item"])["item"]
        parent = self._find_parent(command["parent"])
        self._refuse_archived(number, parent)
        if number in self._with_all_parents(parent):
            raise Refused("cycle")
        return self._set_field(number, "parent", parent)

    def _block(self, command):
        item = self._find(command["item"])
        blocker = self._find(command["blocker"])["item"]
        self._refuse_archived(item["item"], blocker)
        if blocker not in item["blocked_by"]:
            self._check_new_blocker(item, blocker)
            insert_once(item["blocked_by"], blocker)
        return {}

    def _check_new_blocker(self, item, blocker):
        if item["state"] == DONE:
            raise Refused("wrong_state")
        if item["item"] in self._with_all_blockers(blocker):
            raise Refused("cycle")

    def _with_all_blockers(self, number):
        """Return an item and all it waits for, directly or over others."""
        found = set()
        pending = [number]
        while pending:
            current = pending.pop()
            if current not in found:
                found.add(current)
                pending.extend(self._items[current]["blocked_by"])
        return found

    def _unblock(self, command):
        item = self._find(command["item"])
        blocker = self._find(command["blocker"])["item"]
        self._refuse_archived(item["item"], blocker)
        discard(item["blocked_by"], blocker)
        return {}

    def _merge(self, command):
        if command["item"] == command["into"]:
            raise Refused("bad_value")
        item = self._find(command["item"])
        into = self._find(command["into"])
        parts = self._parts_of(item["item"])
        waiting = self._waiting_for(item["item"])
        # Parts and waiting items are changed without being named, but
        # `archived` has to come before the errors below.
        self._refuse_archived(*(changed["item"] for changed
                                in (item, into, *parts, *waiting)))
        self._check_mergeable(item, into)
        for label in item["labels"]:
            insert_once(into["labels"], label)
        for part in parts:
            part["parent"] = into["item"]
        for other in waiting:
            discard(other["blocked_by"], item["item"])
            insert_once(other["blocked_by"], into["item"])
        item["blocked_by"].clear()
        return self._change_state(item["item"], (OPEN, DOING), DONE)

    def _check_mergeable(self, item, into):
        """Refuse to merge an item into another one if a rule forbids it."""
        if DONE in (item["state"], into["state"]):
            raise Refused("wrong_state")
        # Whatever is below or waiting for `item` moves to `into`, which must
        # therefore not be below or waiting for `item` itself.
        number, target = item["item"], into["item"]
        if (number in self._with_all_parents(target)
                or number in self._with_all_blockers(target)):
            raise Refused("cycle")

    def _edit(self, command):
        title = clean_text(command["title"])
        self._find_to_change(command["item"])["title"] = title
        return {}

    def _add_label(self, command):
        label = clean_new_label(command["label"])
        labels = self._find_to_change(command["item"])["labels"]
        insert_once(labels, label)
        return {}

    def _remove_label(self, command):
        label = clean_label(command["label"])
        labels = self._find_to_change(command["item"])["labels"]
        discard(labels, label)
        return {}

    def _rename_label(self, command):
        old = clean_label(command["label"])
        new = clean_new_label(command["name"])
        for item in self._active_items():
            if old in item["labels"]:
                item["labels"].remove(old)
                insert_once(item["labels"], new)
        return {}

    def _add_user(self, command):
        self._users[new_name(self._users, command["user"])] = MEMBER
        return {}

    def _remove_user(self, command):
        name = self._find_user(command["user"])
        self._unassign_all(name)
        for watchers in self._watchers.values():
            watchers.discard(name)
        self._journal.drop_notices(name)
        self._limits.pop(name, None)
        del self._users[name]
        return {}

    def _unassign_all(self, user):
        """Take all items from a user; archived ones only once unarchived."""
        for item in self._items.values():
            if item["assignee"] != user:
                continue
            if item["archived"]:
                self._orphaned.add(item["item"])
            else:
                item["assignee"] = None

    def _set_role(self, command):
        role = command["role"]
        if role not in ROLES:
            raise Refused("bad_value")
        name = self._find_user(command["user"])
        before = self._users[name]
        self._users[name] = role
        return {"before": before}

    def _protect(self, command):
        self._protected = command["on"]
        return {}

    def _set_limit(self, command):
        limit = command["limit"]
        if limit is not None:
            limit = whole_number(limit, 0)
        name = self._find_user(command["user"])
        before = self._limits.get(name)
        self._limits[name] = limit
        return {"before": before}

    def _assign(self, command):
        return self._set_reference(command["item"], "assignee",
                                   command["user"], self._find_user)

    def _plan(self, command):
        return self._set_reference(command["item"], "sprint",
                                   command["sprint"], self._find_sprint)

    def _set_reference(self, number, field, name, find):
        """Let a field of an item name a user or the like; None means none.

        `find` returns the stored form of the name, or refuses it.
        """
        item = self._find(number)
        value = None if name is None else find(name)
        self._refuse_archived(item["item"])
        item[field] = value
        return {}

    def _watch(self, command):
        watchers, user = self._find_watching(command)
        watchers.add(user)
        return {}

    def _unwatch(self, command):
        watchers, user = self._find_watching(command)
        watchers.discard(user)
        return {}

    def _find_watching(self, command):
        """Return who watches the item of a command, and the user it names."""
        number = self._find(command["item"])["item"]
        user = self._find_user(command["user"])
        self._refuse_archived(number)
        return self._watchers.setdefault(number, set()), user

    @listing
    def _inbox(self, command):
        user = self._find_user(command["user"])
        active = {item["item"] for item in self._active_items()}
        return {"notices": [notice for notice in self._journal.notices(user)
                            if notice["item"] in active]}

    def _add_sprint(self, command):
        capacity = whole_number(command["capacity"], 0)
        name = new_name(self._all_sprints(), command["sprint"])
        self._sprints[name] = capacity
        return {}

    def _close_sprint(self, command):
        name, into = command["sprint"].strip(), command["into"]
        if into is not None:
            into = into.strip()
        if name == into:
            raise Refused("bad_value")
        name = self._find_sprint(name)
        if into is not None:
            into = self._find_sprint(into)
        for item in self._items_in(name):
            if item["state"] != DONE:
                item["sprint"] = into
        self._closed_sprints[name] = self._sprints.pop(name)
        return {}

    @listing
    def _show_sprint(self, command):
        name = stored_name(self._all_sprints(), command["sprint"],
                           "unknown_sprint")
        items = self._items_in(name)
        done = sum(item["state"] == DONE for item in items)
        return {"items": item_list(items),
                "hours": counted_hours(items),
                "progress": percentage(done, len(items))}

    def _set_priority(self, command):
        priority = command["priority"]
        if priority not in PRIORITIES:
            raise Refused("bad_value")
        return self._set_field(command["item"], "priority", int(priority))

    def _set_estimate(self, command):
        hours = whole_number(command["hours"], 0)
        return self._set_field(command["item"], "estimate", hours)

    def _set_field(self, number, field, value):
        """Set a field of an item; every `set_` command answers like this."""
        item = self._find_to_change(number)
        before = item[field]
        item[field] = value
        return {"before": before}

    @reading
    def _load(self, command):
        belongs_to_user = self._assigned_to(command["user"])
        own = [item for item in self._active_items() if belongs_to_user(item)]
        hours = counted_hours(own)
        return {"hours": hours,
                "count": sum(item["state"] != DONE for item in own),
                "share": percentage(hours,
                                    counted_hours(self._active_items()))}

    @listing
    def _list(self, command):
        return self._items_meeting([in_state(command.get("state"))])

    @listing
    def _search(self, command):
        # The user comes last: `bad_value` goes before `unknown_user`.
        tests = []
        if "text" in command:
            tests.append(with_text(command["text"]))
        if "label" in command:
            tests.append(with_label(command["label"]))
        if "state" in command:
            tests.append(in_state(command["state"]))
        if "assignee" in command:
            tests.append(self._assigned_to(command["assignee"]))
        return self._items_meeting(tests)

    def _assigned_to(self, user):
        """Return the test for items of a user; None means of nobody."""
        wanted = None if user is None else self._find_user(user)
        return lambda item: item["assignee"] == wanted

    def _items_meeting(self, tests):
        """Answer with the list of the items that pass all the tests."""
        return {"items": item_list(
            item for item in self._active_items()
            if all(test(item) for test in tests)
        )}
