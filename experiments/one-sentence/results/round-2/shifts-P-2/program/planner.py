"""When each job is done."""

from bisect import insort
from dataclasses import dataclass
from heapq import heappop, heappush

from graph import followers_by_name, greatest_sums
from jobs import Job
from pauses import Calendar
from turns import TurnQueue


@dataclass(frozen=True)
class Slot:
    start: int
    end: int
    job: Job
    worker: int  # its place among the workers, counted from 1

    def late_minutes(self):
        """Return how long after its due time the job ends, or 0."""
        if self.job.due is None:
            return 0
        return max(0, self.end - self.job.due)


def turn_order(jobs, followers):
    """Return the positions of the jobs, the first to go first."""
    chains = greatest_sums(jobs, followers)

    def rank(position):
        job = jobs[position]
        return (-job.priority, -chains[job.name], position)

    return sorted(range(len(jobs)), key=rank)


def demand_queues(jobs, order):
    """Return an empty queue for the turns of the jobs of equal demands."""
    turns = {}
    for turn, position in enumerate(order):
        turns.setdefault(jobs[position].demands, []).append(turn)
    return {demands: TurnQueue(own) for demands, own in turns.items()}


class ReadyJobs:
    """The jobs that can start, handed out by priority.

    Among equal priorities, the one with the greatest remaining chain goes
    first: its own length plus the greatest sum of any chain of jobs that
    follows it. Among equal chains, the one standing first in the text does.
    A job whose needs are finished is held until its "after" minute is
    released.
    """

    def __init__(self, jobs):
        self._jobs = jobs
        self._followers = followers_by_name(jobs)
        self._missing = [len(job.needs) for job in jobs]
        self._held = []  # a heap of (after, position)
        # A job's turn is its place in the order in which all jobs would go.
        self._order = turn_order(jobs, self._followers)
        self._turns = {position: turn for turn, position in
                       enumerate(self._order)}
        # Queues of turns, one for each kind of demands, so that jobs waiting
        # for a certain worker are not looked at one by one.
        self._queues = demand_queues(jobs, self._order)
        # Those of the queues that are not empty, by the "on" key and then
        # by the skills, so that those of busy workers can be left alone.
        self._ready = {}
        for position, job in enumerate(jobs):
            if not job.needs:
                self._hold(position)

    def _hold(self, position):
        after = self._jobs[position].after or 0
        heappush(self._held, (after, position))

    def release(self, clock):
        """Make ready the held jobs that may start at this minute."""
        while self._held and self._held[0][0] <= clock:
            _, position = heappop(self._held)
            job = self._jobs[position]
            queue = self._queues[job.demands]
            queue.add(self._turns[position], job.length)
            self._ready.setdefault(job.on_key, {})[job.skills] = queue

    def next_release(self):
        """Return the earliest "after" of the held jobs, or None."""
        return self._held[0][0] if self._held else None

    def take(self, find_worker, room, free_keys):
        """Take and yield, in turn, the jobs that fit and find a worker.

        A job fits if it is no longer than room. Each is yielded with its
        worker, who must be occupied before the next one is asked for. The
        free keys are those of the free workers.
        """
        firsts = []  # a heap of (turn, queue), the first of each queue
        for queue in self._open_queues(free_keys):
            self._offer(firsts, queue, room)
        while firsts:
            turn, queue = heappop(firsts)
            job = self._jobs[self._order[turn]]
            worker = find_worker(job)
            # Without one the queue is dropped: its other jobs make the same
            # demands, and no worker gets free before the next minute.
            if worker is not None:
                self._remove(job, turn)
                self._offer(firsts, queue, room)
                yield job, worker

    def _open_queues(self, free_keys):
        """Return the ready queues whose jobs a free worker may be on."""
        queues = []
        for on_key in [None, *(self._ready.keys() & free_keys)]:
            queues += self._ready.get(on_key, {}).values()
        return queues

    def _offer(self, firsts, queue, room):
        turn = queue.first_fitting(room)
        if turn is not None:
            heappush(firsts, (turn, queue))

    def _remove(self, job, turn):
        queues = self._ready[job.on_key]
        queues[job.skills].remove(turn)
        if queues[job.skills].is_empty():
            del queues[job.skills]
        if not queues:
            del self._ready[job.on_key]

    def finish(self, job):
        for follower in self._followers[job.name]:
            self._missing[follower] -= 1
            if self._missing[follower] == 0:
                self._hold(follower)


class Crew:
    """The workers, known by their places, and which of them are free."""

    def __init__(self, workers):
        self._workers = workers
        self._free = list(range(1, len(workers) + 1))  # stays ascending
        self._places = {w.key: place for place, w in enumerate(workers, 1)}
        self.free_keys = set(self._places)  # the keys of the free workers

    def first_free(self, job):
        """Return the first free worker who can do the job, or None."""
        candidates = self._candidates(job)
        able = (w for w in candidates if self._workers[w - 1].can_do(job))
        return next(able, None)

    def _candidates(self, job):
        """Return the free workers that need to be looked at for the job."""
        if job.on is None:
            return self._free
        if job.on_key in self.free_keys:
            return [self._places[job.on_key]]
        return []

    def occupy(self, worker):
        self._free.remove(worker)
        self.free_keys.remove(self._workers[worker - 1].key)

    def free(self, worker):
        insort(self._free, worker)
        self.free_keys.add(self._workers[worker - 1].key)


def start_jobs(clock, room, ready, crew, running):
    """Give ready jobs that fit to free workers and return the new slots."""
    slots = []
    for job, worker in ready.take(crew.first_free, room, crew.free_keys):
        crew.occupy(worker)
        slot = Slot(clock, clock + job.length, job, worker)
        heappush(running, (slot.end, slot.worker, slot))
        slots.append(slot)
    return sorted(slots, key=lambda slot: slot.worker)


def finish_jobs(clock, ready, crew, running):
    """Finish all jobs that end at this minute."""
    while running and running[0][0] == clock:
        _, worker, slot = heappop(running)
        crew.free(worker)
        ready.finish(slot.job)


def next_minute(clock, ready, calendar, running):
    """Return the next minute at which a job may start, or None if none.

    That is when a job ends or is released, or when paused time ends.
    """
    minutes = [end for end, _, _ in running[:1]]
    minutes += [ready.next_release(), calendar.next_end(clock)]
    return min((m for m in minutes if m is not None), default=None)


def plan_slots(jobs, workers, pauses):
    """Return the slots by start and, within one start, by worker."""
    ready = ReadyJobs(jobs)
    crew = Crew(workers)
    calendar = Calendar(pauses)
    running = []  # a heap of (end, worker, slot)
    slots = []
    clock = 0
    while clock is not None:
        finish_jobs(clock, ready, crew, running)
        ready.release(clock)
        room = calendar.room(clock)
        slots += start_jobs(clock, room, ready, crew, running)
        clock = next_minute(clock, ready, calendar, running)
    return slots
