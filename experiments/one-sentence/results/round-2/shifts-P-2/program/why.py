"""Why a job starts when it does."""

from faults import Fault
from names import name_key


def find_job(jobs, word):
    """Return the job that the word names, whatever its case."""
    key = name_key(word)
    job = next((job for job in jobs if name_key(job.name) == key), None)
    if job is None:
        raise Fault(f"unknown job {word}")
    return job


def awaited_points(job, slots):
    """Return what the job waits for, each as its label and point in time."""
    ends = {slot.job.name: slot.end for slot in slots}
    points = [(f"{need} ends", ends[need]) for need in job.needs]
    if job.after is not None:
        points.append(("after", job.after))
    return points


def why_lines(job, slots, write_point):
    """The slots are those of the whole plan."""
    start = next(slot.start for slot in slots if slot.job == job)
    points = awaited_points(job, slots)
    ready = max((point for _, point in points), default=0)
    lines = [f"start {write_point(start)}"]
    lines += [f"{label} {write_point(point)}" for label, point in points]
    lines.append(f"ready {write_point(ready)}")
    lines.append(f"delay {start - ready}")
    return lines
