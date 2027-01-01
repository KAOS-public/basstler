"""
Tests that ``--help`` shows the command lines a module's docstring gives as written.
"""

from __future__ import annotations

import ast
import os
import subprocess
import sys
from dataclasses import dataclass
from functools import cached_property

import pytest

from basstler.package_layout import PackageModule
from basstler.text_file import TextFile

from .whole_package import whole_package_modules

# %% modules whose docstring is their help


@dataclass(frozen=True, kw_only=True)
class DocumentedCommand:
    """
    A module that passes its docstring as its command's help.
    """

    module: PackageModule
    """
    The module, which runs as ``python -m``.
    """

    @cached_property
    def syntax_tree(self) -> ast.Module:
        """
        The module's parsed source.
        """
        return ast.parse(TextFile(path=self.module.source).read())

    @property
    def shows_its_docstring(self) -> bool:
        """
        Whether the module passes its whole docstring to a call by keyword.
        """
        return any(
            isinstance(node, ast.keyword)
            and isinstance(node.value, ast.Name)
            and node.value.id == "__doc__"
            for node in ast.walk(self.syntax_tree)
        )

    @property
    def command_lines(self) -> tuple[str, ...]:
        """
        The indented lines of the docstring, without their indentation.
        """
        return tuple(
            line.strip()
            for line in (ast.get_docstring(self.syntax_tree) or "").splitlines()
            if line.startswith("    ")
        )

    @classmethod
    def every_command(cls) -> tuple[DocumentedCommand, ...]:
        """
        :return: Every such module of the package whose docstring shows a command line.
        """
        commands = (cls(module=module) for module in whole_package_modules())
        return tuple(
            command
            for command in commands
            if command.shows_its_docstring and command.command_lines
        )


# %% the help


@pytest.mark.parametrize(
    "command",
    DocumentedCommand.every_command(),
    ids=lambda command: command.module.name,
)
def test_help_shows_each_command_line_as_written(command: DocumentedCommand):
    """
    Each command line stands on a line of its own, whole, so it runs as copied.
    """
    shown = subprocess.run(
        [sys.executable, "-m", command.module.command_path, "--help"],
        capture_output=True,
        encoding="utf-8",
        check=True,
        env={**os.environ, "COLUMNS": "80", "PYTHONIOENCODING": "utf-8"},
    ).stdout

    shown_lines = {line.strip() for line in shown.splitlines()}
    assert [line for line in command.command_lines if line not in shown_lines] == []
