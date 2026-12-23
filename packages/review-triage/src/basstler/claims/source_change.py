"""
Which lines of which files a change touches, and which of them are tests.
"""

from __future__ import annotations

import ast
import difflib
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from pathlib import PurePosixPath

from basstler.git.commit_range import FileVersions

# %% tests and code


class TestDirectory(StrEnum):
    """
    The names of the directories whose files are tests, their data or their helpers.
    """

    __test__ = False

    TESTS = "tests"
    TEST_SUPPORT = "test_support"

    @classmethod
    def holds(cls, *, path: PurePosixPath) -> bool:
        """
        :return: Whether the file at *path* belongs to the tests.
        """
        return any(part in tuple(cls) for part in path.parts[:-1])


FunctionNode = ast.FunctionDef | ast.AsyncFunctionDef
"""
A function's definition.
"""


@dataclass(frozen=True, kw_only=True)
class Definition:
    """
    One function or class of a file.
    """

    qualified_name: str
    """
    Its name with the classes around it.
    """

    node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef
    """
    Its syntax tree.
    """

    @property
    def first_line(self) -> int:
        """
        Its first line, decorators included.
        """
        return min(
            [self.node.lineno, *(one.lineno for one in self.node.decorator_list)]
        )

    @property
    def last_line(self) -> int:
        """
        Its last line.
        """
        return self.node.end_lineno or self.node.lineno

    @cached_property
    def meaning(self) -> str:
        """
        The definition as text without its layout, comments and documentation.
        """
        return "\n".join(
            ast.dump(part)
            for part in (
                *self.node.decorator_list,
                *([] if isinstance(self.node, ast.ClassDef) else [self.node.args]),
                *CodeText.without_documentation(statements=self.node.body),
            )
        )


# %% one version of a file


@dataclass(frozen=True, kw_only=True)
class CodeText:
    """
    One version of a Python file.
    """

    text: str
    """
    Its content.
    """

    @cached_property
    def tree(self) -> ast.Module:
        """
        Its syntax tree.
        """
        return ast.parse(self.text)

    @cached_property
    def is_valid(self) -> bool:
        """
        Whether it is Python, which undoing a part of a change may leave it not.
        """
        with ThreadPoolExecutor(max_workers=1) as pool:
            return pool.submit(compile, self.text, "", "exec").exception() is None

    @cached_property
    def lines(self) -> tuple[str, ...]:
        """
        Its lines, each with its ending.
        """
        return tuple(self.text.splitlines(keepends=True))

    @cached_property
    def definitions(self) -> tuple[Definition, ...]:
        """
        Every function and class that is not within a function, outermost first.
        """
        return tuple(self.definitions_among(statements=self.tree.body, prefix=""))

    @classmethod
    def definitions_among(
        cls, *, statements: list[ast.stmt], prefix: str
    ) -> Iterator[Definition]:
        """
        :param prefix: The names of the classes around *statements*.
        :return: Each definition among *statements* and within their classes.
        """
        for statement in statements:
            if not isinstance(statement, FunctionNode | ast.ClassDef):
                continue
            name = f"{prefix}{statement.name}"
            yield Definition(qualified_name=name, node=statement)
            if isinstance(statement, ast.ClassDef):
                yield from cls.definitions_among(
                    statements=statement.body, prefix=f"{name}."
                )

    @cached_property
    def functions(self) -> dict[str, Definition]:
        """
        Its functions and methods by qualified name.
        """
        return {
            definition.qualified_name: definition
            for definition in self.definitions
            if isinstance(definition.node, FunctionNode)
        }

    def definition_at(self, *, line: int) -> Definition | None:
        """
        :return: The innermost function or class holding *line*, if any.
        """
        around = [
            definition
            for definition in self.definitions
            if definition.first_line <= line <= definition.last_line
        ]
        return around[-1] if around else None

    @staticmethod
    def is_documentation(*, statement: ast.stmt) -> bool:
        """
        :return: Whether *statement* is a bare string.
        """
        return (
            isinstance(statement, ast.Expr)
            and isinstance(statement.value, ast.Constant)
            and isinstance(statement.value.value, str)
        )

    @classmethod
    def without_documentation(cls, *, statements: list[ast.stmt]) -> list[ast.stmt]:
        """
        :return: *statements* without the bare strings among them.
        """
        return [
            statement
            for statement in statements
            if not cls.is_documentation(statement=statement)
        ]

    @cached_property
    def meaning(self) -> str:
        """
        The file as text without its layout, comments and documentation.
        """
        tree = ast.parse(self.text)
        for node in ast.walk(tree):
            if isinstance(node, FunctionNode | ast.ClassDef | ast.Module):
                node.body = self.without_documentation(statements=node.body)
        return ast.dump(tree)


# %% the change of one file


@dataclass(frozen=True, kw_only=True)
class Hunk:
    """
    One run of lines a change replaces.
    """

    base_lines: range
    """
    The lines of the base replaced, counted from one; empty when lines are only added.
    """

    head_lines: range
    """
    The lines of the head replacing them; empty when lines are only removed.
    """


@dataclass(frozen=True, kw_only=True)
class ChangedCode:
    """
    A Python file of the code, not the tests, that a change adds or edits.
    """

    path: PurePosixPath
    """
    Where the head has it.
    """

    base: CodeText | None
    """
    Its version in the base, ``None`` when it is new.
    """

    head: CodeText
    """
    Its version in the head.
    """

    @cached_property
    def hunks(self) -> tuple[Hunk, ...]:
        """
        The runs of lines replaced, in order.
        """
        matcher = difflib.SequenceMatcher(
            a=self.base.lines if self.base else (), b=self.head.lines, autojunk=False
        )
        return tuple(
            Hunk(
                base_lines=range(base_start + 1, base_end + 1),
                head_lines=range(head_start + 1, head_end + 1),
            )
            for tag, base_start, base_end, head_start, head_end in matcher.get_opcodes()
            if tag != "equal"
        )

    @cached_property
    def changed_lines(self) -> frozenset[int]:
        """
        The lines of the head that the change adds or edits.
        """
        return frozenset(line for hunk in self.hunks for line in hunk.head_lines)

    @cached_property
    def statement_lines(self) -> frozenset[int]:
        """
        The first line of every statement of the head but documentation.
        """
        return frozenset(
            node.lineno
            for node in ast.walk(self.head.tree)
            if isinstance(node, ast.stmt)
            and not CodeText.is_documentation(statement=node)
        )

    @cached_property
    def changed_functions(self) -> tuple[Definition, ...]:
        """
        The functions whose meaning the change alters, or that it adds.
        """
        before = self.base.functions if self.base else {}
        return tuple(
            function
            for name, function in self.head.functions.items()
            if name not in before or before[name].meaning != function.meaning
        )


@dataclass(frozen=True, kw_only=True)
class SourceChange:
    """
    Every file a change touches, split into code and tests.
    """

    versions: tuple[FileVersions, ...]
    """
    The files with their texts in the base and in the head.
    """

    @cached_property
    def code(self) -> tuple[ChangedCode, ...]:
        """
        The Python files of the code that the head has, whose meaning changed.
        """
        found = []
        for version in self.versions:
            if (
                version.path.suffix != ".py"
                or version.head_text is None
                or TestDirectory.holds(path=version.path)
            ):
                continue
            base = (
                CodeText(text=version.base_text)
                if version.base_text is not None
                else None
            )
            head = CodeText(text=version.head_text)
            if base is None or base.meaning != head.meaning:
                found.append(ChangedCode(path=version.path, base=base, head=head))
        return tuple(found)

    @cached_property
    def other_files(self) -> tuple[PurePosixPath, ...]:
        """
        The files of the code that are not Python, which nothing here breaks.
        """
        return tuple(
            version.path
            for version in self.versions
            if version.path.suffix != ".py"
            and not TestDirectory.holds(path=version.path)
        )

    @cached_property
    def test_files(self) -> tuple[FileVersions, ...]:
        """
        The Python files of the tests.
        """
        return tuple(
            version
            for version in self.versions
            if version.path.suffix == ".py" and TestDirectory.holds(path=version.path)
        )
