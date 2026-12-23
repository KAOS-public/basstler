"""The words that may follow a command: options, and for some a job's name.

The name may stand before, between or after the options. Each option is followed
by its value. A new option is added to OPTIONS, with the
function that turns its value into what it stands for, or raises ValueError.
Every command takes the COMMON_OPTIONS; any other option only those commands
that ask for it.
"""

import re

from faults import Fault
from jobs import parse_length
from times import parse_time_of_day

WORKERS = re.compile(r"[0-9]{1,2}")


def parse_workers(word):
    if not WORKERS.fullmatch(word) or int(word) == 0:
        raise ValueError(word)
    return int(word)


def parse_step(word):
    """Return the minutes of a step, which is written like a job's length."""
    try:
        return parse_length(word)
    except Fault as fault:
        # Here the value of the option is at fault, not a length in the text.
        raise ValueError(word) from fault


OPTIONS = {
    "--workers": parse_workers,
    "--clock": parse_time_of_day,
    "--step": parse_step,
}
COMMON_OPTIONS = ("--workers", "--clock")


def check_option(word, given, allowed):
    if not word.startswith("--"):
        raise Fault(f"unexpected argument {word}")
    if word not in allowed:
        raise Fault(f"unknown option {word}")
    if word in given:
        raise Fault(f"repeated option {word}")


def parse_value(option, word):
    """Return what the word after the option stands for; None is no word."""
    if word is None:
        raise Fault(f"missing value for {option}")
    try:
        return OPTIONS[option](word)
    except ValueError as error:
        raise Fault(f"bad value for {option}") from error


def parse_words(words, takes_job, allowed):
    """Return the options and the job's name, checking the words left to right.

    Allowed are the names of the options that the command takes. The options map
    each option given to its value. The name is None if the command takes no job.
    """
    options = {}
    job_word = None
    remaining = iter(words)
    for word in remaining:
        if takes_job and job_word is None and not word.startswith("--"):
            job_word = word
        else:
            check_option(word, options, allowed)
            # Whatever comes next is the value, even if it looks like an option.
            options[word] = parse_value(word, next(remaining, None))
    if takes_job and job_word is None:
        raise Fault("no job given")
    return options, job_word
