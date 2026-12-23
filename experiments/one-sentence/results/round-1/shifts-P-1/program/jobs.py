"""Jobs and how each is read from the words of its line."""

from dataclasses import dataclass

from faults import Fault
from names import check_name, name_key
from settings import add_setting, is_setting
from times import parse_minutes

LONGEST_LENGTH = 99999  # minutes
DEFAULT_PRIORITY = 5
DEFAULT_AFTER = 0  # the start of the plan


@dataclass(frozen=True)
class Demand:
    """What a job asks of the worker who does it."""

    needs: frozenset[str]  # the keys of the skills that the worker must have
    worker: str | None  # the key of the only worker who may do it, if set


@dataclass(frozen=True)
class Job:
    name: str  # as spelled on its own line, also in dependencies
    length: int
    dependencies: tuple[str, ...]  # each once, in the order of the line
    priority: int  # the higher, the sooner its turn
    after: int | None  # the minute before which it must not start, if set
    due: int | None  # the minute by which it should have ended, if any
    needs: frozenset[str]  # the keys of the skills that its worker must have
    on: str | None  # the only worker who may do it, as written, if set

    def demand(self):
        worker = None if self.on is None else name_key(self.on)
        return Demand(self.needs, worker)

    def earliest_start(self):
        """Return the first minute at which its after time lets it start."""
        return DEFAULT_AFTER if self.after is None else self.after

    def minutes_late(self, end):
        """Return how long after its due time the job ends; 0 if not late."""
        return 0 if self.due is None else max(end - self.due, 0)


def parse_length(word):
    """Return the minutes of a job that the word gives as its length."""
    try:
        minutes = parse_minutes(word)
    except ValueError as error:
        raise Fault(f"bad length {word}") from error
    if not 1 <= minutes <= LONGEST_LENGTH:
        raise Fault(f"bad length {word}")
    return minutes


def resolve_dependency(word, spellings):
    """Return the name of the job that the word means, as its line spells it."""
    check_name(word)
    key = name_key(word)
    if key not in spellings:
        raise Fault(f"unknown job {word}")
    return spellings[key]


def parse_dependencies_and_settings(words, spellings):
    """Return the dependencies and the settings that the words stand for."""
    dependencies = []
    settings = {}
    for word in words:
        if is_setting(word):
            add_setting(word, settings)
        else:
            dependencies.append(resolve_dependency(word, spellings))
    return tuple(dict.fromkeys(dependencies)), settings


def parse_job(words, earlier_keys, spellings):
    """Return the job of one line, checking its words from left to right."""
    name, *rest = words
    check_name(name)
    if name_key(name) in earlier_keys:
        raise Fault(f"duplicate job {name}")
    if not rest:
        raise Fault("no length")
    length_word, *others = rest
    length = parse_length(length_word)
    dependencies, settings = parse_dependencies_and_settings(others, spellings)
    priority = settings.get("prio", DEFAULT_PRIORITY)
    after = settings.get("after")
    due = settings.get("due")
    needs = settings.get("needs", frozenset())
    on = settings.get("on")
    return Job(name, length, dependencies, priority, after, due, needs, on)
