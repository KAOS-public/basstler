"""The totals of a plan."""

from planner import last_end
from times import format_point


def busy_minutes(slots, count):
    """Return how long each worker works, in the order of the workers."""
    busy = [0] * count
    for slot in slots:
        busy[slot.worker - 1] += slot.end - slot.start
    return busy


def summary_lines(slots, labels, clock):
    """Return the lines that sum up the slots, which hold one job each.

    The labels are what the workers are called, in the order of the workers.
    """
    end = last_end(slots)
    busy = busy_minutes(slots, len(labels))
    lines = [
        f"jobs {len(slots)}",
        f"end {format_point(end, clock)}",
        f"work {sum(busy)}",
    ]
    for label, minutes in zip(labels, busy):
        lines.append(f"worker {label} busy {minutes} idle {end - minutes}")
    lines.append(f"late {sum(1 for slot in slots if slot.late)}")
    return lines
