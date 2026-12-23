"""The table of commands."""
from dataclasses import dataclass
from typing import Callable

from .fields import optional_name, whole

COMMANDS = {}


@dataclass(frozen=True)
class Command:
    run: Callable  # (state, args) -> further fields of the answer
    fields: tuple
    reads: bool  # only reads: not in the audit, nothing to undo
    listing: str | None  # the list of the answer that `first` shortens


def command(do, *fields, reads=False, listing=None):
    """Registers a function as the command `do`."""
    every = (*fields, optional_name("by"))
    if listing:
        every += (whole("first", 1),)

    def register(run):
        COMMANDS[do] = Command(run, every, reads, listing)
        return run
    return register
