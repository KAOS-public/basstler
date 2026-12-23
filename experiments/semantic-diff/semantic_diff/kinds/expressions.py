"""
Expressions replaced, wrapped, and arguments and elements added or taken out.
"""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass
from difflib import SequenceMatcher
from functools import cached_property

from basstler.class_property import classproperty
from basstler.code_catalogue.python_source import ParsedSource
from basstler.json_model import ValidatedJSONModel

from semantic_diff.action import (
    Action,
    ActionInPlaces,
    Effect,
    Judgement,
    Recognition,
    Transition,
    counted,
    grouped,
    listed,
    quoted,
)
from semantic_diff.alignment import ElementDifference, NodeDifference
from semantic_diff.code_base import CodeBase, WrittenPlace
from semantic_diff.comma_list import CommaList, ElementHolder, elements_of
from semantic_diff.source_file import CharacterSpan, SourceFile, code_of

HOLE = "…"
"""
What stands for the wrapped expression in a sentence.
"""


def is_dotted_name(node: ast.expr) -> bool:
    """
    :param node: An expression.
    :return: Whether it is a name, or a name followed by attributes.
    """
    while isinstance(node, ast.Attribute):
        node = node.value
    return isinstance(node, ast.Name)


# %% two expressions as written


@dataclass(frozen=True)
class WrittenDifference:
    """
    Two expressions standing in the same place, with their text.
    """

    recognition: Recognition
    """
    The state beside the head.
    """

    difference: NodeDifference
    """
    The expressions.
    """

    head_file: SourceFile
    """
    The head's file holding the second.
    """

    @classmethod
    def found(cls, recognition: Recognition) -> Iterator[WrittenDifference]:
        """
        :param recognition: The state beside the head.
        :return: Every smallest pair of expressions that differ.
        """
        for comparison in recognition.aligned.comparisons:
            for difference in comparison.nodes:
                yield cls(
                    recognition,
                    difference,
                    recognition.head.files[comparison.head_file],
                )

    @property
    def file(self) -> SourceFile:
        """
        The state's file holding the first.
        """
        return self.recognition.state.files[self.difference.holder.file]

    @cached_property
    def spans(self) -> tuple[CharacterSpan, CharacterSpan]:
        """
        Where both are written, with the brackets only one of them has around it.
        """
        before = self.file.span_of(self.difference.before)
        after = self.head_file.span_of(self.difference.after)
        first, second = (
            self.bracketed(self.file, before),
            self.bracketed(self.head_file, after),
        )
        return (
            first[max(0, len(first) - len(second))],
            second[max(0, len(second) - len(first))],
        )

    @staticmethod
    def bracketed(source: SourceFile, span: CharacterSpan) -> list[CharacterSpan]:
        """
        :param source: A file.
        :param span: An expression of it.
        :return: It, then with one more pair of round brackets around it each time, those
            of a call too.
        """
        found = [span]
        text = source.text
        while True:
            start, end = found[-1].start, found[-1].end
            before = text[:start].rstrip()
            after = text[end:].lstrip()
            if not (before.endswith("(") and after.startswith(")")):
                return found
            found.append(CharacterSpan(len(before) - 1, len(text) - len(after) + 1))

    @property
    def before(self) -> str:
        """
        The first as written.
        """
        return self.file.text[self.spans[0].start : self.spans[0].end]

    @property
    def after(self) -> str:
        """
        The second as written.
        """
        return self.head_file.text[self.spans[1].start : self.spans[1].end]

    @property
    def place(self) -> WrittenPlace:
        """
        Where the first is.
        """
        holder = self.difference.holder
        span = self.spans[0]
        return WrittenPlace(holder.file, span.start, span.end, holder.address)


# %% replacing


class Replacement(ActionInPlaces):
    """
    One expression replaced by another wherever it is the only difference.
    """

    before: str
    """
    The expression as it was.
    """

    after: str
    """
    The expression as it is.
    """

    places: tuple[WrittenPlace, ...]
    """
    Where it is replaced.
    """

    @classmethod
    def recognise(cls, recognition: Recognition) -> Iterator[Action]:
        found = (
            ((" ".join(one.before.split()), " ".join(one.after.split())), one.place)
            for one in WrittenDifference.found(recognition)
            if cls.is_one(one.difference.before, one.difference.after)
        )
        for (before, after), places in grouped(found):
            if len(places) >= cls.fewest_places:
                yield cls(before, after, places)

    @classmethod
    def is_one(cls, before: ast.expr, after: ast.expr) -> bool:
        """
        :param before: An expression of the state.
        :param after: What stands there in the head.
        :return: Whether this kind describes the difference.
        """
        return True

    def apply(self, code: CodeBase) -> CodeBase | None:
        return code.replaced(self.before, dict.fromkeys(self.places, self.after))

    @property
    def where(self) -> str:
        """
        The places as a sentence names them.
        """
        holders = listed(place.holder.label for place in self.places)
        count = len(self.places)
        return holders if count == 1 else f"{counted(count, 'place')} of {holders}"

    def judge(self, transition: Transition) -> Judgement:
        return Judgement(Effect.CHANGES, "another expression is computed")


class ChangeLiteral(Replacement):
    """
    Another number, text or other plain value.
    """

    @classproperty
    def order(cls) -> int:
        return 60

    @classmethod
    def is_one(cls, before: ast.expr, after: ast.expr) -> bool:
        """
        :return: Whether both are plain values.
        """
        return cls.is_plain(before) and cls.is_plain(after)

    @classmethod
    def is_plain(cls, node: ast.expr) -> bool:
        """
        :param node: An expression.
        :return: Whether it is a number, text or the like, or a list, tuple or set of some.
        """
        if isinstance(node, ast.List | ast.Tuple | ast.Set):
            return all(map(cls.is_plain, node.elts))
        return isinstance(node, ast.Constant)

    @property
    def sentence(self) -> str:
        return f"Change {quoted(self.before)} to {quoted(self.after)} in {self.where}"


class UseOtherName(Replacement):
    """
    Another variable, function, class or attribute used.
    """

    @classproperty
    def order(cls) -> int:
        return 61

    @classmethod
    def is_one(cls, before: ast.expr, after: ast.expr) -> bool:
        """
        :return: Whether both are names, dotted or not.
        """
        return is_dotted_name(before) and is_dotted_name(after)

    @property
    def sentence(self) -> str:
        return (
            f"Use {quoted(self.after)} instead of {quoted(self.before)} in {self.where}"
        )

    def judge(self, transition: Transition) -> Judgement:
        """
        :return: Always unknown, as another name may stand for the same thing.
        """
        return Judgement(Effect.UNKNOWN, "whether both mean the same is not checked")


class ChangeCalculation(Replacement):
    """
    Another comparison, condition or calculation with an operand in common.
    """

    @classproperty
    def order(cls) -> int:
        return 65

    @classmethod
    def is_one(cls, before: ast.expr, after: ast.expr) -> bool:
        """
        :return: Whether both are of the same sort and have an operand in common.
        """
        match before, after:
            case ast.Compare(), ast.Compare():
                pass
            case ast.BinOp(), ast.BinOp():
                pass
            case ast.BoolOp(), ast.BoolOp():
                pass
            case ast.UnaryOp(), ast.UnaryOp():
                pass
            case _:
                return False
        operands, others = (
            {
                code_of(child)
                for child in ast.iter_child_nodes(node)
                if isinstance(child, ast.expr)
            }
            for node in (before, after)
        )
        return bool(operands & others)

    @property
    def sentence(self) -> str:
        return f"Change {quoted(self.before)} to {quoted(self.after)} in {self.where}"


class ReplaceExpression(Replacement):
    """
    The same expression replaced by the same other one in several places.
    """

    @classproperty
    def order(cls) -> int:
        return 62

    @classproperty
    def fewest_places(cls) -> int:
        """
        Two, as one place alone only repeats the lines.
        """
        return 2

    @property
    def sentence(self) -> str:
        return (
            f"Replace {quoted(self.before)} with {quoted(self.after)} in {self.where}"
        )


# %% wrapping


class WrappedPlace(ValidatedJSONModel):
    """
    An expression that gets something around it, or loses it.
    """

    place: WrittenPlace
    """
    Where it is, with what it loses.
    """

    text: str
    """
    The expression itself.
    """


class WrappingAction(ActionInPlaces):
    """
    Something put around expressions or taken away from around them.
    """

    opening: str
    """
    What stands before the expression.
    """

    closing: str
    """
    What stands after it.
    """

    places: tuple[WrappedPlace, ...]
    """
    The expressions.
    """

    @staticmethod
    def around(
        source: SourceFile, span: CharacterSpan, inner: ast.expr
    ) -> tuple[str, str, str] | None:
        """
        :param source: A file.
        :param span: Where an expression of it is written.
        :param inner: The code of an expression that may be in it.
        :return: What stands before it, it as written, and what stands after it;
            ``None`` when it is not in there exactly once.
        """
        code = code_of(inner)
        found = [
            node
            for node in ast.walk(source.tree)
            if isinstance(node, ast.expr)
            and code_of(node) == code
            and span.start <= source.span_of(node).start
            and source.span_of(node).end <= span.end
        ]
        if len(found) != 1:
            return None
        own = source.span_of(found[0])
        return (
            source.text[span.start : own.start],
            source.text[own.start : own.end],
            source.text[own.end : span.end],
        )

    @property
    def template(self) -> str:
        """
        What is around, with a hole for the expression.
        """
        return quoted(f"{self.opening}{HOLE}{self.closing}")

    @property
    def where(self) -> str:
        """
        The expressions as a sentence names them.
        """
        holders = listed(one.place.holder.label for one in self.places)
        if len(self.places) == 1:
            return f"{quoted(self.places[0].text)} in {holders}"
        return f"{counted(len(self.places), 'expression')} of {holders}"

    def judge(self, transition: Transition) -> Judgement:
        return Judgement(Effect.CHANGES, "another expression is computed")


class WrapExpression(WrappingAction):
    """
    Expressions that get something around them.
    """

    @classproperty
    def order(cls) -> int:
        return 63

    @classmethod
    def recognise(cls, recognition: Recognition) -> Iterator[Action]:
        found = []
        for one in WrittenDifference.found(recognition):
            around = cls.around(one.head_file, one.spans[1], one.difference.before)
            if around:
                opening, _, closing = around
                found.append(((opening, closing), WrappedPlace(one.place, one.before)))
        for (opening, closing), places in grouped(found):
            yield cls(opening, closing, places)

    def apply(self, code: CodeBase) -> CodeBase | None:
        changed = code
        for one in sorted(self.places, key=lambda one: -one.place.start):
            text = f"{self.opening}{one.text}{self.closing}"
            changed = changed.replaced(one.text, {one.place: text})
            if changed is None:
                return None
        return changed

    @property
    def sentence(self) -> str:
        return f"Put {self.template} around {self.where}"


class UnwrapExpression(WrappingAction):
    """
    Expressions that lose what was around them.
    """

    @classproperty
    def order(cls) -> int:
        return 64

    @classmethod
    def recognise(cls, recognition: Recognition) -> Iterator[Action]:
        found = []
        for one in WrittenDifference.found(recognition):
            around = cls.around(one.file, one.spans[0], one.difference.after)
            if around:
                opening, text, closing = around
                found.append(((opening, closing), WrappedPlace(one.place, text)))
        for (opening, closing), places in grouped(found):
            yield cls(opening, closing, places)

    def apply(self, code: CodeBase) -> CodeBase | None:
        changed = code
        for one in sorted(self.places, key=lambda one: -one.place.start):
            text = f"{self.opening}{one.text}{self.closing}"
            changed = changed.replaced(text, {one.place: one.text})
            if changed is None:
                return None
        return changed

    @property
    def sentence(self) -> str:
        return f"Take {self.template} away from around {self.where}"


# %% arguments and elements


class ElementPlace(ValidatedJSONModel):
    """
    A piece of one call or literal.
    """

    holder: WrittenPlace
    """
    The call or literal.
    """

    index: int
    """
    The index of the piece.
    """


@dataclass(frozen=True)
class WrittenElements:
    """
    Two calls or literals in the same place with different pieces.
    """

    difference: ElementDifference
    """
    The two.
    """

    before_file: SourceFile
    """
    The state's file.
    """

    after_file: SourceFile
    """
    The head's file.
    """

    @classmethod
    def found(cls, recognition: Recognition) -> Iterator[WrittenElements]:
        """
        :param recognition: The state beside the head.
        :return: Every pair of them.
        """
        for comparison in recognition.aligned.comparisons:
            for one in comparison.elements:
                yield cls(
                    one,
                    recognition.state.files[one.holder.file],
                    recognition.head.files[comparison.head_file],
                )

    @cached_property
    def before(self) -> CommaList:
        """
        The pieces of the state's.
        """
        return CommaList.of_elements(self.before_file, self.difference.before)

    @cached_property
    def after(self) -> CommaList:
        """
        The pieces of the head's.
        """
        return CommaList.of_elements(self.after_file, self.difference.after)

    @property
    def place(self) -> WrittenPlace:
        """
        Where the state's is.
        """
        holder = self.difference.holder
        span = self.before_file.span_of(self.difference.before)
        return WrittenPlace(holder.file, span.start, span.end, holder.address)

    @cached_property
    def codes(self) -> tuple[list[str], list[str]]:
        """
        For the pieces of both, the code that tells them apart: a named argument by its
        name, another piece by what is written.
        """
        first, second = (
            [
                text.split("=")[0].strip()
                if isinstance(node, ast.Call)
                and any(
                    one.arg is not None and text.startswith(one.arg)
                    for one in node.keywords
                )
                and "=" in text
                else " ".join(text.split())
                for text in pieces.texts
            ]
            for node, pieces in (
                (self.difference.before, self.before),
                (self.difference.after, self.after),
            )
        )
        return first, second

    @cached_property
    def changes(self) -> tuple[list[tuple[int, str]], list[tuple[int, str]]]:
        """
        The pieces only the state has, by their index, and those only the head has, by
        the index in the state's they go before.
        """
        first, second = self.codes
        matcher = SequenceMatcher(None, first, second, autojunk=False)
        removed: list[tuple[int, str]] = []
        added: list[tuple[int, str]] = []
        for tag, start, end, other_start, other_end in matcher.get_opcodes():
            if tag == "equal" or end - start == other_end - other_start:
                continue
            if end == start or other_end == other_start:
                removed += ((one, self.before.texts[one]) for one in range(start, end))
                added += (
                    (start, self.after.texts[one])
                    for one in range(other_start, other_end)
                )
                continue
            old, new = first[start:end], second[other_start:other_end]
            shared = min(len(old), len(new))
            removed += (
                (start + one, self.before.texts[start + one])
                for one in range(shared, len(old))
            )
            added += (
                (end, self.after.texts[other_start + one])
                for one in range(shared, len(new))
            )
        return removed, added


class ElementAction(ActionInPlaces):
    """
    A piece added to calls or literals, or taken out of them.
    """

    holder_name: str
    """
    What the sentence calls the call or literal.
    """

    text: str
    """
    The piece.
    """

    places: tuple[ElementPlace, ...]
    """
    Where.
    """

    @staticmethod
    def name_of(node: ElementHolder) -> str | None:
        """
        :param node: A call or literal.
        :return: What a sentence calls it, ``None`` for a call of something without a
            name.
        """
        if isinstance(node, ast.Call):
            name = ParsedSource.referenced_name(node.func)
            return f"`{name}(…)`" if name else None
        return f"a {type(node).__name__.lower()}"

    @staticmethod
    def list_at(code: CodeBase, place: WrittenPlace) -> CommaList | None:
        """
        :param code: Some code.
        :param place: Where a call or literal is written.
        :return: Its pieces, ``None`` when none is there.
        """
        table = code.definitions(place.file)
        if table is None:
            return None
        source = table.source
        for node in ast.walk(table.node_at(place.address) or ast.Module([], [])):
            if isinstance(node, ElementHolder) and source.span_of(node) == place.span:
                return CommaList.of_elements(source, node)
        return None

    @property
    def where(self) -> str:
        """
        The places as a sentence names them.
        """
        holders = listed(one.holder.holder.label for one in self.places)
        count = len(self.places)
        return holders if count == 1 else f"{counted(count, 'place')} of {holders}"

    def judge(self, transition: Transition) -> Judgement:
        return Judgement(Effect.CHANGES, "another value is passed or built")


class AddElement(ElementAction):
    """
    A new argument of calls or a new element of literals.
    """

    @classproperty
    def order(cls) -> int:
        return 67

    @classmethod
    def recognise(cls, recognition: Recognition) -> Iterator[Action]:
        added = []
        for one in WrittenElements.found(recognition):
            name = cls.name_of(one.difference.before)
            if name and one.changes[1]:
                index, _ = one.changes[1][0]
                texts = [text for other, text in one.changes[1] if other == index]
                added.append(
                    (
                        (name, " ".join(", ".join(texts).split())),
                        ElementPlace(one.place, index),
                    )
                )
        for (name, text), places in grouped(added):
            yield cls(name, text, places)

    def apply(self, code: CodeBase) -> CodeBase | None:
        edits = {}
        for one in self.places:
            pieces = self.list_at(code, one.holder)
            edit = pieces.insertion(one.index, self.text) if pieces else None
            if edit is None:
                return None
            edits.setdefault(one.holder.file, []).append(edit)
        return code.edited(edits)

    @property
    def sentence(self) -> str:
        return f"Add {quoted(self.text)} to {self.holder_name} in {self.where}"


class RemoveElement(ElementAction):
    """
    An argument no longer passed or an element no longer in a literal.
    """

    @classproperty
    def order(cls) -> int:
        return 66

    @classmethod
    def recognise(cls, recognition: Recognition) -> Iterator[Action]:
        removed = []
        for one in WrittenElements.found(recognition):
            name = cls.name_of(one.difference.before)
            if name and one.changes[0]:
                index, text = one.changes[0][0]
                removed.append(
                    ((name, " ".join(text.split())), ElementPlace(one.place, index))
                )
        for (name, text), places in grouped(removed):
            yield cls(name, text, places)

    def apply(self, code: CodeBase) -> CodeBase | None:
        edits = {}
        for one in self.places:
            pieces = self.list_at(code, one.holder)
            if (
                pieces is None
                or one.index >= len(pieces.texts)
                or pieces.texts[one.index].split() != self.text.split()
            ):
                return None
            edits.setdefault(one.holder.file, []).append(pieces.removal(one.index))
        return code.edited(edits)

    @property
    def sentence(self) -> str:
        return f"Remove {quoted(self.text)} from {self.holder_name} in {self.where}"


class NameArgument(ActionInPlaces):
    """
    An argument passed by name that was passed by place.
    """

    function: str
    """
    The name of what is called.
    """

    index: int
    """
    The argument's index.
    """

    name: str
    """
    The parameter's name.
    """

    places: tuple[WrittenPlace, ...]
    """
    The calls.
    """

    @classproperty
    def order(cls) -> int:
        return 49

    @classmethod
    def recognise(cls, recognition: Recognition) -> Iterator[Action]:
        found = []
        for one in WrittenElements.found(recognition):
            before, after = one.difference.before, one.difference.after
            if not isinstance(before, ast.Call):
                continue
            function = ParsedSource.referenced_name(before.func)
            old, new = elements_of(before), elements_of(after)
            for index, first in reversed(list(enumerate(old))):
                if index >= len(new) or isinstance(first, ast.keyword | ast.Starred):
                    continue
                second = new[index]
                if isinstance(second, ast.keyword) and code_of(second.value) == code_of(
                    first
                ):
                    found.append(((function, index, second.arg), one.place))
                    break
        for (function, index, name), places in grouped(found):
            if function and name:
                yield cls(function, index, name, places)

    def apply(self, code: CodeBase) -> CodeBase | None:
        edits = {}
        for place in self.places:
            pieces = ElementAction.list_at(code, place)
            if pieces is None or self.index >= len(pieces.pieces):
                return None
            start = pieces.pieces[self.index].start
            edits.setdefault(place.file, {})[
                WrittenPlace(place.file, start, start, place.address)
            ] = f"{self.name}="
        changed: CodeBase | None = code
        for insertions in edits.values():
            changed = changed.replaced("", insertions) if changed else None
        return changed

    @property
    def sentence(self) -> str:
        holders = listed(place.holder.label for place in self.places)
        calls = counted(len(self.places), "call")
        return (
            f"Pass argument {self.index + 1} of {quoted(self.function)} by its name "
            f"{quoted(self.name)} in {calls} of {holders}"
        )

    def judge(self, transition: Transition) -> Judgement:
        return Judgement(
            Effect.UNKNOWN,
            f"that parameter {self.index + 1} is called {quoted(self.name)} is not "
            "checked",
        )
