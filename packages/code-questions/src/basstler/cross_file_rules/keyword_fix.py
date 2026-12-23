"""
Rewriting the arguments of a call to keywords.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from basstler.code_catalogue.python_source import LineSpan
from basstler.cross_file_rules.calls import CallReader, CallSite
from basstler.cross_file_rules.edits import FixPlan, Refusal, SourceEdit, SourceText
from basstler.cross_file_rules.positional_call import PositionalCallRule
from basstler.cross_file_rules.repository_code import RepositoryCode
from basstler.cross_file_rules.rule import HitPlace

COMMENT_BETWEEN_ARGUMENTS = "a comment stands before an argument"
"""
Why a call whose argument cannot be found by its brackets alone is left as it is.
"""


@dataclass(frozen=True)
class CallText:
    """
    A call as its file writes it.
    """

    source: SourceText
    """
    The file.
    """

    call: CallSite
    """
    The call.
    """

    def after(self, line: int, column: int, mark: bytes) -> int:
        """
        :param line: The line an expression ends on.
        :param column: The bytes of that line before its end.
        :param mark: The bracket or comma the next argument follows.
        :return: Where the next argument starts, its own brackets included.
        """
        content = self.source.content
        position = content.index(mark, self.source.offset(line, column)) + 1
        while content[position : position + 1].isspace():
            position += 1
        return position

    @property
    def argument_starts(self) -> list[int]:
        """
        Where each argument passed by position starts.
        """
        called = self.call.node.func
        starts = [self.after(called.end_lineno, called.end_col_offset, b"(")]
        starts.extend(
            self.after(argument.node.end_lineno, argument.node.end_col_offset, b",")
            for argument in self.call.arguments[:-1]
        )
        return starts

    @property
    def holds_comment(self) -> bool:
        """
        Whether a comment stands before one of its arguments.
        """
        called = self.call.node.func
        before = [called, *(argument.node for argument in self.call.arguments[:-1])]
        return any(
            b"#"
            in self.source.content[
                self.source.offset(
                    previous.end_lineno, previous.end_col_offset
                ) : self.source.offset(argument.node.lineno, argument.node.col_offset)
            ]
            for previous, argument in zip(before, self.call.arguments, strict=True)
        )

    def edits(self) -> tuple[SourceEdit, ...]:
        """
        :return: The keyword written before each argument that takes one.
        """
        return tuple(
            SourceEdit(self.source.file, start, start, f"{argument.parameter.name}=")
            for argument, start in zip(
                self.call.arguments, self.argument_starts, strict=True
            )
            if argument.is_nameable
        )


@dataclass(frozen=True)
class KeywordArgumentFixer:
    """
    Passes the arguments of the calls a rule finds by keyword, which keeps the order
    they are evaluated in and so what the code does.
    """

    fixes_every_call: bool = False
    """
    Whether every call with two or more positional arguments is rewritten, instead of
    those :class:`PositionalCallRule` finds.
    """

    def calls(self, code: RepositoryCode) -> Sequence[CallSite]:
        """
        :param code: A repository.
        :return: The calls to rewrite, those whose parameters are unknown among them
            when every call is.
        """
        if self.fixes_every_call:
            return list(CallReader(code).calls())
        rule = PositionalCallRule()
        return rule.found_in_python(rule.records(code))

    def plan(self, code: RepositoryCode) -> FixPlan:
        """
        :param code: A repository.
        :return: The changes to its commit.
        """
        texts: dict[object, SourceText] = {}
        edits: list[SourceEdit] = []
        refusals: list[Refusal] = []
        fixed: list[HitPlace] = []
        for call in self.calls(code):
            place = HitPlace(
                call.file, LineSpan(call.line, call.node.end_lineno), call.caller
            )
            if call.gap is not None:
                refusals.append(Refusal(place, call.gap))
                continue
            if call.file not in texts:
                texts[call.file] = SourceText.from_text(
                    call.file, code.reader.sources[call.file].text
                )
            text = CallText(texts[call.file], call)
            if text.holds_comment:
                refusals.append(Refusal(place, COMMENT_BETWEEN_ARGUMENTS))
                continue
            edits.extend(text.edits())
            fixed.append(place)
        return FixPlan(tuple(edits), tuple(refusals), tuple(fixed))
