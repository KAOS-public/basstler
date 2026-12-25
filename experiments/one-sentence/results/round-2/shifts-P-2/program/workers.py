"""The workers, their skills and the lines that introduce them by name."""

from dataclasses import dataclass

from faults import Fault
from names import check_name, name_key, name_keys


@dataclass(frozen=True)
class Worker:
    label: str | int  # what the output calls them: a name or a number
    skills: frozenset[str] = frozenset()  # keys

    @property
    def key(self):
        """What "on" settings are compared with."""
        return name_key(str(self.label))

    def can_do(self, job):
        return job.skills <= self.skills and job.on_key in (None, self.key)


def is_directive(word):
    """Tell whether a line that starts with this word is not a job."""
    return word.startswith("@")


def add_worker(words, workers):
    """Add the worker of the line to the workers by the key of their name.

    The words are read from left to right, so the leftmost fault is raised.
    """
    _, *rest = words
    if not rest:
        raise Fault("no name")
    name, *skills = rest
    check_name(name)
    if name_key(name) in workers:
        raise Fault(f"duplicate worker {name}")
    for skill in skills:
        check_name(skill)
    workers[name_key(name)] = Worker(name, name_keys(skills))


def check_all_workers_exist(jobs, workers):
    """Raise for the first job in the text that is on an unknown worker."""
    keys = {worker.key for worker in workers}
    for job in jobs:
        if job.on is not None and job.on_key not in keys:
            raise Fault(f"unknown worker {job.on}")


def check_all_jobs_can_be_done(jobs, workers):
    """Raise for the first job in the text that no worker can do."""
    by_key = {worker.key: worker for worker in workers}
    for job in jobs:
        allowed = workers if job.on is None else [by_key[job.on_key]]
        if not any(worker.can_do(job) for worker in allowed):
            raise Fault(f"no worker can do {job.name}")
