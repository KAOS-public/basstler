"""
Files holding a Python module's source.
"""

from __future__ import annotations

import ast
import importlib.util
from collections.abc import Iterator
from dataclasses import dataclass
from functools import cache, lru_cache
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
            Readers of the same content share it, so it must not be changed.
        """
        return self._parse_once(
            source=self.path.read_bytes(), file_name=self.path.as_posix()
        )

    @staticmethod
    @lru_cache(maxsize=1)
    def _parse_once(*, source: bytes, file_name: str) -> ast.Module:
        """
        :param source: The content of a Python source file.
        :param file_name: The name a syntax error gives the file.
        :return: Its syntax tree, the same one until another file or content is asked
            for.
        """
        return ast.parse(source, filename=file_name)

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
        The module the file defines, named after its stem and left out of
        :data:`sys.modules`. A file is run once in a process, and its module kept, so
        each class it declares exists exactly once.

        :return: The module the file defined.
        """
        return self._run_once(path=self.path.absolute())

    @staticmethod
    @cache
    def _run_once(*, path: Path) -> ModuleType:
        """
        :param path: The absolute path of a Python source file.
        :return: The module running it defined, the same for every later call.
        """
        specification = importlib.util.spec_from_file_location(path.stem, path)
        module = importlib.util.module_from_spec(specification)
        specification.loader.exec_module(module)
        return module
