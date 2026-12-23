"""
A Python file cut into units: each import, function, class heading, value, other
statement and free comment, so that every line with text belongs to exactly one.
"""

from __future__ import annotations

import ast
import io
import tokenize
from bisect import bisect_left, bisect_right
from collections import Counter
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from functools import cached_property
from pathlib import PurePosixPath

from basstler.code_catalogue.python_source import LineSpan
from basstler.code_catalogue.source_module import SourceModule
from basstler.semantic_diff.name_places import DefinitionNode, NamePlaces

# %% units


class UnitKind(StrEnum):
    """
    What a unit is, in the words of the page.
    """

    DESCRIPTION = "file description"
    """
    The documentation at the top of a file.
    """

    IMPORT = "import"
    """
    An import statement at the top level of a file.
    """

    FUNCTION = "function"
    """
    A function outside any class.
    """

    METHOD = "method"
    """
    A function a class holds.
    """

    CLASS = "class"
    """
    The heading of a class: its decorators, name, bases and documentation.
    """

    VALUE = "value"
    """
    One name a module or class assigns, with the documentation below it.
    """

    STATEMENT = "statement"
    """
    Any other code that runs when the file is imported.
    """

    COMMENT = "comment"
    """
    A comment standing on its own.
    """


NAMED_KINDS = frozenset(
    {UnitKind.FUNCTION, UnitKind.METHOD, UnitKind.CLASS, UnitKind.VALUE}
)
"""
The kinds of unit that define a name.
"""


@dataclass(frozen=True)
class UnitKey:
    """
    What tells a unit apart from the others of its file.
    """

    kind: UnitKind
    """
    What it is.
    """

    name: str
    """
    Its path within the file, as ``Class.method``; for a unit defining no name the path
    of the class holding it.
    """

    occurrence: int = 1
    """
    Which of the file's units of that kind and name it is, counted from one.
    """


@dataclass(frozen=True)
class SourceUnit:
    """
    One unit of a file.
    """

    file: PurePosixPath
    """
    The file holding it.
    """

    key: UnitKey
    """
    What tells it apart within the file.
    """

    lines: LineSpan
    """
    Its lines, the comments right above it included.
    """

    owner: str = ""
    """
    The path of the class holding it, empty at the top level of the file.
    """

    nodes: tuple[ast.stmt, ...] = field(default=(), compare=False, repr=False)
    """
    Its statements; a class heading holds its whole class, a comment none.
    """

    code_lines: tuple[str, ...] = field(default=(), compare=False, repr=False)
    """
    The text of its lines.
    """

    lines_ending_in_text: frozenset[int] = field(
        default=frozenset(), compare=False, repr=False
    )
    """
    Those of its lines whose end is inside a string, so that whitespace counts there.
    """

    @property
    def simple_name(self) -> str:
        """
        The name it defines, without the classes around it.
        """
        return self.key.name.rpartition(".")[2]

    @property
    def defines_name(self) -> bool:
        """
        Whether it defines a name.
        """
        return self.key.kind in NAMED_KINDS

    @property
    def is_top_level(self) -> bool:
        """
        Whether no class holds it.
        """
        return not self.owner

    @property
    def stripped_lines(self) -> tuple[str, ...]:
        """
        The text of its lines that are not blank, without trailing whitespace; a line
        ending inside a string as it is.
        """
        return tuple(
            line if number in self.lines_ending_in_text else line.rstrip()
            for number, line in enumerate(self.code_lines, self.lines.first)
            if line.strip() or number in self.lines_ending_in_text
        )

    @property
    def first_code_line(self) -> int:
        """
        The line its code starts on, below the comments above it.
        """
        if not self.nodes:
            return self.lines.first
        return UnitReader.first_line(self.nodes[0])


# %% comments


@dataclass(frozen=True)
class FileTokens:
    """
    The tokens of one file.
    """

    tokens: tuple[tokenize.TokenInfo, ...]
    """
    Every token, in order.
    """

    @classmethod
    def in_text(cls, text: str) -> FileTokens:
        """
        :param text: The text of a file that parses.
        :return: Its tokens.
        """
        return cls(tuple(tokenize.generate_tokens(io.StringIO(text).readline)))

    @cached_property
    def comments(self) -> Mapping[int, str]:
        """
        The comment on each line that has one.
        """
        return {
            token.start[0]: token.string.rstrip()
            for token in self.tokens
            if token.type == tokenize.COMMENT
        }

    @cached_property
    def comment_lines(self) -> frozenset[int]:
        """
        The lines holding nothing but a comment.
        """
        return frozenset(
            token.start[0]
            for token in self.tokens
            if token.type == tokenize.COMMENT
            and token.line[: token.start[1]].strip() == ""
        )

    @cached_property
    def first_token_after(self) -> tuple[int, ...]:
        """
        The line each token starts on, for finding those of some lines.
        """
        return tuple(token.start[0] for token in self.tokens)

    @cached_property
    def lines_ending_in_text(self) -> frozenset[int]:
        """
        The lines whose end is inside a string over several lines.
        """
        return frozenset(
            line
            for token in self.tokens
            if token.type in (tokenize.STRING, tokenize.FSTRING_MIDDLE)
            for line in range(token.start[0], token.end[0])
        )

    def on_lines(self, lines: LineSpan) -> tuple[tokenize.TokenInfo, ...]:
        """
        :param lines: Some lines of the file.
        :return: The tokens starting on them.
        """
        starts = self.first_token_after
        return self.tokens[
            bisect_left(starts, lines.first) : bisect_right(starts, lines.last)
        ]


# %% cutting a file


@dataclass
class UnitReader:
    """
    Cuts one file into its units, from top to bottom.
    """

    module: SourceModule
    """
    The file.
    """

    units: list[SourceUnit] = field(default_factory=list)
    """
    The units found so far.
    """

    seen: Counter[tuple[UnitKind, str]] = field(default_factory=Counter)
    """
    How many units of each kind and name were found so far.
    """

    @cached_property
    def lines(self) -> list[str]:
        """
        The file's lines.
        """
        return self.module.source.text.split("\n")

    @cached_property
    def tokens(self) -> FileTokens:
        """
        The file's tokens.
        """
        return FileTokens.in_text(self.module.source.text)

    @property
    def comment_lines(self) -> frozenset[int]:
        """
        The file's lines holding nothing but a comment.
        """
        return self.tokens.comment_lines

    @staticmethod
    def first_line(statement: ast.stmt) -> int:
        """
        :param statement: A statement.
        :return: Its first line, its decorators included.
        """
        if not isinstance(statement, DefinitionNode):
            return statement.lineno
        return min(
            [statement.lineno, *(node.lineno for node in statement.decorator_list)]
        )

    def read(self) -> tuple[SourceUnit, ...]:
        """
        :return: The file's units.
        """
        self.read_body(self.module.source.tree.body, "", 1, len(self.lines) + 1)
        return tuple(self.units)

    def add(
        self,
        kind: UnitKind,
        name: str,
        lines: LineSpan,
        owner: str,
        nodes: tuple[ast.stmt, ...] = (),
    ) -> None:
        """
        Add a unit.

        :param kind: What it is.
        :param name: Its path, or its owner's when it defines no name.
        :param lines: Its lines.
        :param owner: The path of the class holding it.
        :param nodes: Its statements.
        """
        self.seen[kind, name] += 1
        self.units.append(
            SourceUnit(
                self.module.file,
                UnitKey(kind, name, self.seen[kind, name]),
                lines,
                owner,
                nodes,
                tuple(self.lines[lines.first - 1 : lines.last]),
                self.tokens.lines_ending_in_text,
            )
        )

    def read_body(self, body: list[ast.stmt], owner: str, first: int, end: int) -> None:
        """
        Add the units of a module or class body.

        :param body: Its statements, without the documentation of a class.
        :param owner: The path of the class, empty for the module.
        :param first: The first line after what precedes the body.
        :param end: The line after the body's last.
        """
        next_line = first
        for group in self.groups_of(body):
            start = self.first_line(group[0])
            attached = start
            while attached - 1 >= next_line and attached - 1 in self.comment_lines:
                attached -= 1
            self.add_comments(owner, next_line, attached)
            next_line = self.add_statements(group, owner, attached)
        self.add_comments(owner, next_line, end)

    def groups_of(self, body: list[ast.stmt]) -> Iterator[tuple[ast.stmt, ...]]:
        """
        :param body: The statements of a module or class.
        :return: Those forming one unit each: a value with the documentation below it,
            and statements sharing a line.
        """
        group: list[ast.stmt] = []
        for statement in body:
            shares_line = group and self.first_line(statement) <= group[-1].end_lineno
            documents_value = (
                len(group) == 1
                and self.assigned_name(group[0]) is not None
                and self.module.source.is_documentation(statement)
            )
            if group and not (shares_line or documents_value):
                yield tuple(group)
                group = []
            group.append(statement)
        if group:
            yield tuple(group)

    @staticmethod
    def assigned_name(statement: ast.stmt) -> str | None:
        """
        :param statement: A statement.
        :return: The one plain name it assigns or declares, ``None`` for any other.
        """
        match statement:
            case ast.Assign(targets=[ast.Name(id=name)]):
                return name
            case ast.AnnAssign(target=ast.Name(id=name)):
                return name
        return None

    def add_comments(self, owner: str, first: int, end: int) -> None:
        """
        Add each block of comments between two units.

        :param owner: The path of the class around them.
        :param first: The first line between the units.
        :param end: The line after the last between them.
        """
        block_first = None
        for line in range(first, end + 1):
            if line < end and line in self.comment_lines:
                block_first = block_first or line
                continue
            if block_first is not None:
                self.add(
                    UnitKind.COMMENT, owner, LineSpan(block_first, line - 1), owner
                )
                block_first = None

    def add_statements(
        self, group: tuple[ast.stmt, ...], owner: str, first: int
    ) -> int:
        """
        Add the unit of some statements, and for a class the units in it.

        :param group: The statements.
        :param owner: The path of the class holding them.
        :param first: The first line of the unit.
        :return: The line after its last.
        """
        statement = group[0]
        last = max(node.end_lineno for node in group)
        lines = LineSpan(first, last)
        name = self.assigned_name(statement)
        only_documented = len(group) == 1 or (
            len(group) == 2 and self.module.source.is_documentation(group[1])
        )
        if isinstance(statement, ast.ClassDef) and len(group) == 1:
            self.add_class(statement, owner, first)
        elif isinstance(statement, DefinitionNode) and len(group) == 1:
            kind = UnitKind.METHOD if owner else UnitKind.FUNCTION
            self.add(kind, self.path(owner, statement.name), lines, owner, group)
        elif name is not None and only_documented:
            self.add(UnitKind.VALUE, self.path(owner, name), lines, owner, group)
        elif isinstance(statement, (ast.Import, ast.ImportFrom)) and not owner:
            kind = UnitKind.IMPORT if len(group) == 1 else UnitKind.STATEMENT
            self.add(kind, owner, lines, owner, group)
        elif not owner and self.is_description(statement) and len(group) == 1:
            self.add(UnitKind.DESCRIPTION, owner, lines, owner, group)
        else:
            self.add(UnitKind.STATEMENT, owner, lines, owner, group)
        return last + 1

    def is_description(self, statement: ast.stmt) -> bool:
        """
        :param statement: A statement at the top level of the file.
        :return: Whether it is the file's documentation.
        """
        return statement is self.module.source.tree.body[
            0
        ] and self.module.source.is_documentation(statement)

    @staticmethod
    def path(owner: str, name: str) -> str:
        """
        :param owner: The path of a class, empty for a module.
        :param name: A name it binds.
        :return: The path of what the name is bound to.
        """
        return f"{owner}.{name}" if owner else name

    def add_class(self, node: ast.ClassDef, owner: str, first: int) -> None:
        """
        Add the heading of a class and the units in its body.

        :param node: The class.
        :param owner: The path of the class holding it.
        :param first: The first line of its unit.
        """
        path = self.path(owner, node.name)
        body = node.body
        heading_end = max(
            [
                node.lineno,
                *(
                    part.end_lineno
                    for part in (*node.bases, *node.keywords, *node.type_params)
                ),
            ]
        )
        is_documented = self.module.source.is_documentation(body[0])
        members = body[1:] if is_documented else body
        if self.first_line(body[0]) <= heading_end:
            members = []
            heading_end = node.end_lineno
        elif is_documented:
            heading_end = body[0].end_lineno
        else:
            heading_end = self.last_heading_line(heading_end, self.first_line(body[0]))
        self.add(UnitKind.CLASS, path, LineSpan(first, heading_end), owner, (node,))
        self.read_body(members, path, heading_end + 1, node.end_lineno + 1)

    def last_heading_line(self, known: int, body_first: int) -> int:
        """
        :param known: A line of a class's heading.
        :param body_first: The first line of the first statement of its body.
        :return: The heading's last line, which may hold only its closing bracket.
        """
        last = known
        for line in range(known + 1, body_first):
            text = self.lines[line - 1].strip()
            if text and line not in self.comment_lines:
                last = line
        return last


# %% the units of a file


@dataclass(frozen=True)
class FileUnits:
    """
    The units of one file, in its order.
    """

    module: SourceModule
    """
    The file.
    """

    @cached_property
    def units(self) -> tuple[SourceUnit, ...]:
        """
        The units.
        """
        return UnitReader(self.module).read()

    @cached_property
    def by_key(self) -> Mapping[UnitKey, SourceUnit]:
        """
        Each unit, by what tells it apart.
        """
        return {unit.key: unit for unit in self.units}

    @cached_property
    def by_name(self) -> Mapping[str, tuple[SourceUnit, ...]]:
        """
        The units defining each path of the file.
        """
        found: dict[str, tuple[SourceUnit, ...]] = {}
        for unit in self.units:
            if unit.defines_name:
                found[unit.key.name] = (*found.get(unit.key.name, ()), unit)
        return found

    def members_of(self, owner: str) -> tuple[SourceUnit, ...]:
        """
        :param owner: The path of a class, empty for the module.
        :return: The units directly in it.
        """
        return self.by_owner.get(owner, ())

    @cached_property
    def by_owner(self) -> Mapping[str, tuple[SourceUnit, ...]]:
        """
        The units directly in each class, and under the empty path in the module.
        """
        found: dict[str, tuple[SourceUnit, ...]] = {}
        for unit in self.units:
            found[unit.owner] = (*found.get(unit.owner, ()), unit)
        return found

    def within(self, unit: SourceUnit) -> tuple[SourceUnit, ...]:
        """
        :param unit: A unit of the file.
        :return: The unit, followed for a class by every unit in it at any depth.
        """
        if unit.key.kind is not UnitKind.CLASS:
            return (unit,)
        return (
            unit,
            *(
                inner
                for member in self.members_of(unit.key.name)
                for inner in self.within(member)
            ),
        )

    @cached_property
    def tokens(self) -> FileTokens:
        """
        The file's tokens.
        """
        return FileTokens.in_text(self.module.source.text)

    def comments_in(self, lines: LineSpan) -> tuple[str, ...]:
        """
        :param lines: Some lines of the file.
        :return: The comments on them, in order.
        """
        comments = self.tokens.comments
        return tuple(
            comments[line]
            for line in range(lines.first, lines.last + 1)
            if line in comments
        )

    @cached_property
    def places(self) -> NamePlaces:
        """
        Where each name of the file is looked up.
        """
        return NamePlaces.of_statements(self.module.source.tree.body)
