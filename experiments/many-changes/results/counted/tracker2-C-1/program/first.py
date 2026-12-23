"""The field `first`, which cuts the list in an answer down to its first entries."""

from items import Refused


def wanted_count(command):
    """How many entries to answer with, or None for all of them."""
    if "first" not in command:
        return None
    count = command["first"]
    if type(count) is not int or count < 1:  # `true` is no number here
        raise Refused("bad_value")
    return count


def with_first(handler, listed):
    """The handler, answering with only the first entries of its list `listed` when asked to."""
    def handle(items, command):
        count = wanted_count(command)
        answer = handler(items, command)
        return {**answer, listed: answer[listed][:count]}
    return handle
