"""The jobs and how one is read from the words of its line."""

from dataclasses import dataclass
from functools import cached_property

from faults import Fault
from names import check_name, name_key
from settings import add_setting, is_setting
from times import parse_minutes

DEFAULT_PRIORITY = 5
MAX_LENGTH = 99999  # in minutes


@dataclass(frozen=True)
class Job:
    name: str
    length: int
    needs: tuple[str, ...]  # each once, in the order of its line
    priority: int  # the higher, the sooner its turn
    after: int | None  # the minute before which it must not start, if any
    due: int | None  # the minute by which it should have ended, if any
    skills: frozenset[str]  # keys of the skills its worker must have
    on: str | None = None  # the only worker who may do it, as written

    @cached_property
    def on_key(self):
        return None if self.on is None else name_key(self.on)

    @property
    def demands(self):
        """Jobs with equal demands can be done by the same workers."""
        return self.skills, self.on_key


def read_length(word):
    """Return the length in minutes, or None for a faulty word."""
    length = parse_minutes(word)
    if length is None or not 1 <= length <= MAX_LENGTH:
        return None
    return length


def parse_length(word):
    length = read_length(word)
    if length is None:
        raise Fault(f"bad length {word}")
    return length


def find_need(word, spellings):
    """Return the needed job's name as its own line spells it."""
    check_name(word)
    spelling = spellings.get(name_key(word))
    if spelling is None:
        raise Fault(f"unknown job {word}")
    return spelling


def parse_needs_and_settings(words, spellings):
    """Return the needed names and the settings, which may stand mixed."""
    needs = []
    settings = {}
    for word in words:
        if is_setting(word):
            add_setting(word, settings)
        else:
            needs.append(find_need(word, spellings))
    return tuple(dict.fromkeys(needs)), settings


def parse_job(words, earlier_keys, spellings):
    """Read the words from left to right, so the leftmost fault is raised."""
    name, *rest = words
    check_name(name)
    if name_key(name) in earlier_keys:
        raise Fault(f"duplicate job {name}")
    if not rest:
        raise Fault("no length")
    length_word, *other_words = rest
    length = parse_length(length_word)
    needs, settings = parse_needs_and_settings(other_words, spellings)
    priority = settings.get("prio", DEFAULT_PRIORITY)
    after = settings.get("after")
    due = settings.get("due")
    skills = settings.get("needs", frozenset())
    on = settings.get("on")
    return Job(name, length, needs, priority, after, due, skills, on)
