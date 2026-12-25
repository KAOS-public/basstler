"""Planning jobs for several workers."""

from bisect import insort
from dataclasses import dataclass
from graphlib import TopologicalSorter
from heapq import heappop, heappush

from critical import remaining_chains
from pauses import Calendar


@dataclass(frozen=True)
class PlannedJob:
    start: int
    end: int
    name: str
    worker: int
    due: int | None = None

    @property
    def minutes_late(self):
        """Return how long after its due time the job ends, or 0."""
        if self.due is None:
            return 0
        return max(0, self.end - self.due)


class JobQueue:
    """The jobs not yet finished, handing out those that can start.

    A job can start once its dependencies are finished and its earliest
    start has come. The queue learns the time from release. A job found too
    long for the time before the next pause is set aside until restore.
    """

    def __init__(self, jobs):
        self._jobs = jobs
        self._positions = {job.name: place for place, job in enumerate(jobs)}
        self._sorter = TopologicalSorter(
            {job.name: job.dependencies for job in jobs})
        self._sorter.prepare()
        self._chains = remaining_chains(jobs)
        self._held = []  # heap of (after, position): dependencies finished
        self._ready = {}  # demand on the worker: heap of turns, see _turn
        self._set_aside = []  # positions of ready jobs too long for now
        self._hold_unblocked()
        self.release(0)

    def _hold_unblocked(self):
        """Hold the jobs whose dependencies are now all finished."""
        for name in self._sorter.get_ready():
            position = self._positions[name]
            heappush(self._held, (self._jobs[position].after or 0, position))

    def release(self, minute):
        """Make ready the held jobs that may start at this minute."""
        while self._held and self._held[0][0] <= minute:
            _, position = heappop(self._held)
            self._make_ready(position)

    def _make_ready(self, position):
        demand = self._jobs[position].demand
        heappush(self._ready.setdefault(demand, []), self._turn(position))

    def restore(self):
        """Make ready again the jobs that were set aside."""
        for position in self._set_aside:
            self._make_ready(position)
        self._set_aside.clear()

    def next_release(self):
        """Return the minute the next held job may start, or None."""
        return self._held[0][0] if self._held else None

    def _turn(self, position):
        """Order by highest priority, longest remaining chain, then text."""
        job = self._jobs[position]
        return -job.priority, -self._chains[job.name], position

    def has_unfinished(self):
        return self._sorter.is_active()

    def take(self, can_be_done, room):
        """Hand out the ready job whose turn it is, or None.

        Jobs whose demand fails can_be_done are passed over, and so
        are jobs longer than the room, which must not grow until restore.
        """
        while (position := self._pop(can_be_done)) is not None:
            if self._jobs[position].length <= room:
                return self._jobs[position]
            self._set_aside.append(position)
        return None

    def _pop(self, can_be_done):
        """Remove the first ready job that can be done; return its position."""
        wanted = [demand for demand in self._ready if can_be_done(demand)]
        if not wanted:
            return None
        demand = min(wanted, key=lambda each: self._ready[each][0])
        *_, position = heappop(self._ready[demand])
        if not self._ready[demand]:
            del self._ready[demand]
        return position

    def finish(self, name):
        self._sorter.done(name)
        self._hold_unblocked()


class Schedule:
    """Who works on what, as the minutes pass."""

    def __init__(self, jobs, workers, pauses):
        self.minute = 0
        self._calendar = Calendar(pauses)
        self.queue = JobQueue(jobs)
        self._workers = workers  # worker number n stands at n - 1
        self._free = list(range(1, len(workers) + 1))  # sorted numbers
        self._running = []  # heap of (end, worker, name)

    def _first_free(self, demand):
        """Return the number of the first free worker who can, or None."""
        return next(
            (number for number in self._free
             if self._workers[number - 1].can_do(demand)),
            None)

    def start_jobs(self):
        """Give jobs to free workers, and return them in worker order."""
        started = []
        room = self._calendar.room(self.minute)
        while job := self.queue.take(self._first_free, room):
            end = self.minute + job.length
            worker = self._first_free(job.demand)
            self._free.remove(worker)
            heappush(self._running, (end, worker, job.name))
            started.append(
                PlannedJob(self.minute, end, job.name, worker, job.due))
        return sorted(started, key=lambda planned: planned.worker)

    def _next_minute(self, pause_end):
        """Return the next minute a job ends or is released, or pause_end."""
        minutes = [end for end, _, _ in self._running[:1]]
        for minute in (self.queue.next_release(), pause_end):
            if minute is not None:
                minutes.append(minute)
        return min(minutes)

    def advance(self):
        """Go to the next minute, finish the jobs ending, release those due."""
        pause_end = self._calendar.next_end(self.minute)
        self.minute = self._next_minute(pause_end)
        while self._running and self._running[0][0] == self.minute:
            _, worker, name = heappop(self._running)
            insort(self._free, worker)
            self.queue.finish(name)
        self.queue.release(self.minute)
        if self.minute == pause_end:
            self.queue.restore()


def plan(jobs, workers, pauses=()):
    """Return the planned jobs by start, then by worker.

    Each job must be one that some of the workers can do.
    """
    schedule = Schedule(jobs, workers, pauses)
    planned = []
    while schedule.queue.has_unfinished():
        planned += schedule.start_jobs()
        schedule.advance()
    return planned


def busy_minutes(planned, worker_count):
    """Map each worker, in their order, to the minutes spent on jobs."""
    busy = dict.fromkeys(range(1, worker_count + 1), 0)
    for job in planned:
        busy[job.worker] += job.end - job.start
    return busy
