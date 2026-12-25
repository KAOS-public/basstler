"""Pauses, in which no job runs: the lines @pause <start> <length>."""

from bisect import bisect_right
from dataclasses import dataclass
from math import inf

from durations import parse_length, parse_point_in_time
from names import TextFault


@dataclass(frozen=True)
class Pause:
    start: int
    end: int


def parse_pause(words):
    """Return the pause, raising the leftmost fault."""
    if len(words) == 1:
        raise TextFault("no time")
    start = parse_point_in_time(words[1])
    if start is None:
        raise TextFault(f"bad time {words[1]}")
    if len(words) == 2:
        raise TextFault("no length")
    length = parse_length(words[2])
    if length is None:
        raise TextFault(f"bad length {words[2]}")
    if len(words) > 3:
        raise TextFault(f"unexpected word {words[3]}")
    return Pause(start, start + length)


def merge(pauses):
    """Return the stretches that the pauses cover, apart and in order."""
    merged = []
    for pause in sorted(pauses, key=lambda pause: pause.start):
        if merged and pause.start <= merged[-1].end:
            end = max(merged[-1].end, pause.end)
            merged[-1] = Pause(merged[-1].start, end)
        else:
            merged.append(pause)
    return merged


class Calendar:
    """Tells how the pauses lie ahead of a minute."""

    def __init__(self, pauses):
        self._stretches = merge(pauses)
        self._ends = [stretch.end for stretch in self._stretches]

    def _ahead(self, minute):
        """Return the stretch that is running or comes next, or None."""
        index = bisect_right(self._ends, minute)
        return self._stretches[index] if index < len(self._ends) else None

    def room(self, minute):
        """Return the longest job that may start at this minute."""
        stretch = self._ahead(minute)
        return inf if stretch is None else max(0, stretch.start - minute)

    def next_end(self, minute):
        """Return the next minute after this one that ends a pause, or None."""
        stretch = self._ahead(minute)
        return None if stretch is None else stretch.end
