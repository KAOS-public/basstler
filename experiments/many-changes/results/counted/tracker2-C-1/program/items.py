"""The work items and the commands on them.

Each command checks in the order of the errors: values, then the item, then whether it is archived, then its state.
"""

from collections import Counter
from contextlib import contextmanager
from copy import deepcopy

from journal import Journal
from watching import Watching


class Refused(Exception):
    """A command that is not accepted; its text is the error code, `details` are further fields of the answer."""

    def __init__(self, code, **details):
        super().__init__(code)
        self.details = details


def cleaned_text(text):
    """The string without the white space around it; anything but a string with something left in it is refused."""
    if not isinstance(text, str) or not text.strip():
        raise Refused("bad_value")
    return text.strip()


def cleaned_label(label):
    """The form of a label wherever a command carries one."""
    return cleaned_text(label).lower()


LONGEST_NAME = 12


def new_name(name):
    """The cleaned name, if something may be added under it."""
    if len(name) > LONGEST_NAME:
        raise Refused("bad_value")
    return name


ROLES = ("guest", "member")
NEW_ROLE = "member"
# The errors that come before `unknown_user` in the order of the errors.
BEFORE_UNKNOWN_USER = ("bad_value", "unknown_item")


def trimmed(name):
    """The name without the white space around it, or None for what cannot be a name."""
    return name.strip() if isinstance(name, str) else None


def giver(command):
    """The user a command names in `by`, or None when it has no `by`."""
    return cleaned_text(command["by"]) if "by" in command else None


STATES = ("open", "doing", "done")


def wanted_state(command):
    """The state to list, or None for every state."""
    if "state" not in command:
        return None
    if command["state"] not in STATES:
        raise Refused("bad_value")
    return command["state"]


def wanted_reference(command, field="user"):
    """The name of a user or sprint in `field`, or None for none, which has to be said with `null`."""
    if field not in command:
        raise Refused("bad_value")
    return None if command[field] is None else cleaned_text(command[field])


def title_condition(command):
    text = command["text"]
    if not isinstance(text, str):
        raise Refused("bad_value")
    return lambda item: text.casefold() in item["title"].casefold()


def label_condition(command):
    label = cleaned_label(command["label"])
    return lambda item: label in item["labels"]


def state_condition(command):
    state = wanted_state(command)
    return lambda item: item["state"] == state


def assignee_condition(command):
    user = wanted_reference(command, "assignee")
    return lambda item: item["assignee"] == user


# The fields `search` can carry, each with the function that makes the test an item has to pass.
CONDITIONS = {"text": title_condition, "label": label_condition, "state": state_condition,
              "assignee": assignee_condition}


PRIORITIES = range(1, 6)
NEW_PRIORITY = 3


def wanted_priority(command):
    priority = command.get("priority")
    if type(priority) is not int or priority not in PRIORITIES:  # neither `true` nor 2.0 is a whole number here
        raise Refused("bad_value")
    return priority


def from_zero(value):
    """The value, if it is a whole number of at least 0; neither `true` nor 2.0 is a whole number here."""
    if type(value) is not int or value < 0:
        raise Refused("bad_value")
    return value


def wanted_hours(command):
    return from_zero(command.get("hours"))


def wanted_limit(command):
    """The most items a user may have in `doing`, or None for no limit, which has to be said with `null`."""
    if "limit" not in command:
        raise Refused("bad_value")
    return None if command["limit"] is None else from_zero(command["limit"])


def open_hours(items):
    """The hours these items count with, in every sum and towards every limit: those of done items count nowhere."""
    return sum(item["estimate"] for item in items if item["state"] != "done")


def percentage(part, whole):
    """Rounded down; 100 when there is nothing to be a part of."""
    return 100 if whole == 0 else 100 * part // whole


def wanted_parent(value):
    """The number of the item to be a part of, or None for none."""
    if value is not None and type(value) is not int:  # `true` is no number here
        raise Refused("bad_value")
    return value


def raises_above(limits, before, now):
    """Whether some number is now above both what it was before and its limit; None is no limit."""
    return any(limit is not None and now[name] > max(limit, before[name]) for name, limit in limits.items())


def item_list(items):
    """The form of every list of items in an answer: the shown fields, the most urgent first, then by number."""
    ordered = sorted(items, key=lambda item: (-item["priority"], item["item"]))
    return [{name: item[name] for name in ("item", "title", "state", "priority")} for item in ordered]


class Items:
    def __init__(self):
        self._items = {}
        self._users = {}  # the role of each user
        self._limits = {}  # how many items in `doing` each user may have; None or no entry for no limit
        self._left_by_removed = set()  # archived items whose assignee has been removed
        self._capacities = {}  # the hours each sprint has room for
        self._closed = set()  # the sprints that have ended; they keep their capacity and name
        self._protected = False
        self._journal = Journal()
        self._watching = Watching()

    def carry_out(self, handler, command, roles):
        """Run a command and write down what it changed in what `show` gives, so no handler has to do that itself.

        `roles` are those that may give the command while protection is on, None for a command that only reads.
        """
        self._check_allowed(command, roles)
        by = giver(command)
        if by is not None and by not in self._users:
            self._refuse_unknown_giver(handler, command)
        before = self._all_shown()
        answer = self._change_within_limits(handler, command)
        self._watching.notify(self._journal.record(before, self._all_shown(), by), by)
        return answer

    def change_each(self, handler, change, numbers):
        """Give `change` for one item after the other; if one is refused, undo all and name that item in the refusal."""
        with self._undone_if_refused():
            for number in numbers:
                try:
                    self._change_within_limits(handler, {**change, "item": number})
                except Refused as refusal:
                    raise Refused(str(refusal), item=number) from None

    def create(self, command):
        title = cleaned_text(command.get("title"))
        parent = wanted_parent(command.get("parent"))
        whole = self._whole(parent)  # refuses a parent that does not exist
        self._refuse_archived(whole)
        self._check_opening("open", whole)
        number = len(self._items) + 1
        self._items[number] = {"item": number, "title": title, "state": "open", "priority": NEW_PRIORITY,
                               "labels": [], "assignee": None, "blocked_by": [], "parent": parent,
                               "archived": False, "estimate": 0, "sprint": None}
        return {"item": number}

    def show(self, command):
        return dict(self._find(command["item"]))

    def start(self, command):
        return self._change_state(command["item"], ("open",), "doing")

    def close(self, command):
        return self._change_state(command["item"], ("open", "doing"), "done")

    def reopen(self, command):
        item = self._find(command["item"])
        self._check_opening("open", self._whole(item["parent"]))
        return self._change_state(command["item"], ("done",), "open")

    def set_priority(self, command):
        priority = wanted_priority(command)
        return self._replace_value(command["item"], "priority", priority)

    def set_estimate(self, command):
        hours = wanted_hours(command)
        return self._replace_value(command["item"], "estimate", hours)

    def load(self, command):
        user = self._existing_user(command)  # nobody, `null`, has no load
        theirs = [item for item in self._present() if item["assignee"] == user]
        hours = open_hours(theirs)
        return {"hours": hours, "count": sum(item["state"] != "done" for item in theirs),
                "share": percentage(hours, open_hours(self._present()))}

    def edit(self, command):
        title = cleaned_text(command.get("title"))
        self._find_to_change(command["item"])["title"] = title
        return {}

    def add_label(self, command):
        label = new_name(cleaned_label(command.get("label")))
        item = self._find_to_change(command["item"])
        item["labels"] = sorted({*item["labels"], label})
        return {}

    def remove_label(self, command):
        label = cleaned_label(command.get("label"))
        item = self._find_to_change(command["item"])
        item["labels"] = [kept for kept in item["labels"] if kept != label]
        return {}

    def rename_label(self, command):
        label = cleaned_label(command.get("label"))
        name = new_name(cleaned_label(command.get("name")))
        for item in self._present():
            item["labels"] = sorted({name if kept == label else kept for kept in item["labels"]})
        return {}

    def add_user(self, command):
        user = new_name(cleaned_text(command.get("user")))
        if user in self._users:
            raise Refused("exists")
        self._users[user] = NEW_ROLE
        return {}

    def remove_user(self, command):
        user = self._existing_user(command)
        for item in self._items.values():
            if item["assignee"] == user:
                self._take_from_removed(item)
        del self._users[user]
        self._limits.pop(user, None)
        self._watching.forget(user)
        return {}

    def set_role(self, command):
        user = cleaned_text(command.get("user"))
        role = command.get("role")
        if role not in ROLES:
            raise Refused("bad_value")
        self._check_user(user)
        before, self._users[user] = self._users[user], role
        return {"before": before}

    def set_limit(self, command):
        user = cleaned_text(command.get("user"))
        limit = wanted_limit(command)
        self._check_user(user)
        before, self._limits[user] = self._limits.get(user), limit
        return {"before": before}

    def protect(self, command):
        on = command.get("on")
        if type(on) is not bool:  # 1 and 0 are no truth values here
            raise Refused("bad_value")
        self._protected = on
        return {}

    def add_sprint(self, command):
        sprint = new_name(cleaned_text(command.get("sprint")))
        capacity = from_zero(command.get("capacity"))
        if sprint in self._capacities:
            raise Refused("exists")
        self._capacities[sprint] = capacity
        return {}

    def plan(self, command):
        sprint = wanted_reference(command, "sprint")
        item = self._find(command["item"])
        self._check_sprint(sprint)
        self._refuse_archived(item)
        item["sprint"] = sprint
        return {}

    def sprint(self, command):
        name = cleaned_text(command.get("sprint"))  # no sprint, `null`, has no items
        self._check_sprint_added(name)  # not `_check_sprint`, as a closed sprint is still reported
        planned = self._planned_in(name)
        done = sum(item["state"] == "done" for item in planned)
        return {"items": item_list(planned), "hours": open_hours(planned), "progress": percentage(done, len(planned))}

    def close_sprint(self, command):
        sprint = cleaned_text(command.get("sprint"))
        into = wanted_reference(command, "into")
        if sprint == into:
            raise Refused("bad_value")
        self._check_sprint(sprint)
        self._check_sprint(into)
        for item in self._planned_in(sprint):  # archived items are done, so they keep the sprint anyway
            if item["state"] != "done":
                item["sprint"] = into
        self._closed.add(sprint)
        return {}

    def assign(self, command):
        user = wanted_reference(command)
        item = self._find(command["item"])
        self._check_user(user)
        self._refuse_archived(item)
        item["assignee"] = user
        return {}

    def block(self, command):
        item, blocker = self._blocking_pair(command)
        if blocker["item"] not in item["blocked_by"]:
            self._check_new_blocker(item, blocker)
            item["blocked_by"] = sorted([*item["blocked_by"], blocker["item"]])
        return {}

    def unblock(self, command):
        item, blocker = self._blocking_pair(command)
        item["blocked_by"] = [kept for kept in item["blocked_by"] if kept != blocker["item"]]
        return {}

    def set_parent(self, command):
        if "parent" not in command:  # none has to be said with `null`
            raise Refused("bad_value")
        parent = wanted_parent(command["parent"])
        item = self._find(command["item"])
        whole = self._whole(parent)
        self._refuse_archived(item, whole)
        self._check_opening(item["state"], whole)
        if any(above is item for above in self._upwards(whole)):
            raise Refused("cycle")
        before, item["parent"] = item["parent"], parent
        return {"before": before}

    def merge(self, command):
        if command["item"] == command.get("into"):
            raise Refused("bad_value")
        item, into = self._find(command["item"]), self._find(command.get("into"))
        parts, waiting = self._parts_of(item), self._waiting_for(item)
        self._refuse_archived(item, into, *parts, *waiting)
        self._check_mergeable(item, into)
        into["labels"] = sorted({*into["labels"], *item["labels"]})
        self._move_parts(parts, into)
        self._move_waiting(waiting, item, into)
        item["blocked_by"] = []
        return self._change_state(item["item"], ("open", "doing"), "done")

    def archive(self, command):
        item = self._find_to_change(command["item"])
        if item["state"] != "done":
            raise Refused("wrong_state")
        item["archived"] = True
        return {}

    def unarchive(self, command):
        item = self._find(command["item"])
        if not item["archived"]:
            raise Refused("wrong_state")
        item["archived"] = False
        if item["item"] in self._left_by_removed:
            self._left_by_removed.remove(item["item"])
            item["assignee"] = None
        return {}

    def journal(self, command):
        self._find(command["item"])
        return {"entries": self._journal.entries(command["item"])}

    def watch(self, command):
        return self._set_watching(command, self._watching.start)

    def unwatch(self, command):
        return self._set_watching(command, self._watching.stop)

    def inbox(self, command):
        return {"notices": self._watching.notices(self._existing_user(command))}

    def list_all(self, command):
        state = wanted_state(command)
        return {"items": item_list(item for item in self._present() if state in (None, item["state"]))}

    def search(self, command):
        conditions = [condition(command) for field, condition in CONDITIONS.items() if field in command]
        if "assignee" in command:  # only now, as every bad value comes first
            self._check_user(wanted_reference(command, "assignee"))
        found = (item for item in self._present() if all(meets(item) for meets in conditions))
        return {"items": item_list(found)}

    def _set_watching(self, command, change):
        """Start or stop, as `change` says, the watching of the item by the user."""
        user = cleaned_text(command.get("user"))
        item = self._find(command["item"])
        self._check_user(user)
        self._refuse_archived(item)
        change(item["item"], user)
        return {}

    def _existing_user(self, command):
        """The user a command names in `user`, who has to exist."""
        user = cleaned_text(command.get("user"))
        self._check_user(user)
        return user

    def _take_from_removed(self, item):
        """Assign the item to nobody; an archived one stays as it is until it is unarchived."""
        if item["archived"]:
            self._left_by_removed.add(item["item"])
        else:
            item["assignee"] = None

    def _change_within_limits(self, handler, command):
        """Run the handler and all that follows from it, and take everything back if that breaks a limit."""
        with self._undone_if_refused():
            doing, hours = self._doing_counts(), self._sprint_hours()
            answer = handler(self, command)
            self._reopen_over_open_parts()  # here, so that it follows every command
            # Both here, so that no command gets around the limits and capacities.
            if raises_above(self._limits, doing, self._doing_counts()):
                raise Refused("too_much_work")
            if raises_above(self._capacities, hours, self._sprint_hours()):
                raise Refused("sprint_full")
        return answer

    @contextmanager
    def _undone_if_refused(self):
        """Take back all that was changed inside, the journal apart, when it ends with a refusal."""
        saved = deepcopy({name: value for name, value in vars(self).items() if name != "_journal"})
        try:
            yield
        except Refused:
            vars(self).update(saved)
            raise

    def _doing_counts(self):
        """How many items in `doing` each assignee has."""
        return Counter(item["assignee"] for item in self._present() if item["state"] == "doing")

    def _sprint_hours(self):
        """The hours in each sprint."""
        return Counter({name: open_hours(self._planned_in(name)) for name in self._capacities})

    def _planned_in(self, sprint):
        return [item for item in self._present() if item["sprint"] == sprint]

    def _check_sprint(self, sprint):
        """Refuse a sprint that does not exist or is closed; None, for none, passes."""
        if sprint in self._closed:
            raise Refused("unknown_sprint")
        self._check_sprint_added(sprint)

    def _check_sprint_added(self, sprint):
        """Refuse a sprint that was never added; None, for none, passes."""
        if sprint is not None and sprint not in self._capacities:
            raise Refused("unknown_sprint")

    def _check_allowed(self, command, roles):
        if self._protected and roles is not None and self._users.get(trimmed(command.get("by"))) not in roles:
            raise Refused("not_allowed")

    def _refuse_unknown_giver(self, handler, command):
        """Refuse a command whose `by` no user has, unless an earlier error applies; a copy is tried to find out."""
        try:
            handler(deepcopy(self), command)
        except Refused as refusal:
            if str(refusal) in BEFORE_UNKNOWN_USER:
                raise
        raise Refused("unknown_user")

    def _check_user(self, user):
        """Refuse a user that does not exist; None, for nobody, passes."""
        if user is not None and user not in self._users:
            raise Refused("unknown_user")

    def _all_shown(self):
        """A copy of what `show` gives for every item, which later changes leave as it is."""
        return {number: deepcopy(self.show({"item": number})) for number in self._items}

    def _find(self, number):
        if number not in self._items:
            raise Refused("unknown_item")
        return self._items[number]

    def _replace_value(self, number, field, value):
        """Set one field of an item and answer with the value it had."""
        item = self._find_to_change(number)
        before, item[field] = item[field], value
        return {"before": before}

    def _find_to_change(self, number):
        item = self._find(number)
        self._refuse_archived(item)
        return item

    def _blocking_pair(self, command):
        """The item and its blocker that `block` and `unblock` name."""
        item, blocker = self._find(command["item"]), self._find(command.get("blocker"))
        self._refuse_archived(item, blocker)
        return item, blocker

    def _refuse_archived(self, *items):
        """Refuse if one of the items is archived; None, for no item, passes."""
        if any(item is not None and item["archived"] for item in items):
            raise Refused("archived")

    def _check_opening(self, state, whole):
        """Refuse to put a part in `state` under `whole` if `_reopen_over_open_parts` would then open an archived item."""
        if state != "done" and whole is not None and whole["state"] == "done":
            self._refuse_archived(*self._upwards(whole))

    def _present(self):
        """The items that lists, searches, counts and sums are made of: all but the archived ones."""
        return (item for item in self._items.values() if not item["archived"])

    def _whole(self, parent):
        """The item with the number a `parent` gives, or None for none."""
        return None if parent is None else self._find(parent)

    def _upwards(self, item):
        """The item, the item it is a part of, and so on to the top; nothing for None."""
        while item is not None:
            yield item
            item = self._whole(item["parent"])

    def _parts_of(self, item):
        return [part for part in self._items.values() if part["parent"] == item["item"]]

    def _has_open_parts(self, item):
        return any(part["state"] != "done" for part in self._parts_of(item))

    def _waiting_for(self, blocker):
        """The items that wait directly for this one."""
        return [item for item in self._items.values() if blocker["item"] in item["blocked_by"]]

    def _check_mergeable(self, item, into):
        """Refuse a done item, and a merge after which an item would wait for or be a part of itself."""
        if "done" in (item["state"], into["state"]):
            raise Refused("wrong_state")
        # `into` takes over what waits for `item` and what is a part of it, so it must not be among those itself.
        if self._waits_for(into, item["item"]) or any(above is item for above in self._upwards(into)):
            raise Refused("cycle")

    def _move_parts(self, parts, into):
        for part in parts:
            part["parent"] = into["item"]

    def _move_waiting(self, waiting, old, new):
        """Let the items that wait for `old` wait for `new` instead."""
        for item in waiting:
            item["blocked_by"] = sorted({*item["blocked_by"], new["item"]} - {old["item"]})

    def _reopen_over_open_parts(self):
        """Open every done item that has a part which is not done, and all the items it is a part of."""
        for item in self._items.values():
            if item["state"] == "done" and self._has_open_parts(item):
                for whole in self._upwards(item):
                    whole["state"] = "open"

    def _check_new_blocker(self, item, blocker):
        if item["state"] == "done":
            raise Refused("wrong_state")
        if self._waits_for(blocker, item["item"]):
            raise Refused("cycle")

    def _waits_for(self, item, number):
        """Whether the item is the one with this number, or waits for it directly or over other items."""
        seen, pending = set(), [item["item"]]
        while pending:
            current = pending.pop()
            if current not in seen:
                seen.add(current)
                pending += self._items[current]["blocked_by"]
        return number in seen

    def _is_blocked(self, item):
        return any(self._items[number]["state"] != "done" for number in item["blocked_by"])

    def _change_state(self, number, allowed, new):
        """The one way to change a state, so that no command gets around blocking."""
        item = self._find_to_change(number)
        if item["state"] not in allowed:
            raise Refused("wrong_state")
        if new == "done" and self._is_blocked(item):
            raise Refused("blocked")
        if new == "done" and self._has_open_parts(item):
            raise Refused("open_parts")
        item["state"] = new
        return {}
