"""
Actions that change the files of a source tree, each with its exact inverse.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import libcst

from basstler.code_modification.actions import Action, AppliedAction
from basstler.code_modification.exceptions import (
    FileActionTargetError,
    FileExpectation,
)
from basstler.code_modification.source_tree import SourceTree

# %% moving, creating and deleting files


@dataclass(frozen=True, kw_only=True)
class FileMove(Action[SourceTree]):
    """
    Moves one file to a path no file of the tree holds.
    """

    source: Path
    """
    The file moved, relative to the tree's root.
    """

    destination: Path
    """
    Where it goes, relative to the tree's root.
    """

    def apply(self, *, target: SourceTree) -> AppliedAction[SourceTree]:
        if self.source not in target.files:
            raise FileActionTargetError(
                path=self.source, expectation=FileExpectation.PRESENT
            )
        if self.destination in target.files:
            raise FileActionTargetError(
                path=self.destination, expectation=FileExpectation.ABSENT
            )
        return AppliedAction(
            result=target.change_files(
                added={self.destination: target.files[self.source]},
                removed=(self.source,),
                executable=(self.destination,)
                if self.source in target.executable
                else (),
            ),
            inverse=FileMove(source=self.destination, destination=self.source),
        )


@dataclass(frozen=True, kw_only=True)
class FileCreation(Action[SourceTree]):
    """
    Creates one file at a path no file of the tree holds.
    """

    path: Path
    """
    The file created, relative to the tree's root.
    """

    content: bytes
    """
    What the file holds.
    """

    is_executable: bool = False
    """
    Whether the file is executable.
    """

    def apply(self, *, target: SourceTree) -> AppliedAction[SourceTree]:
        if self.path in target.files:
            raise FileActionTargetError(
                path=self.path, expectation=FileExpectation.ABSENT
            )
        return AppliedAction(
            result=target.change_files(
                added={self.path: self.content},
                removed=(),
                executable=(self.path,) if self.is_executable else (),
            ),
            inverse=FileDeletion(path=self.path, content=self.content),
        )


@dataclass(frozen=True, kw_only=True)
class FileDeletion(Action[SourceTree]):
    """
    Deletes one file holding exactly the content named.
    """

    path: Path
    """
    The file deleted, relative to the tree's root.
    """

    content: bytes
    """
    What the file must hold, and what the inverse creates it with again.
    """

    def apply(self, *, target: SourceTree) -> AppliedAction[SourceTree]:
        if target.files.get(self.path) != self.content:
            raise FileActionTargetError(
                path=self.path, expectation=FileExpectation.CONTENT
            )
        return AppliedAction(
            result=target.change_files(added={}, removed=(self.path,)),
            inverse=FileCreation(
                path=self.path,
                content=self.content,
                is_executable=self.path in target.executable,
            ),
        )


# %% changing a module of the tree


@dataclass(frozen=True, kw_only=True)
class ModuleEdit(Action[SourceTree]):
    """
    Applies an action to one Python module of the tree.
    """

    path: Path
    """
    The module changed, relative to the tree's root; read and written in the encoding it
    declares, UTF-8 where it declares none.
    """

    action: Action[libcst.Module]
    """
    The change made to it.
    """

    def apply(self, *, target: SourceTree) -> AppliedAction[SourceTree]:
        if self.path not in target.files:
            raise FileActionTargetError(
                path=self.path, expectation=FileExpectation.PRESENT
            )
        content = target.files[self.path]
        module = libcst.parse_module(content)
        applied = self.action.apply(target=module)
        # The parser drops a lone carriage return that ends the file.
        dropped_end = content[len(module.bytes) :]
        return AppliedAction(
            result=target.change_files(
                added={self.path: applied.result.bytes + dropped_end}
            ),
            inverse=ModuleEdit(path=self.path, action=applied.inverse),
        )
