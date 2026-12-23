"""Skills of workers, and the jobs that need them."""

import pytest

from test_faults import assert_fault
from test_plan import assert_plan, run

EXAMPLE = "@worker Anna\n@worker Bob weld\nframe 30 needs=weld\nsweep 10\n"


def test_the_example_of_the_requirement():
    assert_plan(EXAMPLE, "0 10 sweep Anna", "0 30 frame Bob")


def test_summary_with_skills():
    result = run(EXAMPLE, "summary")
    assert result.returncode == 0
    assert "worker Anna busy 10 idle 20\n" in result.stdout
    assert "worker Bob busy 30 idle 0\n" in result.stdout


def test_a_job_goes_to_the_first_free_worker_who_can_do_it():
    assert_plan(
        "@worker a\n@worker b x\n@worker c x\nj 1 needs=x\nk 1 needs=x\n",
        "0 1 j b",
        "0 1 k c",
    )


def test_a_worker_needs_all_the_skills():
    assert_plan(
        "@worker a x\n@worker b y\n@worker c y z x\nj 1 needs=x,y\n",
        "0 1 j c",
    )


def test_a_blocked_job_waits_and_the_next_in_turn_is_looked_at():
    assert_plan(
        "@worker a x\n@worker b\n"
        "first 5 needs=x\nsecond 1 needs=x prio=4\nthird 1 prio=0\nfourth 1 prio=0\n",
        "0 5 first a",
        "0 1 third b",
        "1 2 fourth b",
        "5 6 second a",
    )


def test_turns_count_across_different_needs():
    assert_plan(
        "@worker a x y\nplain 1\nx 1 needs=x\ny 1 needs=y prio=9\nx2 1 needs=x\n",
        "0 1 y a",
        "1 2 plain a",
        "2 3 x a",
        "3 4 x2 a",
    )


def test_a_blocked_job_goes_first_once_its_worker_is_free():
    assert_plan(
        "@worker a x\nlong 3 needs=x prio=9\nplain 1 prio=1\nnext 1 needs=x\n",
        "0 3 long a",
        "3 4 next a",
        "4 5 plain a",
    )


def test_skills_ignore_case_and_repetitions():
    assert_plan(
        "@worker a Weld weld PAINT\nj 1 needs=WELD,paint,Paint\n",
        "0 1 j a",
    )


def test_a_skill_may_be_named_like_a_job_or_a_worker():
    assert_plan("@worker a a j\nj 1 needs=a,j\n", "0 1 j a")


@pytest.mark.parametrize("word", ["b.c", "x=y", "@worker", "a,b", "a" * 21, "é"])
def test_faulty_skills_of_a_worker(word):
    result = run(f"@worker a ok {word}\n", "plan")
    assert_fault(result, 1, f"line 1: bad name {word}")


def test_a_duplicate_worker_goes_before_a_faulty_skill():
    result = run("@worker a\n@worker a !\n", "plan")
    assert_fault(result, 1, "line 2: duplicate worker a")


@pytest.mark.parametrize(
    "value", ["", ",", "a,", ",a", "a,,b", "a.b", "a=b", "é", "a" * 21]
)
def test_faulty_needs(value):
    result = run(f"j 1 needs={value}\n", "plan")
    assert_fault(result, 1, f"line 1: bad setting needs={value}")


def test_repeated_needs():
    result = run("j 1 needs=a needs=a\n", "plan")
    assert_fault(result, 1, "line 1: repeated setting needs=a")


@pytest.mark.parametrize("command", ["plan", "summary"])
@pytest.mark.parametrize(
    "workers, options",
    [("", ()), ("", ("--workers", "3")), ("@worker a x\n@worker b y\n", ())],
)
def test_no_worker_can_do_the_first_such_job(command, workers, options):
    text = workers + "ok 1\nBad 1 needs=x,y\nworse 1 needs=z\n"
    assert_fault(run(text, command, *options), 1, "no worker can do Bad")


@pytest.mark.parametrize(
    "text, options, fault",
    [
        ("a 1 a\nb 1 needs=x", (), "no worker can do b"),
        (
            "@worker v\n@worker w x\nb 1 needs=x",
            ("--workers", "1"),
            "no worker can do b",
        ),
        ("b 1 needs=x\nc", (), "line 2: no length"),
    ],
)
def test_the_order_of_the_faults(text, options, fault):
    assert_fault(run(text, "plan", *options), 1, fault)
