"""The length of a day and of a week, and the opening hours."""

from typing import NamedTuple

from spans import Span

MINUTES_PER_DAY = 1440
MINUTES_PER_WEEK = 7 * MINUTES_PER_DAY


def day_of(time):
    """Return the number of the day."""
    return time // MINUTES_PER_DAY


def week_of(time):
    """Return the number of the week; week 0 is day 0 to 6."""
    return time // MINUTES_PER_WEEK


class Hours(NamedTuple):
    """Opening hours of every day, in minutes from the beginning of the day."""

    open: int
    close: int

    def span_on(self, day):
        """Return the stretch of this day in which a room may be booked.

        `close` is at most the length of a day, so it never runs into the next
        day.
        """
        day_start = day * MINUTES_PER_DAY
        return Span(day_start + self.open, day_start + self.close)

    def holds(self, span):
        """Say whether the span lies within the hours of one day."""
        return self.span_on(day_of(span.start)).holds(span)


ALL_DAY = Hours(0, MINUTES_PER_DAY)
