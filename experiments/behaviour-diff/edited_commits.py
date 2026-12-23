"""
Commits made from another one by editing functions, for measuring the behaviour diff.
"""

from __future__ import annotations

import ast
import random
import subprocess
from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, replace
from enum import StrEnum
from pathlib import Path, PurePosixPath

from basstler.behaviour_diff.functions import (
    FileFunctions,
    FunctionNode,
    FunctionVersion,
)
from basstler.git.commands import GitCommandRunner

# %% editing text


@dataclass(frozen=True)
class TextEdit:
    """
    A replacement of a part of a Python file.
    """

    path: PurePosixPath
    """
    The file.
    """

    first: tuple[int, int]
    """
    The line and column the part starts at, the line counted from one.
    """

    last: tuple[int, int]
    """
    The line and column it ends at.
    """

    text: str
    """
    What replaces it.
    """

    @classmethod
    def of_node(cls, path: PurePosixPath, node: ast.AST, text: str) -> TextEdit:
        """
        :return: The replacement of a whole node.
        """
        return cls(
            path,
            (node.lineno, node.col_offset),
            (node.end_lineno, node.end_col_offset),
            text,
        )

    def apply(self, source: str) -> str:
        """
        :param source: The file's text.
        :return: The text after the edit.
        """
        lines = source.splitlines(keepends=True)
        start, end = (
            sum(len(line.encode()) for line in lines[: line_number - 1]) + column
            for line_number, column in (self.first, self.last)
        )
        content = source.encode()
        return (content[:start] + self.text.encode() + content[end:]).decode()


@dataclass(frozen=True)
class EditedCommit:
    """
    Writes a commit that differs from another in some files, touching no branch and no
    checkout.
    """

    git: GitCommandRunner
    """
    The repository.
    """

    parent: str
    """
    The commit edited.
    """

    def write(self, texts: dict[PurePosixPath, str], work: Path) -> str:
        """
        :param texts: The new content of each edited file.
        :param work: A directory for the index of the new commit.
        :return: The new commit.
        """
        index = {"GIT_INDEX_FILE": (work / "edited-index").as_posix()}
        self.git.run("read-tree", self.parent, environment=index)
        for path, text in texts.items():
            blob = subprocess.run(
                ("git", "hash-object", "-w", "--stdin"),
                cwd=self.git.working_directory,
                input=text.encode(),
                capture_output=True,
                check=True,
            ).stdout.decode()
            entry = f"100644,{blob.strip()},{path.as_posix()}"
            self.git.run("update-index", "--cacheinfo", entry, environment=index)
        tree = self.git.run("write-tree", environment=index).strip()
        return self.git.run(
            "commit-tree", tree, "-p", self.parent, "-m", "Edited to measure"
        ).strip()


# %% planted behaviour changes


class PlantedKind(StrEnum):
    """
    The kinds of planted behaviour changes.
    """

    COMPARISON = "comparison replaced"
    CONDITION = "condition negated"
    CONSTANT = "constant changed"
    BOOLEAN_OPERATOR = "and swapped with or"
    STATEMENT = "statement removed"
    RETURNED_VALUE = "returned value replaced"
    ARGUMENT = "argument dropped"
    RAISE = "raise removed"


OTHER_COMPARISON = {
    ast.Lt: ast.LtE,
    ast.LtE: ast.Lt,
    ast.Gt: ast.GtE,
    ast.GtE: ast.Gt,
    ast.Eq: ast.NotEq,
    ast.NotEq: ast.Eq,
    ast.Is: ast.IsNot,
    ast.IsNot: ast.Is,
    ast.In: ast.NotIn,
    ast.NotIn: ast.In,
}
"""
What replaces each comparison.
"""


@dataclass(frozen=True)
class PlantedChange:
    """
    One behaviour change of one function.
    """

    function: str
    """
    The function's name.
    """

    kind: PlantedKind
    """
    What kind of change it is.
    """

    line: int
    """
    The line it is on.
    """

    before: str
    """
    The code it replaces.
    """

    edit: TextEdit
    """
    The edit.
    """


@dataclass(frozen=True)
class ChangePlanter:
    """
    Finds the behaviour changes that can be planted in one function.
    """

    function: FunctionVersion
    """
    The function.
    """

    lines_run: frozenset[int]
    """
    The lines of its file that recorded calls ran.
    """

    def changes(self) -> Iterator[PlantedChange]:
        """
        :return: Every change that can be planted on a line that ran.
        """
        for node in self.function.nodes:
            body = node.body[1:] if ast.get_docstring(node) is not None else node.body
            parts = [part for statement in body for part in ast.walk(statement)]
            texts_of_f_strings = [
                text
                for part in parts
                if isinstance(part, ast.JoinedStr)
                for text in part.values
            ]
            for part in parts:
                if part not in texts_of_f_strings:
                    yield from self.changes_of(part)

    def changes_of(self, node: ast.AST) -> Iterator[PlantedChange]:
        """
        :return: The changes of one node of the function's tree.
        """
        if not hasattr(node, "lineno") or not self.runs(node.lineno):
            return
        if isinstance(node, ast.Compare) and len(node.ops) == 1:
            other = OTHER_COMPARISON[type(node.ops[0])]()
            yield self.change(
                PlantedKind.COMPARISON, node, self.copy(node, ops=[other])
            )
        elif isinstance(node, ast.If | ast.IfExp | ast.While):
            negated = ast.UnaryOp(ast.Not(), node.test)
            yield self.change(PlantedKind.CONDITION, node.test, negated)
        elif isinstance(node, ast.Constant):
            yield from self.constant_changes(node)
        elif isinstance(node, ast.BoolOp):
            other = ast.Or() if isinstance(node.op, ast.And) else ast.And()
            yield self.change(
                PlantedKind.BOOLEAN_OPERATOR, node, self.copy(node, op=other)
            )
        elif isinstance(node, ast.Raise):
            yield self.change(PlantedKind.RAISE, node, ast.Pass())
        elif isinstance(node, ast.Return) and node.value is not None:
            if not self.is_none(node.value):
                yield self.change(
                    PlantedKind.RETURNED_VALUE, node.value, ast.Constant(None)
                )
        elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Call):
            yield self.change(PlantedKind.STATEMENT, node, ast.Pass())
        elif isinstance(node, ast.AugAssign):
            yield self.change(PlantedKind.STATEMENT, node, ast.Pass())
        elif isinstance(node, ast.Call) and len(node.keywords) > 1:
            yield self.change(
                PlantedKind.ARGUMENT, node, self.copy(node, keywords=node.keywords[:-1])
            )

    def constant_changes(self, node: ast.Constant) -> Iterator[PlantedChange]:
        """
        :return: The changes of a constant. A text within an f-string has no place of its
            own and is left as it is.
        """
        value = node.value
        source = ast.get_source_segment(self.function.file_text, node) or ""
        changed = None
        if isinstance(value, bool):
            changed = not value
        elif isinstance(value, int):
            changed = value + 1
        elif isinstance(value, str) and value and source[:1] in ("'", '"'):
            changed = f"{value}x"
        if changed is not None:
            yield self.change(PlantedKind.CONSTANT, node, ast.Constant(changed))

    @staticmethod
    def is_none(node: ast.expr) -> bool:
        """
        :return: Whether an expression is ``None``.
        """
        return isinstance(node, ast.Constant) and node.value is None

    @staticmethod
    def copy(node: ast.expr, **parts: object) -> ast.expr:
        """
        :return: The node with some parts replaced.
        """
        return type(node)(**{**dict(ast.iter_fields(node)), **parts})

    def runs(self, line: int) -> bool:
        """
        :return: Whether the statement on a line ran.
        """
        return not self.lines_run.isdisjoint(self.function.running_lines([line]))

    def change(
        self, kind: PlantedKind, node: ast.AST, replacement: ast.AST
    ) -> PlantedChange:
        """
        :return: The planted change that puts *replacement* in the place of *node*.
        """
        text = ast.unparse(ast.fix_missing_locations(replacement))
        if isinstance(replacement, ast.expr) and not isinstance(
            replacement, ast.Constant
        ):
            text = f"({text})"
        return PlantedChange(
            function=self.function.recorded_name,
            kind=kind,
            line=node.lineno,
            before=ast.get_source_segment(self.function.file_text, node) or "",
            edit=TextEdit.of_node(self.function.path, node, text),
        )


@dataclass(frozen=True)
class PlantedSample:
    """
    Chooses planted changes at random, spread over functions and kinds.
    """

    seed: int = 20261223
    """
    What fixes the choice.
    """

    for_each_function: int = 3
    """
    How many are chosen for one function at most, each of another kind.
    """

    def choose(self, changes: Iterable[PlantedChange]) -> list[PlantedChange]:
        """
        :param changes: Every change that can be planted.
        :return: The chosen ones: for each function kinds drawn at random, and of each kind
            one change drawn at random.
        """
        randomness = random.Random(self.seed)
        by_function: dict[str, dict[PlantedKind, list[PlantedChange]]] = defaultdict(
            lambda: defaultdict(list)
        )
        for change in changes:
            by_function[change.function][change.kind].append(change)
        chosen = []
        for _, by_kind in sorted(by_function.items()):
            kinds = sorted(by_kind)
            randomness.shuffle(kinds)
            chosen.extend(
                randomness.choice(by_kind[kind])
                for kind in kinds[: self.for_each_function]
            )
        return chosen


# %% edits that change nothing


class HarmlessKind(StrEnum):
    """
    The kinds of edits that leave the behaviour as it is.
    """

    REFORMATTED = "reformatted"
    RENAMED_INSIDE = "renamed inside"
    MOVED = "moved"


@dataclass(frozen=True)
class HarmlessEditor:
    """
    Edits one function without changing what it does.
    """

    function: FunctionVersion
    """
    The function.
    """

    @property
    def node(self) -> FunctionNode:
        """
        Its definition.
        """
        return self.function.nodes[-1]

    def edited(self, kind: HarmlessKind) -> str | None:
        """
        :param kind: The kind of edit.
        :return: The text of its file after the edit, ``None`` where the function gives no
            occasion for it.
        """
        editors: dict[HarmlessKind, Callable[[], str | None]] = {
            HarmlessKind.REFORMATTED: self.reformatted,
            HarmlessKind.RENAMED_INSIDE: self.renamed_inside,
            HarmlessKind.MOVED: self.moved,
        }
        return editors[kind]()

    def reformatted(self) -> str:
        """
        :return: The file with the function laid out anew, its comments left out.
        """
        indentation = " " * self.node.col_offset
        text = ast.unparse(self.node).replace("\n", f"\n{indentation}")
        return self.replaced(f"{indentation}{text}\n")

    def replaced(self, text: str) -> str:
        """
        :return: The file with *text* in the place of the function's lines.
        """
        lines = self.function.file_text.splitlines(keepends=True)
        first, last = self.first_line, self.node.end_lineno
        return "".join([*lines[: first - 1], text, *lines[last:]])

    @property
    def first_line(self) -> int:
        """
        The line the function or its first decorator starts on.
        """
        decorators = (each.lineno for each in self.node.decorator_list)
        return min([self.node.lineno, *decorators])

    def renamed_inside(self) -> str | None:
        """
        :return: The file with the function's local variables renamed.
        """
        names = [each for each in ast.walk(self.node) if isinstance(each, ast.Name)]
        arguments = {
            each.arg for each in ast.walk(self.node) if isinstance(each, ast.arg)
        }
        shared = {
            name
            for each in ast.walk(self.node)
            if isinstance(each, ast.Global | ast.Nonlocal)
            for name in each.names
        }
        local = {each.id for each in names if isinstance(each.ctx, ast.Store)}
        renamed = local - arguments - shared
        text = self.function.file_text
        places = sorted(
            (each for each in names if each.id in renamed),
            key=lambda each: (each.lineno, each.col_offset),
            reverse=True,
        )
        for each in places:
            text = TextEdit.of_node(
                self.function.path, each, f"{each.id}_renamed"
            ).apply(text)
        return text if places else None

    def moved(self) -> str:
        """
        :return: The file with the function at the end of its class or module.
        """
        lines = self.function.file_text.splitlines(keepends=True)
        first, last = self.first_line - 1, self.node.end_lineno
        own_lines = lines[first:last]
        end = self.end_of_owner()
        return "".join(
            [*lines[:first], *lines[last:end], "\n", *own_lines, "\n", *lines[end:]]
        )

    def end_of_owner(self) -> int:
        """
        :return: The last line of the class or module the function is in.
        """
        tree = ast.parse(self.function.file_text)
        owners = [
            each
            for each in ast.walk(tree)
            if isinstance(each, ast.ClassDef)
            and any(child.lineno == self.node.lineno for child in each.body)
        ]
        if owners:
            return owners[0].end_lineno
        return len(self.function.file_text.splitlines())


@dataclass(frozen=True)
class HarmlessCommit:
    """
    Edits several functions of a commit, each in one of the ways that change nothing.
    """

    functions: tuple[FunctionVersion, ...]
    """
    The functions.
    """

    def texts(
        self,
    ) -> tuple[dict[PurePosixPath, str], dict[str, HarmlessKind]]:
        """
        :return: The new text of each file, and which edit each function got: the kinds in
            turn, a function without local variables being reformatted.
        """
        texts: dict[PurePosixPath, str] = {}
        kinds: dict[str, HarmlessKind] = {}
        for number, function in enumerate(self.functions):
            kind = list(HarmlessKind)[number % len(HarmlessKind)]
            text = texts.get(function.path, function.file_text)
            current = FileFunctions(path=function.path, text=text).by_name()
            editor = HarmlessEditor(
                replace(current[function.qualified_name], file_text=text)
            )
            edited = editor.edited(kind)
            if edited is None or edited == text:
                kind = HarmlessKind.REFORMATTED
                edited = editor.edited(kind)
            texts[function.path] = edited
            kinds[function.recorded_name] = kind
        return texts, kinds
