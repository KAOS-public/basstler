"""
The ``basstler code-modification`` commands: changes to Python source files.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from types import TracebackType

import libcst
from cyclopts import App
from krrood.exceptions import DataclassException

from basstler.code_modification.commands import CodeModificationCommand
from basstler.code_modification.exceptions import ImportFromItselfError
from basstler.code_modification.file_actions import ModuleEdit
from basstler.code_modification.import_relocation import ImportRelocation
from basstler.code_modification.source_tree import SourceTree
from basstler.exit_codes import ExitCode
from basstler.python_module import PythonModule
from basstler.python_source_file import INITIALIZER_STEM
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
    At least one file was rewritten, and none was refused.
    """

    CHANGES_REFUSED = 2
    """
    A change could not be made; the files rewritten nonetheless, if any, are named.
    """


# %% refusing a change


@dataclass(kw_only=True)
class Refusals:
    """
    Reports why a block of a command cannot change what it works on, instead of ending
    the command with a traceback and a status that means something else.
    """

    subject: str
    """
    What the block works on, as it is named to the user.
    """

    are_reported: bool = False
    """
    Whether any block was refused.
    """

    def __enter__(self) -> None:
        """
        Begin the block.
        """

    def __exit__(
        self,
        exception_type: type[BaseException] | None,
        exception: BaseException | None,
        traceback: TracebackType | None,
    ) -> bool:
        """
        :return: Whether the block raised that a name, a file or its source allows no
            change, which is reported.
        """
        if not isinstance(
            exception,
            (DataclassException, OSError, SyntaxError, libcst.ParserSyntaxError),
        ):
            return False
        logger.error("%s: %s", self.subject, exception)
        self.are_reported = True
        return True


# %% rewriting a file


@dataclass(frozen=True, kw_only=True)
class FileRewrite:
    """
    One Python file as it was read, and with the import of a name relocated.
    """

    path: Path
    """
    The file, absolute or relative to the working directory.
    """

    before: SourceTree
    """
    The tree of the file alone, as it was read.
    """

    after: SourceTree
    """
    :attr:`before` with the import relocated.
    """

    @classmethod
    def from_relocation(
        cls, *, path: Path, relocation: ImportRelocation
    ) -> FileRewrite:
        """
        :param path: The file, which is read and left as it is.
        :param relocation: The change to make to it.
        :return: The rewrite making the change.
        :raises ImportFromItselfError: If the file is the module the name moved to.
        """
        before = SourceTree.read(root=Path(), paths=(path,))
        after = ModuleEdit(path=path, action=relocation).apply(target=before).result
        rewrite = cls(path=path, before=before, after=after)
        if before != after and rewrite.holds(module=relocation.new_module):
            raise ImportFromItselfError(module=relocation.new_module)
        return rewrite

    def holds(self, *, module: PythonModule) -> bool:
        """
        :return: Whether the file is where *module* is imported from, as far as the
            directories above it tell.
        """
        path = self.path.resolve()
        location = (
            path.parent if path.stem == INITIALIZER_STEM else path.with_suffix("")
        )
        depth = len(module.parts)
        return (
            location.parts[-depth:] == module.parts
            and not (location.parents[depth - 1] / f"{INITIALIZER_STEM}.py").exists()
        )


# %% the commands


code_modification_app = App(
    name=CodeModificationCommand.group,
    help="Change Python source, leaving every other byte of a file as it is.",
)
"""
The ``code-modification`` command group.
"""


@code_modification_app.command(name=CodeModificationCommand.RELOCATE_IMPORT)
def relocate_import(
    name: str, old_module: str, new_module: str, paths: list[Path] | None = None
) -> CodeModificationExitCode:
    """
    Import a name from the module it moved to in each Python file in *paths*; when one
    of them cannot be changed, it is named and none is written.

    Relative imports, uses as ``module.Name`` and strings, such as the targets of
    patches, are left as they are and not reported.

    :param name: The name that moved.
    :param old_module: The dotted name of the module it moved out of.
    :param new_module: The dotted name of the module it moved to.
    :param paths: The Python files to relocate the import in; one that imports the name
        beside others in one statement, or by ``*``, cannot be changed.
    """
    refusals = Refusals(subject=CodeModificationCommand.RELOCATE_IMPORT)
    rewrites = []
    with refusals:
        relocation = ImportRelocation(
            name=name,
            old_module=PythonModule.from_dotted_name(dotted_name=old_module),
            new_module=PythonModule.from_dotted_name(dotted_name=new_module),
        )
        for path in {path.resolve(): path for path in paths or ()}.values():
            refusals.subject = path.as_posix()
            with refusals:
                rewrites.append(
                    FileRewrite.from_relocation(path=path, relocation=relocation)
                )
    if refusals.are_reported:
        logger.error("No file was rewritten.")
        return CodeModificationExitCode.CHANGES_REFUSED
    exit_code = CodeModificationExitCode.SUCCESS
    for rewrite in rewrites:
        if rewrite.before == rewrite.after:
            continue
        refusals.subject = rewrite.path.as_posix()
        with refusals:
            rewrite.after.write(root=Path(), previous=rewrite.before)
            logger.info("Rewrote %s", rewrite.path.as_posix())
            exit_code = CodeModificationExitCode.CHANGES_MADE
    if refusals.are_reported:
        return CodeModificationExitCode.CHANGES_REFUSED
    return exit_code
