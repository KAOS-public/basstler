"""Why a job starts when it does: the output of `why`."""

from faults import ArgumentFault
from names import name_key
from times import format_point


def find_job(jobs, word):
    """The job named by the argument `word`."""
    key = name_key(word)
    for job in jobs:
        if name_key(job.name) == key:
            return job
    raise ArgumentFault(f"unknown job {word}")


def limits_of(job, slots):
    """What the job has to wait for: a label and a minute for each thing."""
    ends = {slot.name: slot.end for slot in slots}
    limits = [(f"{name} ends", ends[name]) for name in job.needs]
    if job.after is not None:
        limits.append(("after", job.after))
    return limits


def format_why(job, slots, clock=None):
    """When the job starts, what it waits for, and how long it still waits."""
    start = next(slot.start for slot in slots if slot.name == job.name)
    limits = limits_of(job, slots)
    ready = max((minute for _, minute in limits), default=0)
    points = [("start", start), *limits, ("ready", ready)]
    lines = [f"{label} {format_point(minute, clock)}" for label, minute in points]
    lines.append(f"delay {start - ready}")
    return "".join(f"{line}\n" for line in lines)
