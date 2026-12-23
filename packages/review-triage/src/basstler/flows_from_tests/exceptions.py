"""
The errors drawing the flows of a change ends in.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from krrood.exceptions import DataclassException

# %% errors


@dataclass
class EnvironmentDoesNotInstall(DataclassException):
    """
    Raised when the packages of a copied commit cannot be installed.
    """

    directory: Path
    """
    The copy.
    """

    output: str
    """
    What the installer said.
    """

    def error_message(self) -> str:
        return (
            f"The packages in {self.directory.as_posix()} do not install:\n{self.output}"
        )

    def suggest_correction(self) -> str:
        return "Run `uv sync --all-packages` at that commit and mend what it reports."
