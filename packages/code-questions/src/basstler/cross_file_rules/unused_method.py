"""
The rule that a function only the tests use is questioned.
"""

from __future__ import annotations

import ast
import re
from collections import Counter
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import PurePosixPath

from krrood.entity_query_language.factories import an, entity, not_, variable

from basstler.class_property import classproperty
from basstler.code_catalogue.definitions import DefinitionKind, FunctionDefinition
from basstler.code_catalogue.python_source import ParsedSource
from basstler.code_catalogue.references import DefinitionPlace
from basstler.cross_file_rules.repository_code import RepositoryCode
from basstler.cross_file_rules.rule import CrossFileRule, Hit, HitPlace
from basstler.locations import FileSuffix
from basstler.regular_expression import CharacterClass
from basstler.text_file import UTF_8

DECORATORS_WITHOUT_USE = frozenset(
    {
        "abc.abstractmethod",
        "builtins.classmethod",
        "builtins.property",
        "builtins.staticmethod",
        "contextlib.contextmanager",
        "functools.cache",
        "functools.cached_property",
        "functools.lru_cache",
    }
)
"""
The decorators that hand the function to nothing that may call it.
"""

SPECIAL_NAME_MARK = "__"
"""
What the name of a method Python itself calls starts with.
"""


@dataclass(frozen=True)
class NameMentions:
    """
    How often each word is written in the files of a repository, documentation in the
    code left out.
    """

    outside_tests: Counter[str]
    """
    The words of every file but the tests, each text file that is no Python included.
    """

    in_tests: Counter[str]
    """
    The words of the tests.
    """

    @classproperty
    def word(cls) -> re.Pattern[str]:
        """
        One word.
        """
        return CharacterClass.WORD_CHARACTER.one_or_more().compiled()

    @classmethod
    def from_code(cls, code: RepositoryCode) -> NameMentions:
        """
        :param code: A repository.
        :return: The words of its files.
        """
        mentions = cls(Counter(), Counter())
        for file, source in code.reader.sources.items():
            if source.parses and code.is_own_file(file):
                mentions.counter(code, file).update(cls.words_of(source.tree))
        others = [
            file
            for file in code.reader.tree.file_paths
            if file.suffix != FileSuffix.PYTHON
            and file not in code.reader.tree.symbolic_links
            and code.is_own_file(file)
        ]
        for file, content in code.reader.tree.contents(others).items():
            mentions.counter(code, file).update(
                cls.word.findall(content.decode(UTF_8, "replace"))
            )
        return mentions

    def counter(self, code: RepositoryCode, file: PurePosixPath) -> Counter[str]:
        """
        :param code: The repository.
        :param file: A file of it.
        :return: The words the file's are counted with.
        """
        return self.in_tests if code.is_test_file(file) else self.outside_tests

    @classmethod
    def words_of(cls, tree: ast.Module) -> Iterator[str]:
        """
        :param tree: A Python file.
        :return: Each word its code writes, the names it defines functions by left out.
        """
        documentation = {
            id(node.value)
            for node in ast.walk(tree)
            if ParsedSource.is_documentation(node)
        }
        for node in ast.walk(tree):
            if isinstance(node, ast.Name):
                yield node.id
            elif isinstance(node, ast.Attribute):
                yield node.attr
            elif isinstance(node, ast.keyword) and node.arg:
                yield node.arg
            elif isinstance(node, ast.alias):
                yield from cls.word.findall(node.name)
            elif (
                isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and id(node) not in documentation
            ):
                yield from cls.word.findall(node.value)


@dataclass(frozen=True)
class FunctionUse:
    """
    A function with how often its name is written.
    """

    definition: FunctionDefinition
    """
    The function.
    """

    outside_tests: int
    """
    How often the files that are no tests write its name, its definition aside.
    """

    in_tests: int
    """
    How often the tests write it.
    """

    is_called_unnamed: bool
    """
    Whether something may call it without writing its name: Python itself, a decorator
    it is handed to, or a base whose method it overrides.
    """


class UnusedMethodRule(CrossFileRule[FunctionUse, FunctionUse]):
    """
    Finds a function or method whose name nothing outside the tests writes.
    """

    @classproperty
    def name(cls) -> str:
        return "unused-method"

    @classproperty
    def statement(cls) -> str:
        return (
            "When a function or method is never used outside of the tests, ask whether "
            "it can be removed."
        )

    def records(self, code: RepositoryCode) -> list[FunctionUse]:
        mentions = NameMentions.from_code(code)
        return [
            FunctionUse(
                function,
                mentions.outside_tests[function.name],
                mentions.in_tests[function.name],
                self.is_called_unnamed(code, function),
            )
            for function in code.functions
            if not code.is_test_file(function.file)
        ]

    @staticmethod
    def is_called_unnamed(code: RepositoryCode, function: FunctionDefinition) -> bool:
        """
        :param code: The repository.
        :param function: A function of it.
        :return: As :attr:`FunctionUse.is_called_unnamed`.
        """
        if function.name.startswith(SPECIAL_NAME_MARK) or any(
            decorator.definition not in DECORATORS_WITHOUT_USE
            for decorator in function.decorators
        ):
            return True
        if function.kind is not DefinitionKind.METHOD:
            return False
        hierarchy = code.hierarchy
        owner = hierarchy.by_place[DefinitionPlace(function.owner, function.file)]
        lineage = hierarchy.lineage(owner)
        return not lineage.is_known or any(
            function.name in hierarchy.methods.get(base.place, {})
            for base in lineage.classes[1:]
        )

    def found_in_python(self, records: Sequence[FunctionUse]) -> list[FunctionUse]:
        return [
            one
            for one in records
            if not one.outside_tests and not one.is_called_unnamed
        ]

    def found_by_query(self, records: Sequence[FunctionUse]) -> list[FunctionUse]:
        function = variable(FunctionUse, domain=records)
        unused = an(
            entity(function).where(
                function.outside_tests == 0,
                not_(function.is_called_unnamed),
            )
        )
        return list(unused.evaluate())

    def hit(self, found: FunctionUse) -> Hit:
        return Hit(
            found.definition.qualified_name,
            f"no file outside the tests names it; the tests do {found.in_tests} times",
            (HitPlace.from_definition(found.definition),),
        )
