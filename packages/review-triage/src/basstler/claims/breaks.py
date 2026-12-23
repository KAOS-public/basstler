"""
The small deliberate breaks of a change's lines, and the ways of choosing them.
"""

from __future__ import annotations

import ast
from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass
from enum import Enum, StrEnum
from functools import cached_property
from pathlib import PurePosixPath

from basstler.claims.source_change import ChangedCode, CodeText, FunctionNode

# %% one break


class BreakKind(StrEnum):
    """
    What a break does to the code, in words.
    """

    CONDITION_TRUE = "the condition always holds"
    CONDITION_FALSE = "the condition never holds"
    OPERAND_DROPPED = "one part of the condition is dropped"
    FILTER_DROPPED = "the filter is dropped"
    CALL_REMOVED = "the call is removed"
    RAISE_REMOVED = "the error is no longer raised"
    ARGUMENT_DROPPED = "a named argument is dropped"
    BOUNDARY_MOVED = "the boundary moves by one"
    UNDONE = "this part of the change is undone"
    NUMBER_CHANGED = "a number is one higher"
    FLAG_FLIPPED = "a flag is flipped"
    COMPARISON_NEGATED = "the comparison is turned round"
    CONNECTIVE_SWAPPED = "`and` and `or` are swapped"
    NEGATION_REMOVED = "`not` is removed"
    OPERATOR_SWAPPED = "an arithmetic operator is swapped"
    TEXT_CHANGED = "a text is changed"
    RESULT_NONE = "None is returned instead"
    VALUE_NONE = "None is assigned instead"
    LOOP_CONTROL_SWAPPED = "`break` and `continue` are swapped"


@dataclass(frozen=True, kw_only=True)
class CodeBreak:
    """
    One deliberate break of a file.
    """

    path: PurePosixPath
    """
    The file.
    """

    kind: BreakKind
    """
    What it does.
    """

    function: str
    """
    The qualified name of the function or class broken, empty outside any.
    """

    start: int
    """
    Where the replaced text starts, in bytes.
    """

    end: int
    """
    Where it ends.
    """

    replacement: str
    """
    The text put there.
    """

    original: str
    """
    The text replaced.
    """

    lines: range
    """
    The head's lines whose running can show the break.
    """

    def broken_text(self, *, text: str) -> str:
        """
        :param text: The file's content.
        :return: The content with the break.
        """
        content = text.encode("utf-8")
        return (
            content[: self.start]
            + self.replacement.encode("utf-8")
            + content[self.end :]
        ).decode("utf-8")


# %% where code can be broken


@dataclass(frozen=True, kw_only=True)
class BrokenNode:
    """
    A piece of code and the text put in its place.
    """

    node: ast.expr | ast.stmt | ast.keyword
    """
    The piece replaced.
    """

    replacement: str
    """
    The text put there.
    """

    kind: BreakKind
    """
    What that does.
    """

    telling_line: int | None = None
    """
    The one line whose running can show the break, ``None`` when it is the piece's own.
    """


class BreakRule(ABC):
    """
    One way to break a piece of code.
    """

    @abstractmethod
    def breaks(self, *, node: ast.AST) -> Iterator[BrokenNode]:
        """
        :param node: A piece of code.
        :return: Each break of it.
        """


class ForceCondition(BreakRule):
    """
    Makes a condition always or never hold.
    """

    def breaks(self, *, node: ast.AST) -> Iterator[BrokenNode]:
        if not isinstance(node, ast.If | ast.IfExp | ast.While):
            return
        # Only a run that takes a branch can miss it.
        held, not_held = (
            (None, None)
            if isinstance(node, ast.IfExp)
            else (node.body[0].lineno, node.orelse[0].lineno if node.orelse else None)
        )
        if not isinstance(node, ast.While):
            yield BrokenNode(
                node=node.test,
                replacement="True",
                kind=BreakKind.CONDITION_TRUE,
                telling_line=not_held,
            )
        yield BrokenNode(
            node=node.test,
            replacement="False",
            kind=BreakKind.CONDITION_FALSE,
            telling_line=held,
        )


class DropOperand(BreakRule):
    """
    Drops each part of an ``and`` or ``or`` in turn.
    """

    def breaks(self, *, node: ast.AST) -> Iterator[BrokenNode]:
        if not isinstance(node, ast.BoolOp):
            return
        word = " and " if isinstance(node.op, ast.And) else " or "
        for dropped in node.values:
            kept = [
                f"({ast.unparse(value)})" for value in node.values if value != dropped
            ]
            yield BrokenNode(
                node=node,
                replacement=f"({word.join(kept)})",
                kind=BreakKind.OPERAND_DROPPED,
            )


class DropFilter(BreakRule):
    """
    Drops the filter of a comprehension.
    """

    def breaks(self, *, node: ast.AST) -> Iterator[BrokenNode]:
        if isinstance(node, ast.comprehension):
            for condition in node.ifs:
                yield BrokenNode(
                    node=condition, replacement="True", kind=BreakKind.FILTER_DROPPED
                )


class RemoveCall(BreakRule):
    """
    Removes a call made for its effect alone.
    """

    def breaks(self, *, node: ast.AST) -> Iterator[BrokenNode]:
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Call | ast.Await):
            yield BrokenNode(node=node, replacement="pass", kind=BreakKind.CALL_REMOVED)


class RemoveRaise(BreakRule):
    """
    Removes the raising of an error.
    """

    def breaks(self, *, node: ast.AST) -> Iterator[BrokenNode]:
        if isinstance(node, ast.Raise):
            yield BrokenNode(
                node=node, replacement="pass", kind=BreakKind.RAISE_REMOVED
            )


SILENT_ARGUMENTS = frozenset({"strict", "encoding"})
"""
The arguments whose breaking shows nowhere where the tests run: ``strict`` as long as
the lengths ``zip`` joins agree, ``encoding`` where UTF-8 is the default.
"""

SILENT_DECORATOR = "dataclass"
"""
The decorator whose options forbid uses that correct code does not make.
"""


class DropArgument(BreakRule):
    """
    Drops each named argument of a call in turn.
    """

    def breaks(self, *, node: ast.AST) -> Iterator[BrokenNode]:
        if not isinstance(node, ast.Call):
            return
        for dropped in node.keywords:
            if not self.is_dropped(argument=dropped):
                continue
            shorter = ast.Call(
                func=node.func,
                args=node.args,
                keywords=[one for one in node.keywords if one is not dropped],
            )
            yield BrokenNode(
                node=node,
                replacement=ast.unparse(shorter),
                kind=BreakKind.ARGUMENT_DROPPED,
            )

    def is_dropped(self, *, argument: ast.keyword) -> bool:
        """
        :return: Whether dropping *argument* says something.
        """
        return argument.arg is not None and argument.arg not in SILENT_ARGUMENTS


class DropValueArgument(DropArgument):
    """
    Drops each named argument but ``True`` and ``False``: they are often the default,
    and flipping them says more.
    """

    def is_dropped(self, *, argument: ast.keyword) -> bool:
        """
        As :meth:`DropArgument.is_dropped`, for arguments that are no flag.
        """
        is_flag = isinstance(argument.value, ast.Constant) and isinstance(
            argument.value.value, bool
        )
        return not is_flag and super().is_dropped(argument=argument)


COMPARISON_WORDS: dict[type[ast.cmpop], str] = {
    ast.Eq: "==",
    ast.NotEq: "!=",
    ast.Lt: "<",
    ast.LtE: "<=",
    ast.Gt: ">",
    ast.GtE: ">=",
    ast.Is: "is",
    ast.IsNot: "is not",
    ast.In: "in",
    ast.NotIn: "not in",
}
"""
How each comparison is written.
"""


class ReplaceComparison(BreakRule):
    """
    Replaces the operator of a comparison.
    """

    kind: BreakKind
    """
    What the replacement does.
    """

    replacements: dict[type[ast.cmpop], type[ast.cmpop]]
    """
    The operator put in the place of each.
    """

    def breaks(self, *, node: ast.AST) -> Iterator[BrokenNode]:
        if not isinstance(node, ast.Compare) or len(node.ops) != 1:
            return
        replacement = self.replacements.get(type(node.ops[0]))
        if replacement is None:
            return
        yield BrokenNode(
            node=node,
            replacement=f"({ast.unparse(node.left)} {COMPARISON_WORDS[replacement]} "
            f"{ast.unparse(node.comparators[0])})",
            kind=self.kind,
        )


class MoveBoundary(ReplaceComparison):
    """
    Moves the boundary of an ordering by one.
    """

    kind = BreakKind.BOUNDARY_MOVED
    replacements = {
        ast.Lt: ast.LtE,
        ast.LtE: ast.Lt,
        ast.Gt: ast.GtE,
        ast.GtE: ast.Gt,
    }


class NegateComparison(ReplaceComparison):
    """
    Turns a comparison round.
    """

    kind = BreakKind.COMPARISON_NEGATED
    replacements = {
        ast.Eq: ast.NotEq,
        ast.NotEq: ast.Eq,
        ast.Lt: ast.GtE,
        ast.GtE: ast.Lt,
        ast.Gt: ast.LtE,
        ast.LtE: ast.Gt,
        ast.Is: ast.IsNot,
        ast.IsNot: ast.Is,
        ast.In: ast.NotIn,
        ast.NotIn: ast.In,
    }


class ChangeNumber(BreakRule):
    """
    Raises a number by one.
    """

    def breaks(self, *, node: ast.AST) -> Iterator[BrokenNode]:
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            yield BrokenNode(
                node=node,
                replacement=repr(node.value + 1),
                kind=BreakKind.NUMBER_CHANGED,
            )


class FlipFlag(BreakRule):
    """
    Flips ``True`` and ``False``.
    """

    def breaks(self, *, node: ast.AST) -> Iterator[BrokenNode]:
        if isinstance(node, ast.Constant) and isinstance(node.value, bool):
            yield BrokenNode(
                node=node,
                replacement=repr(not node.value),
                kind=BreakKind.FLAG_FLIPPED,
            )


class SwapConnective(BreakRule):
    """
    Swaps ``and`` and ``or``.
    """

    def breaks(self, *, node: ast.AST) -> Iterator[BrokenNode]:
        if isinstance(node, ast.BoolOp):
            word = " or " if isinstance(node.op, ast.And) else " and "
            yield BrokenNode(
                node=node,
                replacement="("
                + word.join(f"({ast.unparse(value)})" for value in node.values)
                + ")",
                kind=BreakKind.CONNECTIVE_SWAPPED,
            )


class RemoveNegation(BreakRule):
    """
    Removes a ``not``.
    """

    def breaks(self, *, node: ast.AST) -> Iterator[BrokenNode]:
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            yield BrokenNode(
                node=node,
                replacement=f"bool({ast.unparse(node.operand)})",
                kind=BreakKind.NEGATION_REMOVED,
            )


class SwapOperator(BreakRule):
    """
    Swaps an arithmetic operator for its opposite.
    """

    words: dict[type[ast.operator], str] = {
        ast.Add: "-",
        ast.Sub: "+",
        ast.Mult: "/",
        ast.Div: "*",
        ast.FloorDiv: "*",
        ast.Mod: "*",
        ast.BitOr: "&",
        ast.BitAnd: "|",
    }
    """
    How the opposite of each operator is written.
    """

    def breaks(self, *, node: ast.AST) -> Iterator[BrokenNode]:
        if isinstance(node, ast.BinOp) and type(node.op) in self.words:
            yield BrokenNode(
                node=node,
                replacement=f"({ast.unparse(node.left)} {self.words[type(node.op)]} "
                f"{ast.unparse(node.right)})",
                kind=BreakKind.OPERATOR_SWAPPED,
            )


class ChangeText(BreakRule):
    """
    Changes a text.
    """

    def breaks(self, *, node: ast.AST) -> Iterator[BrokenNode]:
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            yield BrokenNode(
                node=node,
                replacement=repr(f"XX{node.value}XX"),
                kind=BreakKind.TEXT_CHANGED,
            )


class ReturnNone(BreakRule):
    """
    Returns nothing in the place of a result.
    """

    def breaks(self, *, node: ast.AST) -> Iterator[BrokenNode]:
        if (
            isinstance(node, ast.Return)
            and node.value is not None
            and not (isinstance(node.value, ast.Constant) and node.value.value is None)
        ):
            yield BrokenNode(
                node=node.value, replacement="None", kind=BreakKind.RESULT_NONE
            )


class AssignNone(BreakRule):
    """
    Assigns nothing in the place of a value.
    """

    def breaks(self, *, node: ast.AST) -> Iterator[BrokenNode]:
        if (
            isinstance(node, ast.Assign | ast.AnnAssign)
            and node.value is not None
            and not (isinstance(node.value, ast.Constant) and node.value.value is None)
        ):
            yield BrokenNode(
                node=node.value, replacement="None", kind=BreakKind.VALUE_NONE
            )


class SwapLoopControl(BreakRule):
    """
    Swaps ``break`` and ``continue``.
    """

    def breaks(self, *, node: ast.AST) -> Iterator[BrokenNode]:
        if isinstance(node, ast.Break | ast.Continue):
            yield BrokenNode(
                node=node,
                replacement="continue" if isinstance(node, ast.Break) else "break",
                kind=BreakKind.LOOP_CONTROL_SWAPPED,
            )


# %% the pieces of a file that a change touches


@dataclass(frozen=True, kw_only=True)
class CodePiece:
    """
    A node of a file that breaking says something about.
    """

    node: ast.AST
    """
    The node.
    """

    statement: ast.stmt
    """
    The innermost statement around it, or itself.
    """


@dataclass(frozen=True, kw_only=True)
class BreakableFile:
    """
    A changed file and the breaks its changed lines allow.
    """

    code: ChangedCode
    """
    The file.
    """

    @cached_property
    def line_starts(self) -> tuple[int, ...]:
        """
        Where each line of the head starts, in bytes.
        """
        starts = [0]
        for line in self.code.head.lines:
            starts.append(starts[-1] + len(line.encode("utf-8")))
        return tuple(starts)

    def pieces(self) -> Iterator[CodePiece]:
        """
        :return: Every node of the head but documentation, annotations, type-checking
            blocks, imports, checks of lengths, and what is only logged.
        """
        yield from self.pieces_among(statements=self.code.head.tree.body)

    @classmethod
    def pieces_among(cls, *, statements: list[ast.stmt]) -> Iterator[CodePiece]:
        """
        :return: The nodes of *statements* and of what they hold.
        """
        for statement in CodeText.without_documentation(statements=statements):
            if isinstance(statement, ast.Import | ast.ImportFrom | ast.TypeAlias):
                continue
            if cls.is_unbreakable(statement=statement):
                continue
            pending: list[ast.AST] = [statement]
            while pending:
                node = pending.pop(0)
                yield CodePiece(node=node, statement=statement)
                for name, value in ast.iter_fields(node):
                    if name in ("annotation", "returns", "type_params", "ctx"):
                        continue
                    children = value if isinstance(value, list) else [value]
                    held = [one for one in children if isinstance(one, ast.stmt)]
                    yield from cls.pieces_among(statements=held)
                    pending.extend(
                        one
                        for one in children
                        if isinstance(one, ast.AST)
                        and not isinstance(one, ast.stmt | ast.JoinedStr)
                        and not cls.is_silent_decorator(node=one, field_name=name)
                        and not (
                            isinstance(one, ast.keyword) and one.arg in SILENT_ARGUMENTS
                        )
                    )

    @staticmethod
    def is_silent_decorator(*, node: ast.AST, field_name: str) -> bool:
        """
        :param field_name: The field of its owner that holds *node*.
        :return: Whether *node* makes a class a dataclass.
        """
        return (
            field_name == "decorator_list"
            and isinstance(node, ast.Call)
            and ast.unparse(node.func).split(".")[-1] == SILENT_DECORATOR
        )

    @staticmethod
    def is_unbreakable(*, statement: ast.stmt) -> bool:
        """
        :return: Whether *statement* only logs, or runs for type checkers alone.
        """
        if isinstance(statement, ast.If):
            return ast.unparse(statement.test) == "TYPE_CHECKING"
        return (
            isinstance(statement, ast.Expr)
            and isinstance(statement.value, ast.Call)
            and ast.unparse(statement.value.func).split(".")[0] in ("logger", "logging")
        )

    def break_of(self, *, piece: CodePiece, broken: BrokenNode) -> CodeBreak | None:
        """
        :return: The break of the file that *broken* describes, ``None`` when it changes
            nothing or leaves no valid file.
        """
        node = broken.node
        start = self.line_starts[node.lineno - 1] + node.col_offset
        end = self.line_starts[(node.end_lineno or 0) - 1] + (node.end_col_offset or 0)
        statement = piece.statement
        definition = self.code.head.definition_at(line=node.lineno)
        last = (
            node.end_lineno or node.lineno
            if isinstance(node, ast.expr)
            else statement.end_lineno or statement.lineno
        )
        body = statement.body if isinstance(statement, ast.If | ast.While) else []
        if body and not isinstance(node, ast.expr):
            last = body[0].lineno
        lines = (
            range(node.lineno, last + 1)
            if isinstance(statement, FunctionNode | ast.ClassDef)
            else range(min(statement.lineno, node.lineno), last + 1)
        )
        if broken.telling_line is not None:
            lines = range(broken.telling_line, broken.telling_line + 1)
        content = self.code.head.text.encode("utf-8")
        found = CodeBreak(
            path=self.code.path,
            kind=broken.kind,
            function=definition.qualified_name if definition else "",
            start=start,
            end=end,
            replacement=broken.replacement,
            original=content[start:end].decode("utf-8"),
            lines=lines,
        )
        return found if self.is_a_break(found=found) else None

    def is_a_break(self, *, found: CodeBreak) -> bool:
        """
        :return: Whether the file still compiles with *found* and means something else.
        """
        broken = CodeText(text=found.broken_text(text=self.code.head.text))
        return broken.is_valid and broken.meaning != self.code.head.meaning

    def breaks_by(self, *, rules: tuple[BreakRule, ...]) -> Iterator[CodeBreak]:
        """
        :return: The breaks *rules* make of the changed lines, in the file's order.
        """
        changed = self.code.changed_lines
        for piece in self.pieces():
            for rule in rules:
                for broken in rule.breaks(node=piece.node):
                    node = broken.node
                    touched = range(node.lineno, (node.end_lineno or node.lineno) + 1)
                    if changed.isdisjoint(touched):
                        continue
                    found = self.break_of(piece=piece, broken=broken)
                    if found:
                        yield found

    def undoings(self) -> Iterator[CodeBreak]:
        """
        :return: Each run of changed lines put back as the base has it, where the base
            has lines there and the file stays valid.
        """
        if self.code.base is None:
            return
        for hunk in self.code.hunks:
            if not hunk.base_lines:
                continue
            first = hunk.head_lines.start
            start = self.line_starts[first - 1]
            end = self.line_starts[hunk.head_lines.stop - 1]
            definition = self.code.head.definition_at(line=first)
            if definition is None or not isinstance(definition.node, FunctionNode):
                continue
            found = CodeBreak(
                path=self.code.path,
                kind=BreakKind.UNDONE,
                function=definition.qualified_name,
                start=start,
                end=end,
                replacement="".join(
                    self.code.base.lines[
                        hunk.base_lines.start - 1 : hunk.base_lines.stop - 1
                    ]
                ),
                original="".join(
                    self.code.head.lines[first - 1 : hunk.head_lines.stop - 1]
                ),
                lines=hunk.head_lines or range(max(first - 1, 1), first + 1),
            )
            if self.is_a_break(found=found):
                yield found


# %% the ways of choosing


class BreakChoice(Enum):
    """
    The ways of choosing which breaks to try.
    """

    CHOSEN = "chosen"
    """
    A few for the kinds of change a reviewer asks about.
    """

    USUAL = "usual"
    """
    Every break the usual tools make of the changed lines.
    """

    @property
    def rules(self) -> tuple[BreakRule, ...]:
        """
        The rules that make its breaks.
        """
        if self is BreakChoice.CHOSEN:
            return (
                ForceCondition(),
                DropOperand(),
                DropFilter(),
                RemoveCall(),
                RemoveRaise(),
                DropValueArgument(),
                MoveBoundary(),
                FlipFlag(),
                ChangeNumber(),
            )
        return (
            NegateComparison(),
            MoveBoundary(),
            SwapConnective(),
            RemoveNegation(),
            SwapOperator(),
            ChangeNumber(),
            FlipFlag(),
            ChangeText(),
            ReturnNone(),
            AssignNone(),
            DropArgument(),
            RemoveCall(),
            SwapLoopControl(),
        )

    def breaks_of(self, *, code: ChangedCode) -> tuple[CodeBreak, ...]:
        """
        :return: The breaks of one file, each once.
        """
        file = BreakableFile(code=code)
        breaks = file.breaks_by(rules=self.rules)
        if self is BreakChoice.USUAL:
            return tuple(dict.fromkeys(breaks))
        # Tests name a constant rather than repeat its number.
        telling = (
            one
            for one in breaks
            if one.kind is not BreakKind.NUMBER_CHANGED
            or one.function in code.head.functions
        )
        return tuple(dict.fromkeys((*file.undoings(), *telling)))
