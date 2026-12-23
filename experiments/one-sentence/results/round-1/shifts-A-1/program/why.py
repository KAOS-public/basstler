"""The command why: explaining when a job starts in the plan."""
from clock import show_time
from names import name_key
from schedule import plan


class UnknownJobError(Exception):
    """The text has no job of the name that the arguments give."""


def format_why(jobs, crew, pauses, options):
    job = find_job(jobs, options.job)
    start, ends = start_and_earlier_ends(job, jobs, crew, pauses)
    # What the job has to wait for, each as the words and the time of its line.
    waits = [(f"{name} ends", ends[name]) for name in job.dependencies]
    if job.earliest_start is not None:
        waits.append(("after", job.earliest_start))
    ready = max((time for _, time in waits), default=0)
    points = [("start", start), *waits, ("ready", ready)]
    lines = [f"{label} {show_time(time, options.clock)}\n" for label, time in points]
    lines.append(f"delay {start - ready}\n")  # a length, so the clock does not apply
    return "".join(lines)


def find_job(jobs, word):
    """Return the job that word names; raise UnknownJobError if there is none."""
    key = name_key(word)
    for job in jobs:
        if name_key(job.name) == key:
            return job
    raise UnknownJobError(f"unknown job {word}")


def start_and_earlier_ends(job, jobs, crew, pauses):
    """Return when job starts, and by name the ends of those planned before it.

    Its dependencies are among these.
    """
    ends = {}
    for start, end, planned, _ in plan(jobs, crew.workers, pauses):
        if planned.name == job.name:
            return start, ends
        ends[planned.name] = end
    raise AssertionError(f"{job.name} is not in the plan")
