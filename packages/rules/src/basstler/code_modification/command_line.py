"""
The ``basstler code-modification`` commands: refactoring the Python files given.
"""

from __future__ import annotations

from dataclasses import dataclass

import libcst
from cyclopts import App
from cyclopts.types import ExistingFile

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


@dataclass(frozen=True, kw_only=True)
class FileModification:
    """
    An action applied to each of some Python files.
    """

    action: Action[libcst.Module]
    """
    The action.
    """

    files: tuple[EditablePythonSourceFile, ...]
    """
    The files.
    """

    def write(self) -> CodeModificationExitCode:
        """
        Write each file the action changes, and say so, once it was applied to all of
        them, so that a file it refuses leaves every file as it is.

        :return: Whether any file was rewritten.
        """
        sources = {
            file: self.action.apply(target=file.parse()).result.code
            for file in self.files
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


code_modification_app = App(
    name=CodeModificationCommand.group,
    help="Refactor the Python files given.",
)
"""
The ``code-modification`` command group.
"""


@code_modification_app.command(name=CodeModificationCommand.RENAME)
def rename(
    old_name: str,
    new_name: str,
    paths: tuple[ExistingFile, ...],
    *,
    include_mentions: bool = False,
) -> CodeModificationExitCode:
    """
    Rename a symbol wherever the files in *paths* name it. Every name spelled alike is
    renamed, whatever it refers to.

    :param old_name: The identifier to replace.
    :param new_name: The identifier that replaces it.
    :param paths: The Python files to rename it in.
    :param include_mentions: Also rename it in the comments and strings mentioning it.
    """
    return FileModification(
        action=SymbolRename(
            old_name=old_name, new_name=new_name, include_mentions=include_mentions
        ),
        files=tuple(EditablePythonSourceFile(path=path) for path in paths),
    ).write()


@code_modification_app.command(name=CodeModificationCommand.RELOCATE_IMPORT)
def relocate_import(
    name: str, old_module: str, new_module: str, paths: tuple[ExistingFile, ...]
) -> CodeModificationExitCode:
    """
    Import a name from the module it moved to wherever the files in *paths* import it.

    :param name: The name that moved.
    :param old_module: The dotted name of the module it moved out of.
    :param new_module: The dotted name of the module it moved to.
    :param paths: The Python files to change the imports of.
    """
    return FileModification(
        action=ImportRelocation(
            name=name, old_module=old_module, new_module=new_module
        ),
        files=tuple(EditablePythonSourceFile(path=path) for path in paths),
    ).write()
