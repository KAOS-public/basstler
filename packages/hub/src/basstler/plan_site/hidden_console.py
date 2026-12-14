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


@dataclass(frozen=True)
class HiddenConsoleCall(HasCommand):
    """
    A command run on Windows in a console that has no window, so neither it nor the
    console programs it starts show one, and whose exit code is reported as it is.
    """

    restart_delay: timedelta = timedelta(minutes=1)
    """
    How long to wait before running the command again once its console stopped it.
    """

    restart_limit: int = 3
    """
    How many times the command is run again, at most, after its console stopped it.
    """

    def run_to_exit_code(self) -> int:
        """
        Run the command, and run it again in a new console, after :attr:`restart_delay`
        and up to :attr:`restart_limit` times, whenever its console stopped it rather
        than it failing by itself.

        :return: The exit code of the command's last run.
        """
        for restarts in range(self.restart_limit + 1):
            if restarts > 0:
                time.sleep(self.restart_delay.total_seconds())
            exit_code = subprocess.run(
                self.command.words, creationflags=subprocess.CREATE_NO_WINDOW
            ).returncode
            if exit_code != STOPPED_BY_CONSOLE:
                return exit_code
        return exit_code


if __name__ == "__main__":
    sys.exit(
        HiddenConsoleCall(
            ProgramCall.from_command_line(sys.argv[1:], __doc__)
        ).run_to_exit_code()
    )
