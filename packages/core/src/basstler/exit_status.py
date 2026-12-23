"""
What a command's printed report says about the status its process exits with.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any

from basstler.exit_codes import ExitCode
from basstler.json_model import ValidatedJSONModel


class ExitStatus(ValidatedJSONModel):
    """
    The part of a report naming the status its process exits with.
    """

    status: str
    """
    What the run means, in the word a caller reads or matches on.
    """

    exit_code: int
    """
    The status the process exits with, so acting on the report needs no decoding.
    """

    @classmethod
    def from_exit_code(cls, *, exit_code: ExitCode) -> ExitStatus:
        """
        :param exit_code: The status the process exits with.
        :return: That status, under its own name.
        """
        return cls(status=exit_code.name_for_a_caller, exit_code=int(exit_code))


class CommandReport(ValidatedJSONModel, ABC):
    """
    What a command prints as JSON, led by the status its process exits with.
    """

    @property
    @abstractmethod
    def exit_code(self) -> ExitCode:
        """
        The status the process exits with.
        """

    @property
    def exit_status(self) -> ExitStatus:
        """
        What the report says about :attr:`exit_code`.
        """
        return ExitStatus.from_exit_code(exit_code=self.exit_code)

    def to_json(self) -> dict[str, Any]:
        """
        :return: The report as :meth:`.ValidatedJSONModel.to_json` writes it, led by
            :attr:`exit_status`.
        """
        return {**self.exit_status.to_json(), **super().to_json()}
