"""Drawing a plan as one row of characters per worker.

Each character stands for one step of time from minute 0 to the end of the
last job, where the last step is cut off.
"""

BUSY, PAUSED, IDLE = "#", "=", "."


def chart_rows(slots, workers, pauses, end, step):
    """Return the row of each of the workers, in their order.

    end is the point in time when the last of the slots ends.
    """
    without_jobs = [IDLE] * steps_up_to(end, step)
    for pause in pauses:
        mark(without_jobs, pause.start, min(pause.end, end), step, PAUSED)
    rows = [without_jobs.copy() for _ in range(workers)]
    # Jobs are marked after the pauses, as they go before them in a step.
    for slot in slots:
        mark(rows[slot.worker - 1], slot.start, slot.end, step, BUSY)
    return ["".join(row) for row in rows]


def steps_up_to(minute, step):
    """Return how many steps it takes to cover the time before the minute."""
    return (minute + step - 1) // step


def mark(row, start, end, step, sign):
    """Put the sign on each step of which some part is from start to end."""
    if start < end:
        first, behind = start // step, steps_up_to(end, step)
        row[first:behind] = [sign] * (behind - first)
