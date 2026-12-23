"""Planning jobs for the workers."""
import bisect
import heapq

from backlog import Backlog
from chains import remaining_chains
from pauses import Breaks


def plan(jobs, workers, pauses=()):
    """Yield (start, end, job, worker) by start, then by worker.

    Workers are numbered from 1, in the order of the list. The jobs that can
    start have their turn by priority, the highest first, among equal ones by
    remaining chain, the greatest first, and then in the order of the list.
    Each goes to the lowest-numbered free worker who can do it, by its skills and
    the worker it is on, and waits if there is none. A job can start once its dependencies are done and
    its earliest start has come. No job runs during a pause, nor is it split:
    one that would run into a pause is passed over until that pause is over.
    There must be no cycle, and for each job a worker who can do it.
    """
    backlog = Backlog(jobs, remaining_chains(jobs))
    breaks = Breaks(pauses)
    free = list(range(1, len(workers) + 1))  # always ascending
    running = []  # heap of (end, worker, job)
    time = 0
    while True:
        for worker, job in start_jobs(backlog, breaks, workers, free, time):
            heapq.heappush(running, (time + job.length, worker, job))
            yield time, time + job.length, job, worker
        # A held job matters only to a free worker. If there is one, can_start
        # has just released all jobs due by now, so the time moves forward.
        time = next_time(running, backlog.held if free else [])
        if time is None:
            return
        # All jobs ending now are finished before any job starts.
        while running and running[0][0] == time:
            _, worker, job = heapq.heappop(running)
            bisect.insort(free, worker)
            backlog.finish(job)


def start_jobs(backlog, breaks, workers, free, time):
    """Give jobs to free workers at time; return (worker, job) by worker.

    The workers who get a job are removed from free.
    """
    def first_able(demand):
        return next((n for n in free if workers[n - 1].can_do(demand)), None)

    def end_of_pause(job):
        return breaks.end_of_pause_in_way(time, job.length)

    started = []
    while free and backlog.can_start(time):
        turn = backlog.take(first_able, end_of_pause)
        if turn is None:
            break
        job, worker = turn
        free.remove(worker)
        started.append((worker, job))
    return sorted(started)


def next_time(*heaps):
    """Return the earliest time at the top of the heaps, None if all are empty."""
    return min((heap[0][0] for heap in heaps if heap), default=None)
