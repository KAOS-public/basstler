"""
The ``basstler code-modification`` commands: refactoring the Python files given.
"""

from __future__ import annotations

from abc import ABC
from dataclasses import dataclass
from typing import Annotated

import libcst
from cyclopts import Parameter
from cyclopts.types import ExistingFile

from basstler.basstler_command import ExecutableCommand
from basstler.class_property import classproperty
from basstler.code_modification.actions import Action
from basstler.code_modification.commands import CodeModificationCommand
from basstler.code_modification.import_relocation import ImportRelocation
from basstler.code_modification.source_file import EditablePythonSourceFile
from basstler.code_modification.symbol_rename import SymbolRename
from basstler.exit_codes import ExitCode
from basstler.standard_streams import StandardStreamHandler

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its commands print through.
"""


class CodeModificationExitCode(ExitCode):
    """
    What a ``basstler code-modification`` command's exit status tells its caller.
    """

    SUCCESS = 0
    """
    Nothing needed changing.
    """

    CHANGES_MADE = 1
    """
    At least one file was rewritten.
    """


@dataclass(kw_only=True)
class FileModificationCommand(ExecutableCommand, ABC):
    """
    Applies an action to each of some Python files.
    """

    action: Action[libcst.Module]
    """
    The action.
    """

    paths: Annotated[
        tuple[ExistingFile, ...], Parameter(consume_multiple=True, negative=())
    ]
    """
    The Python files to change.
    """

    def run(self) -> CodeModificationExitCode:
        """
        Write each file the action changes, and say so, once it was applied to all of
        them, so that a file it refuses leaves every file as it is.
        """
        files = [EditablePythonSourceFile(path=path) for path in self.paths]
        sources = {
            file: self.action.apply(target=file.parse()).result.code for file in files
        }
        changed = {
            file: source for file, source in sources.items() if source != file.read()
        }
        for file, source in changed.items():
            file.write(text=source)
            logger.info("Changed %s", file.path.as_posix())
        if changed:
            return CodeModificationExitCode.CHANGES_MADE
        return CodeModificationExitCode.SUCCESS


@dataclass(kw_only=True)
class RenameCommand(FileModificationCommand):
    """
    Rename a symbol wherever the files name it. Every name spelled alike is renamed,
    whatever it refers to.
    """

    action: Annotated[SymbolRename, Parameter(name="*")]
    """
    The rename, whose fields are options of the command.
    """

    @classproperty
    def command_name(cls) -> CodeModificationCommand:
        """:return: The name of the command."""
        return CodeModificationCommand.RENAME


@dataclass(kw_only=True)
class RelocateImportCommand(FileModificationCommand):
    """
    Import a name from the module it moved to wherever the files import it.
    """

    action: Annotated[ImportRelocation, Parameter(name="*")]
    """
    The relocation, whose fields are options of the command.
    """

    @classproperty
    def command_name(cls) -> CodeModificationCommand:
        """:return: The name of the command."""
        return CodeModificationCommand.RELOCATE_IMPORT
