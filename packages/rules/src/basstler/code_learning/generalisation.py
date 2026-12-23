"""
Turns corrections into rewrites with holes: what a correction passes on may vary, and
what several corrections have in common is kept.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from functools import cached_property

import libcst

from basstler.code_learning.edits import CodeVersions, Edit
from basstler.code_learning.module_names import ImportedName
from basstler.code_learning.rewrites import Rewrite, RewriteRule
from basstler.code_learning.shapes import (
    BUILTIN_NAMES,
    FieldContent,
    NodeField,
    SyntaxShape,
)
from basstler.code_learning.templates import OTHER_KEYWORDS_HOLE, ArgumentList

REPEATED_HOLE = "ARGUMENTS"
"""
The hole that stands for any number of arguments or elements.
"""

TEXT_PIECE = "piece"
"""
Stands for the field holding one piece of a text written in several, which is no value
of its own.
"""

LITERAL_KINDS = (
    libcst.SimpleString,
    libcst.Integer,
    libcst.Float,
    libcst.FormattedStringText,
)
"""
The kinds of shape that write a value out.
"""

# %% a correction with holes


@dataclass(frozen=True, kw_only=True)
class OpenEdit:
    """
    A correction in which what is passed on was replaced by holes.
    """

    before: SyntaxShape
    """
    The code to find.
    """

    after: SyntaxShape
    """
    The code that takes its place.
    """

    holes: tuple[str, ...]
    """
    The names in both that are holes.
    """

    imported: tuple[ImportedName, ...]
    """
    What the other names mean that an import has to bind.
    """

    edits: tuple[Edit, ...]
    """
    The corrections it was learned from.
    """

    @cached_property
    def rewrite(self) -> Rewrite:
        """
        The correction as a rewrite.
        """
        return Rewrite(
            before=self.before.source,
            after=self.after.source,
            holes=self.holes,
            imports=tuple(imported.statement for imported in self.imported),
        )

    @cached_property
    def is_anchored(self) -> bool:
        """
        Whether the code to find holds a name or a literal of its own, without which it
        would match anything.
        """
        return any(
            shape.kind in LITERAL_KINDS
            or (shape.name is not None and shape.name not in self.holes)
            for shape in self.before.descendants()
        )


# %% opening one correction


@dataclass(frozen=True, kw_only=True)
class EditOpener:
    """
    Replaces by holes what a correction passes on unchanged.
    """

    edit: Edit
    """
    The correction.
    """

    @classmethod
    def opened(cls, *, edit: Edit) -> OpenEdit | None:
        """
        :param edit: A correction.
        :return: It with holes, seen with as much of the code around it as the names of
            the new code need; ``None`` where a statement is not enough for that.
        """
        candidate: Edit | None = edit
        while candidate is not None:
            opener = cls(edit=candidate)
            if not opener.unexplained_names and not opener.only_wraps_a_value:
                result = opener.with_holes()
                if result.is_anchored:
                    return result
            candidate = candidate.widened
        opener = cls(edit=edit)
        if opener.unexplained_names:
            return None
        return opener.as_written()

    # %% what it says by itself

    @cached_property
    def only_wraps_a_value(self) -> bool:
        """
        Whether the new code holds the whole of the old, which calls nothing: then only
        the code around it can tell where the correction belongs.
        """
        return self.edit.before.kind is not libcst.Call and any(
            shape == self.edit.before for shape in self.values(shape=self.edit.after)
        )

    @cached_property
    def unexplained_names(self) -> frozenset[str]:
        """
        The names the new code reads that neither the old code, an import nor the
        builtins give.
        """
        return (
            self.edit.after.read_names
            - self.edit.before.read_names
            - BUILTIN_NAMES
            - set(self.edit.versions.after.imported)
        )

    def is_fixed(self, *, shape: SyntaxShape, field_name: str) -> bool:
        """
        :param field_name: The field that holds *shape*.
        :return: Whether *shape* is what the correction is about rather than what it is
            applied to: something called by its own name or by that of the module or class
            it is imported from.
        """
        dotted = shape.dotted_name
        if field_name != NodeField.CALLED or dotted is None:
            return False
        if len(dotted) == 1:
            return True
        imported = (
            self.edit.versions.before.imported | self.edit.versions.after.imported
        ).get(dotted[0])
        return imported is not None and (len(dotted) == 2 or imported.member is None)

    def values(
        self, *, shape: SyntaxShape, field_name: str = ""
    ) -> Iterator[SyntaxShape]:
        """
        :param shape: Code of either side.
        :param field_name: The field that holds it.
        :return: The code in it that may be passed on, each before what it holds.
        """
        if field_name in (NodeField.ATTRIBUTE_NAME, NodeField.KEYWORD):
            return
        if self.is_fixed(shape=shape, field_name=field_name):
            return
        if shape.is_expression and field_name not in (
            NodeField.CALLED,
            TEXT_PIECE,
        ):
            yield shape
        is_text = shape.kind is libcst.ConcatenatedString
        for name, child in shape.children:
            yield from self.values(
                shape=child, field_name=TEXT_PIECE if is_text else name
            )

    # %% holes

    @cached_property
    def dropped_context(self) -> tuple[SyntaxShape, SyntaxShape]:
        """
        Both sides, without the keyword arguments a call keeps, where only the arguments
        of the call change: ``**OTHERS`` stands for them.
        """
        before, after = self.edit.before, self.edit.after
        if not (
            before.kind is libcst.Call
            and after.kind is libcst.Call
            and before.fields[NodeField.CALLED] == after.fields[NodeField.CALLED]
        ):
            return before, after
        old, new = (
            ArgumentList(arguments=call.fields[NodeField.ARGUMENTS])
            for call in (before, after)
        )
        kept = {
            keyword
            for keyword, argument in old.by_keyword.items()
            if new.by_keyword.get(keyword) == argument
            and not self.is_used_elsewhere(argument=argument, call=new)
        }
        return (
            self.with_other_keywords(call=before, arguments=old, left_out=kept),
            self.with_other_keywords(call=after, arguments=new, left_out=kept),
        )

    @staticmethod
    def is_used_elsewhere(*, argument: SyntaxShape, call: ArgumentList) -> bool:
        """
        :param argument: An argument of the new call.
        :return: Whether another argument of it holds the same value.
        """
        value = argument.fields[NodeField.VALUE]
        return any(
            shape == value
            for other in call.arguments
            if other != argument
            for shape in other.descendants()
        )

    @staticmethod
    def with_other_keywords(
        *, call: SyntaxShape, arguments: ArgumentList, left_out: set[str]
    ) -> SyntaxShape:
        """
        :param left_out: The keywords whose arguments are left out.
        :return: *call* with ``**OTHERS`` in their place, behind its other arguments.
        """
        others = SyntaxShape.from_node(
            node=libcst.Arg(star="**", value=libcst.Name(OTHER_KEYWORDS_HOLE))
        )
        return call.with_content(
            content={
                NodeField.ARGUMENTS: (
                    *arguments.positional,
                    *(
                        argument
                        for keyword, argument in arguments.by_keyword.items()
                        if keyword not in left_out
                    ),
                    others,
                )
            }
        )

    def with_holes(self) -> OpenEdit:
        """
        :return: The correction with a hole for each largest piece of code both sides
            hold.
        """
        before, after = self.dropped_context
        passed_on = self.passed_on(before=before, after=after)
        names = HoleNames(taken=before.read_names | after.read_names)
        holes: dict[SyntaxShape, str] = {
            shape: names.name_of(value=shape, after=after) for shape in passed_on
        }
        replacements = {
            id(shape): SyntaxShape.from_node(node=libcst.Name(holes[shape]))
            for side in (before, after)
            for shape in self.values(shape=side)
            if shape in holes
        }
        return self.open_edit(
            before=before.with_replaced(replacements=replacements),
            after=after.with_replaced(replacements=replacements),
            holes=tuple(holes.values()),
        )

    def passed_on(
        self, *, before: SyntaxShape, after: SyntaxShape
    ) -> list[SyntaxShape]:
        """
        :return: The largest pieces of code both sides hold, in the order of the source.
        """
        wanted = set(self.values(shape=after)) - self.unpacked_and_whole(
            before=before, after=after
        )
        found: list[SyntaxShape] = []
        covered: set[int] = set()
        for shape in self.values(shape=before):
            if id(shape) in covered or shape is before:
                continue
            if shape.name == OTHER_KEYWORDS_HOLE or shape not in wanted:
                continue
            covered.update(id(inner) for inner in shape.descendants())
            if shape not in found:
                found.append(shape)
        return found

    @staticmethod
    def unpacked_and_whole(
        *, before: SyntaxShape, after: SyntaxShape
    ) -> set[SyntaxShape]:
        """
        :return: The code that is unpacked at one place and taken whole at another: a
            hole for it would stand for any number of values at the first and for one at
            the second.
        """
        unpacked: set[SyntaxShape] = set()
        whole: set[SyntaxShape] = set()
        for shape in (*before.descendants(), *after.descendants()):
            is_unpacking = (
                shape.kind is libcst.StarredElement or shape.fields.get("star") == "*"
            )
            for name, child in shape.children:
                is_unpacked = is_unpacking and name == NodeField.VALUE
                (unpacked if is_unpacked else whole).add(child)
        return unpacked & whole

    def as_written(self) -> OpenEdit:
        """
        :return: The correction without any hole.
        """
        return self.open_edit(before=self.edit.before, after=self.edit.after, holes=())

    def open_edit(
        self, *, before: SyntaxShape, after: SyntaxShape, holes: tuple[str, ...]
    ) -> OpenEdit:
        """
        :return: The correction with these sides, and the imports their names need.
        """
        if any(shape.name == OTHER_KEYWORDS_HOLE for shape in before.descendants()):
            holes = (*holes, OTHER_KEYWORDS_HOLE)
        known = self.edit.versions.before.imported | self.edit.versions.after.imported
        return OpenEdit(
            before=before,
            after=after,
            holes=holes,
            imported=tuple(
                known[name]
                for name in sorted((before.read_names | after.read_names) - set(holes))
                if name in known
            ),
            edits=(self.edit,),
        )


@dataclass(kw_only=True)
class HoleNames:
    """
    Gives each hole a name that says what stands in it.
    """

    taken: set[str] | frozenset[str]
    """
    The names that already mean something.
    """

    given: list[str] = field(default_factory=list)
    """
    The names given so far.
    """

    def name_of(self, *, value: SyntaxShape, after: SyntaxShape) -> str:
        """
        :param value: The code replaced by the hole.
        :param after: The new code, whose keyword for the value names it best.
        :return: A name in capitals no other hole or name has.
        """
        words = [
            shape.fields[NodeField.KEYWORD].name
            for shape in after.descendants()
            if shape.kind is libcst.Arg
            and shape.fields[NodeField.KEYWORD] is not None
            and shape.fields[NodeField.VALUE] == value
        ]
        if value.dotted_name is not None:
            words.append(value.dotted_name[-1].strip("_"))
        base = (words or ["value"])[0].upper()
        name, number = base, 1
        while name in self.taken or name in self.given:
            number += 1
            name = f"{base}_{number}"
        self.given.append(name)
        return name


# %% what two corrections have in common


@dataclass(kw_only=True)
class CommonForm:
    """
    The most specific code with holes two corrections are both filled forms of.
    """

    first: OpenEdit
    """
    A correction.
    """

    second: OpenEdit
    """
    Another.
    """

    pairs: dict[tuple[object, object], str] = field(default_factory=dict)
    """
    The hole that stands for what the first and the second hold at the same place.
    """

    are_pairs_complete: bool = False
    """
    Whether no hole may be added any more: the new code only writes what the old holds.
    """

    @classmethod
    def of_both(cls, *, first: OpenEdit, second: OpenEdit) -> OpenEdit | None:
        """
        :return: The form that covers both corrections, ``None`` where they have none
            that a name or a literal tells from other code.
        """
        form = cls(first=first, second=second)
        before = form.common_shape(one=first.before, other=second.before)
        if before is None:
            return None
        form.are_pairs_complete = True
        after = form.common_shape(one=first.after, other=second.after)
        if after is None:
            return None
        used = {shape.name for shape in before.descendants()}
        holes = tuple(name for name in form.pairs.values() if name in used)
        if OTHER_KEYWORDS_HOLE in used:
            holes = (*holes, OTHER_KEYWORDS_HOLE)
        imported = {
            name.bound_name: name for name in (*first.imported, *second.imported)
        }
        merged = OpenEdit(
            before=before,
            after=after,
            holes=tuple(dict.fromkeys(holes)),
            imported=tuple(
                name
                for bound, name in sorted(imported.items())
                if bound in (before.read_names | after.read_names)
            ),
            edits=(*first.edits, *second.edits),
        )
        return merged if merged.is_anchored else None

    def hole(self, *, one: object, other: object, wanted: str) -> SyntaxShape | None:
        """
        :param one: What the first correction holds at a place.
        :param other: What the second holds there.
        :param wanted: The name the hole gets where it is a new one.
        :return: The hole for the two; ``None`` where the new code asks for one the old
            code does not hold.
        """
        key = (one, other)
        if key not in self.pairs:
            if self.are_pairs_complete:
                return None
            name, number = wanted, 1
            while name in self.pairs.values():
                number += 1
                name = f"{wanted}_{number}"
            self.pairs[key] = name
        return SyntaxShape.from_node(node=libcst.Name(self.pairs[key]))

    def is_hole(self, *, one: SyntaxShape, other: SyntaxShape) -> bool:
        """
        :return: Whether either correction has a hole there.
        """
        return one.name in self.first.holes or other.name in self.second.holes

    def common_shape(
        self, *, one: SyntaxShape, other: SyntaxShape
    ) -> SyntaxShape | None:
        """
        :return: The code both are filled forms of, ``None`` where a name differs that
            says what the corrections are about.
        """
        if self.is_hole(one=one, other=other):
            wanted = one.name if one.name in self.first.holes else other.name
            return self.hole(one=one, other=other, wanted=wanted)
        if one == other and not self.holds_hole(content=one):
            return one
        if one.kind is not other.kind or one.kind is libcst.Name:
            return (
                self.hole(one=one, other=other, wanted="VALUE")
                if one.is_expression and other.is_expression
                else None
            )
        changed: dict[str, FieldContent] = {}
        for name, content in one.content:
            common = self.common_content(
                field_name=name, one=content, other=other.fields[name]
            )
            if common is NO_COMMON_CONTENT:
                return None
            changed[name] = common
        return one.with_content(content=changed)

    def common_content(
        self, *, field_name: str, one: FieldContent, other: FieldContent
    ) -> FieldContent | object:
        """
        :param field_name: The field of a node.
        :return: The content both fields are filled forms of, :data:`NO_COMMON_CONTENT`
            where there is none.
        """
        if one == other and not self.holds_hole(content=one):
            return one
        if field_name in (NodeField.ATTRIBUTE_NAME, NodeField.KEYWORD):
            return NO_COMMON_CONTENT
        if isinstance(one, SyntaxShape) and isinstance(other, SyntaxShape):
            if field_name == NodeField.CALLED and self.is_named_differently(
                one=one, other=other
            ):
                return NO_COMMON_CONTENT
            common = self.common_shape(one=one, other=other)
            return NO_COMMON_CONTENT if common is None else common
        if isinstance(one, tuple) and isinstance(other, tuple):
            return self.common_items(one=one, other=other)
        return NO_COMMON_CONTENT

    def holds_hole(self, *, content: FieldContent) -> bool:
        """
        :return: Whether *content* of a field holds a hole of either correction.
        """
        shapes = content if isinstance(content, tuple) else (content,)
        holes = {*self.first.holes, *self.second.holes}
        return any(
            inner.name in holes
            for shape in shapes
            if isinstance(shape, SyntaxShape)
            for inner in shape.descendants()
        )

    @staticmethod
    def is_named_differently(*, one: SyntaxShape, other: SyntaxShape) -> bool:
        """
        :return: Whether two things called are names, and not the same.
        """
        return one.kind is libcst.Name and one != other

    def common_items(
        self, *, one: tuple[SyntaxShape, ...], other: tuple[SyntaxShape, ...]
    ) -> tuple[SyntaxShape, ...] | object:
        """
        :param one: The arguments or elements of the first correction.
        :param other: Those of the second.
        :return: Those both are filled forms of, the last standing for any number where
            the two differ in number.
        """
        first, second = (
            tuple(item for item in items if not self.is_passed_by_keyword(item=item))
            for items in (one, other)
        )
        keywords_of_first, keywords_of_second = (
            tuple(item for item in items if self.is_passed_by_keyword(item=item))
            for items in (one, other)
        )
        if [item.fields[NodeField.KEYWORD] for item in keywords_of_first] != [
            item.fields[NodeField.KEYWORD] for item in keywords_of_second
        ]:
            return NO_COMMON_CONTENT
        tail_start = self.tail_start(one=first, other=second)
        if tail_start is None:
            return NO_COMMON_CONTENT
        common: list[SyntaxShape] = []
        for item, counterpart in zip(
            (*first[:tail_start], *keywords_of_first),
            (*second[:tail_start], *keywords_of_second),
            strict=True,
        ):
            shape = self.common_shape(one=item, other=counterpart)
            if shape is None:
                return NO_COMMON_CONTENT
            common.append(shape)
        if tail_start < max(len(first), len(second)):
            tail = self.repeated_item(one=first[tail_start:], other=second[tail_start:])
            if tail is None:
                return NO_COMMON_CONTENT
            common.insert(tail_start, tail)
        return tuple(common)

    @staticmethod
    def is_passed_by_keyword(*, item: SyntaxShape) -> bool:
        """
        :return: Whether *item* is an argument with a keyword, or the unpacked others.
        """
        return item.kind is libcst.Arg and (
            item.fields[NodeField.KEYWORD] is not None or item.fields["star"] == "**"
        )

    def tail_start(
        self, *, one: tuple[SyntaxShape, ...], other: tuple[SyntaxShape, ...]
    ) -> int | None:
        """
        :return: From where on the items are only holes and differ in number, the number
            of items where they do not; ``None`` where fixed items differ in number.
        """
        repeated = any(
            item.fields.get("star") == "*" or item.kind is libcst.StarredElement
            for item in (*one, *other)
        )
        if len(one) == len(other) and not repeated:
            return len(one)
        fixed = max(
            self.fixed_length(items=one, holes=self.first.holes),
            self.fixed_length(items=other, holes=self.second.holes),
        )
        return fixed if fixed <= min(len(one), len(other)) else None

    @staticmethod
    def fixed_length(*, items: tuple[SyntaxShape, ...], holes: Sequence[str]) -> int:
        """
        :return: How many of *items* there are up to the last that is no hole.
        """
        return max(
            (
                index + 1
                for index, item in enumerate(items)
                if item.fields[NodeField.VALUE].name not in holes
            ),
            default=0,
        )

    def repeated_item(
        self, *, one: tuple[SyntaxShape, ...], other: tuple[SyntaxShape, ...]
    ) -> SyntaxShape | None:
        """
        :param one: The last items of the first correction, all holes.
        :param other: Those of the second.
        :return: The item standing for any number of them.
        """
        hole = self.hole(
            one=tuple(item.fields[NodeField.VALUE] for item in one),
            other=tuple(item.fields[NodeField.VALUE] for item in other),
            wanted=REPEATED_HOLE,
        )
        if hole is None:
            return None
        node = (
            libcst.Arg(star="*", value=hole.node)
            if (*one, *other)[0].kind is libcst.Arg
            else libcst.StarredElement(value=hole.node)
        )
        return SyntaxShape.from_node(node=node)


NO_COMMON_CONTENT = object()
"""
Says that two fields have nothing in common, where ``None`` is a content of its own.
"""


# %% learning a rule


@dataclass(frozen=True, kw_only=True)
class LearnedRewrites:
    """
    What the corrections of some examples come to.
    """

    forms: tuple[OpenEdit, ...]
    """
    The corrections with holes, those alike made one, the most specific first.
    """

    unexplained: tuple[Edit, ...] = ()
    """
    The corrections whose new code uses names nothing in the example explains.
    """

    @classmethod
    def from_examples(cls, *, examples: Sequence[CodeVersions]) -> LearnedRewrites:
        """
        :param examples: Files before and after a correction.
        :return: What they come to.
        """
        return cls.from_edits(
            edits=[edit for example in examples for edit in example.edits()]
        )

    @classmethod
    def from_edits(cls, *, edits: Sequence[Edit]) -> LearnedRewrites:
        """
        :param edits: Corrections.
        :return: What they come to.
        """
        opened = [(edit, EditOpener.opened(edit=edit)) for edit in edits]
        forms = cls.merged(forms=[form for _, form in opened if form is not None])
        return cls(
            forms=tuple(
                sorted(
                    (cls.in_its_call(form=form) for form in forms),
                    key=lambda form: -form.rewrite.pattern.fixed_size,
                )
            ),
            unexplained=tuple(edit for edit, form in opened if form is None),
        )

    @staticmethod
    def merged(*, forms: Sequence[OpenEdit]) -> list[OpenEdit]:
        """
        :return: *forms* with each two that have a common form made that one.
        """
        result: list[OpenEdit] = []
        for form in forms:
            for index, known in enumerate(result):
                common = CommonForm.of_both(first=known, second=form)
                if common is not None:
                    result[index] = common
                    break
            else:
                result.append(form)
        return result

    @classmethod
    def in_its_call(cls, *, form: OpenEdit) -> OpenEdit:
        """
        :param form: What some corrections come to.
        :return: The form seen as an argument of the call it is passed to, where two or
            more corrections were all made inside a call of the same thing.
        """
        wider = [edit.calling for edit in form.edits]
        if len(wider) < 2 or None in wider:
            return form
        opened = [EditOpener.opened(edit=edit) for edit in wider if edit is not None]
        merged = cls.merged(forms=[edit for edit in opened if edit is not None])
        if None in opened or len(merged) != 1:
            return form
        return merged[0]

    @cached_property
    def rule(self) -> RewriteRule:
        """
        The rule that makes these corrections.
        """
        return RewriteRule(
            rewrites=tuple(dict.fromkeys(form.rewrite for form in self.forms))
        )
