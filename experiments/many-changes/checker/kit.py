"""What a statement file may use: `statement`, `standing` and the way a case runs the program."""

import inspect
from dataclasses import dataclass, field


@dataclass
class Case:
    name: str
    commands: tuple
    check: object

    @property
    def source(self):
        return inspect.getsource(self.check)


@dataclass
class Statement:
    """One thing that must be true of the program, with the cases that show it."""

    name: str
    text: str
    for_every_command: bool
    cases: list = field(default_factory=list)
    exempt: dict = field(default_factory=dict)

    def case(self, *commands):
        """Mark a function `check(run)` as a case; `commands` names the commands for which it shows a standing statement."""

        def add(check):
            self.cases.append(Case(check.__name__, commands, check))
            return check

        return add

    def exempt_command(self, command, reason):
        """Say why a standing statement does not concern a command."""
        self.exempt[command] = reason


STATEMENTS = {}


def _add(name, text, for_every_command):
    if name in STATEMENTS:
        raise ValueError(f"two statements are named {name!r}")
    STATEMENTS[name] = Statement(name, text, for_every_command)
    return STATEMENTS[name]


def statement(name, text):
    """A statement about particular commands."""
    return _add(name, text, False)


def standing(name, text):
    """A statement about every command, also those added later: each needs a case or an exemption with a reason."""
    return _add(name, text, True)
