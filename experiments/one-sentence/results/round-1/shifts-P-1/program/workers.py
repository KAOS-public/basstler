"""The workers: named by lines of the text, or numbered.

The named workers of a text are a list in the order of their lines; it is empty
if the text names none, and then the workers are numbered from 1. Only named
workers can have skills. A numbered worker is called by their number, written
without leading zeros.
"""

from dataclasses import dataclass

from faults import Fault
from names import check_name, name_key, name_keys

WORKER_DIRECTIVE = "@worker"


@dataclass(frozen=True)
class Worker:
    label: str | int  # the name as its line spells it, or the number
    skills: frozenset[str] = frozenset()  # their keys

    @property
    def key(self):
        """Return the key of the name that a job may call the worker by."""
        return name_key(str(self.label))

    def can_do(self, demand):
        """Tell whether the worker may and can do a job with this demand."""
        may = demand.worker is None or demand.worker == self.key
        return may and demand.needs <= self.skills


def add_worker(words, workers):
    """Add the worker that the words after the directive introduce.

    The words are checked from left to right. The workers map the key of each name
    to its worker.
    """
    if not words:
        raise Fault("no name")
    name, *skills = words
    check_name(name)
    if name_key(name) in workers:
        raise Fault(f"duplicate worker {name}")
    for skill in skills:
        check_name(skill)
    workers[name_key(name)] = Worker(name, name_keys(skills))


def all_workers(named, asked):
    """Return the workers there are, in their order.

    Asked is the number of --workers, or None. Of named workers, only that many
    of the first are there.
    """
    # Without a named worker or a number asked for, one worker does it all.
    return named[:asked] or [Worker(number) for number in range(1, (asked or 1) + 1)]


def check_known_workers(jobs, workers):
    """Refuse a job that is for a worker who is not there."""
    keys = {worker.key for worker in workers}
    for job in jobs:
        wanted = job.demand().worker
        if wanted is not None and wanted not in keys:
            raise Fault(f"unknown worker {job.on}")


def check_able_workers(jobs, workers):
    """Refuse a job that none of the workers can do."""
    for job in jobs:
        demand = job.demand()
        if not any(worker.can_do(demand) for worker in workers):
            raise Fault(f"no worker can do {job.name}")
