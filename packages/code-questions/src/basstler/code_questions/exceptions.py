"""
The errors asking about a commit's code can end in.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import PurePosixPath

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
