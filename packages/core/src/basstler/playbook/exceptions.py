"""
The errors a playbook raises when it is built or read wrongly.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from krrood.exceptions import DataclassException

from basstler.playbook.component import PlaybookComponent


@dataclass(kw_only=True)
class ComponentNotInPlaybook(DataclassException, LookupError):
    """
    Raised when a component to leave out of a playbook is not in it.
    """

    component: PlaybookComponent
    """
    The component that was not found.
    """

    def error_message(self) -> str:
        return f"the playbook holds no {self.component!r}, so it cannot be left out"

    def suggest_correction(self) -> str:
        return (
            "Leave out only components the playbook holds; list them with "
            "Playbook.components."
        )


@dataclass(kw_only=True)
class PlaybookNotDeclared(DataclassException, LookupError):
    """
    Raised when a project's playbook module does not declare its playbook.
    """

    path: Path
    """
    The module that was read.
    """

    variable: str
    """
    The module-level name the playbook is read from.
    """

    def error_message(self) -> str:
        return f"{self.path} declares no Playbook named {self.variable}"

    def suggest_correction(self) -> str:
        return (
            f"Assign the project's playbook to {self.variable} in {self.path}, for "
            f"example {self.variable} = DefaultPlaybook(), or delete the file to use "
            "the default playbook."
        )


@dataclass(kw_only=True)
class MisregisteredHookStep(DataclassException, LookupError):
    """
    Raised when a hook step is registered where its hook does not look for it.
    """

    step_path: str
    """
    The step's class, as ``module:class``.
    """

    registration: str
    """
    The entry point group or the contribution it is registered in.
    """

    def error_message(self) -> str:
        return (
            f"no hook runs {self.step_path}, as it is registered in {self.registration}"
        )

    def suggest_correction(self) -> str:
        return (
            "Register the class in its distribution's pyproject.toml, under the entry "
            "point group its group attribute names, then install the distribution again."
        )


@dataclass(kw_only=True)
class ReportLineNotPrintable(DataclassException, ValueError):
    """
    Raised when a session-start step reports a line the summary cannot print as one row.
    """

    line: str
    """
    The line the step reported.
    """

    def error_message(self) -> str:
        return f"the step reported {self.line!r}, which holds an unprintable character"

    def suggest_correction(self) -> str:
        return "Report one line of text, without line breaks or control characters."
