import pytest

from running import assert_output, run_command


def assert_plan(text, arguments, *lines):
    assert_output(run_command(text, ["plan", *arguments]), lines)


def test_jobs_go_to_the_lowest_free_workers():
    assert_plan(
        "a 3\nb 1\nc 1\nd 1", ["--workers", "3"],
        "0 3 a 1", "0 1 b 2", "0 1 c 3", "1 2 d 2",
    )


def test_all_jobs_ending_are_finished_before_any_starts():
    # b ends on worker 2 as a ends on worker 1: c, first in the text, waits
    # for a and must still go before d.
    assert_plan(
        "c 1 a b\na 2\nb 2\nd 1", ["--workers", "2"],
        "0 2 a 1", "0 2 b 2", "2 3 c 1", "2 3 d 2",
    )


def test_jobs_starting_together_are_printed_in_worker_order():
    assert_plan(
        "a 1\nb 2\nc 5 a\nd 5 a", ["--workers", "3"],
        "0 1 a 1", "0 2 b 2", "1 6 c 1", "1 6 d 3",
    )


def test_earliest_job_that_can_start_is_taken_first():
    assert_plan(
        "late 1 a\na 1\nb 1\nc 1", ["--workers", "2"],
        "0 1 a 1", "0 1 b 2", "1 2 late 1", "1 2 c 2",
    )


@pytest.mark.parametrize("number", ["1", "01", "99"])
def test_worker_number_is_printed_whenever_the_option_is_given(number):
    assert_plan("a 1", ["--workers", number], "0 1 a 1")


def test_ninety_nine_workers():
    text = "".join(f"j{i} 1\n" for i in range(100))
    lines = [f"0 1 j{i} {i + 1}" for i in range(99)]
    assert_plan(text, ["--workers", "99"], *lines, "1 2 j99 1")


def test_empty_text_with_workers():
    assert_plan("", ["--workers", "2"])
