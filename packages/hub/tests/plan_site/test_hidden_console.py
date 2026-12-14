"""
Tests for running a console program in a console that has no window.
"""

from __future__ import annotations

import sys
from datetime import timedelta
from pathlib import Path

import pytest

from basstler.plan_site.hidden_console import STOPPED_BY_CONSOLE, HiddenConsoleCall
from basstler.program_call import ProgramCall

from basstler_testing.constants.paths import DatasetLocation

# %% a command its console stops


def call_stopped_on_runs(run_records: Path, stopped_runs: int) -> HiddenConsoleCall:
    """
    :param run_records: The directory each run of the command leaves a file in.
    :param stopped_runs: How many runs its console stops before one succeeds.
    :return: A call of that command, restarted without waiting.
    """
    run_records.mkdir()
    return HiddenConsoleCall(
        ProgramCall(
            sys.executable,
            (
                str(DatasetLocation.CONSOLE_PROGRAM_STOPPED),
                str(run_records),
                str(stopped_runs),
            ),
        ),
        restart_delay=timedelta(0),
    )


@pytest.mark.skipif(sys.platform != "win32", reason="runs in a Windows console")
def test_a_command_its_console_stopped_runs_again_and_ends_with_its_later_exit_code(
    tmp_path: Path,
):
    """
    A command stopped by its console, not failing by itself, is run again, and the call
    ends with the exit code of that later run.
    """
    call = call_stopped_on_runs(tmp_path / "runs", stopped_runs=1)

    assert call.run_to_exit_code() == 0


@pytest.mark.skipif(sys.platform != "win32", reason="runs in a Windows console")
def test_a_command_its_console_keeps_stopping_is_restarted_only_up_to_the_limit(
    tmp_path: Path,
):
    """
    A command its console stops on every run is run again at most
    :attr:`HiddenConsoleCall.restart_limit` times, and the call ends as it was stopped.
    """
    run_records = tmp_path / "runs"
    call = call_stopped_on_runs(run_records, stopped_runs=sys.maxsize)
    runs_allowed = call.restart_limit + 1

    assert call.run_to_exit_code() == STOPPED_BY_CONSOLE
    assert len(list(run_records.iterdir())) == runs_allowed
