import random
from math import inf

import pytest
from running import assert_fault, assert_output, assert_plan, run

from jobs import Job
from pauses import Pause
from planner import plan_slots
from turns import TurnQueue
from workers import Worker


def test_example():
    assert_plan("build 30\npaint 20 build\n@pause 40 10\n",
                "0 30 build", "40 50 @pause", "50 70 paint")


def test_job_may_end_at_a_pause_and_start_at_its_end():
    assert_plan("a 10\nb 5\n@pause 10 5\n",
                "0 10 a", "10 15 @pause", "15 20 b")


def test_job_that_does_not_fit_is_passed_over():
    assert_plan("a 20 prio=9\nb 10\n@pause 15 5\n",
                "0 10 b", "15 20 @pause", "20 40 a")


def test_job_of_another_skill_set_is_passed_over():
    text = "@worker ann x\na 20 needs=x prio=9\nb 10\n@pause 15 5\n"
    assert_plan(text, "0 10 b ann", "15 20 @pause", "20 40 a ann")


def test_no_job_starts_in_a_pause():
    assert_plan("a 1\n@pause 0 7\n", "0 7 @pause", "7 8 a")


def test_job_released_in_a_pause_waits_for_its_end():
    assert_plan("a 1 after=3\n@pause 2 5\n", "2 7 @pause", "7 8 a")


def test_overlapping_and_touching_pauses():
    text = "a 3\n@pause 6 4\n@pause 2 5\n@pause 10 2\n@pause 3 1\n"
    assert_plan(text, "2 7 @pause", "3 4 @pause", "6 10 @pause",
                "10 12 @pause", "12 15 a")


def test_pauses_with_equal_start_keep_the_order_of_the_text():
    assert_plan("a 9\n@pause 0 3\n@pause 0 1\n@pause 0 2\n",
                "0 3 @pause", "0 1 @pause", "0 2 @pause", "3 12 a")


def test_only_pauses_starting_before_the_last_end_are_printed():
    assert_plan("a 5\n@pause 5 1\n@pause 9 1\n", "0 5 a")


@pytest.mark.parametrize("text", ["@pause 0 1\n", ""])
def test_no_jobs_no_pauses(text):
    assert_plan(text)


def test_pause_among_jobs_of_several_workers():
    result = run("a 30\nb 5\nc 5 b\n@pause 7 3\n", "plan", "--workers", "2")
    assert_output(result, "0 5 b 1", "7 10 @pause", "10 40 a 1",
                  "10 15 c 2")


def test_clock_and_time_forms():
    result = run("a 1h\n@pause 0h30m 15m\n", "plan", "--clock", "23:30")
    assert_output(result, "00:00+1 00:15+1 @pause", "00:15+1 01:15+1 a")


def test_largest_values():
    assert_plan("a 99999\n@pause 99999 99999\n@pause 0 1\n",
                "0 1 @pause", "99999 199998 @pause", "199998 299997 a")


def test_pauses_are_idle_time():
    assert_output(run("build 30\npaint 20 build\n@pause 40 10\n", "summary"),
                  "jobs 2", "end 70", "work 50",
                  "worker 1 busy 50 idle 20", "late 0")


def test_critical_ignores_pauses():
    assert_output(run("a 5\n@pause 0 9\n", "critical"), "a 5", "total 5")


@pytest.mark.parametrize("words, fault", [
    ("", "no time"),
    ("x", "bad time x"),
    ("x y z", "bad time x"),
    ("100000 1", "bad time 100000"),
    ("-1 1", "bad time -1"),
    ("1", "no length"),
    ("0 0", "bad length 0"),
    ("0 100000", "bad length 100000"),
    ("0 x y", "bad length x"),
    ("0 1 y z", "unexpected word y"),
    ("0 # 1", "no length"),
])
def test_faulty_pause(words, fault):
    assert_fault(run(f"\n@pause {words}\n", "plan"), 1, f"line 2: {fault}")


def test_directive_keeps_its_case():
    assert_fault(run("@Pause 1 1\n", "plan"), 1,
                 "line 1: unknown directive @Pause")


def test_queue_finds_the_first_that_fits():
    queue = TurnQueue([2, 5, 9])
    assert queue.first_fitting(100) is None
    queue.add(9, 1)
    queue.add(5, 4)
    assert queue.first_fitting(4) == 5
    assert queue.first_fitting(3) == 9
    assert queue.first_fitting(0) is None
    queue.remove(9)
    assert queue.first_fitting(3) is None
    assert queue.first_fitting(inf) == 5


def test_queue_with_infinite_room_skips_the_turns_not_waiting():
    queue = TurnQueue([0, 1, 2])
    assert queue.first_fitting(inf) is None
    queue.add(2, 1)
    assert queue.first_fitting(inf) == 2


def plan_minute_by_minute(jobs, count, pauses):
    """A slow planner for jobs without needs or skills."""
    paused = {m for p in pauses for m in range(p.start, p.end)}
    waiting = sorted(jobs, key=lambda job: (-job.priority, -job.length))
    free_at = [0] * count
    plan = []
    clock = 0
    while waiting:
        for worker in range(count):
            fitting = (job for job in waiting if job.after <= clock and
                       not paused & set(range(clock, clock + job.length)))
            job = next(fitting, None) if free_at[worker] <= clock else None
            if job:
                waiting.remove(job)
                free_at[worker] = clock + job.length
                plan.append((clock, job.name, worker + 1))
        clock += 1
    return plan


def test_agrees_with_planning_minute_by_minute():
    chance = random.Random(16)
    for _ in range(1000):
        jobs = [
            Job(f"j{n}", chance.randint(1, 6), (), chance.randint(4, 6),
                chance.choice([0, chance.randint(0, 20)]), None, frozenset())
            for n in range(chance.randint(1, 9))
        ]
        pauses = [Pause(chance.randint(0, 30), chance.randint(1, 5))
                  for _ in range(chance.randint(0, 5))]
        count = chance.randint(1, 3)
        workers = [Worker(n + 1) for n in range(count)]
        slots = plan_slots(jobs, workers, pauses)
        found = [(s.start, s.job.name, s.worker) for s in slots]
        assert found == plan_minute_by_minute(jobs, count, pauses)
