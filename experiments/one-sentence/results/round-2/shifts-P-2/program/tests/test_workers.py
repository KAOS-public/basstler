import random

import pytest
from running import assert_output, run


def assert_workers(text, workers, *lines):
    assert_output(run(text, "plan", "--workers", workers), *lines)


@pytest.mark.parametrize("workers", ["1", "01"])
def test_one_worker_is_numbered_if_the_option_is_given(workers):
    assert_workers("paint 20 build\nbuild 30\n", workers,
                   "0 30 build 1", "30 50 paint 1")


def test_jobs_go_to_the_lowest_free_worker_in_turn():
    assert_workers("a 5\nb 2\nc 3\nd 1\ne 1\n", "2",
                   "0 5 a 1", "0 3 c 2", "3 5 b 2", "5 6 d 1", "5 6 e 2")


def test_all_jobs_ending_at_a_minute_finish_before_any_starts():
    # b ends on the higher worker, yet x, freed by it, goes first.
    assert_workers("x 1 b\ny 1 a\na 2\nb 2\n", "2",
                   "0 2 a 1", "0 2 b 2", "2 3 x 1", "2 3 y 2")


def test_idle_worker_takes_a_job_when_it_is_freed():
    assert_workers("a 1\nb 3\nc 1 b\nd 1 b\n", "2",
                   "0 3 b 1", "0 1 a 2", "3 4 c 1", "3 4 d 2")


def test_most_workers():
    text = "".join(f"j{i} 1\n" for i in range(100))
    lines = [f"0 1 j{i} {i + 1}" for i in range(99)]
    assert_workers(text, "99", *lines, "1 2 j99 1")


@pytest.mark.parametrize("workers", ["2", "99"])
def test_empty_text(workers):
    assert_workers("", workers)


def finish_due(minute, busy, done):
    for worker, (end, name) in list(busy.items()):
        if end == minute:
            done.add(name)
            del busy[worker]


def remaining_chain(job, jobs):
    """Try every chain that follows the job, which only small cases allow."""
    name, length = job[:2]
    followers = [other for other in jobs if name in other[2]]
    return length + max(
        (remaining_chain(other, jobs) for other in followers), default=0)


def in_turn(jobs):
    """Sort jobs, whose fourth field is the priority, by their turns."""
    # Sorting is stable, so equal jobs keep the order of the text.
    return sorted(jobs, key=lambda j: (-j[3], -remaining_chain(j, jobs)))


def plan_minute_by_minute(jobs, workers):
    """A slow and plain reading of the rules, to compare with."""
    done, started, busy, lines = set(), set(), {}, []
    minute = 0
    while len(done) < len(jobs):
        finish_due(minute, busy, done)
        for name, length, needs, priority, after in in_turn(jobs):
            free = [w for w in range(1, workers + 1) if w not in busy]
            open_ = name not in started and after <= minute
            if free and open_ and done.issuperset(needs):
                started.add(name)
                busy[free[0]] = (minute + length, name)
                lines.append(f"{minute} {minute + length} {name} {free[0]}")
        minute += 1
    return lines


def random_jobs(dice):
    names = [f"j{i}" for i in range(dice.randint(1, 15))]
    jobs = [
        (name, dice.randint(1, 4),
         dice.sample(names[:i], dice.randint(0, min(i, 3))),
         dice.randint(0, 9), dice.choice([0, 0, dice.randint(1, 30)]))
        for i, name in enumerate(names)
    ]
    dice.shuffle(jobs)
    return jobs


@pytest.mark.parametrize("seed", range(60))
def test_random_plans(seed):
    dice = random.Random(seed)
    jobs = random_jobs(dice)
    workers = dice.randint(1, 4)
    text = "".join(
        f"{n} {t} {' '.join(needs)} prio={p} after={a}\n"
        for n, t, needs, p, a in jobs
    )
    assert_workers(text, str(workers), *plan_minute_by_minute(jobs, workers))
