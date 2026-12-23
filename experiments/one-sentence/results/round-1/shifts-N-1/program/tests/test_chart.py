import pytest
from test_faults import run

EXAMPLE = b"build 30\nsweep 15\n@pause 30 5\npaint 20 build\n"


def chart(text, *arguments):
    """The lines printed by a successful `chart`."""
    code, out, err = run(text, "chart", *arguments)
    assert (code, err) == (0, b"")
    return out.decode().splitlines()


def test_example_of_the_requirement():
    lines = chart(EXAMPLE, "--step", "10", "--workers", "2")
    assert lines == ["from 0 to 55 step 10", "1 ######", "2 ##.=.."]


def test_a_step_is_15_minutes_by_default():
    assert chart(b"a 31\n") == ["from 0 to 31 step 15", "1 ###"]


@pytest.mark.parametrize(
    "word, step, row",
    [("1", 1, "###"), ("2m", 2, "##"), ("1h", 60, "#"), ("99999", 99999, "#")],
)
def test_step_takes_every_form_of_a_length(word, step, row):
    lines = chart(b"a 3\n", "--step", word)
    assert lines == [f"from 0 to 3 step {step}", f"1 {row}"]


@pytest.mark.parametrize("word", ["0", "100000", "1.5h", "x", ""])
def test_bad_step(word):
    result = run(b"a 3\n", "chart", "--step", word)
    assert result == (2, b"", b"error: bad value for --step\n")


def test_other_commands_accept_the_step():
    assert run(b"a 3\n", "plan", "--step", "5") == (0, b"0 3 a\n", b"")


def test_names_are_padded_and_idle_workers_are_shown():
    text = b"@worker Al\n@worker Barbara\n@worker Cy\nx 20 on=Barbara\n"
    assert chart(text, "--step", "10") == [
        "from 0 to 20 step 10",
        "Al      ..",
        "Barbara ##",
        "Cy      ..",
    ]


def test_left_out_workers_do_not_widen_the_names():
    text = b"@worker Al\n@worker Barbara\nx 5\n"
    assert chart(text, "--workers", "1") == ["from 0 to 5 step 15", "Al #"]


def test_a_job_goes_before_a_pause_in_the_same_step():
    text = b"a 5\n@pause 5 10\nb 5 a\n"
    assert chart(text, "--step", "10") == ["from 0 to 20 step 10", "1 ##"]


def test_steps_touching_a_job_or_pause_only_at_an_edge():
    text = b"@pause 10 10\na 10\nb 10 a\n"
    assert chart(text, "--step", "10") == ["from 0 to 30 step 10", "1 #=#"]


def test_pause_after_the_end_is_not_in_the_cut_off_step():
    text = b"a 5\n@pause 5 5\n@pause 50 5\n"
    assert chart(text, "--step", "10") == ["from 0 to 5 step 10", "1 #"]


@pytest.mark.parametrize("text", [b"", b"# none\n@worker Al\n@pause 0 5\n"])
def test_text_without_jobs(text):
    assert chart(text) == ["from 0 to 0 step 15"]


def test_clock_applies_to_both_points_but_not_to_the_step():
    lines = chart(b"a 1h\n", "--clock", "23:30", "--step", "30")
    assert lines == ["from 23:30 to 00:30+1 step 30", "1 ##"]


def test_faults_in_the_text():
    assert run(b"a\n", "chart") == (1, b"", b"error: line 1: no length\n")
