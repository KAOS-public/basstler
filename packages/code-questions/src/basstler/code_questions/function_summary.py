"""
The short description of a function: everything it does, without where and why.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from basstler.code_catalogue.effects.certainty import CertaintyLevel
from basstler.code_catalogue.effects.facts import FunctionFacts
from basstler.code_catalogue.effects.observations import (
    Aspect,
    Effect,
    ExceptionRaised,
    ObjectChange,
    SourceRead,
)
from basstler.code_catalogue.effects.values import FieldSource, ObjectReference
from basstler.code_catalogue.references import DefinitionPlace
from basstler.code_catalogue.scopes import QualifiedNamePart
from basstler.code_questions.answer import WrittenAnswer

# %% names under what they share


@dataclass(frozen=True, order=True)
class SharedPart:
    """
    What several things in one line of a summary have in common.
    """

    owner: str = ""
    """
    The dotted path before the name of each, empty when it has none.
    """

    holder: str = ""
    """
    The object whose fields they are, in words, empty for anything else.
    """

    note: str = ""
    """
    What is true of each of them, empty when there is nothing to add.
    """


@dataclass(frozen=True, order=True)
class SummarizedName:
    """
    One thing a function does, split into its own name and what others share with it.
    """

    shared: SharedPart
    """
    What others may share.
    """

    name: str
    """
    Its own name.
    """

    @classmethod
    def from_path(cls, path: str, holder: str = "", note: str = "") -> SummarizedName:
        """
        :param path: A dotted path, or some words.
        :param holder: As :attr:`SharedPart.holder`.
        :param note: As :attr:`SharedPart.note`.
        :return: The path split before its last name; words are left whole.
        """
        if " " in path:
            return cls(SharedPart("", holder, note), path)
        owner, _, name = path.rpartition(QualifiedNamePart.SEPARATOR)
        return cls(SharedPart(owner, holder, note), name)

    @classmethod
    def from_effect(cls, effect: Effect) -> SummarizedName:
        """
        :param effect: Something a function reads, changes or raises.
        :return: It split.
        """
        match effect:
            case ExceptionRaised(is_exact=False):
                path = effect.class_place.qualified_name
                return cls.from_path(path, note="or a subclass")
            case SourceRead(source=FieldSource()) if effect.holder is not None:
                return cls.from_field(effect.source.field, effect.holder)
            case ObjectChange() if effect.field is not None:
                return cls.from_field(effect.field, effect.changed)
        return cls.from_path(effect.description)

    @classmethod
    def from_field(
        cls, place: DefinitionPlace, holder: ObjectReference
    ) -> SummarizedName:
        """
        :param place: A field.
        :param holder: The object holding it.
        :return: It split.
        """
        return cls.from_path(place.qualified_name, holder.description)


@dataclass(frozen=True)
class NamesOfOwner:
    """
    Names in one module or class, written on one line.
    """

    owner: str
    """
    As :attr:`SharedPart.owner`.
    """

    note: str
    """
    As :attr:`SharedPart.note`.
    """

    names: tuple[str, ...]
    """
    The names.
    """

    @property
    def line(self) -> str:
        """
        The owner, its names and what is true of them.
        """
        before = f"{self.owner}: " if self.owner else ""
        after = f"  ({self.note})" if self.note else ""
        return f"{before}{', '.join(self.names)}{after}"


@dataclass(frozen=True)
class SummarizedPart:
    """
    One part of what a function does, on as few lines as name everything in it.
    """

    title: str
    """
    What the names are.
    """

    names: frozenset[SummarizedName]
    """
    Everything in it.
    """

    @property
    def lines(self) -> Iterator[str]:
        """
        The names, those of one owner on one line, objects with the same fields too.
        """
        if not self.names:
            return
        yield f"    {self.title}"
        together: dict[SharedPart, list[str]] = {}
        for one in sorted(self.names):
            together.setdefault(one.shared, []).append(one.name)
        holders: dict[NamesOfOwner, list[str]] = {}
        for shared, names in together.items():
            owned = NamesOfOwner(shared.owner, shared.note, tuple(names))
            holders.setdefault(owned, []).append(shared.holder)
        owners: dict[tuple[str, ...], list[NamesOfOwner]] = {}
        for owned, held_by in holders.items():
            owners.setdefault(tuple(filter(None, held_by)), []).append(owned)
        for held_by, owned_names in owners.items():
            if held_by:
                yield f"      fields of {', '.join(held_by)}"
            indent = " " * (8 if held_by else 6)
            yield from (f"{indent}{owned.line}" for owned in owned_names)


# %% one function


@dataclass(frozen=True)
class FunctionSummary(WrittenAnswer):
    """
    What one function does and what stays open, each thing named once.
    """

    function: FunctionFacts
    """
    The function.
    """

    @property
    def calls(self) -> Iterator[SummarizedPart]:
        """
        What it calls itself, by how certain it is.
        """
        for level in CertaintyLevel:
            yield SummarizedPart(
                level,
                frozenset(
                    SummarizedName.from_path(
                        call.called.qualified_name,
                        note="only prepared" if call.only_prepares else "",
                    )
                    for call in self.function.calls()
                    if call.evidence.certainty.level is level
                ),
            )

    def effects(self, aspect: Aspect) -> Iterator[SummarizedPart]:
        """
        :param aspect: One part of what it does.
        :return: That part, by how certain it is.
        """
        for level in CertaintyLevel:
            yield SummarizedPart(
                level,
                frozenset(
                    SummarizedName.from_effect(effect)
                    for effect, evidence in self.function.effects.items()
                    if effect.aspect is aspect and evidence.certainty.level is level
                ),
            )

    @property
    def open_steps(self) -> Iterator[SummarizedPart]:
        """
        What the source leaves open, by the reason and what the step may do.
        """
        titles = {
            gap: f"{gap.reason}, which may decide what it "
            f"{', '.join(aspect for aspect in Aspect if aspect in gap.aspects)}"
            for gap in self.function.gaps
        }
        for title in sorted(set(titles.values())):
            yield SummarizedPart(
                title,
                frozenset(
                    SummarizedName.from_path(
                        gap.called_name or gap.argument or "a step"
                    )
                    for gap, its_title in titles.items()
                    if its_title == title
                ),
            )

    @property
    def lines(self) -> Iterator[str]:
        key = self.function.key
        yield f"{key.place.qualified_name}  {key.place.file}:{key.line}"
        yield from self.section("calls itself", self.calls)
        for aspect in (Aspect.CHANGES, Aspect.RAISES, Aspect.READS):
            yield from self.section(
                f"{aspect}, itself or through what it calls", self.effects(aspect)
            )
        yield from self.section("left open by the source", self.open_steps)
        yield (
            "not complete: a step left open may do more than is listed"
            if self.function.gaps
            else "complete under the assumptions named with --detail"
        )
        yield (
            "--detail adds where each is, the way there, the assumptions, "
            "and what decides the result"
        )

    @staticmethod
    def section(title: str, parts: Iterable[SummarizedPart]) -> Iterator[str]:
        """
        :param title: What the parts tell.
        :param parts: The parts.
        :return: Them under the title, which says when there is nothing in them.
        """
        written = [line for part in parts for line in part.lines]
        yield f"  {title}:" + ("" if written else " nothing seen")
        yield from written
