"""
Which sources the repository's type check reads, and the excuses it refuses in them.
"""

from __future__ import annotations

import re
import tomllib
from enum import StrEnum
from pathlib import Path
from typing import Annotated

from basstler.class_property import classproperty
from basstler.json_model import ValidatedJSONModel
from basstler.locations import FileSuffix, WorkspaceLocation
from basstler.regular_expression import (
    RegularExpression,
    Separator,
    Wildcard,
)
from basstler.text_file import TextFile
from pydantic import Field

# %% the settings


class CheckedFileSuffix(StrEnum):
    """
    The endings of the files Pyrefly checks.
    """

    SOURCE = FileSuffix.PYTHON
    """
    A Python source file.
    """

    STUB = FileSuffix.PYTHON_STUB
    """
    The types of a module, without its code.
    """

    WINDOWS_SOURCE = ".pyw"
    """
    A Python source file Windows runs without a console.
    """

    NOTEBOOK = ".ipynb"
    """
    A Jupyter notebook.
    """


class TypeCheckSettings(ValidatedJSONModel):
    """
    The ``[tool.pyrefly]`` table of a ``pyproject.toml``.
    """

    project_includes: Annotated[
        tuple[Path, ...], Field(alias="project-includes", min_length=1)
    ]
    """
    The directories checked, relative to the one the file lies in.
    """

    @classproperty
    def unspecific_excuse(cls) -> re.Pattern[str]:
        """
        An excuse that names no kind of error: it silences every error on its line, or
        in its whole file.

        >>> pattern = TypeCheckSettings.unspecific_excuse
        >>> comments = ("# pyrefly: ignore", "# pyrefly: ignore[bad-return] reason")
        >>> [bool(pattern.search(comment)) for comment in comments]
        [True, False]
        """
        whitespace = Separator.WHITESPACE.zero_or_more()
        return RegularExpression.sequence(
            "#",
            whitespace,
            "pyrefly:",
            whitespace,
            "ignore",
            RegularExpression.negative_lookahead(piece="["),
            Wildcard.ANY_CHARACTER_EXCEPT_LINE_BREAK.zero_or_more(),
        ).compiled()

    @classmethod
    def read(cls, *, directory: Path) -> TypeCheckSettings:
        """
        :param directory: The workspace's root.
        :return: The settings its ``pyproject.toml`` holds.
        """
        metadata = tomllib.loads(
            TextFile(path=directory / WorkspaceLocation.METADATA).read()
        )
        return cls.from_json(data=metadata["tool"]["pyrefly"])

    @staticmethod
    def checked_files(*, directory: Path) -> list[Path]:
        """
        :param directory: A directory to check.
        :return: The files Pyrefly checks in it, at any depth.
        """
        return [
            path
            for path in sorted(directory.rglob("*"))
            if path.suffix in set(CheckedFileSuffix)
        ]

    @classmethod
    def unspecific_excuses(cls, *, path: Path) -> list[str]:
        """
        :param path: A Python file.
        :return: Every :attr:`unspecific_excuse` in it, as written.
        """
        return cls.unspecific_excuse.findall(TextFile(path=path).read())
