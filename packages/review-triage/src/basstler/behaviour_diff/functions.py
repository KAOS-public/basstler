"""
The functions two commits both have and whose code differs.
"""

from __future__ import annotations

import ast
import difflib
from collections import defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from functools import cached_property
from itertools import chain
from pathlib import PurePosixPath

from basstler.git.commit_range import FileVersions

from basstler.review_triage.comparison import FileSuffix
from basstler.review_triage.python_source import PythonSource

# %% one version of a function


FunctionNode = ast.FunctionDef | ast.AsyncFunctionDef
"""
A function's definition.
"""


@dataclass(frozen=True, kw_only=True)
class FunctionVersion:
    """
    A function in one commit, with every definition its qualified name has there, as a
    property's getter and setter share one.
    """

    path: PurePosixPath
    """
    Its file.
    """

    qualified_name: str
    """
    Its name within the module, with the classes it is in.
    """

    nodes: tuple[FunctionNode, ...]
    """
    Its definitions.
    """

    file_text: str
    """
    The text of its file.
    """

    @property
    def recorded_name(self) -> str:
        """
        How the recorder knows it, by its file and qualified name.
        """
        return f"{self.path.as_posix()}::{self.qualified_name}"

    @property
    def importable_name(self) -> str:
        """
        Its module and qualified name, with a colon between them.
        """
        parts = self.path.with_suffix("").parts
        if "src" in parts:
            parts = parts[parts.index("src") + 1 :]
        if parts[-1] == "__init__":
            parts = parts[:-1]
        return f"{'.'.join(parts)}:{self.qualified_name}"

    @cached_property
    def code(self) -> str:
        """
        What it does as text that leaves out its layout and documentation.
        """
        return "\n".join(map(self.code_of, self.nodes))

    @staticmethod
    def code_of(node: FunctionNode) -> str:
        """
        :return: One definition as such text.
        """
        documented = ast.get_docstring(node, clean=False) is not None
        parts = [
            node.args,
            *node.decorator_list,
            *node.type_params,
            *([node.returns] if node.returns else []),
            *(node.body[1:] if documented else node.body),
        ]
        return "\n".join([type(node).__name__, *map(ast.dump, parts)])

    @cached_property
    def lines(self) -> dict[int, str]:
        """
        Its lines by their number in the file, documentation left out.
        """
        file_lines = self.file_text.splitlines()
        lines = {}
        for node in self.nodes:
            first = min([node.lineno, *(each.lineno for each in node.decorator_list)])
            documentation = range(0)
            if ast.get_docstring(node, clean=False) is not None:
                documentation = range(
                    node.body[0].lineno, (node.body[0].end_lineno or 0) + 1
                )
            for number in range(first, (node.end_lineno or first) + 1):
                if number not in documentation:
                    lines[number] = file_lines[number - 1]
        return lines

    @cached_property
    def statement_lines(self) -> dict[int, frozenset[int]]:
        """
        For each line, the lines of the innermost statement it belongs to, a compound
        statement reaching to its body.
        """
        spans: dict[int, frozenset[int]] = {}
        for node in self.nodes:
            for statement in ast.walk(node):
                if not isinstance(statement, ast.stmt):
                    continue
                last = statement.end_lineno or statement.lineno
                inner = [
                    child.lineno
                    for child in ast.iter_child_nodes(statement)
                    if isinstance(child, ast.stmt | ast.ExceptHandler | ast.match_case)
                    and hasattr(child, "lineno")
                ]
                if inner:
                    last = max(statement.lineno, min(inner) - 1)
                span = frozenset(range(statement.lineno, last + 1))
                spans.update(dict.fromkeys(span, span))
        return spans

    def running_lines(self, changed: Iterable[int]) -> frozenset[int]:
        """
        :param changed: Numbers of lines.
        :return: The lines one of which runs when a statement of *changed* does.
        """
        return frozenset(
            chain.from_iterable(
                self.statement_lines.get(line, frozenset({line})) for line in changed
            )
        )


# %% one changed function


@dataclass(frozen=True, kw_only=True)
class ComparedFunction:
    """
    A function both commits have.
    """

    base: FunctionVersion
    """
    The function before the change.
    """

    head: FunctionVersion
    """
    The function after the change.
    """

    @property
    def name(self) -> str:
        """
        What it is reported by: its name in the head.
        """
        return self.head.recorded_name

    @property
    def is_changed(self) -> bool:
        """
        Whether more than its layout, documentation or place differs.
        """
        return self.base.code != self.head.code

    @property
    def is_moved(self) -> bool:
        """
        Whether it is in another file or class than before.
        """
        return self.base.recorded_name != self.head.recorded_name

    @cached_property
    def changed_lines(self) -> tuple[frozenset[int], frozenset[int]]:
        """
        The lines whose running means the change ran, in the base and in the head.
        """
        base_numbers, head_numbers = list(self.base.lines), list(self.head.lines)
        matcher = difflib.SequenceMatcher(
            None,
            list(self.base.lines.values()),
            list(self.head.lines.values()),
            autojunk=False,
        )
        base_changed: list[int] = []
        head_changed: list[int] = []
        for tag, base_first, base_last, head_first, head_last in matcher.get_opcodes():
            if tag != "equal":
                base_changed.extend(base_numbers[base_first:base_last])
                head_changed.extend(head_numbers[head_first:head_last])
        return (
            self.base.running_lines(base_changed),
            self.head.running_lines(head_changed),
        )

    def text_difference(self) -> tuple[str, ...]:
        """
        :return: The lines of a unified diff of the function's code.
        """
        return tuple(
            difflib.unified_diff(
                list(self.base.lines.values()),
                list(self.head.lines.values()),
                lineterm="",
                n=2,
            )
        )[2:]


# %% finding them


@dataclass(frozen=True, kw_only=True)
class FileFunctions:
    """
    The functions of one version of a Python file.
    """

    path: PurePosixPath
    """
    The file.
    """

    text: str
    """
    Its content.
    """

    def by_name(self) -> dict[str, FunctionVersion]:
        """
        :return: Every function that is not within another, by its qualified name.
        """
        nodes: dict[str, list[FunctionNode]] = defaultdict(list)
        for name, node in self.definitions(PythonSource(text=self.text).tree.body):
            nodes[name].append(node)
        return {
            name: FunctionVersion(
                path=self.path,
                qualified_name=name,
                nodes=tuple(definitions),
                file_text=self.text,
            )
            for name, definitions in nodes.items()
        }

    @classmethod
    def definitions(
        cls, statements: Iterable[ast.stmt], prefix: str = ""
    ) -> Iterator[tuple[str, FunctionNode]]:
        """
        :return: Each function among *statements* and in the classes there, with its
            qualified name.
        """
        for statement in statements:
            if isinstance(statement, ast.ClassDef):
                yield from cls.definitions(
                    statement.body, f"{prefix}{statement.name}."
                )
            elif isinstance(statement, FunctionNode):
                yield f"{prefix}{statement.name}", statement
            elif isinstance(statement, ast.If | ast.Try | ast.With):
                yield from cls.definitions(statement.body, prefix)


@dataclass(frozen=True, kw_only=True)
class FunctionComparison:
    """
    Finds the functions of the product both sides of a change have.
    """

    files: tuple[FileVersions, ...]
    """
    The files the change touches.
    """

    @staticmethod
    def is_product_code(path: PurePosixPath) -> bool:
        """
        :return: Whether a file holds Python code that is no test and no help of tests.
        """
        return path.suffix == FileSuffix.PYTHON and (
            (path.parts[0] == "packages" and "src" in path.parts[:3])
            or path.parts[0] == "scripts"
        )

    def functions(self) -> tuple[ComparedFunction, ...]:
        """
        :return: Every function both commits have in the files touched whose text or place
            differs; one that left a file is found in another when no other function shares
            its qualified name.
        """
        pairs: list[tuple[FunctionVersion, FunctionVersion]] = []
        removed: dict[str, list[FunctionVersion]] = defaultdict(list)
        added: dict[str, list[FunctionVersion]] = defaultdict(list)
        for file in self.files:
            base = self.functions_of(file.previous_path or file.path, file.base_text)
            head = self.functions_of(file.path, file.head_text)
            pairs.extend((base[name], head[name]) for name in base if name in head)
            for name in base.keys() - head.keys():
                removed[name].append(base[name])
            for name in head.keys() - base.keys():
                added[name].append(head[name])
        pairs.extend(
            (removed[name][0], added[name][0])
            for name in removed
            if len(removed[name]) == 1 and len(added.get(name, ())) == 1
        )
        compared = (ComparedFunction(base=base, head=head) for base, head in pairs)
        return tuple(
            sorted(
                (
                    function
                    for function in compared
                    if function.is_moved
                    or list(function.base.lines.values())
                    != list(function.head.lines.values())
                ),
                key=lambda function: function.name,
            )
        )

    def functions_of(
        self, path: PurePosixPath, text: str | None
    ) -> dict[str, FunctionVersion]:
        """
        :return: The functions of one version of a file by name, none when it is absent or
            no product code.
        """
        if text is None or not self.is_product_code(path):
            return {}
        return FileFunctions(path=path, text=text).by_name()
