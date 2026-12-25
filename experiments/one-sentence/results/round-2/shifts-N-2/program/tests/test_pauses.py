import pytest

from running import assert_fault, assert_output, run_command


def assert_plan(text, arguments, *lines):
    assert_output(run_command(text, ["plan", *arguments]), lines)


def test_example_of_the_requirement():
    assert_plan(
        "build 30\npaint 20 build\n@pause 40 10", [],
        "0 30 build", "40 50 @pause", "50 70 paint",
    )


def test_job_may_end_at_the_start_and_start_at_the_end():
    assert_plan(
        "a 10\nb 5\n@pause 10 5", [],
        "0 10 a", "10 15 @pause", "15 20 b",
    )


def test_next_in_turn_that_fits_is_taken():
    assert_plan(
        "long 20 prio=9\nalso 15 prio=8\nshort 10\n@pause 10 5", [],
        "0 10 short", "10 15 @pause", "15 35 long", "35 50 also",
    )


def test_job_too_long_for_a_gap_waits_for_a_later_one():
    assert_plan(
        "a 20\n@pause 5 5\n@pause 25 5", [],
        "5 10 @pause", "25 30 @pause", "30 50 a",
    )


def test_overlapping_and_touching_pauses_are_each_printed():
    assert_plan(
        "a 3\n@pause 10 5\n@pause 0 10\n@pause 2 3\n@pause 0 1", [],
        "0 10 @pause", "0 1 @pause", "2 5 @pause", "10 15 @pause", "15 18 a",
    )


def test_pause_starting_when_the_last_job_ends_is_not_printed():
    assert_plan("a 10\n@pause 10 5", [], "0 10 a")


def test_pause_without_jobs_is_not_printed():
    assert_plan("@pause 0 5", [])


def test_all_workers_pause_and_skills_still_count():
    assert_plan(
        "@worker Anna\n@worker Bob weld\n@pause 10 10\n"
        "frame 15 needs=weld\nsweep 10\nmop 12",
        [],
        "0 10 sweep Anna",
        "10 20 @pause", "20 32 mop Anna", "20 35 frame Bob",
    )


def test_earliest_start_inside_a_pause():
    assert_plan(
        "a 5 after=12\n@pause 10 10", [],
        "10 20 @pause", "20 25 a",
    )


def test_times_in_all_forms_and_with_the_clock():
    assert_plan(
        "a 2h\n@pause 1h 30m", ["--clock", "23:00"],
        "00:00+1 00:30+1 @pause", "00:30+1 02:30+1 a",
    )


def test_pauses_are_idle_time_in_summary():
    assert_output(
        run_command("a 30\nb 20 a\n@pause 40 10\n@pause 100 5", ["summary"]),
        ["jobs 2", "end 70", "work 50", "worker 1 busy 50 idle 20", "late 0"],
    )


def test_critical_ignores_pauses():
    assert_output(
        run_command("a 30\n@pause 0 10", ["critical"]), ["a 30", "total 30"]
    )


@pytest.mark.parametrize(
    "line, fault",
    [
        ("@pause", "no time"),
        ("@pause x", "bad time x"),
        ("@pause 100000 0", "bad time 100000"),
        ("@pause -1", "bad time -1"),
        ("@pause 5", "no length"),
        ("@pause 5 0", "bad length 0"),
        ("@pause 5 100000 y", "bad length 100000"),
        ("@pause 5 5 y z", "unexpected word y"),
        ("@Pause 5 5", "unknown directive @Pause"),
    ],
)
def test_faults(line, fault):
    result = run_command(f"a 1\n{line}", ["plan"])
    assert_fault(result, 1, f"line 2: {fault}".encode())


def test_limits_are_allowed():
    assert_plan("a 1\n@pause 99999 99999\n@pause 0 1", [],
                "0 1 @pause", "1 2 a")
