"""The arguments after the command: options and, for some commands, a job name.

Every command accepts all options. Each option has one value, the argument right
after it. A new option needs a field in `Options` and an entry in `OPTIONS`.
"""

import re
from dataclasses import dataclass

from faults import ArgumentFault
from times import read_length, read_time_of_day

WORKERS = re.compile(r"[0-9]{1,2}")


@dataclass(frozen=True)
class Options:
    """What the arguments give. None stands for what is not given."""

    workers: int | None = None
    clock: int | None = None  # the time of day at minute 0, since midnight
    job: str | None = None  # the job name, as written in the argument
    step: int | None = None  # minutes per character of `chart`


def read_workers(word):
    """The number of workers, or None if the word is not one."""
    if not WORKERS.fullmatch(word) or int(word) == 0:
        return None
    return int(word)


# For each option: its field in `Options` and the function reading its value,
# which returns None for a bad one.
OPTIONS = {
    "--workers": ("workers", read_workers),
    "--clock": ("clock", read_time_of_day),
    "--step": ("step", read_length),
}


def find_option(word, values):
    """The field and reader of the option `word`, not yet among the values."""
    if not word.startswith("--"):
        raise ArgumentFault(f"unexpected argument {word}")
    if word not in OPTIONS:
        raise ArgumentFault(f"unknown option {word}")
    field, read = OPTIONS[word]
    if field in values:
        raise ArgumentFault(f"repeated option {word}")
    return field, read


def read_value(option, read, word):
    """The value of the option. `word` is None if no argument follows it."""
    if word is None:
        raise ArgumentFault(f"missing value for {option}")
    value = read(word)
    if value is None:
        raise ArgumentFault(f"bad value for {option}")
    return value


def is_job_name(word, takes_job, values):
    """Whether `word` is the job name that the command still waits for."""
    return takes_job and "job" not in values and not word.startswith("--")


def read_options(arguments, takes_job=False):
    """What the arguments after the command give.

    `takes_job` says whether the command needs a job name: the first argument
    that is neither an option nor the value of one.

    Arguments are read from left to right, so the leftmost fault is raised; a
    missing job name stands after all of them.
    """
    values = {}
    rest = iter(arguments)
    for word in rest:
        if is_job_name(word, takes_job, values):
            values["job"] = word
        else:
            field, read = find_option(word, values)
            values[field] = read_value(word, read, next(rest, None))
    if takes_job and "job" not in values:
        raise ArgumentFault("no job given")
    return Options(**values)
