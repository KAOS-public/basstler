"""
The committed files of a project, as the finders read them.
"""

from __future__ import annotations

import ast
import re
from collections import Counter
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from itertools import pairwise
from pathlib import Path, PurePosixPath

from basstler.class_property import classproperty
from basstler.git.commands import GitCommandRunner
from basstler.regular_expression import CharacterClass, RegularExpression
from basstler.text_file import TextFile

# %% the files


class TextSuffix(StrEnum):
    """
    The suffixes of the files that are read.
    """

    PYTHON = ".py"
    MARKDOWN = ".md"
    SHELL = ".sh"
    YAML = ".yaml"
    SHORT_YAML = ".yml"
    TOML = ".toml"
    TEMPLATE = ".jinja"
    HTML = ".html"
    JAVASCRIPT = ".js"
    JSON = ".json"


class TestDirectory(StrEnum):
    """
    The directories whose files only tests read or run.
    """

    TESTS = "tests"
    TEST_SUPPORT = "test_support"
    DATASET = "dataset"


# %% definitions


@dataclass(frozen=True, kw_only=True)
class Definition[Node: ast.ClassDef | ast.FunctionDef | ast.AnnAssign]:
    """
    A class, function or annotated field a module defines, outside any function.
    """

    path: PurePosixPath
    """
    The module's file, relative to the project's root.
    """

    node: Node
    """
    Its syntax tree.
    """

    owners: tuple[ast.ClassDef, ...]
    """
    The classes it is nested in, outermost first.
    """

    @property
    def defined_name(self) -> str:
        """
        The name it binds in its module or class.
        """
        if isinstance(self.node, ast.AnnAssign):
            return ast.unparse(self.node.target)
        return self.node.name

    @property
    def qualified_name(self) -> str:
        """
        Its name after those of the classes it is nested in.
        """
        return ".".join([*(owner.name for owner in self.owners), self.defined_name])

    @property
    def is_special(self) -> bool:
        """
        Whether Python itself uses it, as it does ``__init__``.
        """
        return self.defined_name.startswith("__")

    @property
    def decorators(self) -> tuple[str, ...]:
        """
        The names of its decorators, without their arguments.
        """
        if isinstance(self.node, ast.AnnAssign):
            return ()
        return tuple(
            ast.unparse(node.func if isinstance(node, ast.Call) else node)
            for node in self.node.decorator_list
        )

    @property
    def statements(self) -> list[ast.stmt]:
        """
        The statements of its body, without the docstring.
        """
        if isinstance(self.node, ast.AnnAssign):
            return []
        documented = ast.get_docstring(self.node) is not None
        return self.node.body[1:] if documented else self.node.body


# %% the project


@dataclass(frozen=True, kw_only=True)
class ProjectSource:
    """
    A project's files git tracks, read once.
    """

    root: Path
    """
    The project's root directory, the top of its git checkout.
    """

    @cached_property
    def texts(self) -> Mapping[PurePosixPath, str]:
        """
        The text of each tracked file with a :class:`TextSuffix`, by its path relative to
        :attr:`root`.
        """
        tracked = GitCommandRunner(working_directory=self.root).run("ls-files")
        paths = [PurePosixPath(line) for line in tracked.splitlines()]
        suffixes = set(TextSuffix)
        return {
            path: TextFile(path=self.root / path).read()
            for path in paths
            if path.suffix in suffixes and (self.root / path).is_file()
        }

    @cached_property
    def shipped_texts(self) -> Mapping[PurePosixPath, str]:
        """
        Those of :attr:`texts` that are not tests or what only tests read.
        """
        return {
            path: text
            for path, text in self.texts.items()
            if not set(path.parts) & set(TestDirectory)
        }

    @cached_property
    def modules(self) -> Mapping[PurePosixPath, ast.Module]:
        """
        The syntax tree of each Python file, but those of a test's dataset.
        """
        return {
            path: ast.parse(text)
            for path, text in self.texts.items()
            if path.suffix == TextSuffix.PYTHON
            and TestDirectory.DATASET not in path.parts
        }

    @cached_property
    def shipped_modules(self) -> Mapping[PurePosixPath, ast.Module]:
        """
        Those of :attr:`modules` that are not tests.
        """
        return {
            path: module
            for path, module in self.modules.items()
            if path in self.shipped_texts
        }

    @cached_property
    def definitions(self) -> tuple[Definition, ...]:
        """
        Every class, function and annotated field the shipped modules define outside
        functions.
        """
        return tuple(
            definition
            for path, module in self.shipped_modules.items()
            for definition in self.definitions_in(path=path, body=module.body)
        )

    @cached_property
    def classes(self) -> Mapping[str, list[ast.ClassDef]]:
        """
        The classes the shipped modules define, by their name.
        """
        classes: dict[str, list[ast.ClassDef]] = {}
        for definition in self.definitions:
            if isinstance(definition.node, ast.ClassDef):
                classes.setdefault(definition.node.name, []).append(definition.node)
        return classes

    @cached_property
    def used_modules(self) -> frozenset[tuple[str, str]]:
        """
        Each module a shipped module imports or a shipped file names, by the names of
        its directory and its file; a module kept for tests alone is not among them.
        """
        dotted_names = [
            dotted_name
            for module in self.shipped_modules.values()
            for node in ast.walk(module)
            for dotted_name in self.imported_names(node=node)
        ] + [
            dotted_name
            for path, text in self.shipped_texts.items()
            if path.suffix != TextSuffix.PYTHON
            for dotted_name in self.dotted_name.findall(text)
        ]
        return frozenset(
            pair
            for dotted_name in set(dotted_names)
            for pair in pairwise(dotted_name.split("."))
        )

    @classproperty
    def dotted_name(cls) -> re.Pattern[str]:
        """
        Names joined by dots.

        >>> ProjectSource.dotted_name.findall("python -m shop.order now")
        ['shop.order']
        """
        name = CharacterClass.WORD_CHARACTER.one_or_more()
        return RegularExpression.sequence(
            name, RegularExpression.sequence(".", name).one_or_more()
        ).compiled()

    @staticmethod
    def imported_names(*, node: ast.AST) -> list[str]:
        """
        :param node: Any node of a syntax tree.
        :return: The dotted name of each thing it imports, none when it is no import.
        """
        match node:
            case ast.ImportFrom(module=str(module), names=names):
                return [f"{module}.{alias.name}" for alias in names]
            case ast.Import(names=names):
                return [alias.name for alias in names]
            case _:
                return []

    def is_used_module(self, *, path: PurePosixPath) -> bool:
        """
        :param path: A shipped module's file.
        :return: Whether something shipped imports or runs it.
        """
        return (path.parent.name, path.stem) in self.used_modules

    @classmethod
    def definitions_in(
        cls,
        *,
        path: PurePosixPath,
        body: list[ast.stmt],
        owners: tuple[ast.ClassDef, ...] = (),
    ) -> Iterator[Definition]:
        """
        :param path: The module's file.
        :param body: The statements of the module or of a class in it.
        :param owners: The classes *body* is nested in, outermost first.
        :return: What *body* defines, and what the classes in it define.
        """
        for node in body:
            if isinstance(node, ast.ClassDef | ast.FunctionDef | ast.AnnAssign):
                yield Definition(path=path, node=node, owners=owners)
            if isinstance(node, ast.ClassDef):
                yield from cls.definitions_in(
                    path=path, body=node.body, owners=(*owners, node)
                )


# %% where names are used

EXAMPLE_PROMPTS = (">>>", "...")
"""
What a line of a docstring's example starts with.
"""


class NameUses:
    """
    Counts how often names are used in code, docstrings left out.
    """

    @classmethod
    def in_module(cls, *, module: ast.Module) -> Counter[str]:
        """
        :param module: A module's syntax tree.
        :return: How often each name is used in it, words inside its strings included and
            the places that define a name left out.
        """
        docstrings = {
            id(node.value)
            for node in ast.walk(module)
            if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)
        }
        return Counter(
            name
            for node in ast.walk(module)
            if id(node) not in docstrings
            for name in cls.names_of(node=node)
        )

    @classmethod
    def names_of(cls, *, node: ast.AST) -> list[str]:
        """
        :param node: Any node of a syntax tree.
        :return: The names it uses itself, without those of the nodes it holds.
        """
        match node:
            case ast.Name(id=name, ctx=ast.Load()) | ast.Attribute(attr=name):
                return [name]
            case ast.keyword(arg=str(name)):
                return [name]
            case ast.alias(name=dotted_name):
                return dotted_name.split(".")
            case ast.Constant(value=str(text)):
                return cls.words_in(text=text)
            case _:
                return []

    @classmethod
    def words_in(cls, *, text: str) -> list[str]:
        """
        :param text: Any text.
        :return: Its words, in order.
        """
        return CharacterClass.WORD_CHARACTER.one_or_more().compiled().findall(text)

    @classmethod
    def in_examples(cls, *, text: str) -> list[str]:
        """
        :param text: A module's text.
        :return: The words of the examples its docstrings run.
        """
        return [
            word
            for line in text.splitlines()
            if line.strip().startswith(EXAMPLE_PROMPTS)
            for word in cls.words_in(text=line)
        ]
