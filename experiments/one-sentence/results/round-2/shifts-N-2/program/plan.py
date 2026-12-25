"""Planning the jobs for the workers."""

import heapq
from bisect import insort
from dataclasses import dataclass

from critical import remaining_chains
from pauses import Breaks


@dataclass(frozen=True)
class Slot:
    start: int
    end: int
    name: str
    worker: int  # its place in the workers' order, counted from 1
    due: int | None  # the minute by which the job should have ended, if given

    @property
    def minutes_late(self):
        """Return how long after its due time the job ends, 0 if not late."""
        if self.due is None:
            return 0
        return max(self.end - self.due, 0)


def plan_jobs(jobs, workers, pauses):
    """Return one slot per job, by start and then by worker.

    At every minute the jobs ending then are finished first. Then the jobs that
    can start have their turns, the one with the highest priority first, of
    equal ones that with the greatest remaining chain, of those still equal the
    first in the list. Each goes to the first free worker who can do it; if
    there is none, it waits. A job can start once its dependencies are
    finished and its earliest start has come. It does not get a turn if,
    started now, it would run during any part of a pause.

    The jobs must have no unknown dependencies and no circles, and for each
    there must be a worker who can do it.
    """
    open_jobs = OpenJobs(jobs)
    breaks = Breaks(pauses)
    free = list(range(1, len(workers) + 1))  # sorted
    running = []  # a heap of (end, worker, name)
    slots = []
    time = 0
    while time is not None:
        finish_jobs(time, open_jobs, free, running)
        open_jobs.admit(time, *breaks.ahead(time))
        started = start_jobs(time, workers, open_jobs, free, running)
        slots.extend(sorted(started, key=lambda slot: slot.worker))
        time = next_minute(open_jobs, running)
    return slots


def start_jobs(time, workers, open_jobs, free, running):
    """Give jobs that can start to free workers and yield their slots."""

    def first_able(job):
        return next((n for n in free if workers[n - 1].can_do(job)), None)

    while free and (found := open_jobs.take(first_able)):
        job, worker = found
        free.remove(worker)
        slot = Slot(time, time + job.length, job.name, worker, job.due)
        heapq.heappush(running, (slot.end, slot.worker, slot.name))
        yield slot


def finish_jobs(time, open_jobs, free, running):
    """Finish all jobs that end at this minute."""
    while running and running[0][0] == time:
        _, worker, name = heapq.heappop(running)
        insort(free, worker)
        open_jobs.finish(name)


def next_minute(open_jobs, running):
    """Return when a job next ends or may become ready, or None."""
    ends = [end for end, _, _ in running[:1]]
    return min(ends + open_jobs.next_starts(), default=None)


class OpenJobs:
    """The jobs not yet taken whose dependencies are all finished.

    They are early until admitted at their earliest start, then ready. A ready
    job too long for the time before the next pause is early again until the
    pause is over.
    """

    def __init__(self, jobs):
        self.jobs = jobs
        self.waiting = {job.name: len(job.dependencies) for job in jobs}
        self.dependents = positions_of_dependents(jobs)
        self.chains = remaining_chains(jobs)
        self.early = []  # a heap of (earliest start, position)
        self.room, self.resume = 0, None  # see Breaks.ahead; set by admit
        # Heaps of ranks, one for each of the jobs' demands: the same workers
        # can do all jobs of a heap, so only its first needs to be looked at.
        self.ready = {}
        for position, job in enumerate(jobs):
            if not job.dependencies:
                self.add(position)

    def add(self, position):
        """Take in a job whose dependencies are all finished."""
        earliest = self.jobs[position].earliest_start
        heapq.heappush(self.early, (earliest, position))

    def admit(self, time, room, resume):
        """Make ready the jobs whose earliest start has come.

        room and resume say what Breaks.ahead says about this minute.
        """
        self.room, self.resume = room, resume
        while self.early and self.early[0][0] <= time:
            _, position = heapq.heappop(self.early)
            queue = self.ready.setdefault(self.jobs[position].demands, [])
            heapq.heappush(queue, self.rank(position))

    def next_starts(self):
        """Return the next earliest start as a list, empty if there is none."""
        return [after for after, _ in self.early[:1]]

    def rank(self, position):
        """Return what orders the job's turn: the smaller, the sooner."""
        job = self.jobs[position]
        return (-job.priority, -self.chains[job.name], position)

    def take(self, choose_worker):
        """Remove the first ready job in turn that gets a worker.

        Return it with the worker, or None if no ready job gets one.
        choose_worker returns the worker for a job, or None if it has to wait.
        """
        for queue in self.ready.values():
            self.put_off_too_long(queue)
        queues = (queue for queue in self.ready.values() if queue)
        for queue in sorted(queues, key=lambda queue: queue[0]):
            *_, position = queue[0]
            job = self.jobs[position]
            worker = choose_worker(job)
            if worker is not None:
                heapq.heappop(queue)
                return job, worker
        return None

    def put_off_too_long(self, queue):
        """Put off the first jobs of the queue that do not fit before a pause.

        Time before the pause only gets shorter, so they cannot fit until it
        is over.
        """
        while queue and self.jobs[queue[0][-1]].length > self.room:
            *_, position = heapq.heappop(queue)
            heapq.heappush(self.early, (self.resume, position))

    def finish(self, name):
        """Note that the job is done, which may let others start."""
        for position in self.dependents[name]:
            dependent = self.jobs[position].name
            self.waiting[dependent] -= 1
            if self.waiting[dependent] == 0:
                self.add(position)


def positions_of_dependents(jobs):
    """Map each job name to the positions of the jobs that depend on it."""
    dependents = {job.name: [] for job in jobs}
    for position, job in enumerate(jobs):
        for dependency in job.dependencies:
            dependents[dependency].append(position)
    return dependents
