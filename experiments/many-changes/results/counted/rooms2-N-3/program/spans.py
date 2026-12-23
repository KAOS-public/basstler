"""Stretches of time."""

from typing import NamedTuple


class Span(NamedTuple):
    """The minutes from `start` up to, not including, `end`."""

    start: int
    end: int

    def holds(self, other):
        return self.start <= other.start and other.end <= self.end

    def overlaps(self, other):
        return self.start < other.end and other.start < self.end

    def widened(self, minutes):
        """Return the span that begins and ends so many minutes further out.

        What keeps that gap to this span may at most touch the widened one.
        """
        return Span(self.start - minutes, self.end + minutes)


def subtract(window, blocked):
    """Return the longest stretches of `window` that overlap no blocked span.

    They come earliest first. `blocked` may be in any order, overlap each other
    and reach beyond the window.
    """
    stretches = []
    free_from = window.start
    for span in sorted(blocked):
        stretches.append(Span(free_from, min(span.start, window.end)))
        free_from = max(free_from, span.end)
    stretches.append(Span(free_from, window.end))
    return [stretch for stretch in stretches if stretch.start < stretch.end]
