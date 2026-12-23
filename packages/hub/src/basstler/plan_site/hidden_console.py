"""
Run a console program, from one that has no console, in a console of its own that has no
window, and exit with its exit code.
"""

from __future__ import annotations

import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import timedelta

from basstler.program_call import HasCommand, ProgramCall

STOPPED_BY_CONSOLE = 0xC000013A
"""
The exit code of a Windows program its console stopped, by a console control event such
as Ctrl+C or the console closing (``STATUS_CONTROL_C_EXIT``).
"""

# %% the call


@dataclass(frozen=True, kw_only=True)
class HiddenConsoleCall(HasCommand):
    """
    A command run on Windows in a console that has no window, so neither it nor the
    console programs it starts show one, and whose exit code is reported as it is.
    """

    restart_delay: timedelta = timedelta(minutes=1)
    """
    How long to wait before running the command again once its console stopped it.
    """

    settled_after: timedelta = timedelta(minutes=1)
    """
    How long a run lasts before its console stopping it no longer counts as a quick
    stop.
    """

    quick_stop_limit: int = 3
    """
    How many quick stops in a row end the call instead of running the command again.
    """

    def run_to_exit_code(self) -> int:
        """
        Run the command, and run it again in a new console, after :attr:`restart_delay`,
        whenever its console stopped it rather than it failing by itself, unless that
        was the :attr:`quick_stop_limit`-th quick stop in a row.

        :return: The exit code of the command's last run.
        """
        quick_stops_in_a_row = 0
        while True:
            started = time.monotonic()
            exit_code = subprocess.run(
                self.command.words, creationflags=subprocess.CREATE_NO_WINDOW
            ).returncode
            ran_for = timedelta(seconds=time.monotonic() - started)
            if exit_code != STOPPED_BY_CONSOLE:
                return exit_code
            stopped_quickly = ran_for < self.settled_after
            quick_stops_in_a_row = quick_stops_in_a_row + 1 if stopped_quickly else 0
            if quick_stops_in_a_row >= self.quick_stop_limit:
                return exit_code
            time.sleep(self.restart_delay.total_seconds())


if __name__ == "__main__":
    sys.exit(
        HiddenConsoleCall(
            command=ProgramCall.from_command_line(
                arguments=sys.argv[1:], description=__doc__
            )
        ).run_to_exit_code()
    )
