"""Reading the command line: a command, then options with their values.

A command that takes a job also needs its name, anywhere among the options.
"""

import re
from dataclasses import dataclass

from jobs import LONGEST
from times import parse_clock, parse_time

WORKERS = re.compile(r"[0-9]{1,2}")


class ArgumentError(Exception):
    """The arguments do not say what to do."""


@dataclass(frozen=True)
class Options:
    workers: int | None = None  # None if --workers is not given
    clock: int | None = None  # the time of day of minute 0, if given
    step: int = 15  # the minutes per character of a chart
    job: str | None = None  # as written, for a command that takes a job


def parse_workers(word):
    """Return the number of workers, or None if the word is not one."""
    if not WORKERS.fullmatch(word) or int(word) == 0:
        return None
    return int(word)


def parse_step(word):
    """Return the minutes of a step, or None if the word does not give any."""
    step = parse_time(word)
    if step is None or not 1 <= step <= LONGEST:
        return None
    return step


# Each option names its field of Options and the parser of its value, which
# returns None for a bad value.
OPTIONS = {
    "--workers": ("workers", parse_workers),
    "--clock": ("clock", parse_clock),
    "--step": ("step", parse_step),
}


def parse_arguments(arguments, commands):
    """Return the command and its options, or raise the leftmost fault."""
    if not arguments:
        raise ArgumentError("no command")
    command, *rest = arguments
    if command not in commands:
        raise ArgumentError(f"unknown command {command}")
    return command, parse_options(rest, commands[command].takes_job)


def parse_options(words, takes_job):
    values = {}
    ahead = iter(words)
    for word in ahead:
        if word.startswith("--"):
            field, parse = find_option(word, values)
            values[field] = parse_value(word, next(ahead, None), parse)
        elif takes_job and "job" not in values:
            values["job"] = word
        else:
            raise ArgumentError(f"unexpected argument {word}")
    if takes_job and "job" not in values:
        raise ArgumentError("no job given")
    return Options(**values)


def find_option(word, values):
    """Return the entry of the option, which must not be among the values."""
    if word not in OPTIONS:
        raise ArgumentError(f"unknown option {word}")
    field, parse = OPTIONS[word]
    if field in values:
        raise ArgumentError(f"repeated option {word}")
    return field, parse


def parse_value(option, word, parse):
    """Return the value of the option; word is None if there is none."""
    if word is None:
        raise ArgumentError(f"missing value for {option}")
    value = parse(word)
    if value is None:
        raise ArgumentError(f"bad value for {option}")
    return value
