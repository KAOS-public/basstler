"""The commands: each takes the request and returns the fields of its answer.

Rules for every answer, including those of commands added later:
- a command named set_... answers with `before`, the value valid until then;
- a percentage is a whole number, rounded down, and 100 when there is nothing
  of which it could be a part;
- a list of things that happened begins with what the last command did;
- a list of items is made with `items.listing`;
- every item a request names is checked with `require_present`, after all
  bad_value, unknown_item, unknown_user, unknown_sprint and exists checks and
  before any other; only show, journal and unarchive take archived items;
- items to list, count or sum up are taken from `items.all`, which leaves out
  the archived ones;
- hours are summed, also to hold them against a limit, only with
  `items.hours`, which leaves out those of done items;
- a label in a request is read with `required_label`;
- a command that changes a state changes nothing else before it, because the
  item itself refuses to become done while it is blocked or has open parts;
- no command has to check the limit of a user: the item itself refuses to
  become one more item that the user is doing than the limit allows;
- no command has to check the capacity of a sprint: the item itself refuses
  every change that would overfill it;
- a sprint a request names is checked with `Sprints.require`, which refuses
  closed ones; only `sprint` takes them;
- a command refused at any point, also while items are reopened after it,
  changes nothing;
- no command has to reopen done items with open parts: that happens after
  every command;
- while protection is on, only members may give a command, unless it is named
  in READ_ONLY; so a new command that only reads has to be added there;
- `bulk` takes the commands named in WITH_ITEM that are not in READ_ONLY; so a
  new command with a field `item` has to be added to WITH_ITEM.
"""

from contextlib import contextmanager
from copy import deepcopy

from errors import Refused
from items import DOING, DONE, OPEN, STATES, Item, Items, hours, listing
from journal import Journal
from sprints import Sprints
from users import GUEST, MEMBER, ROLES, Users
from watching import Watching

READ_ONLY = ("show", "list", "search", "load", "journal", "sprint",
             "inbox")
OPEN_TO_GUESTS = ("create", "watch", "unwatch")
WITH_ITEM = (  # the commands with a field `item`
    "show", "journal", "start", "close", "reopen", "edit", "assign",
    "set_priority", "set_estimate", "set_parent", "add_label", "remove_label",
    "block", "unblock", "archive", "unarchive", "merge", "plan", "watch",
    "unwatch",
)


def required_text(text):
    """A title or other text, without the white space around it."""
    if not isinstance(text, str):
        raise Refused("bad_value")
    stripped = text.strip()
    if not stripped:
        raise Refused("bad_value")
    return stripped


def required_label(text):
    return required_text(text).lower()


def optional_name(name):
    """The name of a user or a sprint, or None for none."""
    return None if name is None else required_text(name)


def required_whole(number, lowest):
    """A whole number of at least `lowest`."""
    if type(number) is not int or number < lowest:
        raise Refused("bad_value")
    return number


def required_count(number):
    return required_whole(number, 1)


def required_hours(number):
    return required_whole(number, 0)


def optional_limit(number):
    """A limit on work, or None for no limit."""
    return None if number is None else required_whole(number, 0)


def required_state(state):
    if state not in STATES:
        raise Refused("bad_value")
    return state


def required_priority(number):
    if required_whole(number, 1) > 5:
        raise Refused("bad_value")
    return number


def required_role(role):
    if role not in ROLES:
        raise Refused("bad_value")
    return role


def required_switch(on):
    if type(on) is not bool:
        raise Refused("bad_value")
    return on


def required_list(values):
    if not isinstance(values, list):
        raise Refused("bad_value")
    return values


def required_change(change):
    """A command that `bulk` can give for one item after the other."""
    if not isinstance(change, dict):
        raise Refused("bad_value")
    do = change.get("do")
    if do not in WITH_ITEM or do in READ_ONLY:
        raise Refused("bad_value")
    return change


def title_contains(text):
    wanted = required_text(text).casefold()
    return lambda item: wanted in item.title.casefold()


def has_label(label):
    wanted = required_label(label)
    return lambda item: wanted in item.labels


def is_in_state(state):
    wanted = required_state(state)
    return lambda item: item.state == wanted


def require_present(*items):
    """Refuses if one of the items is archived; None, for no item, is fine."""
    for item in items:
        if item is not None:
            item.require_present()


def percentage(part, whole):
    return 100 * part // whole if whole else 100


def shortened(value, count):
    return value[:count] if isinstance(value, list) else value


def takes_first(command):
    """For commands that only read and answer with a list: adds `first`.

    `first` is checked before the command runs, so that bad_value wins over
    the errors the command itself may raise.
    """

    def run(request):
        if "first" not in request:
            return command(request)
        count = required_count(request["first"])
        answer = command(request)
        return {name: shortened(value, count) for name, value in answer.items()}

    return run


class Tracker:
    def __init__(self):
        self._users = Users()
        self._sprints = Sprints()
        self._items = Items(self._users, self._sprints)
        self._journal = Journal()
        self._watching = Watching()
        self._protected = False
        self._commands = {
            "create": self._create,
            "show": self._show,
            "start": self._start,
            "close": self._close,
            "reopen": self._reopen,
            "list": takes_first(self._list),
            "search": takes_first(self._search),
            "set_priority": self._setter("priority", required_priority),
            "set_estimate": self._setter("estimate", required_hours, "hours"),
            "load": self._load,
            "journal": takes_first(self._read_journal),
            "edit": self._edit,
            "add_label": self._labeler(Item.add_label),
            "remove_label": self._labeler(Item.remove_label),
            "rename_label": self._rename_label,
            "add_user": self._add_user,
            "remove_user": self._remove_user,
            "set_role": self._set_role,
            "set_limit": self._set_limit,
            "protect": self._protect,
            "assign": self._assign,
            "block": self._blocking(Item.add_blocker),
            "unblock": self._blocking(Item.remove_blocker),
            "set_parent": self._set_parent,
            "archive": self._archive,
            "unarchive": self._unarchive,
            "merge": self._merge,
            "bulk": self._bulk,
            "add_sprint": self._add_sprint,
            "plan": self._plan,
            "close_sprint": self._close_sprint,
            "sprint": takes_first(self._read_sprint),
            "watch": self._watcher(Watching.watch),
            "unwatch": self._watcher(Watching.unwatch),
            "inbox": takes_first(self._read_inbox),
        }

    def handle(self, request):
        try:
            answer = self._run(request)
        except Refused as refusal:
            return {"ok": False, **refusal.fields()}
        self._watching.deliver()  # once, also after several commands in bulk
        return {"ok": True, **answer}

    def _run(self, request):
        command = self._commands.get(request["do"])
        if command is None:
            raise Refused("unknown_command")
        by = self._author(request["do"], request.get("by"))
        if request["do"] == "bulk":  # each of its commands is recorded
            return command(request)
        return self._run_recorded(command, request, by)

    def _run_recorded(self, command, request, by):
        """Runs a command, then does what has to follow every change."""
        before = self._snapshot()
        with self._all_or_nothing():
            answer = command(request)
            self._items.reopen_unfinished()
        written = self._journal.record(before, self._snapshot(), by)
        self._watching.note(written)
        return answer

    def _save(self):
        """A copy of all that commands can change."""
        state = {name: value for name, value in vars(self).items()
                 if name != "_commands"}
        return deepcopy(state)  # in one go: they keep sharing the users

    @contextmanager
    def _all_or_nothing(self):
        """Undoes all changes made inside if something there is refused."""
        saved = self._save()
        try:
            yield
        except Refused:
            vars(self).update(saved)
            raise

    def _author(self, do, by):
        """The name in `by`, or None; refused if protection forbids `do`."""
        if self._protected and do not in READ_ONLY:
            self._require_permitted(do, by)
        return optional_name(by)

    def _require_permitted(self, do, by):
        name = by.strip() if isinstance(by, str) else None
        permitted = (MEMBER, GUEST) if do in OPEN_TO_GUESTS else (MEMBER,)
        if self._users.role(name) not in permitted:
            raise Refused("not_allowed")

    def _snapshot(self):
        """What `show` gives for every item, by item number."""
        return {
            item.item: self._show({"item": item.item})
            for item in self._items.with_archived()
        }

    def _setter(self, name, required, key=None):
        """A set_ command for the item field `name`, checked by `required`.

        The request gives the value as `key`, by default the name of the field.
        """

        def run(request):
            value = required(request[key or name])
            item = self._present_item(request["item"])
            return {"before": item.replace(name, value)}

        return run

    def _labeler(self, change):
        """A command that applies `change` to an item and a label."""

        def run(request):
            label = required_label(request["label"])
            change(self._present_item(request["item"]), label)
            return {}

        return run

    def _blocking(self, change):
        """A command that applies `change` to an item and its `blocker`."""

        def run(request):
            item = self._items.get(request["item"])
            blocker = self._items.get(request["blocker"])
            require_present(item, blocker)
            change(item, blocker)
            return {}

        return run

    def _watcher(self, change):
        """A command that applies `change` to a `user` and an item."""

        def run(request):
            user = required_text(request["user"])
            item = self._items.get(request["item"])
            self._users.require(user)
            item.require_present()
            change(self._watching, user, item.item)
            return {}

        return run

    def _read_inbox(self, request):
        user = required_text(request["user"])
        self._users.require(user)
        return {"notices": self._watching.notices(user)}

    def _optional_item(self, number):
        """The item with that number, or None for no item."""
        return None if number is None else self._items.get(number)

    def _present_item(self, number):
        """The item with that number, refused if it is archived."""
        item = self._items.get(number)
        item.require_present()
        return item

    def _create(self, request):
        title = required_text(request["title"])
        whole = self._optional_item(request.get("parent"))
        if whole is not None:
            whole.require_reopenable()  # before a number is used up
        item = self._items.add(title)
        item.move_under(whole)
        return {"item": item.item}

    def _set_parent(self, request):
        item = self._items.get(request["item"])
        whole = self._optional_item(request["parent"])
        require_present(item, whole)
        return {"before": item.move_under(whole)}

    def _edit(self, request):
        title = required_text(request["title"])
        self._present_item(request["item"]).replace("title", title)
        return {}

    def _rename_label(self, request):
        old = required_label(request["label"])
        new = required_label(request["name"])
        for item in self._items.all():  # archived ones stay as they are
            item.rename_label(old, new)
        return {}

    def _add_user(self, request):
        self._users.add(required_text(request["user"]))
        return {}

    def _remove_user(self, request):
        user = required_text(request["user"])
        self._users.remove(user)
        for item in self._items.all():  # archived ones stay as they are
            if item.assignee == user:
                item.replace("assignee", None)
        self._watching.forget(user)
        return {}

    def _set_role(self, request):
        role = required_role(request["role"])
        user = required_text(request["user"])
        return {"before": self._users.set_role(user, role)}

    def _set_limit(self, request):
        limit = optional_limit(request["limit"])
        user = required_text(request["user"])
        return {"before": self._users.set_limit(user, limit)}

    def _protect(self, request):
        self._protected = required_switch(request["on"])
        return {}

    def _assign(self, request):
        user = optional_name(request["user"])
        item = self._items.get(request["item"])
        self._require_known(user)
        item.require_present()
        item.replace("assignee", user)
        return {}

    def _require_known(self, user):
        """Refuses a name that no user has; None, for nobody, is fine."""
        if user is not None:
            self._users.require(user)

    def _add_sprint(self, request):
        name = required_text(request["sprint"])
        self._sprints.add(name, required_hours(request["capacity"]))
        return {}

    def _plan(self, request):
        sprint = optional_name(request["sprint"])
        item = self._items.get(request["item"])
        self._require_open_sprint(sprint)
        item.require_present()
        item.replace("sprint", sprint)
        return {}

    def _require_open_sprint(self, name):
        """Refuses an unknown or closed sprint; None, for no sprint, is fine."""
        if name is not None:
            self._sprints.require(name)

    def _close_sprint(self, request):
        name = required_text(request["sprint"])
        into = optional_name(request["into"])
        if name == into:
            raise Refused("bad_value")
        self._sprints.require(name)
        self._require_open_sprint(into)
        for item in self._items.planned(name):
            if item.state != DONE:
                item.replace("sprint", into)
        self._sprints.close(name)
        return {}

    def _read_sprint(self, request):
        name = required_text(request["sprint"])
        self._sprints.require_known(name)
        items = self._items.planned(name)
        done = sum(item.state == DONE for item in items)
        return {
            "items": listing(items),
            "hours": hours(items),
            "progress": percentage(done, len(items)),
        }

    def _load(self, request):
        user = required_text(request["user"])
        is_theirs = self._is_assigned_to(user)
        items = self._items.all()
        theirs = [item for item in items if is_theirs(item)]
        return {
            "hours": hours(theirs),
            "count": sum(item.state != DONE for item in theirs),
            "share": percentage(hours(theirs), hours(items)),
        }

    def _show(self, request):
        return self._items.get(request["item"]).fields()

    def _start(self, request):
        self._present_item(request["item"]).move((OPEN,), DOING)
        return {}

    def _close(self, request):
        self._present_item(request["item"]).move((OPEN, DOING), DONE)
        return {}

    def _reopen(self, request):
        self._present_item(request["item"]).move((DONE,), OPEN)
        return {}

    def _archive(self, request):
        self._items.get(request["item"]).archive()
        return {}

    def _unarchive(self, request):
        self._items.get(request["item"]).unarchive()
        return {}

    def _merge(self, request):
        if request["item"] == request["into"]:
            raise Refused("bad_value")
        item = self._items.get(request["item"])
        item.merge_into(self._items.get(request["into"]))
        return {}

    def _bulk(self, request):
        numbers = required_list(request["items"])
        change = required_change(request["change"])
        with self._all_or_nothing():
            for number in numbers:
                self._run_for(number, change, request.get("by"))
        return {}

    def _run_for(self, number, change, by):
        """Gives `change` for one item; a refusal names that item."""
        try:
            self._run({**change, "item": number, "by": by})
        except Refused as refusal:
            raise Refused(refusal.code, number) from refusal

    def _read_journal(self, request):
        item = self._items.get(request["item"])
        return {"entries": self._journal.entries(item.item)}

    def _list(self, request):
        return self._matching(request, {"state": is_in_state})

    def _search(self, request):
        # assignee stands last: bad_value in the others wins over unknown_user
        return self._matching(request, {
            "text": title_contains,
            "label": has_label,
            "state": is_in_state,
            "assignee": self._is_assigned_to,
        })

    def _matching(self, request, conditions):
        """The items that meet each of the `conditions` named in the request.

        `conditions` maps a name in the request to what turns its value into
        a test for one item. All values are read before any item is tested.
        """
        tests = [condition(request[name])
                 for name, condition in conditions.items() if name in request]
        items = [item for item in self._items.all()
                 if all(test(item) for test in tests)]
        return {"items": listing(items)}

    def _is_assigned_to(self, name):
        user = optional_name(name)
        self._require_known(user)
        return lambda item: item.assignee == user
