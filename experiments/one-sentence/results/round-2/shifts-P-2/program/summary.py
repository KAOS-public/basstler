"""The totals of a plan."""


def busy_minutes(slots, workers):
    """Return the busy minutes of each worker, in their order."""
    busy = [0] * workers
    for slot in slots:
        busy[slot.worker - 1] += slot.job.length
    return busy


def late_jobs(slots):
    return sum(slot.late_minutes() > 0 for slot in slots)


def last_end(slots):
    """Return when the last job ends, or 0 if there is none."""
    return max((slot.end for slot in slots), default=0)


def summary_lines(slots, labels, write_point):
    """The labels are what the workers are called, in their order."""
    end = last_end(slots)
    busy = busy_minutes(slots, len(labels))
    lines = [
        f"jobs {len(slots)}",
        f"end {write_point(end)}",
        f"work {sum(busy)}",
    ]
    lines += [
        f"worker {label} busy {minutes} idle {end - minutes}"
        for label, minutes in zip(labels, busy)
    ]
    lines.append(f"late {late_jobs(slots)}")
    return lines
