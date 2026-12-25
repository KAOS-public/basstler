"""The command line: a command, followed by options and their values.

A command about one job also takes its name, before, between or after the
options.
"""

import re

from clock import parse_clock
from durations import parse_length

WORKER_COUNT = re.compile(r"[0-9]{1,2}")


class ArgumentFault(Exception):
    """A fault in the arguments."""


def parse_worker_count(word):
    """Return the number from 1 to 99 that the word is, or None."""
    if not WORKER_COUNT.fullmatch(word):
        return None
    return int(word) or None


# Each option turns its value into what it means, or None if the value is bad.
OPTIONS = {
    "--workers": parse_worker_count,
    "--clock": parse_clock,
    "--step": parse_length,
}


def check_command(arguments, commands):
    if not arguments:
        raise ArgumentFault("no command")
    if arguments[0] not in commands:
        raise ArgumentFault(f"unknown command {arguments[0]}")
    return arguments[0]


def check_option(word, given):
    if not word.startswith("--"):
        raise ArgumentFault(f"unexpected argument {word}")
    if word not in OPTIONS:
        raise ArgumentFault(f"unknown option {word}")
    if word in given:
        raise ArgumentFault(f"repeated option {word}")
    return word


def parse_value(option, word):
    """Parse the word after the option; it is None if there is none."""
    if word is None:
        raise ArgumentFault(f"missing value for {option}")
    value = OPTIONS[option](word)
    if value is None:
        raise ArgumentFault(f"bad value for {option}")
    return value


def parse_words(words, takes_job):
    """Return the job names and the value of each option given.

    There is one job name if the command takes a job, else none. The
    leftmost fault is raised, and a missing job name only after all others.
    """
    jobs = []
    options = {}
    remaining = iter(words)
    for word in remaining:
        if takes_job and not jobs and not word.startswith("--"):
            jobs.append(word)
        else:
            option = check_option(word, options)
            options[option] = parse_value(option, next(remaining, None))
    if takes_job and not jobs:
        raise ArgumentFault("no job given")
    return jobs, options


def parse_command_line(arguments, commands, job_commands):
    """Return the command, the job names it takes and the options."""
    command = check_command(arguments, commands)
    return command, *parse_words(arguments[1:], command in job_commands)
