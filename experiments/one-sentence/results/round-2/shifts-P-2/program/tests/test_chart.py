"""The chart command."""

from random import Random

import pytest
from running import assert_fault, assert_output, run

from chart import chart_lines
from jobs import Job
from pauses import Pause
from planner import plan_slots
from workers import Worker


def assert_chart(text, arguments, *lines):
    assert_output(run(text, "chart", *arguments), *lines)


def test_example():
    text = "build 30\nsweep 15\n@pause 30 5\npaint 20 build\n"
    assert_chart(text, ("--step", "10", "--workers", "2"),
                 "from 0 to 55 step 10", "1 ######", "2 ##.=..")


def test_step_is_15_without_the_option():
    assert_chart("a 16\n", (), "from 0 to 16 step 15", "1 ##")


@pytest.mark.parametrize("text", ["", "@pause 0 5\n", "@worker ann\n# a 1\n"])
def test_text_without_jobs(text):
    assert_chart(text, (), "from 0 to 0 step 15")


def test_names_are_filled_up_to_the_longest():
    text = "@worker Al\n@worker barbara\na 5\n"
    assert_chart(text, ("--step", "5"), "from 0 to 5 step 5",
                 "Al      #", "barbara .")


def test_missing_workers_do_not_widen_the_names():
    text = "@worker Al\n@worker barbara\na 5\n"
    assert_chart(text, ("--step", "5", "--workers", "1"),
                 "from 0 to 5 step 5", "Al #")


def test_numbers_are_filled_up_too():
    lines = run("a 1\n", "chart", "--workers", "10").stdout.splitlines()
    assert lines[1] == "1  #"
    assert lines[10] == "10 ."


def test_pause_after_the_end_is_cut_off():
    # The last step ends at 12, so the pause from 12 on is not in it.
    assert_chart("a 12\nb 1\n@pause 12 5\n", ("--step", "10", "--workers", "2"),
                 "from 0 to 12 step 10", "1 ##", "2 #.")


def test_job_goes_before_pause_in_one_step():
    assert_chart("a 1\nb 1 after=9\n@pause 1 8\n", ("--step", "5"),
                 "from 0 to 10 step 5", "1 ##")


def test_clock_writes_the_points_but_not_the_step():
    assert_chart("a 90\n", ("--clock", "23:00", "--step", "1h"),
                 "from 23:00 to 00:30+1 step 60", "1 ##")


@pytest.mark.parametrize("word, minutes", [
    ("1", 1), ("7m", 7), ("1h30m", 90), ("99999", 99999),
])
def test_step_is_a_length(word, minutes):
    result = run("", "chart", "--step", word)
    assert_output(result, f"from 0 to 0 step {minutes}")


@pytest.mark.parametrize("word", ["0", "0h", "100000", "1667h", "x", "-1", ""])
def test_bad_step(word):
    assert_fault(run("?\n", "chart", "--step", word), 2,
                 "bad value for --step")


@pytest.mark.parametrize("arguments, message", [
    (("--step",), "missing value for --step"),
    (("--step", "1", "--step", "1"), "repeated option --step"),
    (("a",), "unexpected argument a"),
])
def test_faulty_arguments(arguments, message):
    assert_fault(run("", "chart", *arguments), 2, message)


def test_other_commands_accept_and_ignore_the_step():
    assert_output(run("a 20\n", "plan", "--step", "1"), "0 20 a")


def test_long_plan_in_single_minutes():
    text = "a 99999\n" + "@pause 99999 99999\n" * 500 + "b 1 a\n"
    result = run(text, "chart", "--step", "1")
    row = "#" * 99999 + "=" * 99999 + "#"
    assert_output(result, "from 0 to 199999 step 1", f"1 {row}")


def mark_of_step(minutes, busy, paused):
    if minutes & busy:
        return "#"
    return "=" if minutes & paused else "."


def minutes_of(spans):
    return {minute for span in spans for minute in range(span.start, span.end)}


def draw_minute_by_minute(slots, workers, pauses, step):
    """Draw the chart by looking at every minute of every step."""
    end = max(slot.end for slot in slots)
    paused = minutes_of(pauses)
    steps = [set(range(at, min(at + step, end))) for at in range(0, end, step)]
    lines = [f"from 0 to {end} step {step}"]
    for place, worker in enumerate(workers, 1):
        busy = minutes_of(slot for slot in slots if slot.worker == place)
        marks = (mark_of_step(minutes, busy, paused) for minutes in steps)
        lines.append(f"{worker.label} {''.join(marks)}")
    return lines


def random_job(chance, number):
    length, after = chance.randint(1, 9), chance.randint(0, 30)
    return Job(f"j{number}", length, (), 5, after, None, frozenset())


def random_pause(chance):
    return Pause(chance.randint(0, 40), chance.randint(1, 9))


def test_agrees_with_looking_at_every_minute():
    chance = Random(20)
    for _ in range(1000):
        jobs = [random_job(chance, n) for n in range(chance.randint(1, 8))]
        pauses = [random_pause(chance) for _ in range(chance.randint(0, 4))]
        workers = [Worker(n + 1) for n in range(chance.randint(1, 3))]
        step = chance.randint(1, 12)
        slots = plan_slots(jobs, workers, pauses)
        labels = [worker.label for worker in workers]
        found = list(chart_lines(slots, labels, pauses, step, str))
        assert found == draw_minute_by_minute(slots, workers, pauses, step)
