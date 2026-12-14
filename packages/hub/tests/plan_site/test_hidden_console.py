"""
Tests for running a console program in a console that has no window.
"""

from __future__ import annotations

import sys
from datetime import timedelta
from pathlib import Path

import pytest

from basstler.plan_site.hidden_console import HiddenConsoleCall
from basstler.program_call import ProgramCall

from basstler_testing.constants.paths import DatasetLocation

# %% a command its console stops


@pytest.mark.skipif(sys.platform != "win32", reason="runs in a Windows console")
def test_a_command_its_console_stopped_runs_again_and_ends_with_its_later_exit_code(
    tmp_path: Path,
):
    """
    A command stopped by its console, not failing by itself, is run again, and the call
    ends with the exit code of that later run.
    """
    first_run_record = tmp_path / "first-run"
    call = HiddenConsoleCall(
        ProgramCall(
            sys.executable,
            (str(DatasetLocation.CONSOLE_PROGRAM_STOPPED_ONCE), str(first_run_record)),
        ),
        restart_delay=timedelta(0),
    )

    assert call.run_to_exit_code() == 0
