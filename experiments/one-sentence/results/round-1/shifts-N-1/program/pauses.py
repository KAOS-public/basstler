"""Pauses: times during which no worker does a job."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Pause:
    start: int  # the minute it begins
    length: int  # minutes

    @property
    def end(self):
        return self.start + self.length

    def overlaps(self, start, end):
        """Whether any part of the time from `start` to `end` is in the pause.

        Merely touching it, at either side, is no overlap.
        """
        return start < self.end and self.start < end
