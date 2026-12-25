"""The plan drawn with one row per worker and one character per step.

A step is marked if any part of it lies in a marked span of time. The last
step is cut off when the last job ends.
"""

from pauses import joined_spans
from summary import last_end

DEFAULT_STEP = 15  # in minutes
BUSY, PAUSED, IDLE = b"#", b"=", b"."


def mark_spans(row, spans, mark, step, end):
    """Mark the steps that the [start, end) spans have a part in."""
    for span_start, span_end in spans:
        cut_end = min(span_end, end)
        if span_start < cut_end:
            first = span_start // step
            after_last = (cut_end - 1) // step + 1
            row[first:after_last] = mark * (after_last - first)


def busy_spans(slots, workers):
    """Return the spans of the jobs of each worker, in their order."""
    spans = [[] for _ in range(workers)]
    for slot in slots:
        spans[slot.worker - 1].append((slot.start, slot.end))
    return spans


def worker_rows(slots, labels, pauses, step, end):
    """Yield the line of each worker."""
    steps = (end + step - 1) // step
    background = bytearray(IDLE) * steps
    # Joined, so that overlapping pauses are not marked over and over.
    mark_spans(background, joined_spans(pauses), PAUSED, step, end)
    width = max(len(str(label)) for label in labels)
    for label, spans in zip(labels, busy_spans(slots, len(labels))):
        row = background.copy()
        mark_spans(row, spans, BUSY, step, end)
        yield f"{label!s:<{width}} {row.decode()}"


def chart_lines(slots, labels, pauses, step, write_point):
    """Yield the lines. The labels are what the workers are called."""
    end = last_end(slots)
    yield f"from {write_point(0)} to {write_point(end)} step {step}"
    if slots:
        yield from worker_rows(slots, labels, pauses, step, end)
