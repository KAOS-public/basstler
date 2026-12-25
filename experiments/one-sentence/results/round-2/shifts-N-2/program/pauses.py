"""The time that pauses leave for jobs."""

import math
from bisect import bisect_right


class Breaks:
    """The stretches in which all workers pause.

    Pauses that overlap or touch make one break, so that there is time for a
    job between any two breaks.
    """

    def __init__(self, pauses):
        self.starts, self.ends = [], []  # both sorted
        for pause in sorted(pauses, key=lambda pause: pause.start):
            if self.ends and pause.start <= self.ends[-1]:
                self.ends[-1] = max(self.ends[-1], pause.end)
            else:
                self.starts.append(pause.start)
                self.ends.append(pause.end)

    def ahead(self, time):
        """Return how long a job started now may be, and when that changes.

        The first is the minutes until the next break starts, 0 during one;
        the second is the end of that break. Without a break to come, they are
        infinity and None.
        """
        index = bisect_right(self.ends, time)
        if index == len(self.ends):
            return math.inf, None
        return max(self.starts[index] - time, 0), self.ends[index]
