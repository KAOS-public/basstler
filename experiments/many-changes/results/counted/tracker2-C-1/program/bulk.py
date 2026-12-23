"""The command `bulk`, which gives one command for several items."""

from items import Refused


def wanted_numbers(command):
    numbers = command.get("items")
    if not isinstance(numbers, list) or any(type(number) is not int for number in numbers):  # `true` is no number here
        raise Refused("bad_value")
    return numbers


def wanted_change(command, changes):
    """The command to give for each item and its handler; `changes` has the handler of each command that may be given."""
    change = command.get("change")
    name = change.get("do") if isinstance(change, dict) else None
    if not isinstance(name, str) or name not in changes:
        raise Refused("bad_value")
    return changes[name], change


def bulk_of(changes):
    """The handler of `bulk` over the commands in `changes`."""
    def bulk(items, command):
        numbers = wanted_numbers(command)
        handler, change = wanted_change(command, changes)
        items.change_each(handler, change, numbers)
        return {}
    return bulk
