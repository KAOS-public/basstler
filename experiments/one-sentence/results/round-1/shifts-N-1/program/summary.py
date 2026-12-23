"""The totals of a plan."""

from plan import last_end
from times import format_point


def busy_minutes(slots, workers):
    """For each worker, in their order, the minutes spent on jobs."""
    busy = dict.fromkeys(range(1, workers + 1), 0)
    for slot in slots:
        busy[slot.worker] += slot.end - slot.start
    return busy


def count_late(slots):
    """The number of jobs that end after their due time."""
    return sum(slot.late_minutes > 0 for slot in slots)


def format_summary(slots, worker_names, clock=None):
    """The number of jobs, the end, the work, a line for each worker, the late jobs."""
    end = last_end(slots)
    busy = busy_minutes(slots, len(worker_names))
    lines = [
        f"jobs {len(slots)}",
        f"end {format_point(end, clock)}",
        f"work {sum(busy.values())}",
    ]
    lines += [
        f"worker {name} busy {minutes} idle {end - minutes}"
        for name, minutes in zip(worker_names, busy.values())
    ]
    lines.append(f"late {count_late(slots)}")
    return "".join(f"{line}\n" for line in lines)
