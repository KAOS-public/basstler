"""The plan as a chart: a row for each worker, a character for each step.

The first step begins at minute 0, and the last one is cut off at the end of
the last job. A step is marked by what happens during some part of it.
"""

from pauses import merge
from planner import last_end
from times import format_point

DEFAULT_STEP = 15  # minutes
BUSY = b"#"
PAUSED = b"="
IDLE = b"."


def mark_steps(row, spans, mark, step):
    """Mark in the row each step of which a span takes up some part.

    A span has a start and an end and, like a pause, lasts up to but not
    including its end. The row holds one character for each step.
    """
    for span in spans:
        first = span.start // step
        # Rounded up, but a span may reach beyond the row.
        stop = min(-(-span.end // step), len(row))
        if first < stop:
            row[first:stop] = mark * (stop - first)


def slots_by_worker(slots, count):
    """Return the slots of each worker, in the order of the workers."""
    own = [[] for _ in range(count)]
    for slot in slots:
        own[slot.worker - 1].append(slot)
    return own


def rows(slots, count, pauses, step):
    """Yield the characters of each worker, in the order of the workers."""
    # Rounded up: the last step may be cut off.
    background = bytearray(IDLE) * -(-last_end(slots) // step)
    # Merged, so that no step is marked over and over.
    mark_steps(background, merge(pauses), PAUSED, step)
    for own in slots_by_worker(slots, count):
        row = background.copy()
        mark_steps(row, own, BUSY, step)
        yield row.decode("ascii")


def chart_lines(slots, labels, pauses, step, clock):
    """Yield the lines of the chart of the slots.

    The labels are what the workers are called, in the order of the workers.
    Without a slot, there is only the first line.
    """
    start = format_point(0, clock)
    end = format_point(last_end(slots), clock)
    yield f"from {start} to {end} step {step}"
    if not slots:
        return
    names = [str(label) for label in labels]
    width = max(map(len, names))
    for name, row in zip(names, rows(slots, len(names), pauses, step)):
        yield f"{name.ljust(width)} {row}"
