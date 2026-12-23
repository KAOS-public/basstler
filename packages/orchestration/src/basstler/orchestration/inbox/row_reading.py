"""
One stored row read field by field, and what was wrong with it.
"""

from __future__ import annotations

import json
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from functools import cache
from textwrap import shorten
from typing import Any, Self

from pydantic import TypeAdapter

from basstler.json_model import ValidatedJSONModel

# %% what can be wrong with a row


class BoardCollection(StrEnum):
    """
    The collections of a board the inbox reads, by the name their files carry.
    """

    BOARD = "board"
    """
    What the board says of itself.
    """

    ITEMS = "items"
    """
    What is asked, on hold, running, queued or done.
    """

    MAP = "map"
    """
    What comes after what.
    """

    ANSWERS = "answers"
    """
    The person's answers, each named as the item it answers.
    """


class RowFault(StrEnum):
    """
    Why a row was not used, or not used in full.
    """

    NOT_AN_OBJECT = "not used: no JSON object"
    """
    The line or entry is not readable as a row at all.
    """

    NO_DATA = "not used: the export left the content out"
    """
    The storage exports a row that is too large without its content.
    """

    FIELDS_MISSING = "not used, without"
    """
    The row lacks a field it cannot be used without.
    """

    FIELDS_NOT_UNDERSTOOD = "not used, with an unknown"
    """
    A field the row cannot be used without holds something the inbox does not know.
    """

    READ_WITHOUT_FIELDS = "used without"
    """
    A field the row can be used without holds something the inbox does not know.
    """

    UNKNOWN_PREDECESSOR = "used, but the board has no step to come after named"
    """
    The step waits for one its board does not have.
    """

    MORE_ROWS_NOT_EXPORTED = "the export stops here; its board has more rows"
    """
    Only a part of the collection was exported.
    """

    NO_ITEMS = "the board gives no items, so what it asks is not known"
    """
    The board has no file of items, or an empty one.
    """

    EMPTY_ANSWER = "not used: neither an option nor a note"
    """
    The answer is empty.
    """

    @property
    def loses_a_row(self) -> bool:
        """
        Whether something the board holds is not in the inbox at all.
        """
        return self in (
            RowFault.NOT_AN_OBJECT,
            RowFault.NO_DATA,
            RowFault.FIELDS_MISSING,
            RowFault.FIELDS_NOT_UNDERSTOOD,
            RowFault.MORE_ROWS_NOT_EXPORTED,
            RowFault.NO_ITEMS,
        )


@dataclass(frozen=True, kw_only=True)
class RowAddress:
    """
    Where a row was read.
    """

    board_name: str
    """
    The board, by the name of its folder or files.
    """

    collection: BoardCollection
    """
    The collection the row belongs to.
    """

    identifier: str = ""
    """
    The row's name, or its line where it has none; empty for the collection itself.
    """

    def __str__(self) -> str:
        """:return: The address as a path from the boards' folder."""
        parts = (self.board_name, self.collection, self.identifier)
        return "/".join(part for part in parts if part)


@dataclass(frozen=True, kw_only=True)
class RowProblem:
    """
    A row that could not be used, or not in full.
    """

    address: RowAddress
    """
    Which row.
    """

    fault: RowFault
    """
    What is wrong with it.
    """

    names: tuple[str, ...] = ()
    """
    The fields or steps the fault is about.
    """

    @property
    def may_hide_a_matter(self) -> bool:
        """
        Whether the person may be asked something the inbox does not show.
        """
        return self.address.collection is BoardCollection.ITEMS and (
            self.fault.loses_a_row
        )

    def __str__(self) -> str:
        """:return: The problem in one line."""
        return " ".join((f"{self.address}:", self.fault, ", ".join(self.names))).strip()


@dataclass(frozen=True, kw_only=True)
class RowProblemGroup:
    """
    The problems of one cause in one collection of a board.
    """

    problems: tuple[RowProblem, ...]
    """
    The problems, at least one.
    """

    @classmethod
    def grouped(cls, *, problems: Iterable[RowProblem]) -> tuple[Self, ...]:
        """
        :param problems: Any problems.
        :return: Their groups, in the order each first occurs.
        """
        by_cause = defaultdict(list)
        for problem in problems:
            address = problem.address
            cause = (address.board_name, address.collection, problem.fault)
            by_cause[cause].append(problem)
        return tuple(cls(problems=tuple(group)) for group in by_cause.values())

    @property
    def fault(self) -> RowFault:
        """
        What is wrong with every row of the group.
        """
        return self.problems[0].fault

    def __str__(self) -> str:
        """:return: The group in one line, a row's name only where it is the only one."""
        first, *others = self.problems
        if not others:
            return str(first)
        place = replace(first.address, identifier="")
        names = dict.fromkeys(
            name for problem in self.problems for name in problem.names
        )
        shown = shorten(", ".join(names), width=80, placeholder=" ...")
        return f"{place}: {len(self.problems)} rows {self.fault} {shown}".strip()


# %% one row


@dataclass(frozen=True, kw_only=True)
class RowField:
    """
    One field of a row's model, checked on its own.
    """

    key: str
    """
    The field's name in the stored row.
    """

    is_required: bool
    """
    Whether the row is useless without it.
    """

    type_adapter: TypeAdapter[Any]
    """
    What a value of the field is checked against.
    """

    @classmethod
    @cache
    def every(cls, *, model: type[ValidatedJSONModel]) -> tuple[RowField, ...]:
        """
        :param model: The model of a row.
        :return: The model's fields.
        """
        return tuple(
            cls(
                key=field_info.alias or name,
                is_required=field_info.is_required(),
                type_adapter=TypeAdapter(field_info.rebuild_annotation()),
            )
            for name, field_info in model.__pydantic_fields__.items()
        )


@dataclass(frozen=True, kw_only=True)
class RowReading[RowModel: ValidatedJSONModel]:
    """
    What reading one row gave.
    """

    content: RowModel | None = None
    """
    The row, ``None`` when it cannot be used, or is no row.
    """

    problems: tuple[RowProblem, ...] = ()
    """
    What was wrong with it.
    """

    @classmethod
    def field_by_field(
        cls, *, model: type[RowModel], data: Any, address: RowAddress
    ) -> RowReading[RowModel]:
        """
        Read a row field by field, so that a field that cannot be read costs only itself
        unless the row is useless without it.

        :param model: The model of the row.
        :param data: The row as stored; a field holding ``None`` counts as missing.
        :param address: Where the row was read.
        """
        if not isinstance(data, dict):
            fault = RowFault.NOT_AN_OBJECT
            return cls(problems=(RowProblem(address=address, fault=fault),))
        written = {key: value for key, value in data.items() if value is not None}
        missing: list[str] = []
        unreadable_required: list[str] = []
        unreadable: list[str] = []
        for field in RowField.every(model=model):
            if field.key not in written:
                missing += [field.key] * field.is_required
            elif not field.type_adapter.validator.isinstance_python(written[field.key]):
                names = unreadable_required if field.is_required else unreadable
                value = shorten(json.dumps(written.pop(field.key)), width=80)
                names.append(f"{field.key} ({value})")
        problems = tuple(
            RowProblem(address=address, fault=fault, names=tuple(names))
            for fault, names in (
                (RowFault.FIELDS_MISSING, missing),
                (RowFault.FIELDS_NOT_UNDERSTOOD, unreadable_required),
                (RowFault.READ_WITHOUT_FIELDS, unreadable),
            )
            if names
        )
        is_usable = not (missing or unreadable_required)
        return cls(
            content=model.from_json(data=written) if is_usable else None,
            problems=problems,
        )


@dataclass(frozen=True, kw_only=True)
class BoardHeading:
    """
    How a board is called and where it is.
    """

    name: str
    """
    The board's folder, or the start of its files' names, told apart from every other
    board's.
    """

    title: str
    """
    The board's own title, its name where it gives none.
    """

    url: str | None = None
    """
    The address of the board's page.
    """


@dataclass(frozen=True, kw_only=True)
class BoardRow[RowModel: ValidatedJSONModel]:
    """
    A usable row, on its board.
    """

    board: BoardHeading
    """
    The board the row is on.
    """

    identifier: str
    """
    The row's name within its collection.
    """

    content: RowModel
    """
    The row itself.
    """

    updated_at: datetime | None = None
    """
    When the row was last written.
    """
