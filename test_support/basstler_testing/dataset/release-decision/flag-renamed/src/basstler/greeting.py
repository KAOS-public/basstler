"""
A command group whose module refuses to be imported.
"""

from __future__ import annotations

from enum import StrEnum

from cyclopts import App


class GreetingCommand(StrEnum):
    """
    The commands of the group.
    """

    SAY = "say-hello"
    """
    Greet somebody.
    """


greeting_app = App(name="greeting")
"""
The group.
"""


@greeting_app.command(name=GreetingCommand.SAY)
def say(*, person: str, repetitions: int = 1) -> None:
    """
    Greet *person*.
    """


raise RuntimeError("a release decision never runs the code it reads")
