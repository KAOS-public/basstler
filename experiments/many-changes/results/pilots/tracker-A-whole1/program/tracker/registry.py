"""The table of commands.

A command is a function of the workspace and the command object that returns
the fields of its answer.
"""

from dataclasses import dataclass
from typing import Callable

from tracker import rules
from tracker.errors import Refused


@dataclass(frozen=True)
class Command:
    run: Callable
    reads_only: bool = False
    takes_item: bool = False
    open_to_guests: bool = False


COMMANDS = {}


def reads(name, **traits):
    return _register(name, reads_only=True, **traits)


def writes(name, **traits):
    return _register(name, **traits)


def _register(name, **traits):
    def register(run):
        COMMANDS[name] = Command(run, **traits)
        return run
    return register


def find(name):
    if name not in COMMANDS:
        raise Refused("unknown_command")
    return COMMANDS[name]


def apply(workspace, command):
    """Runs one writing command on a copy and returns the copy and the answer.
    `workspace` stays as it is, also when the command is refused."""
    draft = workspace.draft()
    answer = find(command["do"]).run(draft, command)
    rules.enforce(workspace, draft)
    return draft, answer
