"""
Tests for a program started with arguments.
"""

from __future__ import annotations

import sys

import pytest

from basstler.program_call import ProgramCall

# %% the words of a call


def test_a_call_reads_back_from_the_words_it_makes():
    """
    The program and then each argument are the call's words, which make the call again.
    """
    call = ProgramCall("git", ("status", "--short"))

    assert call.words == ("git", "status", "--short")
    assert ProgramCall.from_words(call.words) == call


def test_a_program_alone_is_a_call_without_arguments():
    """
    One word names the program and nothing it is started with.
    """
    assert ProgramCall.from_words(["git"]) == ProgramCall("git")


def test_a_command_line_names_the_program_and_its_own_options():
    """
    Options after the program are the program's, not the command line's.
    """
    arguments = ["python", "-m", "module", "--help"]

    call = ProgramCall.from_command_line(arguments, "runs a program")

    assert call == ProgramCall("python", ("-m", "module", "--help"))


def test_a_command_line_answers_help_without_naming_a_program(
    capsys: pytest.CaptureFixture[str],
):
    """
    ``--help`` alone is the command line's own, and says what it does.
    """
    with pytest.raises(SystemExit) as exit_info:
        ProgramCall.from_command_line(["--help"], "runs a program")

    assert (exit_info.value.code, "runs a program" in capsys.readouterr().out) == (
        0,
        True,
    )


# %% running a call


def test_running_a_call_answers_with_the_programs_status_and_output():
    """
    The program runs with its arguments, and its output is read as UTF-8, which the
    interpreter started here is told to write on every platform.
    """
    script = "import sys; print(sys.argv[1]); sys.exit(3)"

    answer = ProgramCall(
        sys.executable, ("-X", "utf8", "-c", script, "caf\u00e9")
    ).run()

    assert (answer.returncode, answer.stdout.strip()) == (3, "caf\u00e9")


def test_a_call_reads_the_input_it_is_given_in_the_directory_it_is_given(tmp_path):
    """
    The program sees neither this process's input nor its directory.
    """
    script = "import os, sys; print(sys.stdin.read(), os.listdir())"
    (tmp_path / "file").touch()

    answer = ProgramCall(sys.executable, ("-c", script)).run("material", tmp_path)

    assert answer.stdout.strip() == "material ['file']"
