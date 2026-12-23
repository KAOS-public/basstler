"""Lines that are not jobs: those whose first word starts with `@`.

`@worker <name> <skill> ...` introduces a worker, `@pause <start> <length>` sets
a pause for all workers.
"""

from faults import Fault
from names import check_name, name_key
from pauses import Pause
from times import read_length, read_point
from workers import Worker, skill_set


def is_directive(words):
    return words[0].startswith("@")


def add_directive(words, workers, pauses):
    """Put what a directive line introduces into `workers` or `pauses`.

    Both hold what the earlier lines introduced, in the order of the text:
    `workers` maps the key of each name to its `Worker`, `pauses` is a list.
    """
    directive, *arguments = words
    if directive == "@worker":
        add_worker(arguments, workers)
    elif directive == "@pause":
        pauses.append(read_pause(arguments))
    else:
        raise Fault(f"unknown directive {directive}")


def add_worker(words, workers):
    """Add the worker given by the words after `@worker`.

    The words are checked from left to right.
    """
    if not words:
        raise Fault("no name")
    name, *skills = words
    check_name(name)
    if name_key(name) in workers:
        raise Fault(f"duplicate worker {name}")
    for skill in skills:
        check_name(skill)
    workers[name_key(name)] = Worker(name, skill_set(skills))


def read_pause(words):
    """The pause given by the words after `@pause`.

    The words are checked from left to right.
    """
    if not words:
        raise Fault("no time")
    time, *rest = words
    start = read_point(time)
    if start is None:
        raise Fault(f"bad time {time}")
    if not rest:
        raise Fault("no length")
    length, *extra = rest
    minutes = read_length(length)
    if minutes is None:
        raise Fault(f"bad length {length}")
    if extra:
        raise Fault(f"unexpected word {extra[0]}")
    return Pause(start, minutes)
