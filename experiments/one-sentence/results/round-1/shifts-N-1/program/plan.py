"""Which worker does each job, and when, and the output of `plan`."""

from bisect import insort
from dataclasses import dataclass
from heapq import heappop, heappush

from chain import longest_chains
from times import format_point
from workers import numbered_workers


@dataclass(frozen=True)
class Slot:
    start: int
    end: int
    name: str
    worker: int
    due: int | None = None  # the minute by which the job should have ended

    @property
    def late_minutes(self):
        """How long after its due time the job ends, 0 if it is not late."""
        return 0 if self.due is None else max(self.end - self.due, 0)


class Crew:
    """The workers, each doing at most one job at a time.

    A worker is known by their number: the place among all workers, from 1.
    """

    def __init__(self, workers):
        self.workers = workers
        self.free = list(range(1, len(workers) + 1))  # kept in ascending order
        self.running = []  # a heap of (end, worker, name): earliest end first

    def first_free_for(self, job):
        """The number of the first free worker who can do the job, or None."""
        able = (n for n in self.free if self.workers[n - 1].can_do(job))
        return next(able, None)

    def start(self, job, worker, clock):
        """Give the job to the free worker of this number."""
        self.free.remove(worker)
        slot = Slot(clock, clock + job.minutes, job.name, worker, job.due)
        heappush(self.running, (slot.end, slot.worker, slot.name))
        return slot

    def next_end(self):
        """The minute the next job ends, or None if no job is running."""
        return self.running[0][0] if self.running else None

    def finish(self, clock):
        """Finish all jobs that end by this minute. Return their names."""
        names = []
        while self.running and self.running[0][0] <= clock:
            _, worker, name = heappop(self.running)
            insort(self.free, worker)
            names.append(name)
        return names


def can_start(job, finished, clock, pauses):
    """Whether the job may be started at this minute, given a worker for it.

    Its dependencies must be finished, its earliest start must have come, and
    it must not run into a pause.
    """
    if job.earliest_start > clock or not finished.issuperset(job.needs):
        return False
    return not any(pause.overlaps(clock, clock + job.minutes) for pause in pauses)


def next_event(crew, waiting, clock, pauses):
    """The next minute with a job ending, an earliest start or a pause ending."""
    minutes = [job.earliest_start for job in waiting if job.earliest_start > clock]
    minutes += [pause.end for pause in pauses if pause.end > clock]
    end = crew.next_end()
    if end is not None:
        minutes.append(end)
    return min(minutes)


def in_turn_order(jobs):
    """By priority, then by remaining chain, the greatest of each first.

    The remaining chain of a job is the greatest sum of lengths of a chain
    starting at it. Jobs equal in both stay in the order of the text.
    """
    remaining, _ = longest_chains(jobs)
    return sorted(
        jobs, key=lambda job: (job.priority, remaining[job.name]), reverse=True
    )


def start_jobs(crew, waiting, finished, clock, pauses):
    """Start all that can start now, each job in its turn. Return their slots.

    Started jobs are removed from `waiting`. A job that no free worker can do
    stays, and the next one is looked at.
    """
    slots = []
    for job in list(waiting):
        if not crew.free:
            break
        if not can_start(job, finished, clock, pauses):
            continue
        if worker := crew.first_free_for(job):
            waiting.remove(job)
            slots.append(crew.start(job, worker, clock))
    return sorted(slots, key=lambda slot: slot.worker)


def plan_jobs(jobs, workers=numbered_workers(1), pauses=()):
    """One slot per job, by start and then worker, from minute 0 on.

    Every job must have a worker among `workers` who can do it.
    """
    crew = Crew(workers)
    waiting = in_turn_order(jobs)
    finished = set()
    slots = []
    clock = 0
    while waiting:
        slots += start_jobs(crew, waiting, finished, clock, pauses)
        if waiting:
            clock = next_event(crew, waiting, clock, pauses)
            finished.update(crew.finish(clock))
    return slots


def format_times(item, clock):
    """`<start> <end>` of a slot or a pause."""
    return f"{format_point(item.start, clock)} {format_point(item.end, clock)}"


def format_slot(slot, worker_names, clock):
    line = f"{format_times(slot, clock)} {slot.name}"
    if worker_names:
        line += f" {worker_names[slot.worker - 1]}"
    if slot.late_minutes:
        line += f" late {slot.late_minutes}"
    return line


def last_end(slots):
    """The minute the last job ends, 0 without jobs."""
    return max((slot.end for slot in slots), default=0)


def pauses_to_show(pauses, slots):
    """The pauses that start before the last job ends."""
    end = last_end(slots)
    return [pause for pause in pauses if pause.start < end]


def format_plan(slots, worker_names=None, clock=None, pauses=()):
    """A line `<start> <end> <name>` for each slot, then the worker if wanted.

    `worker_names` are the names of all workers, in their order, or None if the
    worker is not to be shown. The line of a late job ends with `late <minutes>`.
    Among these lines, by start, stands `<start> <end> @pause` for each pause
    that starts before the last job ends.
    """
    lines = [(slot.start, format_slot(slot, worker_names, clock)) for slot in slots]
    lines += [
        (pause.start, f"{format_times(pause, clock)} @pause")
        for pause in pauses_to_show(pauses, slots)
    ]
    # The sort is stable: equal starts keep the order of workers or of the text.
    lines.sort(key=lambda entry: entry[0])
    return "".join(f"{line}\n" for _, line in lines)
