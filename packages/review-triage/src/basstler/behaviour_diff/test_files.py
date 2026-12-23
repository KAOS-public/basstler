"""
Which test files are worth running to see a function called, the nearest first.
"""

from __future__ import annotations

import ast
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path, PurePosixPath

from basstler.behaviour_diff.functions import ComparedFunction
from basstler.text_file import TextFile

# %% what imports what


@dataclass(frozen=True, kw_only=True)
class ImportGraph:
    """
    The imports between the Python files of a checkout.
    """

    checkout: Path
    """
    The checkout.
    """

    @cached_property
    def files(self) -> dict[str, Path]:
        """
        Each Python file of the packages and their tests, by the name of its module.
        """
        files: dict[str, Path] = {}
        for package in sorted(self.checkout.glob("packages/*")):
            for source in sorted(package.glob("src/**/*.py")):
                files[self.module_name(source, package / "src")] = source
            for test in sorted(package.glob("tests/**/*.py")):
                files[self.module_name(test, self.checkout)] = test
        support = self.checkout / "test_support"
        for helper in sorted(support.glob("basstler_testing/**/*.py")):
            if "dataset" not in helper.relative_to(support).parts:
                files[self.module_name(helper, support)] = helper
        return files

    @staticmethod
    def module_name(file: Path, root: Path) -> str:
        """
        :return: The name *file* is imported by when *root* is searched for modules.
        """
        parts = file.relative_to(root).with_suffix("").parts
        return ".".join(parts[:-1] if parts[-1] == "__init__" else parts)

    @cached_property
    def texts(self) -> dict[str, str]:
        """
        The content of each file, by the name of its module.
        """
        return {name: TextFile(path=path).read() for name, path in self.files.items()}

    @cached_property
    def importers(self) -> dict[str, set[str]]:
        """
        The modules importing each module, by its name.
        """
        importers: dict[str, set[str]] = defaultdict(set)
        for name, text in self.texts.items():
            for imported in self.imports_of(name, ast.parse(text)):
                importers[imported].add(name)
        return importers

    def imports_of(self, name: str, tree: ast.Module) -> Iterator[str]:
        """
        :return: The modules of the checkout the module *name* imports, and for a test the
            shared fixtures it finds without importing them.
        """
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                yield from (alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                source = node.module or ""
                if node.level:
                    package = name.split(".")[: -node.level]
                    source = ".".join([*package, *([source] if source else [])])
                for alias in node.names:
                    submodule = f"{source}.{alias.name}"
                    yield submodule if submodule in self.files else source
        parts = name.split(".")
        if parts[0] == "packages":
            for length in range(3, len(parts)):
                fixtures = ".".join([*parts[:length], "conftest"])
                if fixtures in self.files and fixtures != name:
                    yield fixtures

    def distances_from(self, module: str) -> dict[str, int]:
        """
        :param module: A module's name.
        :return: How many imports away each module reaching it is.
        """
        distances = {module: 0}
        reached = [module]
        while reached:
            following = []
            for each in reached:
                for importer in self.importers.get(each, ()):
                    if importer not in distances:
                        distances[importer] = distances[each] + 1
                        following.append(importer)
            reached = following
        return distances


# %% the order test files are tried in


@dataclass(frozen=True, kw_only=True)
class NearbyTests:
    """
    Orders the test files of a checkout by how likely they call a function.
    """

    graph: ImportGraph
    """
    The checkout's imports.
    """

    def files_for(self, function: ComparedFunction) -> tuple[PurePosixPath, ...]:
        """
        :param function: A function of the checkout.
        :return: The test files that can reach it: those naming it first, then those naming
            its class, and among them the ones the fewest imports away.
        """
        module = function.head.importable_name.partition(":")[0]
        names = function.head.qualified_name.split(".")
        ranked = []
        for name, distance in self.graph.distances_from(module).items():
            file = self.graph.files.get(name)
            if file is None or not file.name.startswith("test_"):
                continue
            text = self.graph.texts[name]
            names_function = names[-1] in text and not names[-1].startswith("__")
            names_class = any(part in text for part in names[:-1])
            ranked.append(
                (
                    2 * distance - 3 * names_function - 2 * names_class,
                    PurePosixPath(file.relative_to(self.graph.checkout)),
                )
            )
        return tuple(path for _, path in sorted(ranked))
