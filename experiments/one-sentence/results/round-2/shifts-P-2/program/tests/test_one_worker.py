import random

import pytest
from running import assert_fault, assert_output, assert_plan, run
from test_skills import plan_minute_by_minute

TWO = "@worker Anna\n@worker Bob\n"


def test_example():
    assert_plan(TWO + "sweep 10 on=bob\nbuild 5\n",
                "0 5 build Anna", "0 10 sweep Bob")


def test_a_job_waits_for_its_worker_and_lets_others_start():
    assert_plan(TWO + "a 5 on=ANNA\nb 3 on=anna prio=1\nc 1 prio=0\n",
                "0 5 a Anna", "0 1 c Bob", "5 8 b Anna")


def test_on_mixes_with_needed_jobs_and_settings():
    assert_plan(TWO + "b 1 on=Bob a prio=9\na 2 on=Bob\n",
                "0 2 a Bob", "2 3 b Bob")


@pytest.mark.parametrize("arguments, word", [
    (("--workers", "3"), "2"), (("--workers", "3"), "3"), ((), "1"),
])
def test_numbered_workers(arguments, word):
    shown = f" {word}" if arguments else ""
    assert_output(run(f"a 1 on={word}\n", "plan", *arguments),
                  f"0 1 a{shown}")


@pytest.mark.parametrize("word", ["0", "02", "4", "Anna"])
def test_unknown_numbered_worker(word):
    assert_fault(run(f"a 1 on={word}\n", "plan", "--workers", "3"), 1,
                 f"unknown worker {word}")


@pytest.mark.parametrize("command", [
    ("plan",), ("summary",), ("critical",), ("why", "a"), ("why", "nothing"),
])
def test_every_command_reports_the_first_unknown_worker(command):
    text = "@worker A\na 1\nb 1 on=Zed\nc 1 on=Y\n"
    assert_fault(run(text, *command), 1, "unknown worker Zed")


def test_numbers_are_no_names_of_named_workers():
    assert_fault(run(TWO + "a 1 on=1\n", "plan"), 1, "unknown worker 1")


def test_a_skill_or_job_is_no_worker():
    assert_fault(run("@worker A x\nx 1 on=x\n", "plan"), 1,
                 "unknown worker x")


def test_unknown_worker_with_option_and_lines():
    result = run("@worker A\na 1 on=B\n", "plan", "--workers", "1")
    assert_fault(result, 1, "unknown worker B")


@pytest.mark.parametrize("text", [
    "a 1 needs=x\nb 1 on=Z\n",
    "a 1 a\nb 1 on=Z\n",
])
def test_unknown_worker_goes_before_nobody_and_cycles(text):
    assert_fault(run(text, "plan"), 1, "unknown worker Z")


def test_line_fault_goes_before_unknown_worker():
    assert_fault(run("a 1 on=Z\nb\n", "plan"), 1, "line 2: no length")


def test_the_worker_needs_the_skills():
    text = "@worker A x\n@worker B\n"
    assert_plan(text + "a 1 on=a needs=x\n", "0 1 a A")
    assert_fault(run(text + "a 1 on=B needs=x\n", "plan"), 1,
                 "no worker can do a")


def test_numbered_worker_with_needs_cannot_be_done():
    assert_fault(run("a 1 on=1 needs=x\n", "plan"), 1, "no worker can do a")


@pytest.mark.parametrize("words, fault", [
    (word, f"bad setting {word}")
    for word in ("on=", "on=a,b", "on=a.b", "on=a=b", "on=" + "a" * 21)
] + [("on=1 on=1", "repeated setting on=1")])
def test_faulty_setting(words, fault):
    assert_fault(run(f"a 1 {words}\n", "plan"), 1, f"line 1: {fault}")


def random_pinned_case(dice):
    """Being on a worker is like needing a skill that only they have."""
    count = dice.randint(1, 4)
    names = [f"j{i}" for i in range(dice.randint(1, 15))]
    jobs = []
    for i, name in enumerate(names):
        on = dice.choice([None, *range(count)])
        jobs.append((
            name, dice.randint(1, 4),
            dice.sample(names[:i], dice.randint(0, min(i, 2))),
            dice.randint(0, 9),
            set() if on is None else {on},
        ))
    dice.shuffle(jobs)
    return jobs, [{place} for place in range(count)]


@pytest.mark.parametrize("seed", range(60))
def test_random_plans(seed):
    jobs, crew = random_pinned_case(random.Random(seed))
    text = "".join(f"@worker w{i}\n" for i in range(len(crew)))
    for name, length, needs, priority, places in jobs:
        setting = "".join(f"on=W{place}" for place in places)
        text += f"{name} {length} {' '.join(needs)} prio={priority} {setting}\n"
    assert_plan(text, *plan_minute_by_minute(jobs, crew))


@pytest.mark.parametrize("length", ["1", "{}"])
def test_thousands_of_workers_with_jobs_of_their_own(length):
    """The run would exceed its timeout if every start looked at every queue."""
    workers = "".join(f"@worker w{i}\n" for i in range(3000))
    jobs = "".join(
        f"j{i} {length.format(i % 97 + 1)} on=w{i % 3000}\n"
        for i in range(12000)
    )
    result = run(workers + jobs, "plan")
    assert result.returncode == 0
    assert len(result.stdout.splitlines()) == 12000
