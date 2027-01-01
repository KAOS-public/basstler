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


def call_stopped_on_runs(
    run_records: Path,
    stopped_runs: int,
    settled_after: timedelta,
    quick_stop_limit: int = 2,
) -> HiddenConsoleCall:
    """
    :param run_records: The directory each run of the command leaves a file in.
    :param stopped_runs: How many runs its console stops before one succeeds.
    :param settled_after: How long a run lasts before its stop no longer counts as quick.
    :param quick_stop_limit: How many quick stops in a row end the call.
    :return: A call of that command, restarted without waiting.
    """
    run_records.mkdir()
    return HiddenConsoleCall(
        command=ProgramCall(
            program=sys.executable,
            arguments=(
                DatasetLocation.CONSOLE_PROGRAM_STOPPED.as_posix(),
                str(run_records),
                str(stopped_runs),
            ),
        ),
        restart_delay=timedelta(0),
        settled_after=settled_after,
        quick_stop_limit=quick_stop_limit,
    )


@pytest.mark.skipif(sys.platform != "win32", reason="runs in a Windows console")
def test_a_command_its_console_stopped_runs_again_and_ends_with_its_later_exit_code(
    tmp_path: Path,
):
    """
    A command stopped by its console, not failing by itself, is run again, and the call
    ends with the exit code of that later run.
    """
    call = call_stopped_on_runs(
        tmp_path / "runs", stopped_runs=1, settled_after=timedelta(hours=1)
    )

    assert call.run_to_exit_code() == 0


@pytest.mark.skipif(sys.platform != "win32", reason="runs in a Windows console")
def test_a_command_its_console_keeps_stopping_quickly_is_given_up_on(tmp_path: Path):
    """
    A command its console stops on every run, each before it settled, is run
    :attr:`HiddenConsoleCall.quick_stop_limit` times, and the call ends as it was
    stopped.
    """
    run_records = tmp_path / "runs"
    call = call_stopped_on_runs(
        run_records, stopped_runs=sys.maxsize, settled_after=timedelta(hours=1)
    )

    assert call.run_to_exit_code() == STOPPED_BY_CONSOLE
    assert len(list(run_records.iterdir())) == call.quick_stop_limit


@pytest.mark.skipif(sys.platform != "win32", reason="runs in a Windows console")
def test_a_command_stopped_after_it_settled_is_restarted_past_the_quick_stop_limit(
    tmp_path: Path,
):
    """
    Stops of runs that settled first do not count toward the quick stop limit, so the
    command is run again after more stops than it allows.
    """
    run_records = tmp_path / "runs"
    quick_stop_limit = 2
    stopped_runs = quick_stop_limit + 1
    call = call_stopped_on_runs(
        run_records,
        stopped_runs=stopped_runs,
        settled_after=timedelta(0),
        quick_stop_limit=quick_stop_limit,
    )
    runs_until_success = stopped_runs + 1

    assert call.run_to_exit_code() == 0
    assert len(list(run_records.iterdir())) == runs_until_success
