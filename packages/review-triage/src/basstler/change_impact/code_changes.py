"""
The functions a change touches, and whether a record of what tests ran can answer for
each change.
"""

from __future__ import annotations

import ast
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from enum import Enum
from functools import cached_property
from pathlib import PurePosixPath

from basstler.git.commit_range import FileVersions
from basstler.review_triage.comparison import FileSuffix
from basstler.review_triage.python_source import PythonSource
from basstler.review_triage.renames import RenameMap

# %% kinds of change


class CodeChangeKind(Enum):
    """
    What changed about a piece of the workspace, in words.
    """

    BODY = "body changed"
    """
    Only what a function does changed: a test that never runs it runs the same code.
    """

    NEW = "new"
    """
    A module's function, or a class, no test of the base can have named.
    """

    REMOVED = "removed or renamed"
    SIGNATURE = "signature or decorator changed"
    CLASS = "fields, bases or decorators of a class changed"
    METHODS = "class gained or lost a method"
    MODULE = "code outside functions changed"
    FILE = "not Python"


@dataclass(frozen=True)
class CodeChange:
    """
    One change of a file.
    """

    path: PurePosixPath
    """
    The file changed, where the base has it unless it is new.
    """

    name: str
    """
    The qualified name of the function or class changed, empty for the whole file.
    """

    kind: CodeChangeKind
    """
    What changed about it.
    """

    @property
    def recorded_name(self) -> str:
        """
        How a record names the function.
        """
        return f"{self.path}::{self.name}"


# %% the definitions of one file


FunctionNode = ast.FunctionDef | ast.AsyncFunctionDef
"""
A function's definition.
"""


@dataclass(frozen=True)
class DefinitionText:
    """
    One function or class as text to compare, without its documentation.
    """

    interface: str
    """
    What its users see: a function's parameters and decorators, or a class's bases,
    decorators and fields.
    """

    body: str
    """
    What a function does, or the names of a class's methods.
    """


@dataclass(frozen=True)
class FileDefinitions:
    """
    The functions and classes of one version of a Python file.
    """

    text: str
    """
    The file's content.
    """

    @cached_property
    def functions(self) -> dict[str, DefinitionText]:
        """
        Every function that is not within another, by its qualified name.
        """
        functions: dict[str, DefinitionText] = {}
        for name, node in self.definitions(PythonSource(self.text).tree.body):
            if isinstance(node, ast.ClassDef):
                continue
            text = DefinitionText(
                self.dump(
                    [node.args, *node.decorator_list, *node.type_params]
                    + ([node.returns] if node.returns else [])
                )
                + type(node).__name__,
                self.dump(PythonSource.code_statements(node.body)),
            )
            earlier = functions.get(name, DefinitionText("", ""))
            functions[name] = DefinitionText(
                earlier.interface + text.interface, earlier.body + text.body
            )
        return functions

    @cached_property
    def classes(self) -> dict[str, DefinitionText]:
        """
        Every class that is not within a function, by its qualified name.
        """
        return {
            name: DefinitionText(
                self.dump(
                    [*node.decorator_list, *node.bases, *node.keywords]
                    + self.outside_definitions(node.body)
                ),
                repr(
                    sorted(
                        {
                            method.name
                            for method in node.body
                            if isinstance(method, FunctionNode)
                        }
                    )
                ),
            )
            for name, node in self.definitions(PythonSource(self.text).tree.body)
            if isinstance(node, ast.ClassDef)
        }

    @cached_property
    def module_code(self) -> str:
        """
        What the file runs outside functions and classes, but for its imports.
        """
        return self.dump(self.outside_definitions(PythonSource(self.text).tree.body))

    @classmethod
    def definitions(
        cls, statements: Iterable[ast.stmt], prefix: str = ""
    ) -> Iterator[tuple[str, FunctionNode | ast.ClassDef]]:
        """
        :return: Each function and class among *statements* and within those classes,
            with its qualified name.
        """
        for statement in statements:
            if not isinstance(statement, FunctionNode | ast.ClassDef):
                continue
            name = f"{prefix}{statement.name}"
            yield name, statement
            if isinstance(statement, ast.ClassDef):
                yield from cls.definitions(statement.body, f"{name}.")

    @staticmethod
    def outside_definitions(statements: list[ast.stmt]) -> list[ast.stmt]:
        """
        :return: Those *statements* that are code but define no function or class.
        """
        return [
            statement
            for statement in PythonSource.code_statements(statements)
            if not isinstance(statement, FunctionNode | ast.ClassDef)
            and not PythonSource.is_documentation(statement)
        ]

    @staticmethod
    def dump(nodes: Iterable[ast.AST]) -> str:
        """
        :return: *nodes* as text that leaves their layout out.
        """
        return "\n".join(map(ast.dump, nodes))


# %% the changes of one file


@dataclass(frozen=True)
class ChangedFile:
    """
    A file a change touches, split into the changes of its functions and classes.
    """

    versions: FileVersions
    """
    The file in the base and in the head.
    """

    @property
    def base_path(self) -> PurePosixPath:
        """
        Where the base has the file, or the head when it is new.
        """
        return self.versions.previous_path or self.versions.path

    def changes(self) -> tuple[CodeChange, ...]:
        """
        :return: Each change of what the file does; none when only its layout, comments
            or documentation strings changed.
        """
        base_text, head_text = self.versions.base_text, self.versions.head_text
        if self.versions.path.suffix != FileSuffix.PYTHON:
            return (self.change("", CodeChangeKind.FILE),)
        if head_text is None or self.versions.previous_path is not None:
            return (self.change("", CodeChangeKind.REMOVED),)
        base = FileDefinitions(base_text or "")
        head = FileDefinitions(head_text)
        return (
            *self.function_changes(base, head),
            *self.class_changes(base, head),
            *self.module_changes(base, head),
        )

    def function_changes(
        self, base: FileDefinitions, head: FileDefinitions
    ) -> Iterator[CodeChange]:
        """
        :return: The changes of the functions and methods, a method that appears being a
            change of its class instead.
        """
        for name in {**base.functions, **head.functions}:
            before, after = base.functions.get(name), head.functions.get(name)
            if before == after:
                continue
            owner = name.rpartition(".")[0]
            if after is None:
                if not owner or owner in head.classes:
                    yield self.change(name, CodeChangeKind.REMOVED)
            elif before is None:
                if not owner:
                    yield self.change(name, CodeChangeKind.NEW)
            elif before.interface != after.interface:
                yield self.change(name, CodeChangeKind.SIGNATURE)
            else:
                yield self.change(name, CodeChangeKind.BODY)

    def class_changes(
        self, base: FileDefinitions, head: FileDefinitions
    ) -> Iterator[CodeChange]:
        """
        :return: The changes of the classes themselves.
        """
        for name in {**base.classes, **head.classes}:
            before, after = base.classes.get(name), head.classes.get(name)
            if before == after:
                continue
            if after is None:
                yield self.change(name, CodeChangeKind.REMOVED)
            elif before is None:
                yield self.change(name, CodeChangeKind.NEW)
            elif before.interface != after.interface:
                yield self.change(name, CodeChangeKind.CLASS)
            else:
                yield self.change(name, CodeChangeKind.METHODS)

    def module_changes(
        self, base: FileDefinitions, head: FileDefinitions
    ) -> Iterator[CodeChange]:
        """
        :return: The change of the code outside them, or of what an import binds a name
            to; none for a new file, which nothing of the base imports.
        """
        if self.versions.base_text is None:
            return
        unrenamed = RenameMap()
        same_imports = (
            PythonSource(base.text)
            .imports(unrenamed)
            .agrees_with(PythonSource(head.text).imports(unrenamed))
        )
        if base.module_code != head.module_code or not same_imports:
            yield self.change("", CodeChangeKind.MODULE)

    def change(self, name: str, kind: CodeChangeKind) -> CodeChange:
        """
        :return: The change of what *name* names in the file.
        """
        return CodeChange(self.base_path, name, kind)
