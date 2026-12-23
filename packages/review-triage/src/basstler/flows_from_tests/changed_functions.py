"""
The functions a change adds, removes or edits, and what each says about itself.
"""

from __future__ import annotations

import ast
import difflib
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from functools import cached_property
from pathlib import PurePosixPath

from basstler.flows_from_tests.call_recorder import SourcePart
from basstler.git.commit_range import FileVersions
from basstler.review_triage.comparison import FileSuffix
from basstler.review_triage.python_source import PythonSource

# %% one function


FunctionNode = ast.FunctionDef | ast.AsyncFunctionDef
"""
A function's definition.
"""


class CommandDecorator(StrEnum):
    """
    The decorators that make a function a command of a command line.
    """

    COMMAND = "command"
    DEFAULT = "default"


@dataclass(frozen=True, kw_only=True)
class FunctionText:
    """
    One function as one version of its file has it.
    """

    source: str
    """
    Its lines, decorators included; those of a property's setter too.
    """

    code: str
    """
    What it does and how it is called, without documentation, comments and layout.
    """

    documentation: str
    """
    Its documentation string, empty when it has none.
    """

    first_line: int
    """
    The line it starts at.
    """

    is_command: bool
    """
    Whether a decorator makes it a command.
    """

    def with_part(self, *, part: FunctionText) -> FunctionText:
        """
        :param part: Another definition of the same name, such as a property's setter.
        :return: Both as one function.
        """
        return FunctionText(
            source=f"{self.source}\n{part.source}",
            code=f"{self.code}\n{part.code}",
            documentation=self.documentation or part.documentation,
            first_line=self.first_line,
            is_command=self.is_command or part.is_command,
        )


# %% the functions of one file


@dataclass(frozen=True, kw_only=True)
class FileFunctions:
    """
    The functions of one version of a Python file.
    """

    text: str
    """
    The file's content.
    """

    @cached_property
    def functions(self) -> dict[str, FunctionText]:
        """
        Every function that is not within another, by its qualified name.
        """
        functions: dict[str, FunctionText] = {}
        lines = self.text.splitlines()
        for name, node in self.definitions(statements=ast.parse(self.text).body):
            text = self.function_text(node=node, lines=lines)
            earlier = functions.get(name)
            functions[name] = (
                text if earlier is None else earlier.with_part(part=text)
            )
        return functions

    @classmethod
    def definitions(
        cls, *, statements: Iterable[ast.stmt], prefix: str = ""
    ) -> Iterator[tuple[str, FunctionNode]]:
        """
        :return: Each function among *statements* and within their classes, with its
            qualified name.
        """
        for statement in statements:
            if isinstance(statement, FunctionNode):
                yield f"{prefix}{statement.name}", statement
            elif isinstance(statement, ast.ClassDef):
                yield from cls.definitions(
                    statements=statement.body, prefix=f"{prefix}{statement.name}."
                )

    @staticmethod
    def function_text(*, node: FunctionNode, lines: list[str]) -> FunctionText:
        """
        :param lines: The lines of the file.
        :return: The function *node* defines.
        """
        first = min([node.lineno, *(each.lineno for each in node.decorator_list)])
        documentation = ast.get_docstring(node) or ""
        for part in ast.walk(node):
            if isinstance(part, FunctionNode | ast.ClassDef):
                part.body = [
                    statement
                    for statement in part.body
                    if not PythonSource.is_documentation(statement=statement)
                ]
        return FunctionText(
            source="\n".join(lines[first - 1 : node.end_lineno]),
            code=ast.dump(node),
            documentation=documentation,
            first_line=first,
            is_command=any(
                isinstance(part, ast.Attribute) and part.attr in list(CommandDecorator)
                for decorator in node.decorator_list
                for part in ast.walk(decorator)
            ),
        )


# %% the changes


class FunctionChangeKind(StrEnum):
    """
    What a change does to a function.
    """

    ADDED = "added"
    REMOVED = "removed"
    EDITED = "edited"


@dataclass(frozen=True, kw_only=True)
class ChangedFunction:
    """
    A function whose code differs between base and head, or that only one of them has.
    """

    path: PurePosixPath
    """
    The file it is in, where the head has it, or the base when the file is removed.
    """

    qualified_name: str
    """
    Its name within the file.
    """

    base: FunctionText | None
    """
    The function in the base, ``None`` when it is added.
    """

    head: FunctionText | None
    """
    The function in the head, ``None`` when it is removed.
    """

    @property
    def recorded_name(self) -> str:
        """
        How a call tree names the function.
        """
        return f"{self.path}::{self.qualified_name}"

    @property
    def kind(self) -> FunctionChangeKind:
        """
        What happened to it.
        """
        if self.base is None:
            return FunctionChangeKind.ADDED
        if self.head is None:
            return FunctionChangeKind.REMOVED
        return FunctionChangeKind.EDITED

    def difference(self) -> tuple[str, ...]:
        """
        :return: The function's own lines, each after the mark of a unified difference.
        """
        base = self.base.source.splitlines() if self.base else []
        head = self.head.source.splitlines() if self.head else []
        lines = difflib.unified_diff(base, head, lineterm="", n=max(len(base), 3))
        return tuple(line for line in lines if not line.startswith(("---", "+++", "@@")))


@dataclass(frozen=True, kw_only=True)
class SourceChange:
    """
    What a change does to the Python sources of a repository's packages.
    """

    files: tuple[FileVersions, ...]
    """
    Every file changed, with both its versions.
    """

    @staticmethod
    def is_source(*, path: PurePosixPath) -> bool:
        """
        :return: Whether *path* is a Python file of a package's sources.
        """
        return (
            path.suffix == FileSuffix.PYTHON
            and path.parts[0] == SourcePart.PACKAGES
            and path.parts[2:3] == (SourcePart.SOURCE,)
        )

    @cached_property
    def source_files(self) -> tuple[FileVersions, ...]:
        """
        The changed files that are Python sources of a package.
        """
        return tuple(file for file in self.files if self.is_source(path=file.path))

    @cached_property
    def base_names(self) -> Mapping[str, str]:
        """
        The head's path of each source file the change moves, by the base's path.
        """
        return {
            str(file.previous_path.as_posix()): file.path.as_posix()
            for file in self.source_files
            if file.previous_path is not None
        }

    @cached_property
    def functions(self) -> dict[str, ChangedFunction]:
        """
        Each function changed, by the name a call tree gives it, in file order.
        """
        changed = {}
        for file in sorted(self.source_files, key=lambda file: file.path):
            base = FileFunctions(text=file.base_text or "").functions
            head = FileFunctions(text=file.head_text or "").functions
            for name in {**head, **base}:
                before, after = base.get(name), head.get(name)
                if before and after and before.code == after.code:
                    continue
                function = ChangedFunction(
                    path=file.path, qualified_name=name, base=before, head=after
                )
                changed[function.recorded_name] = function
        return changed

    @cached_property
    def other_paths(self) -> tuple[PurePosixPath, ...]:
        """
        The changed files outside the tests in which no function changed.
        """
        with_functions = {function.path for function in self.functions.values()}
        return tuple(
            sorted(
                file.path
                for file in self.files
                if file.path not in with_functions
                and not any(part.startswith("test") for part in file.path.parts)
            )
        )


# %% every function of a version


@dataclass(frozen=True, kw_only=True)
class FunctionCatalog:
    """
    The functions of a set of files, looked up by the name a call tree gives them.
    """

    texts: Mapping[str, str]
    """
    The content of each file, by its path.
    """

    parsed: dict[str, dict[str, FunctionText]] = field(default_factory=dict)
    """
    The functions of each file looked into so far.
    """

    def function(self, *, recorded_name: str) -> FunctionText | None:
        """
        :return: The function, ``None`` when the files do not hold it.
        """
        path, _, name = recorded_name.partition("::")
        if path not in self.parsed:
            self.parsed[path] = FileFunctions(text=self.texts.get(path, "")).functions
        return self.parsed[path].get(name)
