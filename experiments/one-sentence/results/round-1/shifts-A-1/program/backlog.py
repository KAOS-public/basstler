"""The dependencies between the jobs, and which jobs can start."""
import heapq
import math

from cycles import find_cycle


def check_no_cycle(jobs):
    """Raise ValueError if the dependencies form a cycle."""
    in_dependency_order(jobs)


def in_dependency_order(jobs):
    """Return the jobs, each after all its dependencies.

    Raise ValueError if the dependencies form a cycle.
    """
    # Any order of turns will do here.
    backlog = Backlog(jobs, dict.fromkeys((job.name for job in jobs), 0))
    order = []
    # At the end of time, no job is held back by its earliest start.
    while backlog.can_start(math.inf):
        job, _ = backlog.take(lambda demand: True)  # anyone will do here
        backlog.finish(job)
        order.append(job)
    if len(order) < len(jobs):
        raise ValueError(f"cycle {' '.join(cycle_in(jobs, backlog.dependents))}")
    return order


class Backlog:
    """The jobs not yet taken, and which of them can start."""

    def __init__(self, jobs, remaining_chains):
        """remaining_chains maps each name to what goes first among equals."""
        self.jobs = jobs
        self.remaining_chains = remaining_chains
        self.waiting = {job.name: len(job.dependencies) for job in jobs}
        self.dependents = dependents_by_name(jobs)
        # A job whose dependencies are done is held until its earliest start
        # has come, and is ready from then on. A ready job that is postponed
        # is held again.
        self.held = []  # heap of (time it is ready, position in the list)
        # Jobs with the same demand share a heap, so that those no free worker
        # can do are passed over at once. No heap here is empty.
        self.ready = {}  # by demand: heap of turn keys, see turn_key
        for i, job in enumerate(jobs):
            if not job.dependencies:
                self.hold_until_earliest_start(i)

    def can_start(self, time):
        """Tell whether a job can start at time; time must never go back."""
        while self.held and self.held[0][0] <= time:
            _, i = heapq.heappop(self.held)
            job = self.jobs[i]
            ready = self.ready.setdefault(job.demand, [])
            heapq.heappush(ready, self.turn_key(i))
        return bool(self.ready)

    def turn_key(self, i):
        """Return what the job at position i is ordered by; the least goes first."""
        job = self.jobs[i]
        return (-job.priority, -self.remaining_chains[job.name], i)

    def take(self, find_worker, postponed_to=lambda job: None):
        """Remove the job whose turn it is and return it with its worker.

        find_worker maps the demand of a job to who can take it now, or None.
        postponed_to maps a job to the later time it has to wait for, or None
        if it can start now. Among the jobs that can start and have such a
        worker, the one with the least turn key is taken. Those before it that
        have to wait are held until their time. Return None if there is no job
        to take.
        """
        while turn := self.next_turn(find_worker):
            (*_, i), demand, worker = turn
            self.remove_first(demand)
            later = postponed_to(self.jobs[i])
            if later is None:
                return self.jobs[i], worker
            self.hold(i, later)
        return None

    def next_turn(self, find_worker):
        """Return turn key, demand and worker of the job whose turn it is, or None."""
        turns = [(ready[0], demand, worker)
                 for demand, ready in self.ready.items()
                 if (worker := find_worker(demand)) is not None]
        return min(turns, default=None)  # positions differ, so no ties

    def remove_first(self, demand):
        heapq.heappop(self.ready[demand])
        if not self.ready[demand]:
            del self.ready[demand]

    def hold(self, i, time):
        heapq.heappush(self.held, (time, i))

    def hold_until_earliest_start(self, i):
        self.hold(i, self.jobs[i].earliest_start or 0)

    def finish(self, job):
        for i in self.dependents[job.name]:
            name = self.jobs[i].name
            self.waiting[name] -= 1
            if self.waiting[name] == 0:
                self.hold_until_earliest_start(i)


def cycle_in(jobs, dependents):
    return find_cycle(
        {job.name: job.dependencies for job in jobs},
        {name: [jobs[i].name for i in found] for name, found in dependents.items()},
    )


def dependents_by_name(jobs):
    """Map each name to the positions of the jobs that depend on it."""
    dependents = {job.name: [] for job in jobs}
    for i, job in enumerate(jobs):
        for name in job.dependencies:
            dependents[name].append(i)
    return dependents
