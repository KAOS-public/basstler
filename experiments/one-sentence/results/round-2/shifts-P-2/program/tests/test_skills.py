import random

import pytest
from running import assert_fault, assert_output, assert_plan, run
from test_workers import finish_due, in_turn


def test_example():
    assert_plan("@worker Anna\n@worker Bob weld\n"
                "frame 30 needs=weld\nsweep 10\n",
                "0 10 sweep Anna", "0 30 frame Bob")


def test_the_first_free_worker_who_can_do_it_gets_the_job():
    assert_plan("@worker A\n@worker B x\n@worker C x\n"
                "a 1 needs=x\nb 1 needs=x\n",
                "0 1 a B", "0 1 b C")


def test_a_waiting_job_lets_the_next_one_in_turn_start():
    assert_plan("@worker A x\n@worker B\n"
                "a 5 needs=x\nb 1 needs=x prio=9\nc 1\n",
                "0 1 b A", "0 1 c B", "1 6 a A")


def test_a_skilled_worker_takes_the_job_first_in_turn():
    assert_plan("@worker A x\na 1\nb 1 needs=x\nc 1 prio=6\n",
                "0 1 c A", "1 2 a A", "2 3 b A")


def test_all_skills_are_needed():
    assert_plan("@worker A x\n@worker B y\n@worker C y z x\n"
                "a 1 needs=x,y\n",
                "0 1 a C")


def test_case_and_repeats_change_nothing():
    assert_plan("@worker A Weld weld PAINT\na 1 needs=WELD,paint,Paint\n",
                "0 1 a A")


def test_a_skill_may_share_a_name_and_needs_no_holder():
    assert_plan("@worker A A spare\nA 1 needs=a\n", "0 1 A A")


def test_skills_mix_with_needed_jobs_and_settings():
    assert_plan("@worker A x\nb 1 needs=x a prio=1\na 1\n",
                "0 1 a A", "1 2 b A")


@pytest.mark.parametrize("command", ["plan", "summary"])
def test_first_job_in_the_text_that_nobody_can_do(command):
    text = "@worker A x\n@worker B y\nok 1\nBig 1 needs=x,y\nc 1 needs=z\n"
    assert_fault(run(text, command), 1, "no worker can do Big")


@pytest.mark.parametrize("arguments", [(), ("--workers", "3")])
def test_numbered_workers_have_no_skills(arguments):
    assert_fault(run("a 1 needs=x\n", "plan", *arguments), 1,
                 "no worker can do a")


def test_nobody_goes_before_a_cycle():
    assert_fault(run("a 1 a\nb 1 needs=x\n", "plan"), 1,
                 "no worker can do b")


def test_nobody_with_option_and_lines():
    result = run("@worker A\na 1 needs=x\n", "plan", "--workers", "1")
    assert_fault(result, 1, "no worker can do a")


def test_line_fault_goes_before_nobody():
    assert_fault(run("a 1 needs=x\nb\n", "plan"), 1, "line 2: no length")


@pytest.mark.parametrize("word", [
    "needs=", "needs=,", "needs=a,", "needs=,a", "needs=a,,b", "needs=a.b",
    "needs=a=b", "needs=" + "a" * 21,
])
def test_bad_setting(word):
    assert_fault(run(f"a 1 {word}\n", "plan"), 1,
                 f"line 1: bad setting {word}")


def test_repeated_setting():
    assert_fault(run("a 1 needs=x needs=x\n", "plan"), 1,
                 "line 1: repeated setting needs=x")


def test_summary():
    assert_output(run("@worker A\n@worker B x\na 3 needs=x\nb 2 needs=x\n",
                      "summary"),
                  "jobs 2", "end 5", "work 5",
                  "worker A busy 0 idle 5", "worker B busy 5 idle 0",
                  "late 0")


def plan_minute_by_minute(jobs, crew):
    """Like the one for numbered workers, but with skills."""
    done, started, busy, lines = set(), set(), {}, []
    minute = 0
    while len(done) < len(jobs):
        finish_due(minute, busy, done)
        new = []
        for name, length, needs, priority, skills in in_turn(jobs):
            able = [w for w, has in enumerate(crew)
                    if w not in busy and skills <= has]
            if able and name not in started and done.issuperset(needs):
                started.add(name)
                busy[able[0]] = (minute + length, name)
                new.append((able[0], f"{minute} {minute + length} {name}"))
        lines += [f"{line} w{worker}" for worker, line in sorted(new)]
        minute += 1
    return lines


def random_case(dice):
    crew = [set(dice.sample("xyz", dice.randint(0, 2)))
            for _ in range(dice.randint(1, 5))]
    names = [f"j{i}" for i in range(dice.randint(1, 15))]
    jobs = []
    for i, name in enumerate(names):
        has = sorted(dice.choice(crew))
        jobs.append((
            name, dice.randint(1, 4),
            dice.sample(names[:i], dice.randint(0, min(i, 2))),
            dice.randint(0, 9),
            set(dice.sample(has, dice.randint(0, len(has)))),
        ))
    dice.shuffle(jobs)
    return jobs, crew


@pytest.mark.parametrize("seed", range(80))
def test_random_plans(seed):
    jobs, crew = random_case(random.Random(seed))
    text = "".join(
        f"@worker w{i} {' '.join(sorted(has))}\n" for i, has in enumerate(crew)
    )
    for name, length, needs, priority, skills in jobs:
        setting = f"needs={','.join(sorted(skills))}" if skills else ""
        text += f"{name} {length} {' '.join(needs)} prio={priority} {setting}\n"
    assert_plan(text, *plan_minute_by_minute(jobs, crew))
