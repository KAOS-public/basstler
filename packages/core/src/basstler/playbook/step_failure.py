"""
What a playbook step run by a hook raised, and the warning a hook prints for the steps
that failed.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Annotated

from pydantic import Field

from basstler.json_model import ValidatedJSONModel

# %% a step's failure


@dataclass(frozen=True)
class StepFailure:
    """
    An error a step raised, or its ending the process, instead of doing its work.
    """

    subject: str
    """
    What failed, such as a step's class name.
    """

    error: BaseException
    """
    What it raised.
    """

    @classmethod
    def caught[**Parameters, Result](
        cls,
        subject: str,
        action: Callable[Parameters, Result],
        *arguments: Parameters.args,
        **keyword_arguments: Parameters.kwargs,
    ) -> Result | StepFailure:
        """
        :param subject: What *action* does, named in the failure.
        :param action: The work, called with *arguments* and *keyword_arguments*.
        :return: What *action* returns, or its failure when it raises or ends the
            process.
        """
        try:
            return action(*arguments, **keyword_arguments)
        except (Exception, SystemExit) as error:  # a step's failure never ends a hook
            return cls(subject, error)

    @property
    def cause(self) -> str:
        """
        What failed and the error's type, which stay the same when its message changes.
        """
        return f"{self.subject} raised {type(self.error).__name__}"

    @property
    def description(self) -> str:
        """
        The failure in one line: its :attr:`cause` and the error's message.
        """
        return f"{self.cause}: {self.error}"


# %% what the user is told


class UndoneWork(StrEnum):
    """
    What a hook's failed steps leave undone, as its warning starts.
    """

    NOT_RECORDED = "not recorded"
    """
    A record of what happened in the session was not written.
    """

    NOT_STAMPED = "not stamped"
    """
    The stamp saying which hooks are in force was not written.
    """

    NOT_CHECKED = "not checked"
    """
    A tool call was not checked by a gate, which let it through.
    """


class HookWarning(ValidatedJSONModel):
    """
    What a hook prints to warn the user, without changing what the session does.
    """

    message: Annotated[str, Field(alias="systemMessage")]
    """
    The warning, as Claude Code shows it to the user.
    """

    @classmethod
    def for_failures(
        cls, undone: UndoneWork, failures: Sequence[StepFailure]
    ) -> HookWarning | None:
        """
        :param undone: What the failed steps left undone.
        :param failures: The steps that failed, in the order they ran.
        :return: The warning naming each, ``None`` when none failed.
        """
        if not failures:
            return None
        descriptions = "; ".join(failure.description for failure in failures)
        return cls(f"{undone}: {descriptions}")
