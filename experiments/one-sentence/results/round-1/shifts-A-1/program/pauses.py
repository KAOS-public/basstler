"""Pauses: the times during which no job runs."""
import bisect
from dataclasses import dataclass


@dataclass(frozen=True)
class Pause:
    start: int
    length: int

    @property
    def end(self):
        return self.start + self.length


class Breaks:
    """All pauses taken together, however they overlap."""

    def __init__(self, pauses):
        # The stretches without work, apart from each other and ascending.
        self.starts = []
        self.ends = []
        for pause in sorted(pauses, key=lambda each: each.start):
            if self.ends and pause.start <= self.ends[-1]:
                self.ends[-1] = max(self.ends[-1], pause.end)
            else:
                self.starts.append(pause.start)
                self.ends.append(pause.end)

    def stretches(self):
        """Return start and end of each stretch without work, ascending."""
        return zip(self.starts, self.ends)

    def end_of_pause_in_way(self, start, length):
        """Return when the first pause that a job would run into is over.

        The job would start at start and take length. Return None if it can
        run without meeting a pause. Until the time returned, it can not.
        """
        i = bisect.bisect_right(self.ends, start)  # the first not yet over
        if i < len(self.ends) and self.starts[i] < start + length:
            return self.ends[i]
        return None
