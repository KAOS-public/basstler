"""Why a job starts when it does in the plan."""

from faults import Fault
from names import name_key
from times import format_point


def find_job(jobs, word):
    """Return the job that the word names."""
    key = name_key(word)
    for job in jobs:
        if name_key(job.name) == key:
            return job
    raise Fault(f"unknown job {word}")


def waits_of(job, slot_of):
    """Return what the job waits for, each as a label and a point in time."""
    waits = [(f"{name} ends", slot_of[name].end) for name in job.dependencies]
    if job.after is not None:
        waits.append(("after", job.after))
    return waits


def why_lines(job, slots, clock):
    """Return the lines that explain the start of the job in the slots."""
    slot_of = {slot.name: slot for slot in slots}
    start = slot_of[job.name].start
    waits = waits_of(job, slot_of)
    ready = max((minute for _, minute in waits), default=0)
    points = [("start", start), *waits, ("ready", ready)]
    lines = [f"{label} {format_point(minute, clock)}" for label, minute in points]
    # A number of minutes, not a point in time: the clock has no say in it.
    return [*lines, f"delay {start - ready}"]
