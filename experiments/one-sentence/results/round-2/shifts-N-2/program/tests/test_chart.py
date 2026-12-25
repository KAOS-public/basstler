import pytest

from running import assert_fault, assert_output, run_command


def assert_chart(text, arguments, *lines):
    assert_output(run_command(text, ["chart", *arguments]), lines)


def test_example():
    assert_chart(
        "build 30\nsweep 15\n@pause 30 5\npaint 20 build",
        ["--step", "10", "--workers", "2"],
        "from 0 to 55 step 10", "1 ######", "2 ##.=..",
    )


def test_step_is_15_without_the_option():
    assert_chart("a 31", [], "from 0 to 31 step 15", "1 ###")


@pytest.mark.parametrize(
    "step, row",
    [("1", "#" * 30), ("29", "##"), ("30", "#"), ("1h", "#"),
     ("99999", "#")],
)
def test_steps(step, row):
    minutes = 60 if step == "1h" else int(step)
    assert_chart(
        "a 30", ["--step", step],
        f"from 0 to 30 step {minutes}", f"1 {row}",
    )


@pytest.mark.parametrize(
    "pause, row",
    [
        ("@pause 10 5", "#="),
        ("@pause 14 1", "#="),
        # The last step is cut off at minute 15, when the pause starts.
        ("@pause 15 5", "#."),
        ("@pause 18 5", "#."),
    ],
)
def test_pauses_up_to_the_end(pause, row):
    # Worker 1 is busy until 15; worker 2 is free from 10 on.
    result = run_command(
        f"a 10\nb 5 a\nc 10\n{pause}",
        ["chart", "--step", "10", "--workers", "2"],
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.decode().splitlines()[2] == f"2 {row}"


def test_job_goes_before_pause_in_a_step():
    assert_chart(
        "a 5\nb 5\n@pause 5 15", ["--step", "10"],
        "from 0 to 25 step 10", "1 #=#",
    )


def test_named_workers_are_filled_up():
    assert_chart(
        "@worker Anna\n@worker bo\n@worker Christine\na 20\nb 10",
        ["--step", "10"],
        "from 0 to 20 step 10",
        "Anna      ##",
        "bo        #.",
        "Christine ..",
    )


def test_only_workers_who_are_there_set_the_width():
    assert_chart(
        "@worker bo\n@worker Christine\na 15", ["--workers", "1"],
        "from 0 to 15 step 15", "bo #",
    )


def test_numbers_are_filled_up():
    result = run_command("a 1", ["chart", "--workers", "10"])
    lines = result.stdout.decode().splitlines()
    assert lines[1] == "1  #"
    assert lines[10] == "10 ."


def test_clock_changes_points_but_not_the_step():
    assert_chart(
        "a 90", ["--clock", "23:00", "--step", "1h"],
        "from 23:00 to 00:30+1 step 60", "1 ##",
    )


@pytest.mark.parametrize("text", ["", "@worker Anna\n@pause 0 10"])
def test_without_jobs(text):
    assert_chart(text, [], "from 0 to 0 step 15")


@pytest.mark.parametrize(
    "word", ["", "0", "0h0m", "100000", "1667h", "1.5h", "-1", "x", "--clock"],
)
def test_bad_step(word):
    result = run_command("!", ["chart", "--step", word])
    assert_fault(result, 2, b"bad value for --step")


@pytest.mark.parametrize(
    "arguments, fault",
    [
        (["chart", "--step"], b"missing value for --step"),
        (["chart", "--step", "1", "--step", "1"], b"repeated option --step"),
        (["chart", "a"], b"unexpected argument a"),
    ],
)
def test_argument_faults(arguments, fault):
    assert_fault(run_command("", arguments), 2, fault)


@pytest.mark.parametrize("command", ["plan", "summary", "critical"])
def test_other_commands_accept_step(command):
    plain = run_command("a 5", [command])
    stepped = run_command("a 5", [command, "--step", "3"])
    assert_output(stepped, plain.stdout.decode().splitlines())


def test_text_is_checked():
    assert_fault(run_command("a", ["chart"]), 1, b"line 1: no length")
