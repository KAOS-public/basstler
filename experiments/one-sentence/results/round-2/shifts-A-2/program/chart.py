"""The chart of a plan: a line per worker, a character per step of minutes.

# marks a step in which the worker is on a job, = another step with a pause
in it, and . any other.
"""

from pauses import merge


def paint(cells, stretches, step, mark):
    """Mark every step that one of the stretches covers some part of.

    The cells are the steps from minute 0 to the end of the chart. What a
    stretch covers beyond that end does not count.
    """
    for stretch in stretches:
        first = stretch.start // step
        past_last = min(-(-stretch.end // step), len(cells))
        cells[first:past_last] = mark * len(cells[first:past_last])


def chart_background(pauses, end, step):
    """Return the cells up to the end as they are for a worker with no job."""
    cells = ["."] * -(-end // step)
    # A pause starting at the end or later is not in the last, cut off step.
    paint(cells, [pause for pause in merge(pauses) if pause.start < end],
          step, ["="])
    return cells


def draw_rows(planned, workers, pauses, end, step):
    """Return the line of each worker, in their order.

    The planned jobs must end by the end, which is where the chart stops.
    """
    background = chart_background(pauses, end, step)
    if not background:
        return []
    jobs_of = [[] for _ in workers]
    for job in planned:
        jobs_of[job.worker - 1].append(job)
    width = max(len(str(worker.name)) for worker in workers)
    rows = []
    for worker, jobs in zip(workers, jobs_of):
        cells = background.copy()
        paint(cells, jobs, step, ["#"])
        rows.append(f"{worker.name!s:<{width}} {''.join(cells)}\n")
    return rows
