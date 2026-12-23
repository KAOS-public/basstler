"""When which worker does which job."""

import bisect
import heapq
from collections import defaultdict
from dataclasses import dataclass
from operator import itemgetter

from graph import dependent_graph, longest_sums, positions_of_dependents
from pauses import Timetable


@dataclass(frozen=True)
class Slot:
    start: int
    end: int
    name: str
    worker: int  # its place among the workers, from 1
    late: int  # minutes after the due time of the job, 0 if it is not late


class ReadyJobs:
    """The jobs that can start, as time passes and jobs get finished.

    A job whose dependencies are finished waits until its earliest start is
    released; only then is it ready. A ready job that is found to take longer
    than there is room for is set aside until there is room for it again.
    """

    def __init__(self, jobs):
        self.jobs = jobs
        self.dependents = positions_of_dependents(jobs)
        # The remaining chain of each job; no setting has a say in it.
        self.remaining = longest_sums(jobs, dependent_graph(jobs))
        self.unfinished = [len(job.dependencies) for job in jobs]
        self.waiting = []  # a heap of (after, position)
        # A heap of turns for each demand that ready jobs make of a worker.
        self.ready = defaultdict(list)
        # For each such demand, a heap of (length, turn) of the jobs set aside.
        self.set_aside = defaultdict(list)
        for position, count in enumerate(self.unfinished):
            if not count:
                self.add(position)

    def add(self, position):
        """Take in a job whose dependencies are all finished."""
        heapq.heappush(self.waiting, (self.jobs[position].earliest_start(), position))

    def release(self, minute, room):
        """Make ready the jobs that may start at this minute.

        These are the waiting jobs whose time has come and the jobs set aside
        for which there is room again.
        """
        self.take_back(room)
        while self.waiting and self.waiting[0][0] <= minute:
            _, position = heapq.heappop(self.waiting)
            self.make_ready(position)

    def next_release(self):
        """Return when the next waiting job may start, or None."""
        return self.waiting[0][0] if self.waiting else None

    def make_ready(self, position):
        # The smallest turn goes first: the highest priority, then the greatest
        # remaining chain, then the text.
        job = self.jobs[position]
        turn = (-job.priority, -self.remaining[position], position)
        heapq.heappush(self.ready[job.demand()], turn)

    def take_back(self, room):
        for demand, shortest in self.set_aside.items():
            while shortest and shortest[0][0] <= room:
                _, turn = heapq.heappop(shortest)
                heapq.heappush(self.ready[demand], turn)

    def first_fitting(self, demand, room):
        """Return the turn of the first ready job with this demand that fits.

        Jobs before it are set aside. Return None if no job is left.
        """
        turns = self.ready[demand]
        while turns:
            *_, position = turns[0]
            length = self.jobs[position].length
            if length <= room:
                return turns[0]
            turn = heapq.heappop(turns)
            heapq.heappush(self.set_aside[demand], (length, turn))
        del self.ready[demand]
        return None

    def take_next(self, team, room):
        """Remove the ready job whose turn it is among those that can start.

        Return it with the worker of the team who gets it, or None if no free
        worker can do any ready job that there is room for.
        """
        # Which workers can do a job depends on its demand only, so only the
        # first fitting job of each demand has to be looked at.
        able = [want for want in self.ready if team.first_able(want) is not None]
        startable = [
            (turn, want) for want in able if (turn := self.first_fitting(want, room))
        ]
        if not startable:
            return None
        _, demand = min(startable, key=itemgetter(0))
        *_, position = heapq.heappop(self.ready[demand])
        if not self.ready[demand]:
            del self.ready[demand]
        return self.jobs[position], team.first_able(demand)

    def finish(self, name):
        for position in self.dependents[name]:
            self.unfinished[position] -= 1
            if not self.unfinished[position]:
                self.add(position)


class Team:
    """The workers, each known by its place from 1, and who of them is free."""

    def __init__(self, workers):
        self.workers = workers
        self.places = {worker.key: place for place, worker in enumerate(workers, 1)}
        self.free = list(range(1, len(workers) + 1))  # in rising order

    def candidates(self, demand):
        """Return the places of the free workers whom the demand may mean."""
        if demand.worker is None:
            return self.free
        # Only one can be meant, so there is no need to ask all the others.
        place = self.places[demand.worker]
        return [place] if place in self.free else []

    def first_able(self, demand):
        """Return the first free worker who can meet the demand, or None."""
        able = (
            place
            for place in self.candidates(demand)
            if self.workers[place - 1].can_do(demand)
        )
        return next(able, None)

    def occupy(self, worker):
        self.free.remove(worker)

    def give_back(self, worker):
        bisect.insort(self.free, worker)


def start_jobs(minute, room, ready, team, running):
    """Give ready jobs to free workers; return the new slots in worker order."""
    started = []
    while team.free and (choice := ready.take_next(team, room)):
        job, worker = choice
        team.occupy(worker)
        end = minute + job.length
        slot = Slot(minute, end, job.name, worker, job.minutes_late(end))
        heapq.heappush(running, (slot.end, worker, slot.name))
        started.append(slot)
    return sorted(started, key=lambda slot: slot.worker)


def finish_jobs(minute, ready, team, running):
    """Finish all jobs that end at this minute."""
    while running and running[0][0] == minute:
        _, worker, name = heapq.heappop(running)
        team.give_back(worker)
        ready.finish(name)


def next_minute(minute, ready, timetable, running):
    """Return when next something happens, or None if nothing ever does.

    That is the end of a job or of a pause, or the release of a waiting job.
    """
    minutes = [end for end, _, _ in running[:1]]
    for other in (ready.next_release(), timetable.next_end(minute)):
        if other is not None:
            minutes.append(other)
    return min(minutes, default=None)


def last_end(slots):
    """Return when the last of the slots ends; 0 if there is none."""
    return max((slot.end for slot in slots), default=0)


def plan(jobs, workers, pauses):
    """Return the slots of all jobs, by start and then by worker.

    Each job must have a worker who can do it. No job runs during a pause.
    """
    ready = ReadyJobs(jobs)
    team = Team(workers)
    timetable = Timetable(pauses)
    running = []  # a heap of (end, worker, name)
    slots = []
    minute = 0
    while minute is not None:
        finish_jobs(minute, ready, team, running)
        room = timetable.room(minute)
        ready.release(minute, room)
        slots += start_jobs(minute, room, ready, team, running)
        minute = next_minute(minute, ready, timetable, running)
    return slots
