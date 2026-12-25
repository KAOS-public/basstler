"""
The errors raised while applying an action to a module or a source tree.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from krrood.exceptions import DataclassException
from libcst.metadata import CodeRange

from basstler.python_module import PythonModule


@dataclass(kw_only=True)
class ActionTargetMissingError(DataclassException, LookupError):
    """
    Raised when the module an action is applied to has no node where the action expects
    the node it changes.
    """

    location: CodeRange
    """
    Where the action expected the node.
    """

    node_type: str
    """
    The name of the expected node's type.
    """

    def error_message(self) -> str:
        start, end = self.location.start, self.location.end
        return (
            f"no {self.node_type} from {start.line}:{start.column} to "
            f"{end.line}:{end.column} matches the node the action changes"
        )

    def suggest_correction(self) -> str:
        return (
            "Apply the action to the module it was made for, or to the module the "
            "action before it in its plan produced."
        )


class FileExpectation(StrEnum):
    """
    What a file action expects of the file it changes.
    """

    PRESENT = "present"
    """
    The tree holds the file.
    """

    ABSENT = "absent"
    """
    The tree holds no file at the path.
    """

    CONTENT = "holding the content the action names"
    """
    The tree holds the file with exactly the content the action names.
    """


@dataclass(kw_only=True)
class FileActionTargetError(DataclassException, LookupError):
    """
    Raised when the tree a file action is applied to does not hold its file as the action
    expects.
    """

    path: Path
    """
    The file the action changes, relative to the tree's root.
    """

    expectation: FileExpectation
    """
    What the action expected of the file.
    """

    def error_message(self) -> str:
        return f"{self.path.as_posix()} is not {self.expectation}"

    def suggest_correction(self) -> str:
        return (
            "Apply the action to the tree it was made for, or to the tree the action "
            "before it in its plan produced."
        )


@dataclass(kw_only=True)
class FileChangedSinceReadError(DataclassException, RuntimeError):
    """
    Raised when a file about to be written or removed no longer holds what was read from
    it, so the change would undo someone else's edit.
    """

    path: Path
    """
    The file, relative to the tree's root.
    """

    def error_message(self) -> str:
        return (
            f"{self.path.as_posix()} was changed since it was read, so it is left as it "
            "is"
        )

    def suggest_correction(self) -> str:
        return "Make the change again, from what the file holds now."


@dataclass(kw_only=True)
class UnrewritableImportError(DataclassException, ValueError):
    """
    Raised when a relocation would have to rewrite an import whose rewrite changes the
    name the statement binds.
    """

    path: Path
    """
    The module holding the import, relative to the tree's root.
    """

    line: int
    """
    The line the import starts on, counted from one.
    """

    module: str
    """
    The dotted name of the moved module the statement imports.
    """

    def error_message(self) -> str:
        return (
            f"{self.path.as_posix()}:{self.line} imports {self.module} by its dotted "
            "name, which binds a name a moved module no longer has"
        )

    def suggest_correction(self) -> str:
        return (
            f"Import it as 'from <package> import <module>' or 'import {self.module} "
            "as <name>' before relocating it."
        )


@dataclass(kw_only=True)
class InvalidPythonNameError(DataclassException, ValueError):
    """
    Raised when an action is made with a text that Python does not read as a name.
    """

    text: str
    """
    The text given as a name.
    """

    def error_message(self) -> str:
        return f"{self.text!r} is not a name Python code can use here"

    def suggest_correction(self) -> str:
        return (
            "Give a symbol by its own name alone, and a module by its absolute dotted "
            "name; neither may hold a keyword."
        )


@dataclass(kw_only=True)
class ImportRelocationUnsupportedError(DataclassException, ValueError):
    """
    Raised when import statements bring other names beside the moved one, listed or by
    ``*``, which one statement cannot import from two modules.
    """

    module: PythonModule
    """
    The module the statements import from.
    """

    locations: tuple[CodeRange, ...]
    """
    Where each statement is.
    """

    def error_message(self) -> str:
        lines = ", ".join(str(location.start.line) for location in self.locations)
        return (
            f"line {lines}: the import brings other names of {self.module} too, listed "
            "or by *, so it cannot come from another module"
        )

    def suggest_correction(self) -> str:
        return "Import the moved name in a statement of its own, then relocate it."


@dataclass(kw_only=True)
class ImportFromItselfError(DataclassException, ValueError):
    """
    Raised when the module a name moved to imports that name, which relocating the
    import would make it import from itself.
    """

    module: PythonModule
    """
    The module.
    """

    def error_message(self) -> str:
        return f"this file is {self.module}, which would import the name from itself"

    def suggest_correction(self) -> str:
        return "Remove the import: the module defines the name now."
