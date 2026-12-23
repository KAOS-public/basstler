"""
Which files of a checkout import which, so a change's suites and tests can be found.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path, PurePosixPath

from basstler.claims.source_change import TestDirectory
from basstler.text_file import TextFile


@dataclass(frozen=True, kw_only=True)
class ImportGraph:
    """
    The imports among the Python files of one checkout.
    """

    root: Path
    """
    The checkout's root.
    """

    @cached_property
    def files(self) -> tuple[PurePosixPath, ...]:
        """
        Every Python file, but for those of environments and of test data.
        """
        return tuple(
            relative
            for path in sorted(self.root.rglob("*.py"))
            for relative in [PurePosixPath(path.relative_to(self.root).as_posix())]
            if not relative.parts[0].startswith(".") and "dataset" not in relative.parts
        )

    @cached_property
    def modules(self) -> dict[str, PurePosixPath]:
        """
        The file of each module by the name code imports it under.
        """
        found = {}
        for path in self.files:
            parts = path.with_suffix("").parts
            for root in ("src", TestDirectory.TEST_SUPPORT):
                if root in parts:
                    parts = parts[parts.index(root) + 1 :]
                    break
            if parts and parts[-1] == "__init__":
                parts = parts[:-1]
            found[".".join(parts)] = path
        return found

    def imported_by(self, *, path: PurePosixPath) -> Iterator[PurePosixPath]:
        """
        :return: Each file of the checkout that *path* names in an import.
        """
        tree = ast.parse(TextFile(path=self.root / path).read())
        package = path.parent
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level:
                nearest = package
                for _ in range(node.level - 1):
                    nearest = nearest.parent
                beside = nearest.joinpath(*(node.module or "").split("."))
                yield from (
                    candidate
                    for candidate in (
                        beside.with_suffix(".py"),
                        *(beside / f"{alias.name}.py" for alias in node.names),
                    )
                    if candidate in self.file_set
                )
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [
                    node.module,
                    *(f"{node.module}.{alias.name}" for alias in node.names),
                ]
            yield from (self.modules[name] for name in names if name in self.modules)

    @cached_property
    def modules_in_scripts(self) -> tuple[PurePosixPath, ...]:
        """
        The files of the modules the plugin's shell scripts name.
        """
        words = {
            word.strip("\"'`;)(")
            for script in (self.root / "plugin").rglob("*.sh")
            for word in TextFile(path=script).read().split()
        }
        return tuple(path for name, path in self.modules.items() if name in words)

    @cached_property
    def script_starters(self) -> tuple[PurePosixPath, ...]:
        """
        The files of the tests that name bash, and so may start those scripts.
        """
        return tuple(
            path
            for path in self.files
            if TestDirectory.holds(path=path)
            and "bash" in TextFile(path=self.root / path).read().lower()
        )

    @cached_property
    def file_set(self) -> frozenset[PurePosixPath]:
        """
        Every file, to look one up.
        """
        return frozenset(self.files)

    @cached_property
    def importers(self) -> dict[PurePosixPath, frozenset[PurePosixPath]]:
        """
        The files importing each file directly.

        .. note:: A test also depends on the ``conftest.py`` files around it.
        """
        found: dict[PurePosixPath, set[PurePosixPath]] = {
            module: set(self.script_starters) for module in self.modules_in_scripts
        }
        for path in self.files:
            for imported in self.imported_by(path=path):
                found.setdefault(imported, set()).add(path)
            for directory in path.parents:
                configuration = directory / "conftest.py"
                if configuration != path and configuration in self.file_set:
                    found.setdefault(configuration, set()).add(path)
        return {path: frozenset(files) for path, files in found.items()}

    def distances(
        self, *, paths: Iterable[PurePosixPath]
    ) -> dict[PurePosixPath, int]:
        """
        :return: Every file that imports one of *paths*, however indirectly, with the
            number of imports between them.
        """
        found = dict.fromkeys(paths, 0)
        edge = list(found)
        while edge:
            following = []
            for path in edge:
                for importer in self.importers.get(path, frozenset()):
                    if importer not in found:
                        found[importer] = found[path] + 1
                        following.append(importer)
            edge = following
        return found

    @cached_property
    def tests(self) -> tuple[PurePosixPath, ...]:
        """
        Every file pytest collects tests from.
        """
        return tuple(
            path
            for path in self.files
            if path.name.startswith("test_") and TestDirectory.holds(path=path)
        )
