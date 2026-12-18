"""
What a playbook step run by a hook raised instead of doing its work.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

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
    def description(self) -> str:
        """
        The failure in one line, naming the subject, the error's type and its message.
        """
        return f"{self.subject} raised {type(self.error).__name__}: {self.error}"
