"""The drawing of the plan that the command chart prints."""

import pytest

from test_faults import assert_fault
from test_plan import assert_prints, run


def assert_chart(text, options, *lines):
    assert_prints(run(text, "chart", *options), lines)


def test_the_example_of_the_requirement():
    assert_chart(
        "build 30\nsweep 15\n@pause 30 5\npaint 20 build\n",
        ["--step", "10", "--workers", "2"],
        "from 0 to 55 step 10",
        "1 ######",
        "2 ##.=..",
    )


def test_a_step_has_15_minutes_unless_set():
    assert_chart("a 31\n", [], "from 0 to 31 step 15", "1 ###")


@pytest.mark.parametrize("length, row", [(29, "##"), (30, "##"), (31, "###")])
def test_the_steps_cover_the_end(length, row):
    assert_chart(f"a {length}\n", [], f"from 0 to {length} step 15", f"1 {row}")


def test_a_job_goes_before_a_pause_in_the_same_step():
    assert_chart(
        "a 5\nb 5\n@pause 5 10\n",
        ["--step", "10"],
        "from 0 to 20 step 10",
        "1 ##",
    )


def test_spans_end_before_their_end_and_start_at_their_start():
    assert_chart(
        "a 10\nb 10 after=30\n@pause 10 10\n",
        ["--step", "10"],
        "from 0 to 40 step 10",
        "1 #=.#",
    )


def test_a_pause_of_one_minute_marks_its_step():
    assert_chart(
        "a 1 after=30\n@pause 19 1\n",
        ["--step", "10"],
        "from 0 to 31 step 10",
        "1 .=.#",
    )


def test_pauses_beyond_the_end_are_not_drawn():
    assert_chart(
        "a 5\n@pause 5 99999\n@pause 500 1\n",
        ["--step", "10"],
        "from 0 to 5 step 10",
        "1 #",
    )


def test_overlapping_pauses():
    assert_chart(
        "a 1 after=40\n@pause 10 20\n@pause 0 15\n@pause 12 1\n",
        ["--step", "10"],
        "from 0 to 41 step 10",
        "1 ===.#",
    )


def test_names_are_filled_up_and_keep_their_order_and_spelling():
    assert_chart(
        "@worker Bo\n@worker Annabel\n@worker cy\na 15 on=annabel\n",
        [],
        "from 0 to 15 step 15",
        "Bo      .",
        "Annabel #",
        "cy      .",
    )


def test_only_the_workers_who_are_there_set_the_width():
    assert_chart(
        "@worker Bo\n@worker Annabel\na 1\n",
        ["--workers", "1"],
        "from 0 to 1 step 15",
        "Bo #",
    )


def test_numbers_of_two_digits():
    result = run("a 1\n", "chart", "--workers", "10")
    lines = result.stdout.splitlines()
    assert lines[1] == "1  #"
    assert lines[10] == "10 ."


def test_the_clock():
    assert_chart(
        "a 90\n",
        ["--clock", "23:00", "--step", "1h"],
        "from 23:00 to 00:30+1 step 60",
        "1 ##",
    )


@pytest.mark.parametrize("text", ["", "# nothing\n", "@worker Ann\n@pause 0 5\n"])
def test_text_without_jobs(text):
    assert_chart(text, [], "from 0 to 0 step 15")


@pytest.mark.parametrize(
    "word, minutes", [("1", 1), ("7m", 7), ("1h5m", 65), ("99999", 99999)]
)
def test_the_ways_to_write_a_step(word, minutes):
    result = run("a 1\n", "chart", "--step", word)
    assert result.stdout.startswith(f"from 0 to 1 step {minutes}\n")


@pytest.mark.parametrize("word", ["0", "100000", "x", "-1", "", "1h60m", "--clock"])
def test_bad_steps(word):
    result = run("a 1\n", "chart", "--step", word)
    assert_fault(result, 2, "bad value for --step")


@pytest.mark.parametrize(
    "arguments, fault",
    [
        (["--step"], "missing value for --step"),
        (["--step", "1", "--step", "x"], "repeated option --step"),
        (["a"], "unexpected argument a"),
    ],
)
def test_faulty_arguments(arguments, fault):
    assert_fault(run("? ?\n", "chart", *arguments), 2, fault)


@pytest.mark.parametrize(
    "arguments", [["plan"], ["summary"], ["critical"], ["why", "a"]]
)
def test_only_chart_takes_a_step(arguments):
    result = run("a 1\n", *arguments, "--step", "5")
    assert_fault(result, 2, "unknown option --step")


def test_faults_of_the_text():
    assert_fault(run("a 1 a", "chart"), 1, "cycle a a")
