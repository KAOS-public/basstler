"""
Tests for :mod:`basstler.python_source_file`.
"""

from __future__ import annotations

import ast
import codecs
import sys
from pathlib import Path

import pytest

from basstler_testing.constants.paths import DatasetLocation, PlaybookSnippet

from basstler.locations import ProjectLocation
from basstler.playbook.core_contribution import CoreContribution
from basstler.playbook.playbook import Playbook
from basstler.python_module import PythonModule
from basstler.python_source_file import (
    INITIALIZER_STEM,
    PythonSourceFile,
    PythonSourceText,
)
from basstler.text_file import TextFile

# %% loading


def test_a_loaded_file_defines_its_modules_variables():
    """
    The module holds what the file assigns at its top level.
    """
    source = PythonSourceFile(path=PlaybookSnippet.DECLARED / ProjectLocation.PLAYBOOK)

    assert source.load_module().BASSTLER_PLAYBOOK == Playbook(
        components=CoreContribution.playbook_components
    )


def test_a_loaded_module_is_named_after_its_file_and_left_unregistered():
    """
    Loading names the module after the file's stem and leaves :data:`sys.modules` alone.
    """
    module = PythonSourceFile(
        path=PlaybookSnippet.EMPTY / ProjectLocation.PLAYBOOK
    ).load_module()

    assert (module.__name__, module.__name__ in sys.modules) == (
        ProjectLocation.PLAYBOOK.stem,
        False,
    )


def test_a_file_is_run_once_however_often_it_is_loaded(tmp_path, monkeypatch):
    """
    Loading it again, by another spelling of its path, gives the same module.
    """
    playbook = PlaybookSnippet.EMPTY / ProjectLocation.PLAYBOOK
    copied = PythonSourceFile(path=tmp_path / playbook.name)
    copied.write(text=PythonSourceFile(path=playbook).read())
    monkeypatch.chdir(tmp_path)

    assert (
        PythonSourceFile(path=Path(playbook.name)).load_module() is copied.load_module()
    )


# %% parsing


def test_a_byte_order_mark_does_not_change_what_a_file_parses_to(tmp_path):
    """
    Some Windows editors start a file with the mark, which Python skips.
    """
    plain = PythonSourceFile(path=PlaybookSnippet.DECLARED / ProjectLocation.PLAYBOOK)
    marked = PythonSourceFile(path=tmp_path / plain.path.name)
    marked.path.write_bytes(codecs.BOM_UTF8 + plain.path.read_bytes())

    assert ast.dump(marked.syntax_tree()) == ast.dump(plain.syntax_tree())


def test_a_file_that_is_not_python_is_named_in_the_error(tmp_path):
    """
    A check reads many files, so the error has to say which one to correct.
    """
    source = PythonSourceFile(path=tmp_path / "prose.py")
    source.write(text="This is prose.")

    with pytest.raises(SyntaxError) as error:
        source.syntax_tree()

    assert error.value.filename == source.path.as_posix()


@pytest.mark.parametrize(
    ("text", "is_valid"), [('ARROW = "→"', True), ('ARROW = "→', False)]
)
def test_source_parses_whatever_encoding_programs_print_in(
    text: str, is_valid: bool, monkeypatch
):
    """
    A Windows code page has no arrow.
    """
    monkeypatch.setenv("PYTHONIOENCODING", "cp1252")
    with pytest.raises(UnicodeEncodeError):
        text.encode("cp1252")

    assert PythonSourceText(text=text).parses is is_valid


def test_source_parses_beside_a_module_named_as_python_s_own(tmp_path, monkeypatch):
    """
    Nothing in the working directory is run.
    """
    source = PythonSourceText(text="NUMBER = 1")
    monkeypatch.chdir(tmp_path)
    TextFile(path=tmp_path / f"{ast.__name__}.py").write(text="raise SystemExit(1)")

    assert source.parses


def test_a_string_is_read_as_python_evaluates_it():
    """
    Its parts are joined and its escapes resolved; an f-string gives the text around its
    fields, and bytes are no text.
    """
    source = PythonSourceFile(path=DatasetLocation.STRINGS_WRITTEN_IN_PARTS)

    assert sorted(source.evaluated_strings()) == sorted(
        [
            "\nStrings.\n",
            "name",
            "plain",
            "split",
            "escaped",
            "continued",
            "formatted ",
            ">",
            "width",
            " text",
        ]
    )


# %% the module a file holds


def test_a_file_holds_the_module_named_by_its_path_below_the_package(tmp_path):
    """
    ``stack/model.py`` below ``basstler``'s directory holds ``basstler.stack.model``.
    """
    package = PythonModule.from_dotted_name(dotted_name="basstler")
    source = PythonSourceFile(path=tmp_path / "stack" / "model.py")

    assert source.module_below(directory=tmp_path, package=package) == PythonModule(
        parts=("stack", "model"), root=package
    )


def test_a_package_initializer_holds_the_package_itself(tmp_path):
    """
    ``stack/__init__.py`` holds the package ``basstler.stack``, not a module named
    ``__init__``.
    """
    package = PythonModule.from_dotted_name(dotted_name="basstler")
    source = PythonSourceFile(path=tmp_path / "stack" / f"{INITIALIZER_STEM}.py")

    assert source.module_below(directory=tmp_path, package=package) == PythonModule(
        parts=("stack",), root=package
    )
