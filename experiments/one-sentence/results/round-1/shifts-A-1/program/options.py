"""Reading the arguments that stand after the command."""
import re
from dataclasses import dataclass

from clock import parse_clock
from durations import parse_minutes_within

WORKERS = re.compile(r"[0-9]{1,2}")
LONGEST_STEP = 99999  # minutes


@dataclass(frozen=True)
class Options:
    workers: int | None = None  # None if the option is not given
    clock: int | None = None  # time of day at minute 0, after midnight
    job: str | None = None  # the job name, as given
    step: int = 15  # minutes per character of the chart


def parse_workers(word):
    if not WORKERS.fullmatch(word) or int(word) == 0:
        raise ValueError
    return int(word)


def parse_step(word):
    return parse_minutes_within(word, 1, LONGEST_STEP)


# Each option sets one field of Options, to what its parser makes of the value.
# These are the options of every command:
OPTIONS = {
    "--workers": ("workers", parse_workers),
    "--clock": ("clock", parse_clock),
}
# and these are the ones only chart has:
CHART_OPTIONS = {
    "--step": ("step", parse_step),
}


def parse_options(arguments, takes_job=False, own_options=()):
    """Check the arguments from left to right, so the first fault raises.

    With takes_job, one argument that is no option or value of one names a job.
    A missing name is reported after all other faults.
    own_options are those the command has beyond the ones every command has.
    """
    options = OPTIONS | dict(own_options)
    values = {}
    words = iter(arguments)
    for word in words:
        if takes_job and "job" not in values and not word.startswith("--"):
            values["job"] = word
            continue
        field, parser = find_option(word, options)
        if field in values:
            raise ValueError(f"repeated option {word}")
        # The next argument is the value, whatever it looks like.
        values[field] = parse_value(word, parser, next(words, None))
    if takes_job and "job" not in values:
        raise ValueError("no job given")
    return Options(**values)


def find_option(word, options):
    if not word.startswith("--"):
        raise ValueError(f"unexpected argument {word}")
    if word not in options:
        raise ValueError(f"unknown option {word}")
    return options[word]


def parse_value(option, parser, word):
    if word is None:
        raise ValueError(f"missing value for {option}")
    try:
        return parser(word)
    except ValueError:
        raise ValueError(f"bad value for {option}") from None
