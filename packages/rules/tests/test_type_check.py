"""
What the repository's type check reads and may excuse, checked here because this suite
runs for every change.
"""

from __future__ import annotations

import pytest
from basstler.text_file import TextFile

from basstler_testing.constants.paths import RepositoryLocation
from basstler_testing.type_check import TypeCheckSettings

# %% the sources checked


def test_every_directory_the_type_check_lists_holds_python_files():
    """
    Pyrefly passes over a directory that is missing or empty without a word.
    """
    root = RepositoryLocation.ROOT.value
    directories = TypeCheckSettings.read(directory=root).project_includes

    assert [
        directory
        for directory in directories
        if TypeCheckSettings.checked_files(directory=root / directory)
    ] == list(directories)


@pytest.mark.parametrize(
    ("file_name", "is_checked"),
    [
        ("module.py", True),
        ("module.pyi", True),
        ("module.pyw", True),
        ("notebook.ipynb", True),
        ("module.pyc", False),
        ("notes.md", False),
    ],
)
def test_every_kind_of_file_pyrefly_checks_is_read(
    file_name: str, is_checked: bool, tmp_path
):
    """
    Also in a directory below the one listed.
    """
    path = tmp_path / "package" / file_name
    path.parent.mkdir()
    assert TypeCheckSettings.checked_files(directory=tmp_path) == []

    path.touch()

    checked = TypeCheckSettings.checked_files(directory=tmp_path)
    assert checked == ([path] if is_checked else [])


# %% the excuses


@pytest.mark.parametrize(
    ("comment", "is_refused"),
    [
        ("# pyrefly: ignore", True),
        ("# pyrefly: ignore the reason in words", True),
        ("#pyrefly:ignore", True),
        ("# a remark # pyrefly: ignore", True),
        ("# pyrefly: ignore-errors", True),
        ("# pyrefly: ignore-errors[bad-assignment]", True),
        ("# pyrefly: ignore[bad-assignment] the reason in words", False),
        ("# pyrefly ignores nothing here", False),
    ],
)
def test_an_excuse_that_names_no_kind_of_error_is_found(
    comment: str, is_refused: bool, tmp_path
):
    """
    One for a whole file is found too, also where it names a kind.
    """
    path = tmp_path / "module.py"
    TextFile(path=path).write(text="number = 1\n")
    assert TypeCheckSettings.unspecific_excuses(path=path) == []

    TextFile(path=path).write(text=f"number = 1  {comment}\n")

    assert bool(TypeCheckSettings.unspecific_excuses(path=path)) == is_refused


def test_every_excuse_in_the_checked_sources_names_its_kind_of_error():
    """
    Pyrefly has no setting that refuses the others.
    """
    root = RepositoryLocation.ROOT.value

    assert {
        path.relative_to(root): excuses
        for directory in TypeCheckSettings.read(directory=root).project_includes
        for path in TypeCheckSettings.checked_files(directory=root / directory)
        if (excuses := TypeCheckSettings.unspecific_excuses(path=path))
    } == {}
