import random

import pytest
from running import assert_fault, assert_output, run

from chain import critical_chain
from jobs import Job


def assert_critical(text, *lines, arguments=()):
    assert_output(run(text, "critical", *arguments), *lines)


def test_example():
    assert_critical("paint 20 build\nbuild 30\nwire 20 build\ntest 5 wire\n",
                    "build 30", "wire 20", "test 5", "total 55")


@pytest.mark.parametrize("text", ["", "\n \n", "# a 1\n", "@worker ann\n"])
def test_text_without_jobs(text):
    assert_critical(text, "total 0")


def test_single_longest_job_beats_a_longer_row():
    assert_critical("a 1\nb 1 a\nc 1 b\nd 4\n", "d 4", "total 4")


def test_greatest_sum_is_not_found_by_taking_the_longest_first_job():
    assert_critical("a 9\nb 2\nc 1 a\nd 20 b\n",
                    "b 2", "d 20", "total 22")


def test_earliest_first_job_wins():
    # The chain of b and c is complete first, but a stands before b.
    assert_critical("d 1 a\nc 1 b\na 1\nb 1\n", "a 1", "d 1", "total 2")


def test_earliest_second_job_wins():
    assert_critical("r 1\ny 2 r\nx 2 r\n", "r 1", "y 2", "total 3")


def test_second_job_goes_before_third():
    text = "r 1\np 1 r\nq 1 r\nlate 1 p\nearly 1 q\n"
    assert_critical(text, "r 1", "p 1", "late 1", "total 3")


def test_order_of_the_dependencies_on_a_line_does_not_matter():
    assert_critical("a 1\nb 1\nc 1 b a\n", "a 1", "c 1", "total 2")


def test_indirect_dependency_is_taken_through_the_jobs_between():
    assert_critical("a 1\nb 1 a\nc 1 a b\n",
                    "a 1", "b 1", "c 1", "total 3")


def test_names_are_spelled_as_on_their_own_lines():
    assert_critical("Test 1h BUILD\nBuild 1h30m\n",
                    "Build 90", "Test 60", "total 150")


@pytest.mark.parametrize("arguments", [
    ("--workers", "1"), ("--workers", "9"), ("--clock", "08:00"),
])
def test_options_have_no_influence(arguments):
    assert_critical("a 5\nb 7\n", "b 7", "total 7", arguments=arguments)


def test_settings_and_workers_have_no_influence():
    text = ("@worker ann\n@worker bob x\n"
            "a 5 prio=9 due=1\nb 3 after=500 needs=x\nc 4 b\n")
    assert_critical(text, "b 3", "c 4", "total 7")


def test_long_chain():
    count = 20000
    text = "".join(f"j{i} 1 j{i + 1}\n" for i in range(count - 1))
    text += f"j{count - 1} 1\n"
    lines = [f"j{i} 1" for i in reversed(range(count))]
    assert_critical(text, *lines, f"total {count}")


@pytest.mark.parametrize("text, arguments, exit_code, message", [
    ("?\n", ("--other",), 2, "unknown option --other"),
    ("a\n", (), 1, "line 1: no length"),
    ("a 1 a\n", (), 1, "cycle a a"),
    ("a 1 needs=x\n", (), 1, "no worker can do a"),
    ("@worker a\n@worker b\nj 1 on=b\n", ("--workers", "1"), 1,
     "unknown worker b"),
])
def test_faults_are_those_of_plan(text, arguments, exit_code, message):
    assert_fault(run(text, "critical", *arguments), exit_code, message)


def all_chains(jobs):
    """Return every chain as the positions of its jobs."""
    chains = [[position] for position in range(len(jobs))]
    for chain in chains:  # The list grows while it is walked.
        last = jobs[chain[-1]].name
        chains += [chain + [position] for position, job in enumerate(jobs)
                   if last in job.needs]
    return chains


def random_jobs(chance):
    names = [f"j{number}" for number in range(chance.randint(1, 8))]
    jobs = []
    for rank, name in enumerate(names):
        needs = tuple(n for n in names[:rank] if chance.random() < 0.4)
        length = chance.randint(1, 3)
        jobs.append(Job(name, length, needs, 5, 0, None, frozenset()))
    chance.shuffle(jobs)
    return jobs


def test_agrees_with_trying_all_chains():
    chance = random.Random(14)
    for _ in range(2000):
        jobs = random_jobs(chance)
        best = min(all_chains(jobs), key=lambda chain: (
            -sum(jobs[position].length for position in chain), chain))
        assert critical_chain(jobs) == [jobs[position] for position in best]
