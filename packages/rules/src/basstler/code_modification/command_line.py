"""
The ``basstler code-modification`` commands: reversible changes to Python source.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import libcst
from cyclopts import App

from basstler.code_modification.actions import Action, ActionPlan
from basstler.code_modification.commands import CodeModificationCommand
from basstler.code_modification.exceptions import ImportRelocationUnsupportedError
from basstler.code_modification.file_actions import ModuleEdit
from basstler.code_modification.import_relocation import ImportRelocation
from basstler.code_modification.positions import PositionedModule
from basstler.code_modification.renames import SymbolRename
from basstler.code_modification.source_tree import SourceTree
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

    CHANGES_REFUSED = 2
    """
    A file holds a place the command cannot change, so no file was rewritten.
    """


# %% rewriting files


@dataclass(frozen=True, kw_only=True)
class FileRewrite:
    """
    One action applied to each of a set of Python files.
    """

    action: Action[libcst.Module]
    """
    The change made to each file.
    """

    paths: tuple[Path, ...]
    """
    The files, absolute or relative to the working directory.
    """

    def write(self) -> CodeModificationExitCode:
        """
        Write every file the action changes, once the action is applied to all of them,
        and name each one written.

        :return: The exit status that says whether any file was written.
        """
        root = Path()
        tree = SourceTree.read(root=root, paths=self.paths)
        plan = ActionPlan(
            actions=tuple(
                ModuleEdit(path=path, action=self.action) for path in tree.files
            )
        )
        rewritten = plan.apply(target=tree).result
        if rewritten == tree:
            return CodeModificationExitCode.SUCCESS
        rewritten.write(root=root, previous=tree)
        for path, content in rewritten.files.items():
            if content != tree.files[path]:
                logger.info("Rewrote %s", path.as_posix())
        return CodeModificationExitCode.CHANGES_MADE


# %% the commands


code_modification_app = App(
    name=CodeModificationCommand.group,
    help="Change Python source in ways that can be undone exactly.",
)
"""
The ``code-modification`` command group.
"""


@code_modification_app.command(name=CodeModificationCommand.RENAME)
def rename(
    old_name: str,
    new_name: str,
    paths: list[Path] | None = None,
    *,
    include_mentions: bool = False,
) -> CodeModificationExitCode:
    """
    Rename a symbol in each Python file in *paths* wherever it is named; a file is
    written only once every file is renamed.

    :param old_name: The identifier to replace.
    :param new_name: The identifier that replaces it.
    :param paths: The Python files to rename in.
    :param include_mentions: Whether comments and strings that mention the old name
        name the new one too.
    """
    return FileRewrite(
        action=SymbolRename(
            old_name=old_name, new_name=new_name, include_mentions=include_mentions
        ),
        paths=tuple(paths or ()),
    ).write()


@code_modification_app.command(name=CodeModificationCommand.RELOCATE_IMPORT)
def relocate_import(
    name: str, old_module: str, new_module: str, paths: list[Path] | None = None
) -> CodeModificationExitCode:
    """
    Import a name from the module it moved to in each Python file in *paths*; none is
    written when one imports other names in the same statement.

    :param name: The name that moved.
    :param old_module: The dotted name of the module it moved out of.
    :param new_module: The dotted name of the module it moved to.
    :param paths: The Python files to relocate the import in.
    """
    relocation = ImportRelocation(
        name=name, old_module=old_module, new_module=new_module
    )
    rewrite = FileRewrite(action=relocation, paths=tuple(paths or ()))
    refusals = [
        (path, occurrence.location)
        for path in rewrite.paths
        for occurrence in relocation.occurrences(
            module=PositionedModule(module=libcst.parse_module(path.read_bytes()))
        )
        if occurrence.names_others
    ]
    for path, location in refusals:
        logger.error(
            "%s:%d: %s",
            path.as_posix(),
            location.start.line,
            ImportRelocationUnsupportedError(location=location),
        )
    if refusals:
        return CodeModificationExitCode.CHANGES_REFUSED
    return rewrite.write()
