"""
The Python files of a repository read together, so that a class is known by every file
that imports it.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from functools import cached_property, lru_cache
from pathlib import Path
from typing import override

from basstler.code_rules.checker import CheckedFile
from basstler.code_rules.module_source import ClassIndex, ClassSource, ModuleSource
from basstler.git.command_options import GitOption
from basstler.git.commands import GitCommandRunner

PACKAGE_MODULE = "__init__.py"
"""
The file whose names are those of the package holding it.
"""

# %% the repository


@dataclass(frozen=True, eq=False, kw_only=True)
class RepositorySource(ClassIndex):
    """
    The Python files git tracks in a directory, parsed without running any.
    """

    directory: Path
    """
    The directory, in any git repository.
    """

    @classmethod
    @lru_cache(maxsize=1)
    def read_once(cls, *, directory: Path) -> RepositorySource:
        """
        :param directory: The root of a repository.
        :return: Its files, read again only after another repository's.
        """
        return cls(directory=directory)

    @classmethod
    def holding(cls, *, path: Path) -> RepositorySource:
        """
        :param path: A file in a repository.
        :return: The files of that repository.
        """
        root = GitCommandRunner(working_directory=path.resolve().parent).run(
            "rev-parse", "--show-toplevel"
        )
        return cls.read_once(directory=Path(root))

    @cached_property
    def paths(self) -> tuple[Path, ...]:
        """
        The tracked Python files, links to other files left out.
        """
        listed = GitCommandRunner(working_directory=self.directory).run(
            "ls-files", GitOption.NUL_TERMINATED, CheckedFile.PYTHON_SOURCE
        )
        paths = (self.directory / name for name in listed.split("\0") if name)
        return tuple(path for path in paths if path.is_file() and not path.is_symlink())

    @cached_property
    def modules(self) -> dict[Path, ModuleSource]:
        """
        Every file that is valid Python, by its path.
        """
        modules = [ModuleSource(path=path, class_index=self) for path in self.paths]
        with ThreadPoolExecutor(max_workers=1) as executor:
            parsed = [
                executor.submit(lambda module: module.tree, module)
                for module in modules
            ]
        return {
            module.path: module
            for module, tree in zip(modules, parsed, strict=True)
            if not isinstance(
                tree.exception(), SyntaxError | UnicodeDecodeError | ValueError
            )
        }

    @property
    def unparsed_paths(self) -> tuple[Path, ...]:
        """
        The files that are not valid Python, whose classes are unknown.
        """
        return tuple(path for path in self.paths if path not in self.modules)

    def module_at(self, *, path: Path) -> ModuleSource:
        """
        :param path: A Python file, which git need not track.
        :return: The file, read with the repository's.
        """
        resolved = path.resolve()
        return self.modules.get(resolved) or ModuleSource(
            path=resolved, class_index=self
        )

    # %% following imports

    @cached_property
    def import_roots(self) -> tuple[Path, ...]:
        """
        The directories modules are imported from: the repository's, each ``src`` and
        each holding a package, those of tests last.
        """
        packages = {path.parent for path in self.modules if path.name == PACKAGE_MODULE}
        roots = {
            self.directory,
            *(package.parent for package in packages if package.parent not in packages),
            *(
                parent
                for path in self.modules
                for parent in path.parents
                if parent.name == "src"
            ),
        }
        return tuple(
            sorted(roots, key=lambda root: ("test" in root.as_posix(), root.as_posix()))
        )

    def imported_module(
        self, *, dotted_name: str, importing_module: ModuleSource
    ) -> ModuleSource | None:
        """
        :param dotted_name: The name of a module, led by its dots when it is relative.
        :param importing_module: The module importing it.
        :return: The module; none when it is not one of the repository's.
        """
        name = dotted_name.lstrip(".")
        level = len(dotted_name) - len(name)
        roots = (
            (importing_module.path.parents[level - 1],) if level else self.import_roots
        )
        for root in roots:
            location = root.joinpath(*name.split(".")) if name else root
            for path in (location / PACKAGE_MODULE, location.with_suffix(".py")):
                if path in self.modules:
                    return self.modules[path]
        return None

    @override
    def imported_class(
        self, *, dotted_name: str, importing_module: ModuleSource
    ) -> ClassSource | None:
        return self.followed_class(
            dotted_name=dotted_name,
            importing_module=importing_module,
            modules_passed=frozenset(),
        )

    def followed_class(
        self,
        *,
        dotted_name: str,
        importing_module: ModuleSource,
        modules_passed: frozenset[ModuleSource],
    ) -> ClassSource | None:
        """
        :meth:`imported_class`, through the modules that import the class themselves.

        :param modules_passed: The modules the class was looked for in already.
        """
        class_name = dotted_name.rpartition(".")[2]
        module_name = dotted_name.removesuffix(class_name)
        if module_name.strip("."):
            module_name = module_name.removesuffix(".")
        if not module_name:
            return None
        module = self.imported_module(
            dotted_name=module_name, importing_module=importing_module
        )
        if module is None or module in modules_passed:
            return None
        named = [
            definition
            for definition in module.classes
            if definition.node.name == class_name
        ]
        if named:
            return named[0]
        sources = (
            (module.imported_names[class_name],)
            if class_name in module.imported_names
            else tuple(f"{prefix}{class_name}" for prefix in module.star_imports)
        )
        found = (
            self.followed_class(
                dotted_name=source,
                importing_module=module,
                modules_passed=modules_passed | {module},
            )
            for source in sources
        )
        return next((definition for definition in found if definition), None)

    # %% the classes below a class

    @cached_property
    def descendants_by_ancestor(self) -> dict[ClassSource, tuple[ClassSource, ...]]:
        """
        Every class below each class that has one.
        """
        descendants: dict[ClassSource, list[ClassSource]] = defaultdict(list)
        for module in self.modules.values():
            for definition in module.classes:
                for ancestor in definition.ancestors:
                    if isinstance(ancestor, ClassSource):
                        descendants[ancestor].append(definition)
        return {ancestor: tuple(below) for ancestor, below in descendants.items()}

    @override
    def descendants(self, *, definition: ClassSource) -> tuple[ClassSource, ...]:
        return self.descendants_by_ancestor.get(definition, ())

    # %% the classes by name

    @cached_property
    def classes_by_words(self) -> Mapping[tuple[str, ...], ClassSource]:
        named: dict[tuple[str, ...], list[ClassSource]] = defaultdict(list)
        for module in self.modules.values():
            if not module.is_test:
                for definition in module.classes:
                    named[definition.words].append(definition)
        return {
            words: definitions[0]
            for words, definitions in named.items()
            if len(definitions) == 1
        }
