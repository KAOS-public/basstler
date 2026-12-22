"""
The names of the ``basstler judge`` commands.
"""

from __future__ import annotations

from basstler.basstler_command import BasstlerCommand
from basstler.class_property import classproperty


class JudgeCommand(BasstlerCommand):
    """
    The ``basstler judge`` command group and its commands, by name.
    """

    @classproperty
    def group(cls) -> str:
        """:return: The word that invokes the group."""
        return "judge"

    GATHER = "gather"
    """
    Read the owner's reviews of a repository's pull requests.
    """
    LEARN = "learn"
    """
    Propose criteria and decision kinds from the reviews gathered.
    """
    PREDICT = "predict"
    """
    Predict what the owner would write on a pull request.
    """
    COMPARE = "compare"
    """
    Compare a prediction with what the owner wrote.
    """
    REPORT = "report"
    """
    Show what was caught, missed and raised without need so far.
    """
    PROPOSE_GATES = "propose-gates"
    """
    Propose checks, tests and fixes for the criteria a script could ask.
    """
    CONFIRM = "confirm"
    """
    Confirm a proposed entry for the owner.
    """
    REFUSE = "refuse"
    """
    Drop a proposed entry the owner said no to.
    """
    BACKTEST = "backtest"
    """
    Test the judge on reviews already made.
    """
