"""
Files holding a Python module's source.
"""

from __future__ import annotations

import ast
import importlib.util
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

from basstler.python_module import PythonModule
from basstler.text_file import TextFile

INITIALIZER_STEM = "__init__"
"""
The stem of the file that holds a package's own source.
"""


@dataclass(frozen=True, kw_only=True)
class PythonSourceFile(TextFile):
    """
    A file holding a Python module's source.
    """

    def syntax_tree(self) -> ast.Module:
        """
        :return: The syntax tree Python compiles the source from, without its comments.
        """
        return ast.parse(self.path.read_bytes(), filename=self.path.as_posix())

    def evaluated_strings(self) -> Iterator[str]:
        """
        :return: The text of every string literal as Python evaluates it: without
            escapes, and whole where the source splits it over several literals. An
            f-string gives the text between its fields.
        """
        for node in ast.walk(self.syntax_tree()):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                yield node.value

    def module_below(self, *, directory: Path, package: PythonModule) -> PythonModule:
        """
        :param directory: The directory of *package*, which holds this file.
        :param package: The package whose directory is *directory*.
        :return: The module this file holds, relative to *package*.
        """
        parts = (
            self.path.resolve().relative_to(directory.resolve()).with_suffix("").parts
        )
        if parts[-1] == INITIALIZER_STEM:
            parts = parts[:-1]
        return PythonModule(parts=parts, root=package)

    def load_module(self) -> ModuleType:
        """
        Run the file as a fresh module named after its stem, without registering it in
        :data:`sys.modules`.

        :return: The module the file defined.
        """
        specification = importlib.util.spec_from_file_location(
            self.path.stem, self.path
        )
        module = importlib.util.module_from_spec(specification)
        specification.loader.exec_module(module)
        return module
