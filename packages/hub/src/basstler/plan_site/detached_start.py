"""
Start a command so that it outlives the process tree that asked for it, and return at
once.
"""

from __future__ import annotations

import subprocess
import sys
from dataclasses import dataclass

from basstler.program_call import HasCommand, ProgramCall

# %% the start


@dataclass(frozen=True, kw_only=True)
class DetachedStart(HasCommand):
    """
    A command started in a session of its own - on Windows, in a console of its own that
    has no window - by a process that ends at once, so ending the tree of the process that
    ran this one leaves it running.
    """

    def start(self) -> None:
        """
        Start the command, without waiting for it or giving it this process's streams.
        """
        creation_flags = (
            subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
            if sys.platform == "win32"
            else 0
        )
        subprocess.Popen(
            self.command.words,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=creation_flags,
            start_new_session=True,
        )


if __name__ == "__main__":
    DetachedStart(
        command=ProgramCall.from_command_line(
            arguments=sys.argv[1:], description=__doc__
        )
    ).start()
