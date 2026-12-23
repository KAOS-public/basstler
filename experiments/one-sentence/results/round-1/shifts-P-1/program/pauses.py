"""The pauses: times at which no worker works.

The pauses of a text are a list in the order of their lines. They may overlap.
A pause lasts from its start up to, but not including, its end.
"""

import bisect
import math
from dataclasses import dataclass

from faults import Fault
from jobs import parse_length
from settings import parse_point

PAUSE_DIRECTIVE = "@pause"


@dataclass(frozen=True)
class Pause:
    start: int
    end: int


def parse_start(word):
    """Return the point in time at which the word lets a pause start."""
    try:
        return parse_point(word)
    except ValueError as error:
        raise Fault(f"bad time {word}") from error


def add_pause(words, pauses):
    """Add the pause that the words after the directive give, left to right."""
    if not words:
        raise Fault("no time")
    start_word, *rest = words
    start = parse_start(start_word)
    if not rest:
        raise Fault("no length")
    length_word, *others = rest
    length = parse_length(length_word)
    if others:
        raise Fault(f"unexpected word {others[0]}")
    pauses.append(Pause(start, start + length))


def merge(pauses):
    """Return the same paused times as pauses apart from each other, in order."""
    merged = []
    for pause in sorted(pauses, key=lambda pause: pause.start):
        if merged and pause.start <= merged[-1].end:
            last = merged.pop()
            pause = Pause(last.start, max(last.end, pause.end))
        merged.append(pause)
    return merged


class Timetable:
    """When the pauses let work be done."""

    def __init__(self, pauses):
        self.pauses = merge(pauses)
        self.ends = [pause.end for pause in self.pauses]  # in rising order

    def next_pause(self, minute):
        """Return the first pause that is not over at this minute, or None."""
        place = bisect.bisect_right(self.ends, minute)
        return self.pauses[place] if place < len(self.pauses) else None

    def room(self, minute):
        """Return how long a job that starts at this minute may take."""
        pause = self.next_pause(minute)
        return math.inf if pause is None else max(pause.start - minute, 0)

    def next_end(self, minute):
        """Return when next after this minute a pause ends, or None."""
        pause = self.next_pause(minute)
        return None if pause is None else pause.end
