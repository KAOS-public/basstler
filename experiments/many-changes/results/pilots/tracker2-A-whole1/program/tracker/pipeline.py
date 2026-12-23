"""How one command is carried out: the checks in their order, then the work.

A command is declared with `@command(...)` on the function that does its work.
That function gets the store (a copy that may be changed) and the arguments,
in which item numbers are replaced by the items, and returns the fields of the
answer. The data handed in is never changed, so a refusal changes nothing.
"""
import copy
from dataclasses import dataclass, field

from . import rules, values
from .errors import refuse_if

COMMANDS = {}


@dataclass
class Command:
    run: object
    values: dict = field(default_factory=dict)  # field -> parser
    items: tuple = ()  # fields that name an item
    users: tuple = ()  # fields that name a user
    sprints: tuple = ()  # fields that name a sprint
    differ: tuple = ()  # two fields that must not be the same
    taken: object = None  # (store, args) -> the new name is in use
    check: object = None  # (store, args) -> refuses with wrong_state
    also_changes: object = None  # (store, args) -> further items it changes
    reads_only: bool = False
    open_to_guests: bool = False
    takes_archived: bool = False
    sees_closed_sprints: bool = False

    def apply(self, store, request):
        """Returns the store after the command and the answer's fields."""
        work = store if self.reads_only else copy.deepcopy(store)
        args = self._parse(request)
        self._resolve(work, args)
        self._check_archived(work, args)
        if self.check:
            self.check(work, args)
        answer = self.run(work, args)
        if self.reads_only:
            return store, cut(answer, args.get("first"))
        rules.enforce(store, work, self.takes_archived)
        return work, answer

    def _parsers(self):
        parsers = {name: as_given for name in self.items}
        parsers.update(self.values)
        for name in self.users + self.sprints + ("by",):
            parsers[name] = values.nullable(values.reference)
        if self.reads_only:
            parsers["first"] = values.whole(1)
        return parsers

    def _parse(self, request):
        args = {name: parse(request[name])
                for name, parse in self._parsers().items() if name in request}
        if self.differ:
            one, other = self.differ
            refuse_if(args[one] == args[other], "bad_value")
        return args

    def _resolve(self, store, args):
        for name in self.items:
            if args_name_something(args, name):
                refuse_if(args[name] not in store.items, "unknown_item")
                args[name] = store.items[args[name]]
        for name in self.users + ("by",):
            if args_name_something(args, name):
                refuse_if(args[name] not in store.users, "unknown_user")
        for name in self.sprints:
            if args_name_something(args, name):
                self._check_sprint(store, args[name])
        if self.taken:
            refuse_if(self.taken(store, args), "exists")

    def _check_sprint(self, store, name):
        sprint = store.sprints.get(name)
        hidden = sprint is None or (sprint.closed
                                    and not self.sees_closed_sprints)
        refuse_if(hidden, "unknown_sprint")

    def _check_archived(self, store, args):
        if self.reads_only or self.takes_archived:
            return
        named = [args[name] for name in self.items
                 if args_name_something(args, name)]
        if self.also_changes:
            named += self.also_changes(store, args)
        refuse_if(any(item.archived for item in named), "archived")


def as_given(value):
    """An item number: whether there is such an item is checked later."""
    return value


def args_name_something(args, name):
    return args.get(name) is not None


def cut(answer, first):
    """Shortens the lists of an answer to their first entries."""
    return {key: value[:first] if isinstance(value, list) else value
            for key, value in answer.items()}


def command(name, **spec):
    def register(run):
        COMMANDS[name] = Command(run, **spec)
        return run
    return register
