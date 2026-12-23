"""The command chart: drawing what each worker does, one character per step."""
from clock import show_time
from pauses import Breaks
from schedule import plan

JOB = "#"
PAUSE = "="
IDLE = "."


def format_chart(jobs, crew, pauses, options):
    entries = list(plan(jobs, crew.workers, pauses))
    last_end = max((end for _, end, _, _ in entries), default=0)
    first_line = (f"from {show_time(0, options.clock)} "
                  f"to {show_time(last_end, options.clock)} "
                  f"step {options.step}\n")  # a length, so the clock does not apply
    if not entries:
        return first_line
    return first_line + format_rows(entries, crew.workers, pauses,
                                    options.step, last_end)


def format_rows(entries, workers, pauses, step, last_end):
    """Return one line per worker, which shows the steps from 0 to last_end."""
    background = [IDLE] * steps_up_to(last_end, step)
    for start, end in Breaks(pauses).stretches():
        # The last step is cut off: what comes from last_end on does not count.
        mark(background, start, min(end, last_end), step, PAUSE)
    rows = [background.copy() for _ in workers]
    # A job goes over a pause that shares a step with it.
    for start, end, _, worker in entries:
        mark(rows[worker - 1], start, end, step, JOB)
    width = max(len(worker.name) for worker in workers)
    return "".join(f"{worker.name.ljust(width)} {''.join(row)}\n"
                   for worker, row in zip(workers, rows))


def mark(row, start, end, step, sign):
    """Put sign on every step of row that the time from start to end has part in.

    Nothing is marked if end is not after start.
    """
    if start < end:
        first, stop = start // step, steps_up_to(end, step)
        row[first:stop] = [sign] * (stop - first)


def steps_up_to(time, step):
    """Return how many steps it takes from minute 0 to cover time."""
    return -(-time // step)  # rounded up
