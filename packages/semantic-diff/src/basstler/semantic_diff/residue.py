"""
What is left of two versions of one definition once every statement that is the same in
both is taken out.
"""

from __future__ import annotations

import ast
import tokenize
from collections.abc import Container, Hashable, Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from functools import cached_property

from basstler.code_catalogue.python_source import LineSpan, ParsedSource
from basstler.semantic_diff.forms import FormReader
from basstler.semantic_diff.units import SourceUnit, UnitKind

ELSE_IF = "elif"
"""
The word that is an ``else`` and the ``if`` in it at once.
"""

BODY_FIELDS = ("body", "handlers", "orelse", "finalbody", "cases")
"""
The fields of a syntax tree holding the statements inside a statement.
"""

LAYOUT_TOKENS = frozenset(
    {
        tokenize.NEWLINE,
        tokenize.NL,
        tokenize.INDENT,
        tokenize.DEDENT,
        tokenize.COMMENT,
        tokenize.ENDMARKER,
    }
)
"""
The kinds of token that are not compared: what they mean is in the steps' nesting.
"""

# %% the steps of a definition


@dataclass(frozen=True)
class SourcePosition:
    """
    A place in a file.
    """

    line: int
    """
    The line, counted from one.
    """

    column: int
    """
    The character in the line, counted from zero.
    """

    @property
    def order(self) -> tuple[int, int]:
        """
        What sorts places from top to bottom.
        """
        return (self.line, self.column)


@dataclass(frozen=True)
class CodeStep:
    """
    One simple statement of a definition, or the opening line of one holding others.
    """

    form: Hashable
    """
    What it does, whatever its layout.
    """

    start: SourcePosition
    """
    Where it starts.
    """

    end: SourcePosition
    """
    Where it ends.
    """

    parent: int | None
    """
    Which of the definition's steps holds it, ``None`` for none.
    """

    documentation: str | None = None
    """
    Its text when it is documentation.
    """

    @property
    def is_keyword(self) -> bool:
        """
        Whether it is only the word opening a block, such as ``else``, placed where the
        block's first statement starts.
        """
        return self.start == self.end


@dataclass
class StepReader:
    """
    Cuts a unit into its steps, from top to bottom.
    """

    forms: FormReader
    """
    Writes the forms of the unit's file.
    """

    steps: list[CodeStep] = field(default_factory=list)
    """
    The steps found so far.
    """

    @classmethod
    def steps_of(cls, forms: FormReader, unit: SourceUnit) -> tuple[CodeStep, ...]:
        """
        :param forms: Writes the forms of the unit's file.
        :param unit: A unit.
        :return: Its steps; those of a class heading leave out the members, which are
            units of their own.
        """
        reader = cls(forms)
        if unit.key.kind is not UnitKind.CLASS:
            for node in unit.nodes:
                reader.read(node, None)
            return tuple(reader.steps)
        node = unit.nodes[0]
        if unit.lines.last >= node.end_lineno:
            reader.read(node, None)
            return tuple(reader.steps)
        opening = reader.read_opening(node, None)
        if ParsedSource.is_documentation(node.body[0]):
            reader.read(node.body[0], opening)
        return tuple(reader.steps)

    @staticmethod
    def start_of(node: ast.AST) -> SourcePosition:
        """
        :param node: A part of the source with a place.
        :return: Where it starts.
        """
        return SourcePosition(node.lineno, node.col_offset)

    @staticmethod
    def end_of(node: ast.AST) -> SourcePosition:
        """
        :param node: A part of the source with a place.
        :return: Where it ends.
        """
        return SourcePosition(node.end_lineno, node.end_col_offset)

    def add(
        self,
        form: Hashable,
        start: SourcePosition,
        end: SourcePosition,
        parent: int | None,
        documentation: str | None = None,
    ) -> int:
        """
        Add a step.

        :param form: What it does.
        :param start: Where it starts.
        :param end: Where it ends.
        :param parent: The step holding it.
        :param documentation: Its text when it is documentation.
        :return: Its number.
        """
        self.steps.append(CodeStep(form, start, end, parent, documentation))
        return len(self.steps) - 1

    def read(self, node: ast.stmt, parent: int | None) -> None:
        """
        Add the steps of a statement.

        :param node: The statement.
        :param parent: The step holding it.
        """
        if ParsedSource.is_documentation(node):
            text = self.forms.documented(node)
            form = ("documentation", text)
            self.add(form, self.start_of(node), self.end_of(node), parent, text)
            return
        if not self.inner_blocks(node):
            form = self.forms.written(node, [])
            self.add(form, self.start_of(node), self.end_of(node), parent)
            return
        opening = self.read_opening(node, parent)
        for name, block in self.inner_blocks(node):
            self.read_block(node, name, block, opening)

    @staticmethod
    def inner_blocks(node: ast.AST) -> list[tuple[str, list[ast.AST]]]:
        """
        :param node: A statement, or a part of one holding statements.
        :return: The blocks of statements in it that are not empty, by field.
        """
        return [
            (name, block)
            for name, block in ast.iter_fields(node)
            if name in BODY_FIELDS and isinstance(block, list) and block
        ]

    def read_block(
        self, node: ast.AST, name: str, block: list[ast.AST], opening: int
    ) -> None:
        """
        Add the steps of a block of statements.

        :param node: What holds the block.
        :param name: The field holding it.
        :param block: The block.
        :param opening: The step opening what holds it.
        """
        parent = opening
        if name in ("orelse", "finalbody"):
            start = self.first_position(block[0])
            parent = self.add((name,), start, start, opening)
        for part in block:
            if isinstance(part, ast.stmt):
                self.read(part, parent)
                continue
            inner = self.read_opening(part, parent)
            for inner_name, inner_block in self.inner_blocks(part):
                self.read_block(part, inner_name, inner_block, inner)

    @staticmethod
    def first_position(node: ast.AST) -> SourcePosition:
        """
        :param node: A statement, or a clause of one.
        :return: Where it starts, its decorators included.
        """
        if isinstance(node, ast.match_case):
            return StepReader.start_of(node.pattern)
        return min(
            (
                StepReader.start_of(part)
                for part in (
                    node,
                    *(
                        node.decorator_list
                        if isinstance(
                            node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
                        )
                        else ()
                    ),
                )
            ),
            key=lambda position: position.order,
        )

    def read_opening(self, node: ast.AST, parent: int | None) -> int:
        """
        Add the step opening a statement that holds others, its decorators before it.

        :param node: The statement, or a clause of one.
        :param parent: The step holding it.
        :return: The opening's number.
        """
        parts: list[Hashable] = [type(node).__name__]
        for name, value in ast.iter_fields(node):
            if name in BODY_FIELDS and isinstance(value, list):
                continue
            if name == "decorator_list":
                for decorator in value:
                    form = ("decorator", self.forms.written(decorator, []))
                    self.add(
                        form, self.start_of(decorator), self.end_of(decorator), parent
                    )
                continue
            if name != "type_comment":
                parts.append(self.forms.written(value, []))
        start = (
            self.start_of(node.pattern)
            if isinstance(node, ast.match_case)
            else self.start_of(node)
        )
        first_inner = self.first_position(self.inner_blocks(node)[0][1][0])
        return self.add(tuple(parts), start, first_inner, parent)


# %% comparing two versions


@dataclass(frozen=True)
class LinesLeft:
    """
    The lines of the two versions that are left to read.
    """

    base: frozenset[int] = frozenset()
    """
    Those of the earlier version.
    """

    head: frozenset[int] = frozenset()
    """
    Those of the later one.
    """

    @classmethod
    def every_line(cls, unit: SourceUnit, is_base: bool) -> LinesLeft:
        """
        :param unit: A unit.
        :param is_base: Whether it is the earlier version's.
        :return: Its lines that are not blank.
        """
        lines = frozenset(
            number
            for number, text in enumerate(unit.code_lines, unit.lines.first)
            if text.strip()
        )
        return cls(base=lines) if is_base else cls(head=lines)

    @property
    def is_empty(self) -> bool:
        """
        Whether nothing is left.
        """
        return not self.base and not self.head

    def joined(self, other: LinesLeft) -> LinesLeft:
        """
        :param other: More lines.
        :return: Both.
        """
        return LinesLeft(self.base | other.base, self.head | other.head)


@dataclass(frozen=True)
class SideSteps:
    """
    One version of a unit, cut into steps.
    """

    forms: FormReader
    """
    Writes the forms of its file.
    """

    unit: SourceUnit
    """
    The unit.
    """

    @cached_property
    def steps(self) -> tuple[CodeStep, ...]:
        """
        Its steps.
        """
        return StepReader.steps_of(self.forms, self.unit)

    @cached_property
    def tokens(self) -> tuple[tokenize.TokenInfo, ...]:
        """
        Its tokens that are neither layout nor comments.
        """
        return tuple(
            token
            for token in self.forms.units.tokens.on_lines(self.unit.lines)
            if token.type not in LAYOUT_TOKENS
        )

    def text_lines(self, lines: Iterable[int]) -> frozenset[int]:
        """
        :param lines: Some line numbers of the file.
        :return: Those of the unit that are not blank.
        """
        first = self.unit.lines.first
        return frozenset(
            line
            for line in lines
            if first <= line <= self.unit.lines.last
            and self.unit.code_lines[line - first].strip()
        )

    @cached_property
    def all_lines(self) -> frozenset[int]:
        """
        Every line of the unit that is not blank.
        """
        lines = self.unit.lines
        return self.text_lines(range(lines.first, lines.last + 1))

    def tokens_of(self, step: CodeStep) -> tuple[tokenize.TokenInfo, ...]:
        """
        :param step: One of the steps.
        :return: Its tokens; those of a step opening others end before the first.
        """
        start, end = self.characters(step.start), self.characters(step.end)
        if step.is_keyword:
            before = [token for token in self.tokens if token.start < start]
            is_elif = any(
                token.start == start and token.string == ELSE_IF
                for token in self.tokens
            )
            return () if is_elif else tuple(before[-2:])
        return tuple(token for token in self.tokens if start <= token.start < end)

    def characters(self, position: SourcePosition) -> tuple[int, int]:
        """
        :param position: A place in the file, its column counted in bytes as
            :mod:`ast` does.
        :return: The place with its column counted in characters, the last line's end
            for one below the unit.
        """
        if position.line > self.unit.lines.last:
            return (self.unit.lines.last + 1, 0)
        line = self.unit.code_lines[position.line - self.unit.lines.first]
        return (position.line, len(line.encode()[: position.column].decode()))

    def lines_of(self, step: CodeStep) -> frozenset[int]:
        """
        :param step: One of the steps.
        :return: The lines holding its tokens.
        """
        tokens = self.tokens_of(step)
        if not tokens:
            return self.text_lines([step.start.line])
        return self.text_lines(
            line for token in tokens for line in range(token.start[0], token.end[0] + 1)
        )


@dataclass(frozen=True)
class UnitResidue:
    """
    Compares two versions of one unit.
    """

    base: SideSteps
    """
    The earlier version.
    """

    head: SideSteps
    """
    The later one.
    """

    @classmethod
    def of_units(
        cls,
        base_forms: FormReader,
        base: SourceUnit,
        head_forms: FormReader,
        head: SourceUnit,
    ) -> UnitResidue:
        """
        :param base_forms: Writes the forms of the earlier version's file.
        :param base: The earlier version.
        :param head_forms: Writes the forms of the later version's file.
        :param head: The later version.
        :return: Their comparison.
        """
        return cls(SideSteps(base_forms, base), SideSteps(head_forms, head))

    @cached_property
    def lines_left(self) -> LinesLeft:
        """
        The lines left to read; every line of both when the versions differ in a way no
        line shows.
        """
        left = self.changed_steps.joined(self.changed_comments)
        if left.is_empty:
            return LinesLeft(self.base.all_lines, self.head.all_lines)
        return left

    @cached_property
    def same_steps(self) -> dict[int, int]:
        """
        Which step of the earlier version is which of the later one: the same code in
        the same order, held by steps that are each other's.
        """
        matcher = SequenceMatcher(
            None,
            [step.form for step in self.base.steps],
            [step.form for step in self.head.steps],
            autojunk=False,
        )
        paired: dict[int, int] = {}
        changed: dict[int, int] = {}
        for tag, base_start, base_end, head_start, head_end in matcher.get_opcodes():
            if tag == "equal":
                paired |= dict(
                    zip(
                        range(base_start, base_end),
                        range(head_start, head_end),
                        strict=True,
                    )
                )
            elif tag == "replace":
                changed |= self.versions_of_each_other(
                    range(base_start, base_end), range(head_start, head_end)
                )
        return self.held_alike(paired, paired | changed)

    def versions_of_each_other(
        self, base: Sequence[int], head: Sequence[int]
    ) -> dict[int, int]:
        """
        :param base: Steps of the earlier version replaced together.
        :param head: The steps of the later one in their place.
        :return: Each step holding others with the one of the same kind that took its
            place, first with first.
        """
        found: dict[int, int] = {}
        taken = 0
        for step in base:
            if not self.is_opening(self.base.steps[step], step, self.base.steps):
                continue
            for position in range(taken, len(head)):
                other = head[position]
                if self.is_opening(self.head.steps[other], other, self.head.steps) and (
                    self.base.steps[step].form[0] == self.head.steps[other].form[0]
                ):
                    found[step] = other
                    taken = position + 1
                    break
        return found

    @staticmethod
    def is_opening(step: CodeStep, number: int, steps: Sequence[CodeStep]) -> bool:
        """
        :param step: A step.
        :param number: Its number.
        :param steps: Every step of its version.
        :return: Whether it holds others.
        """
        return (
            step.documentation is None
            and number + 1 < len(steps)
            and steps[number + 1].parent == number
        )

    def held_alike(
        self, paired: dict[int, int], known: dict[int, int]
    ) -> dict[int, int]:
        """
        :param paired: The steps equal in both versions.
        :param known: Those, and the changed ones that are versions of each other.
        :return: The equal steps whose holders are each other's too. A holder with no
            counterpart is passed over, unless the other version has another of its kind
            the step may have moved out of or into.
        """
        heads = set(known.values())
        base_kinds = self.kinds_without_counterpart(self.base.steps, known)
        head_kinds = self.kinds_without_counterpart(self.head.steps, heads)
        kept: dict[int, int] = {}
        for base, head in sorted(paired.items()):
            base_holder = self.nearest_holder(self.base.steps, base, known)
            head_holder = self.nearest_holder(self.head.steps, head, heads)
            expected = None if base_holder is None else known[base_holder]
            base_passed = self.kinds_passed(self.base.steps, base, known)
            head_passed = self.kinds_passed(self.head.steps, head, heads)
            may_have_moved = base_passed != head_passed and (
                any(kind in head_kinds for kind in base_passed)
                or any(kind in base_kinds for kind in head_passed)
            )
            if expected == head_holder and not may_have_moved:
                kept[base] = head
        return kept

    def kinds_without_counterpart(
        self, steps: Sequence[CodeStep], known: Container[int]
    ) -> frozenset[Hashable]:
        """
        :param steps: The steps of one version.
        :param known: Those with a counterpart in the other version.
        :return: The kinds of the others that hold steps.
        """
        return frozenset(
            step.form[0]
            for number, step in enumerate(steps)
            if number not in known and self.is_opening(step, number, steps)
        )

    @staticmethod
    def kinds_passed(
        steps: Sequence[CodeStep], number: int, known: Container[int]
    ) -> list[Hashable]:
        """
        :param steps: The steps of one version.
        :param number: One of them.
        :param known: Those with a counterpart in the other version.
        :return: The kinds of the steps around it, up to the innermost known one.
        """
        found: list[Hashable] = []
        holder = steps[number].parent
        while holder is not None and holder not in known:
            found.append(steps[holder].form[0])
            holder = steps[holder].parent
        return found

    @staticmethod
    def nearest_holder(
        steps: Sequence[CodeStep], number: int, known: Iterable[int]
    ) -> int | None:
        """
        :param steps: The steps of one version.
        :param number: One of them.
        :param known: Those with a counterpart in the other version.
        :return: The innermost of the known ones holding it.
        """
        holder = steps[number].parent
        while holder is not None and holder not in known:
            holder = steps[holder].parent
        return holder

    @cached_property
    def changed_steps(self) -> LinesLeft:
        """
        The lines of the steps that differ, only those holding a difference when a step
        took another's place.
        """
        same = self.same_steps
        base_left = [
            number for number in range(len(self.base.steps)) if number not in same
        ]
        same_heads = set(same.values())
        head_left = [
            number for number in range(len(self.head.steps)) if number not in same_heads
        ]
        left = LinesLeft()
        for base, head in self.between_same(base_left, head_left):
            left = left.joined(self.left_between(base, head))
        return left

    def between_same(
        self, base_left: list[int], head_left: list[int]
    ) -> Iterator[tuple[list[CodeStep], list[CodeStep]]]:
        """
        :param base_left: The steps of the earlier version that differ.
        :param head_left: Those of the later one.
        :return: The steps that differ between each two that are the same.
        """
        start = (0, 0)
        ends = [*self.in_order(self.same_steps)]
        for end in (*ends, (len(self.base.steps), len(self.head.steps))):
            base = [n for n in base_left if start[0] <= n < end[0]]
            head = [n for n in head_left if start[1] <= n < end[1]]
            if base or head:
                yield (
                    [self.base.steps[number] for number in base],
                    [self.head.steps[number] for number in head],
                )
            start = end

    @staticmethod
    def in_order(same: dict[int, int]) -> Iterator[tuple[int, int]]:
        """
        :param same: The steps that are each other's.
        :return: Each pair, in order.
        """
        yield from sorted(same.items())

    def left_between(self, base: list[CodeStep], head: list[CodeStep]) -> LinesLeft:
        """
        :param base: Steps of the earlier version replaced together.
        :param head: The steps of the later version in their place.
        :return: Their lines left to read.
        """
        left = LinesLeft()
        for first, second in StepPairing(self, tuple(base), tuple(head)).pairs():
            if first is None or second is None:
                left = left.joined(
                    self.whole([first] if first else [], [second] if second else [])
                )
            elif first.documentation is not None:
                left = left.joined(self.changed_documentation(first, second))
            else:
                left = left.joined(self.changed_tokens(first, second))
        return left

    def whole(self, base: list[CodeStep], head: list[CodeStep]) -> LinesLeft:
        """
        :param base: Steps of the earlier version.
        :param head: Steps of the later one.
        :return: All their lines.
        """
        return LinesLeft(
            frozenset(line for step in base for line in self.base.lines_of(step)),
            frozenset(line for step in head for line in self.head.lines_of(step)),
        )

    def changed_documentation(self, base: CodeStep, head: CodeStep) -> LinesLeft:
        """
        :param base: Documentation in the earlier version.
        :param head: That in its place in the later one.
        :return: Its lines that differ.
        """
        base_text = [line.rstrip() for line in base.documentation.split("\n")]
        head_text = [line.rstrip() for line in head.documentation.split("\n")]
        matcher = SequenceMatcher(None, base_text, head_text, autojunk=False)
        base_lines: set[int] = set()
        head_lines: set[int] = set()
        for tag, base_start, base_end, head_start, head_end in matcher.get_opcodes():
            if tag == "equal":
                continue
            base_lines |= {base.start.line + n for n in range(base_start, base_end)}
            head_lines |= {head.start.line + n for n in range(head_start, head_end)}
        left = LinesLeft(
            self.base.text_lines(base_lines), self.head.text_lines(head_lines)
        )
        return left if not left.is_empty else self.whole([base], [head])

    def changed_tokens(self, base: CodeStep, head: CodeStep) -> LinesLeft:
        """
        :param base: A step of the earlier version.
        :param head: The one in its place in the later version.
        :return: The lines holding what differs between them.
        """
        base_tokens = TokenLine.in_tokens(self.base.tokens_of(base))
        head_tokens = TokenLine.in_tokens(self.head.tokens_of(head))
        matcher = SequenceMatcher(
            None,
            [token.text for token in base_tokens],
            [token.text for token in head_tokens],
            autojunk=False,
        )
        base_lines: set[int] = set()
        head_lines: set[int] = set()
        for tag, base_start, base_end, head_start, head_end in matcher.get_opcodes():
            if tag == "equal":
                continue
            base_lines |= {token.line for token in base_tokens[base_start:base_end]}
            head_lines |= {token.line for token in head_tokens[head_start:head_end]}
            if base_start == base_end and TokenLine.share_line(
                head_tokens, head_start, head_end
            ):
                base_lines |= TokenLine.lines_beside(base_tokens, base_start)
            if head_start == head_end and TokenLine.share_line(
                base_tokens, base_start, base_end
            ):
                head_lines |= TokenLine.lines_beside(head_tokens, head_start)
        left = LinesLeft(
            self.base.text_lines(base_lines), self.head.text_lines(head_lines)
        )
        return left if not left.is_empty else self.whole([base], [head])

    @cached_property
    def changed_comments(self) -> LinesLeft:
        """
        The lines of the comments that differ.
        """
        base = CommentLine.in_unit(self.base)
        head = CommentLine.in_unit(self.head)
        matcher = SequenceMatcher(
            None,
            [comment.text for comment in base],
            [comment.text for comment in head],
            autojunk=False,
        )
        left = LinesLeft()
        for tag, base_start, base_end, head_start, head_end in matcher.get_opcodes():
            if tag != "equal":
                left = left.joined(
                    LinesLeft(
                        frozenset(c.line for c in base[base_start:base_end]),
                        frozenset(c.line for c in head[head_start:head_end]),
                    )
                )
        return left


# %% which changed step took the place of which


@dataclass(frozen=True)
class StepPairing:
    """
    Pairs the steps two versions have in one place, so that each shows only what it
    changes.
    """

    residue: UnitResidue
    """
    The comparison of the versions.
    """

    base: tuple[CodeStep, ...]
    """
    The steps of the earlier version.
    """

    head: tuple[CodeStep, ...]
    """
    The steps of the later one.
    """

    least_likeness: float = 0.5
    """
    The share of tokens two steps must have in common to be shown as one changed step.
    """

    most_pairs: int = 900
    """
    How many pairs are compared at most, all steps being left unpaired beyond.
    """

    def pairs(self) -> list[tuple[CodeStep | None, CodeStep | None]]:
        """
        :return: Each step of both versions once, in order, beside its counterpart or
            ``None``.
        """
        if len(self.base) * len(self.head) > self.most_pairs:
            return self.unpaired(self.base, self.head)
        best = self.best_likeness
        found: list[tuple[CodeStep | None, CodeStep | None]] = []
        first, second = 0, 0
        while first < len(self.base) and second < len(self.head):
            likeness = self.likeness[first][second]
            if likeness and best[first][second] == (
                likeness + best[first + 1][second + 1]
            ):
                found.append((self.base[first], self.head[second]))
                first, second = first + 1, second + 1
            elif best[first][second] == best[first + 1][second]:
                found.append((self.base[first], None))
                first += 1
            else:
                found.append((None, self.head[second]))
                second += 1
        return [*found, *self.unpaired(self.base[first:], self.head[second:])]

    @staticmethod
    def unpaired(
        base: Iterable[CodeStep], head: Iterable[CodeStep]
    ) -> list[tuple[CodeStep | None, CodeStep | None]]:
        """
        :param base: Steps of the earlier version.
        :param head: Steps of the later one.
        :return: Each beside no counterpart.
        """
        return [*((step, None) for step in base), *((None, step) for step in head)]

    @cached_property
    def best_likeness(self) -> list[list[float]]:
        """
        The most the pairs of the steps from each two on can have in common.
        """
        best = [[0.0] * (len(self.head) + 1) for _ in range(len(self.base) + 1)]
        for first in reversed(range(len(self.base))):
            for second in reversed(range(len(self.head))):
                likeness = self.likeness[first][second]
                paired = likeness + best[first + 1][second + 1] if likeness else 0.0
                best[first][second] = max(
                    paired, best[first + 1][second], best[first][second + 1]
                )
        return best

    @cached_property
    def likeness(self) -> list[list[float]]:
        """
        What each two steps have in common, nothing below :attr:`least_likeness`.
        """
        base = [self.words(self.residue.base, step) for step in self.base]
        head = [self.words(self.residue.head, step) for step in self.head]
        return [
            [
                self.likeness_of(first, base[row], second, head[column])
                for column, second in enumerate(self.head)
            ]
            for row, first in enumerate(self.base)
        ]

    @staticmethod
    def words(side: SideSteps, step: CodeStep) -> list[str]:
        """
        :param side: One version.
        :param step: One of its steps.
        :return: Its tokens, or its words when it is documentation.
        """
        if step.documentation is not None:
            return step.documentation.split()
        return [token.string for token in side.tokens_of(step)]

    def likeness_of(
        self,
        base: CodeStep,
        base_words: list[str],
        head: CodeStep,
        head_words: list[str],
    ) -> float:
        """
        :param base: A step of the earlier version.
        :param base_words: Its words.
        :param head: A step of the later one.
        :param head_words: Its words.
        :return: What they have in common, nothing when only one is documentation.
        """
        if (base.documentation is None) != (head.documentation is None):
            return 0.0
        if base.is_keyword or head.is_keyword:
            return 1.0 if base.form == head.form else 0.0
        ratio = SequenceMatcher(None, base_words, head_words, autojunk=False).ratio()
        return ratio if ratio >= self.least_likeness else 0.0


# %% tokens and comments with their lines


@dataclass(frozen=True)
class TokenLine:
    """
    A token, or one line of a string over several, and the line it is on.
    """

    text: str
    """
    The text.
    """

    line: int
    """
    The line.
    """

    @classmethod
    def in_tokens(cls, tokens: Iterable[tokenize.TokenInfo]) -> tuple[TokenLine, ...]:
        """
        :param tokens: Tokens.
        :return: Each, one over several lines cut into its lines.
        """
        return tuple(
            cls(text, token.start[0] + number)
            for token in tokens
            for number, text in enumerate(token.string.split("\n"))
        )

    @staticmethod
    def share_line(tokens: Sequence[TokenLine], start: int, end: int) -> bool:
        """
        :param tokens: The tokens of one version.
        :param start: The first of some of them.
        :param end: The one after the last of those.
        :return: Whether a line holds both one of those and another.
        """
        inside = {token.line for token in tokens[start:end]}
        outside = {token.line for token in (*tokens[:start], *tokens[end:])}
        return not inside.isdisjoint(outside)

    @staticmethod
    def lines_beside(tokens: Sequence[TokenLine], position: int) -> set[int]:
        """
        :param tokens: The tokens of the version lacking something.
        :param position: Where in them it is missing.
        :return: The lines of the tokens before and after that place.
        """
        return {token.line for token in tokens[max(position - 1, 0) : position + 1]}


@dataclass(frozen=True)
class CommentLine:
    """
    A comment and the line it is on.
    """

    text: str
    """
    The text.
    """

    line: int
    """
    The line.
    """

    @classmethod
    def in_unit(cls, side: SideSteps) -> tuple[CommentLine, ...]:
        """
        :param side: One version of a unit.
        :return: Its comments, in order.
        """
        lines: LineSpan = side.unit.lines
        comments = side.forms.units.tokens.comments
        return tuple(
            cls(comments[line], line)
            for line in range(lines.first, lines.last + 1)
            if line in comments
        )
