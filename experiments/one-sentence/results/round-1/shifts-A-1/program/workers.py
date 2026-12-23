"""The workers: reading their lines, and settling who they are."""
from dataclasses import dataclass

from names import check_name, name_key, skill_keys


@dataclass(frozen=True)
class Demand:
    """What a job asks of the worker who does it."""

    skills: frozenset  # keys of the skills the worker must have
    worker: str | None  # key of the only worker who may do it, if only one may


@dataclass(frozen=True)
class Worker:
    name: str
    skills: frozenset = frozenset()  # keys of the skills

    def can_do(self, demand):
        """Tell whether the worker is one the demand allows and has the skills."""
        return (demand.worker in (None, name_key(self.name))
                and demand.skills <= self.skills)


@dataclass(frozen=True)
class Crew:
    workers: list  # in the order in which free workers get jobs
    shown_in_plan: bool  # whether plan lines name the worker


def add_worker(workers, words):
    """Add the worker of the words after @worker to workers, by name key.

    The words are checked from left to right, so the first fault raises.
    """
    if not words:
        raise ValueError("no name")
    name, *skills = words
    check_name(name)
    if name_key(name) in workers:
        raise ValueError(f"duplicate worker {name}")
    workers[name_key(name)] = Worker(name, skill_keys(skills))


def make_crew(named, count):
    """Return the crew of the workers named in the text, or else of numbered workers.

    count is what --workers says, None if it is not given. Of the workers named
    in the text, only the first count are there.
    """
    if named:
        # A slice up to None takes them all, as does one longer than the list.
        return Crew(named[:count], shown_in_plan=True)
    # Without the option there is one worker, and plan lines do not name it.
    numbers = range(1, (count or 1) + 1)
    workers = [Worker(str(number)) for number in numbers]
    return Crew(workers, shown_in_plan=count is not None)


def check_named_workers_exist(jobs, crew):
    """Raise ValueError for the first job that is on a worker the crew lacks."""
    keys = {name_key(worker.name) for worker in crew.workers}
    for job in jobs:
        if job.on is not None and job.demand.worker not in keys:
            raise ValueError(f"unknown worker {job.on}")


def check_all_can_be_done(jobs, crew):
    """Raise ValueError for the first job that none of the workers can do."""
    for job in jobs:
        if not any(worker.can_do(job.demand) for worker in crew.workers):
            raise ValueError(f"no worker can do {job.name}")
