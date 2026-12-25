"""
Tests for :mod:`basstler.code_modification.command_line`: which files a command
rewrites, which it refuses to, and what it tells its caller about either.
"""

from __future__ import annotations

import itertools
import shutil
from pathlib import Path

import pytest

from basstler.code_modification.command_line import (
    CodeModificationExitCode,
    code_modification_app,
)
from basstler.code_modification.commands import CodeModificationCommand
from basstler.code_modification.source_tree import SourceTree
from basstler.code_rules.contribution import RulesContribution
from basstler.playbook.command_group import CommandGroup

from basstler_testing.constants.paths import CodeModificationSnippet

# %% the files and the command run on them


@pytest.fixture
def directory(tmp_path, monkeypatch) -> Path:
    """
    :return: The working directory, holding ``first.py``, ``second.py`` and ``third.py``
        that import ``Mover`` from ``helpers``.
    """
    monkeypatch.chdir(tmp_path)
    for name in ("first.py", "second.py", "third.py"):
        shutil.copyfile(CodeModificationSnippet.RELOCATED_IMPORT_BEFORE, name)
    return tmp_path


def relocate(
    *paths: str,
    name: str = "Mover",
    old_module: str = "helpers",
    new_module: str = "relocated",
) -> CodeModificationExitCode:
    """
    Relocate the import of *name* in the files at *paths*.

    :return: The status the command ends the process with.
    """
    with pytest.raises(SystemExit) as ended:
        code_modification_app(
            [
                CodeModificationCommand.RELOCATE_IMPORT,
                name,
                old_module,
                new_module,
                *paths,
            ]
        )
    return CodeModificationExitCode(ended.value.code)


def holds_the_relocated_import(path: Path) -> bool:
    """
    :return: Whether the file at *path* is the snippet once ``Mover`` is relocated, not
        the snippet as it was.
    """
    content = path.read_bytes()
    assert content in (
        CodeModificationSnippet.RELOCATED_IMPORT_BEFORE.read_bytes(),
        CodeModificationSnippet.RELOCATED_IMPORT_AFTER.read_bytes(),
    )
    return content == CodeModificationSnippet.RELOCATED_IMPORT_AFTER.read_bytes()


def test_the_commands_are_registered():
    """
    The default playbook mounts the command group.
    """
    assert (
        CommandGroup(app=code_modification_app) in RulesContribution.playbook_components
    )


# %% rewriting


def test_each_file_importing_the_name_is_rewritten_and_named(directory, capsys):
    """
    A file that does not import the name is neither written nor named.
    """
    shutil.copyfile(CodeModificationSnippet.TWO_CALLS, "other.py")

    status = relocate("first.py", "other.py", "second.py")

    assert status is CodeModificationExitCode.CHANGES_MADE
    assert holds_the_relocated_import(directory / "first.py")
    assert holds_the_relocated_import(directory / "second.py")
    assert capsys.readouterr().out == "Rewrote first.py\nRewrote second.py\n"


def test_a_file_already_rewritten_needs_no_change(directory, capsys):
    """
    Running the command again finds nothing to do and says so by its status alone.
    """
    relocate("first.py")
    capsys.readouterr()

    assert relocate("first.py") is CodeModificationExitCode.SUCCESS
    assert capsys.readouterr().out == ""


def test_a_file_given_twice_is_rewritten_once(directory, capsys):
    """
    The second mention of a file is not taken for one someone else changed.
    """
    status = relocate((directory / "first.py").as_posix(), "first.py")

    assert status is CodeModificationExitCode.CHANGES_MADE
    assert capsys.readouterr().out == "Rewrote first.py\n"


# %% files that keep every file as it is


@pytest.mark.parametrize(
    "snippet",
    [
        CodeModificationSnippet.IMPORT_OF_SEVERAL_NAMES,
        CodeModificationSnippet.IMPORT_OF_EVERY_NAME,
        CodeModificationSnippet.UNFINISHED_IMPORT,
    ],
)
def test_a_file_that_cannot_be_changed_is_named_and_none_is_written(
    snippet, directory, capsys
):
    """
    The file the command could have rewritten is left as it is too, and not named.
    """
    shutil.copyfile(snippet, "refused.py")

    status = relocate("first.py", "refused.py")

    assert status is CodeModificationExitCode.CHANGES_REFUSED
    assert not holds_the_relocated_import(directory / "first.py")
    printed = capsys.readouterr()
    assert printed.err.startswith("refused.py: ")
    assert "first.py" not in printed.out + printed.err


def test_every_path_that_holds_no_file_is_named(directory, capsys):
    """
    A missing file and a directory are both named, and no file is written.
    """
    (directory / "package").mkdir()

    status = relocate("missing.py", "first.py", "package")

    assert status is CodeModificationExitCode.CHANGES_REFUSED
    assert not holds_the_relocated_import(directory / "first.py")
    errors = capsys.readouterr().err
    assert "missing.py: " in errors
    assert "package: " in errors


def test_a_name_python_cannot_read_is_refused(directory):
    """
    The status never says that a file was rewritten.
    """
    status = relocate("first.py", new_module="not-a-module")

    assert status is CodeModificationExitCode.CHANGES_REFUSED


@pytest.mark.parametrize(
    "path", ["package/relocated.py", "package/relocated/__init__.py"]
)
def test_the_new_module_never_imports_from_itself(path, directory, capsys):
    """
    The module the name moved to is named, not given an import of itself.
    """
    module = directory / path
    module.parent.mkdir(parents=True)
    (directory / "package" / "__init__.py").touch()
    shutil.copyfile(CodeModificationSnippet.RELOCATED_IMPORT_BEFORE, module)

    status = relocate(path, new_module="package.relocated")

    assert status is CodeModificationExitCode.CHANGES_REFUSED
    assert not holds_the_relocated_import(module)
    assert capsys.readouterr().err.startswith(f"{path}: ")


def test_a_module_of_the_same_name_in_a_package_is_another_module(directory):
    """
    ``package.relocated`` is not ``relocated``, so its import is relocated.
    """
    module = directory / "package" / "relocated.py"
    module.parent.mkdir()
    (directory / "package" / "__init__.py").touch()
    shutil.copyfile(CodeModificationSnippet.RELOCATED_IMPORT_BEFORE, module)

    assert relocate("package/relocated.py") is CodeModificationExitCode.CHANGES_MADE
    assert holds_the_relocated_import(module)


# %% files that change or cannot be written while the command runs


def test_an_edit_made_while_the_command_runs_is_kept(directory, monkeypatch, capsys):
    """
    The file someone else saves in the meantime is named and keeps what they saved; the
    files rewritten are named as such.
    """
    write = SourceTree.write

    def write_after_an_edit(
        self: SourceTree, *, root: Path, previous: SourceTree
    ) -> None:
        """
        Write as :meth:`SourceTree.write` does, once someone else saved ``second.py``.
        """
        (directory / "second.py").write_bytes(b"saved by someone else")
        write(self, root=root, previous=previous)

    monkeypatch.setattr(SourceTree, "write", write_after_an_edit)

    status = relocate("first.py", "second.py", "third.py")

    assert status is CodeModificationExitCode.CHANGES_REFUSED
    assert (directory / "second.py").read_bytes() == b"saved by someone else"
    assert holds_the_relocated_import(directory / "first.py")
    assert holds_the_relocated_import(directory / "third.py")
    printed = capsys.readouterr()
    assert printed.out == "Rewrote first.py\nRewrote third.py\n"
    assert printed.err.startswith("second.py: ")


def test_a_file_that_cannot_be_written_leaves_the_rewritten_ones_named(
    directory, monkeypatch, capsys
):
    """
    The disk refusing the second file is reported with that file's name.
    """
    write_bytes = Path.write_bytes
    writes = itertools.count()

    def write_all_but_the_second(self: Path, content: bytes) -> int:
        """
        Write as :meth:`pathlib.Path.write_bytes` does, but for the second time.
        """
        if next(writes) == 1:
            raise PermissionError(self)
        return write_bytes(self, content)

    monkeypatch.setattr(Path, "write_bytes", write_all_but_the_second)

    status = relocate("first.py", "second.py")

    assert status is CodeModificationExitCode.CHANGES_REFUSED
    assert not holds_the_relocated_import(directory / "second.py")
    printed = capsys.readouterr()
    assert printed.out == "Rewrote first.py\n"
    assert printed.err.startswith("second.py: ")
