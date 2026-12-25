import random
from dataclasses import replace

import pytest

from jobs import Job
from pauses import Pause
from planner import plan
from test_plan import run
from workers import Worker


@pytest.mark.parametrize(
    "text, workers, expected",
    [
        ("", "3", ""),
        ("paint 20 build\nbuild 30\n", "1", "0 30 build 1\n30 50 paint 1\n"),
        ("a 3\nb 1\nc 1\n", "2", "0 3 a 1\n0 1 b 2\n1 2 c 2\n"),
        # All jobs ending at a minute are finished before any is started.
        ("c 1 b\nd 1 a\na 2\nb 2\n", "2",
         "0 2 a 1\n0 2 b 2\n2 3 c 1\n2 3 d 2\n"),
        # The job whose turn is first goes to the lowest-numbered worker.
        ("x 1 b\ny 1 a\na 1\nb 2\n", "3",
         "0 2 b 1\n0 1 a 2\n1 2 y 2\n2 3 x 1\n"),
        # A worker waits while no job can start.
        ("a 2\nb 1 a\nc 1 a\n", "2", "0 2 a 1\n2 3 b 1\n2 3 c 2\n"),
    ],
)
def test_plan_with_workers(text, workers, expected):
    result = run(text, "plan", "--workers", workers)

    assert (result.returncode, result.stdout, result.stderr) == (0, expected, "")


def remaining_chain(job, jobs):
    """Follow the definition literally: the job, then its longest follower."""
    return job.length + max(
        (remaining_chain(other, jobs) for other in jobs
         if job.name in other.dependencies),
        default=0)


def runs_into_pause(start, length, pauses):
    return any(
        pause.start < start + length and start < pause.end for pause in pauses)


def free_and_able(job, workers, busy):
    """Return the numbers of the free workers who may do the job."""
    return [number for number, worker in enumerate(workers, start=1)
            if number not in busy and job.needs <= worker.skills
            and job.on in (None, str(worker.name))]


def plan_minute_by_minute(jobs, workers, pauses):
    """Follow the rules literally, one minute after the other."""
    busy = {}  # worker number to (end, name)
    started, finished, planned = set(), set(), []
    minute = 0
    while len(finished) < len(jobs):
        for number, (end, name) in list(busy.items()):
            if end == minute:
                finished.add(name)
                del busy[number]
        startable = [job for job in jobs if job.name not in started
                     and finished.issuperset(job.dependencies)
                     and job.after <= minute
                     and not runs_into_pause(minute, job.length, pauses)]
        starting = []
        # Sorting keeps the order of the text among equals.
        for job in sorted(startable, key=lambda job: (
                -job.priority, -remaining_chain(job, jobs))):
            able = free_and_able(job, workers, busy)
            if able:
                started.add(job.name)
                busy[able[0]] = (minute + job.length, job.name)
                starting.append(
                    (minute, minute + job.length, job.name, able[0]))
        planned += sorted(starting, key=lambda entry: entry[3])
        minute += 1
    return planned


def random_skills(chance):
    return frozenset(chance.sample("xyz", chance.choice([0, 0, 1, 2])))


def random_workers(chance, jobs):
    """Return workers who between them can do every job."""
    workers = [Worker(i, random_skills(chance))
               for i in range(chance.randint(1, 4))]
    for job in jobs:
        if not any(worker.can_do(job.demand) for worker in workers):
            workers.append(Worker(len(workers), job.needs))
    return workers


def random_jobs(chance):
    names = [f"j{i}" for i in range(chance.randint(0, 9))]
    jobs = [
        Job(name, chance.randint(1, 4),
            tuple(chance.sample(names[:i], min(i, chance.choice([0, 1, 2])))),
            chance.choice([0, 4, 5, 5, 6, 9]),
            chance.choice([0, 0, 0, 1, 3, 6, 15]),
            needs=random_skills(chance))
        for i, name in enumerate(names)
    ]
    chance.shuffle(jobs)
    return jobs


def set_on_some(chance, jobs, workers):
    """Set some jobs on one of the workers who have the skills."""
    return [
        replace(job, on=str(chance.choice(
            [worker.name for worker in workers if job.needs <= worker.skills])))
        if chance.random() < 0.3 else job
        for job in jobs
    ]


def random_pauses(chance):
    starts = [chance.randint(0, 20) for _ in range(chance.choice([0, 1, 3]))]
    return [Pause(start, start + chance.randint(1, 5)) for start in starts]


def test_plan_agrees_with_going_minute_by_minute():
    chance = random.Random(4)
    for _ in range(3000):
        jobs = random_jobs(chance)
        workers = random_workers(chance, jobs)
        jobs = set_on_some(chance, jobs, workers)
        pauses = random_pauses(chance)

        planned = [(job.start, job.end, job.name, job.worker)
                   for job in plan(jobs, workers, pauses)]

        assert planned == plan_minute_by_minute(jobs, workers, pauses), (
            jobs, workers, pauses)
