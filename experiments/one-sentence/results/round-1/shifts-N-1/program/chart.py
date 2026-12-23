"""The output of `chart`: a line of characters over time for each worker."""

from plan import last_end
from times import format_point

DEFAULT_STEP = 15  # minutes per character
JOB, PAUSE, IDLE = "#", "=", "."


def step_count(minutes, step):
    """The number of steps that cover this many minutes, the last one in part."""
    return -(-minutes // step)


def mark(row, mark_as, item, step, end):
    """Mark each step that holds some part of the slot or pause before `end`."""
    if item.start >= end:
        return
    first = item.start // step
    after_last = step_count(min(item.end, end), step)
    row[first:after_last] = mark_as * (after_last - first)


def draw_row(slots, pauses, step, end):
    """One character for each step from minute 0 to `end`.

    `slots` are those of one worker. A job goes before a pause in the same step.
    """
    row = [IDLE] * step_count(end, step)
    for pause in pauses:
        mark(row, PAUSE, pause, step, end)
    for slot in slots:
        mark(row, JOB, slot, step, end)
    return "".join(row)


def draw_rows(slots, worker_names, pauses, step):
    """The line of each worker, in their order. None for a plan without jobs."""
    if not slots:
        return []
    end = last_end(slots)
    width = max(map(len, worker_names))
    by_worker = {number: [] for number in range(1, len(worker_names) + 1)}
    for slot in slots:
        by_worker[slot.worker].append(slot)
    return [
        f"{name:<{width}} {draw_row(by_worker[number], pauses, step, end)}"
        for number, name in enumerate(worker_names, start=1)
    ]


def format_chart(slots, worker_names, pauses=(), step=None, clock=None):
    """The line on the time shown, then a line for each worker.

    `step` is the number of minutes per character, or None for the default.
    """
    step = step or DEFAULT_STEP
    start, end = (format_point(minute, clock) for minute in (0, last_end(slots)))
    lines = [f"from {start} to {end} step {step}"]
    lines += draw_rows(slots, worker_names, pauses, step)
    return "".join(f"{line}\n" for line in lines)
