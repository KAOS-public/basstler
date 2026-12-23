"""
The errors asking about a commit's code can end in.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Self

from krrood.exceptions import DataclassException


@dataclass
class NameNotInCatalogue(DataclassException, LookupError):
    """
    Raised when a question names something the commit neither defines nor refers to.
    """

    qualified_name: str
    """
    The name asked about.
    """

    similar_names: tuple[str, ...]
    """
    The qualified names ending in the same last name.
    """

    unreadable_files: tuple[PurePosixPath, ...] = ()
    """
    The Python files of the commit that cannot be read, one of which may define it.
    """

    def error_message(self) -> str:
        message = f"the commit neither defines nor refers to {self.qualified_name!r}"
        if not self.unreadable_files:
            return message
        files = ", ".join(str(file) for file in self.unreadable_files)
        return f"{message}, as far as its files can be read; these cannot: {files}"

    def suggest_correction(self) -> str:
        if not self.similar_names:
            return "give the full dotted path it is defined or imported by"
        return f"give its full dotted path: {' or '.join(self.similar_names)}"


@dataclass
class NameInSeveralFiles(DataclassException, LookupError):
    """
    Raised when several files of the commit define the name a question is about.
    """

    qualified_name: str
    """
    The name asked about.
    """

    files: tuple[PurePosixPath, ...]
    """
    The files defining it, in order.
    """

    def error_message(self) -> str:
        return f"{len(self.files)} files of the commit define {self.qualified_name!r}"

    def suggest_correction(self) -> str:
        return f"name the file too: {' or '.join(str(file) for file in self.files)}"


@dataclass
class SubjectNotUnderstood(DataclassException, ValueError):
    """
    Raised when a condition asks about something no kind of subject is written as.
    """

    text: str
    """
    What it asks about, as written.
    """

    known_forms: tuple[str, ...]
    """
    What it may be written as.
    """

    def error_message(self) -> str:
        return f"{self.text!r} names nothing a function can read or change"

    def suggest_correction(self) -> str:
        return f"write one of: {', '.join(self.known_forms)}"


@dataclass
class ConditionNotUnderstood(DataclassException, ValueError):
    """
    Raised when the text of a question is no combination of conditions.
    """

    text: str
    """
    The part that is none.
    """

    known_forms: tuple[str, ...]
    """
    The conditions there are, as they are written.
    """

    def error_message(self) -> str:
        return f"{self.text!r} is no condition on a function"

    def suggest_correction(self) -> str:
        return (
            f"combine these with and, or, not and brackets: "
            f"{', '.join(self.known_forms)}"
        )


@dataclass
class FunctionNotInCommit(DataclassException, LookupError):
    """
    Raised when a question names something the commit neither defines nor calls.
    """

    qualified_name: str
    """
    The name asked about.
    """

    similar_names: tuple[str, ...]
    """
    The names ending in the same last name, or of what it holds.
    """

    @classmethod
    def from_names(cls, qualified_name: str, names: Iterable[str]) -> Self:
        """
        :param qualified_name: The name asked about.
        :param names: The names it could have been.
        :return: The error, suggesting the similar ones.
        """
        last_name = qualified_name.rpartition(".")[2]
        return cls(
            qualified_name,
            tuple(
                sorted(
                    {
                        name
                        for name in names
                        if name.rpartition(".")[2] == last_name
                        or name.rpartition(".")[0] == qualified_name
                    }
                )
            ),
        )

    def error_message(self) -> str:
        return (
            f"{self.qualified_name!r} is no function of the commit, nor something it is "
            f"seen to call"
        )

    def suggest_correction(self) -> str:
        if not self.similar_names:
            return "give the full dotted path of a function"
        return f"give one of: {', '.join(self.similar_names)}"
