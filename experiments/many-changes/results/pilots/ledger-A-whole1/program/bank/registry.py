"""Which function runs which command.

A handler takes the state and the command and returns the fields of its
answer. It must either refuse before changing anything or succeed.
"""

from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class Command:
    run: Callable
    reads_only: bool


COMMANDS = {}


def command(name, reads_only=False):
    def register(run):
        COMMANDS[name] = Command(run, reads_only)
        return run
    return register
