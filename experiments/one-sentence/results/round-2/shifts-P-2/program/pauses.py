"""The pauses, during which no job runs, and the lines that set them."""

from bisect import bisect_right
from dataclasses import dataclass
from math import inf

from faults import Fault
from jobs import parse_length
from settings import parse_point


@dataclass(frozen=True)
class Pause:
    start: int
    length: int

    @property
    def end(self):
        return self.start + self.length


def parse_start(word):
    start = parse_point(word)
    if start is None:
        raise Fault(f"bad time {word}")
    return start


def parse_pause(words):
    """Read the words from left to right, so the leftmost fault is raised."""
    _, *rest = words
    if not rest:
        raise Fault("no time")
    start = parse_start(rest[0])
    if len(rest) == 1:
        raise Fault("no length")
    length = parse_length(rest[1])
    if len(rest) > 2:
        raise Fault(f"unexpected word {rest[2]}")
    return Pause(start, length)


def joined_spans(pauses):
    """Return the paused time as [start, end] spans, apart and ascending."""
    spans = []
    for pause in sorted(pauses, key=lambda pause: pause.start):
        if spans and pause.start <= spans[-1][1]:
            spans[-1][1] = max(spans[-1][1], pause.end)
        else:
            spans.append([pause.start, pause.end])
    return spans


class Calendar:
    """Which time the pauses leave for the jobs."""

    def __init__(self, pauses):
        spans = joined_spans(pauses)
        self._starts = [start for start, _ in spans]
        self._ends = [end for _, end in spans]

    def room(self, clock):
        """Return how long a job starting at this minute may be at most."""
        at = bisect_right(self._ends, clock)
        if at == len(self._ends):
            return inf
        return max(0, self._starts[at] - clock)

    def next_end(self, clock):
        """Return when paused time ends next after this minute, or None."""
        at = bisect_right(self._ends, clock)
        return self._ends[at] if at < len(self._ends) else None
