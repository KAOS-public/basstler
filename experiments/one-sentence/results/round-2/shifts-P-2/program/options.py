"""What may follow the command: the options and, for some, a job's name."""

from digits import parse_positive
from faults import Fault
from jobs import read_length
from times import parse_time_of_day


def parse_workers(word):
    return parse_positive(word, 2)


# Each option with the reader of its value, which returns None for a bad one.
VALUE_PARSERS = {
    "--workers": parse_workers,
    "--clock": parse_time_of_day,
    "--step": read_length,
}


def check_option(word, given):
    if word not in VALUE_PARSERS:
        raise Fault(f"unknown option {word}")
    if word in given:
        raise Fault(f"repeated option {word}")


def parse_value(option, word):
    """The word is None if the arguments ended at the option."""
    if word is None:
        raise Fault(f"missing value for {option}")
    value = VALUE_PARSERS[option](word)
    if value is None:
        raise Fault(f"bad value for {option}")
    return value


def parse_options(arguments, takes_job):
    """Return the options and the job's name, which is None if not taken.

    Read from left to right, so the leftmost fault is raised. Only that the
    name is missing is known, and raised, at the end.
    """
    options = {}
    job_word = None
    rest = iter(arguments)
    for word in rest:
        if word.startswith("--"):
            check_option(word, options)
            # What follows an option is its value, even if it looks like one.
            options[word] = parse_value(word, next(rest, None))
        elif takes_job and job_word is None:
            job_word = word
        else:
            raise Fault(f"unexpected argument {word}")
    if takes_job and job_word is None:
        raise Fault("no job given")
    return options, job_word
