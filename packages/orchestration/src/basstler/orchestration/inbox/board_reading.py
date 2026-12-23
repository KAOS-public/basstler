"""
Exported boards read from their files.

A row that cannot be used is named with its fault, and never left out without a word.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, replace
from enum import StrEnum
from itertools import chain
from pathlib import Path
from typing import Any

from pydantic import Json, TypeAdapter

from basstler.json_model import ValidatedJSONModel
from basstler.orchestration.exceptions import NoBoardFound
from basstler.orchestration.inbox.board_rows import (
    BoardAnswer,
    BoardDescription,
    BoardItem,
    BoardMap,
    ExportPage,
    ExportSummary,
    ItemKind,
    MapStep,
    StepStatus,
    StoredDocument,
)
from basstler.orchestration.inbox.row_reading import (
    BoardCollection,
    BoardHeading,
    BoardRow,
    RowAddress,
    RowFault,
    RowProblem,
    RowReading,
)
from basstler.text_file import TextFile

# %% one file


class ExportSuffix(StrEnum):
    """
    The endings of the files a collection is exported to.
    """

    DOCUMENT = ".json"
    """
    One JSON document, or one a line.
    """

    LINES = ".jsonl"
    """
    One JSON object a line.
    """

    NEWLINE_DELIMITED = ".ndjson"
    """
    One JSON object a line, under its other common ending.
    """


@dataclass(frozen=True, kw_only=True)
class CollectionFile:
    """
    A file holding one collection of one board.
    """

    path: Path
    """
    Where the file is.
    """

    board_name: str
    """
    The board, by the name of its folder or files.
    """

    collection: BoardCollection
    """
    The collection the file holds.
    """

    @classmethod
    def find(cls, *, path: Path) -> CollectionFile | None:
        """
        :param path: A file named after its collection, or after its board and its
            collection with a ``-``, ``_`` or ``.`` between them.
        :return: The collection file it is, ``None`` for any other file.
        """
        for collection in BoardCollection:
            if path.stem == collection:
                return cls(
                    path=path, board_name=path.parent.name, collection=collection
                )
            before = path.stem.removesuffix(collection)
            if before != path.stem and before.endswith(("-", "_", ".")):
                return cls(path=path, board_name=before[:-1], collection=collection)
        return None

    @staticmethod
    def is_json(*, text: str) -> bool:
        """
        :param text: A text.
        :return: Whether it is one JSON value.
        """
        return TypeAdapter(Json[Any]).validator.isinstance_python(text)

    def entries(self) -> list[Any]:
        """
        :return: What the file holds, one entry a row, a line that is no JSON as its
            text. A last entry says whether a document holding every row is complete.
        """
        text = TextFile(path=self.path).read_leniently()
        if not self.is_json(text=text):
            return [
                json.loads(line) if self.is_json(text=line) else line
                for line in text.split("\n")
                if line.strip()
            ]
        content = json.loads(text)
        if isinstance(content, list):
            return content
        if not TypeAdapter(ExportPage).validator.isinstance_python(content):
            return [content]
        page = ExportPage.from_json(data=content)
        return [*page.docs, ExportSummary(next_cursor=page.next_cursor).to_json()]

    def address(self, *, identifier: str) -> RowAddress:
        """
        :param identifier: A row's name in this file.
        :return: The row's address.
        """
        return RowAddress(
            board_name=self.board_name,
            collection=self.collection,
            identifier=identifier,
        )

    def read_entry(self, *, entry: Any, number: int) -> RowReading[StoredDocument]:
        """
        :param entry: One entry of the file.
        :param number: Its place in the file, from one.
        :return: The document it is, or why it is none.
        """
        address = self.address(identifier=f"row {number}")
        if TypeAdapter(ExportSummary).validator.isinstance_python(entry):
            is_complete = not ExportSummary.from_json(data=entry).next_cursor
            fault = RowFault.MORE_ROWS_NOT_EXPORTED
            return RowReading(
                problems=()
                if is_complete
                else (RowProblem(address=address, fault=fault),)
            )
        reading = RowReading.field_by_field(
            model=StoredDocument, data=entry, address=address
        )
        document = reading.content
        if document is None or document.data is not None:
            return reading
        fault = RowFault.NO_DATA
        address = self.address(identifier=document.name)
        return RowReading(
            problems=(*reading.problems, RowProblem(address=address, fault=fault))
        )

    def documents(self) -> tuple[RowReading[StoredDocument], ...]:
        """
        :return: The reading of each entry of the file.
        """
        return tuple(
            self.read_entry(entry=entry, number=number)
            for number, entry in enumerate(self.entries(), start=1)
        )


# %% one board


@dataclass(frozen=True, kw_only=True)
class PlacedStep:
    """
    A map's step, on its map and board.
    """

    board: BoardHeading
    """
    The board the map is on.
    """

    map_name: str
    """
    The map's name on its board.
    """

    step: MapStep
    """
    The step itself.
    """

    @property
    def place(self) -> str:
        """
        The map the step is on, told apart from every other board's.
        """
        return f"{self.board.name}/{self.map_name}"


@dataclass(frozen=True, kw_only=True)
class Board:
    """
    One orchestrator's board, as far as it could be read.
    """

    heading: BoardHeading
    """
    How the board is called.
    """

    items: tuple[BoardRow[BoardItem], ...] = ()
    """
    The board's items.
    """

    steps: tuple[PlacedStep, ...] = ()
    """
    The steps of every map of the board.
    """

    answers: tuple[BoardRow[BoardAnswer], ...] = ()
    """
    The person's answers, each named as the item it answers.
    """

    problems: tuple[RowProblem, ...] = ()
    """
    What could not be used, or not in full.
    """

    unread_files: tuple[Path, ...] = ()
    """
    The files beside the board's that hold no collection the inbox reads.
    """


@dataclass(kw_only=True)
class BoardBuilder:
    """
    Reads one board's files, collecting what is wrong with their rows on the way.
    """

    name: str
    """
    The board's name.
    """

    files: tuple[CollectionFile, ...]
    """
    The board's files.
    """

    problems: list[RowProblem]
    """
    What could not be used so far.
    """

    def usable[RowModel: ValidatedJSONModel](
        self, *, reading: RowReading[RowModel]
    ) -> tuple[RowModel, ...]:
        """
        Keep a reading's problems.

        :param reading: What reading a row gave.
        :return: The row, none when it cannot be used.
        """
        self.problems.extend(reading.problems)
        return () if reading.content is None else (reading.content,)

    def documents(
        self, *, collection: BoardCollection
    ) -> tuple[tuple[RowAddress, StoredDocument], ...]:
        """
        :param collection: A collection of the board.
        :return: The collection's rows, each with its address.
        """
        return tuple(
            (file.address(identifier=document.name), document)
            for file in self.files
            if file.collection is collection
            for reading in file.documents()
            for document in self.usable(reading=reading)
        )

    def rows[RowModel: ValidatedJSONModel](
        self,
        *,
        collection: BoardCollection,
        model: type[RowModel],
        heading: BoardHeading,
    ) -> tuple[BoardRow[RowModel], ...]:
        """
        :param collection: A collection of the board.
        :param model: The model of its rows.
        :param heading: The board's heading.
        :return: The collection's usable rows.
        """
        return tuple(
            BoardRow(
                board=heading,
                identifier=document.name,
                content=content,
                updated_at=document.updated_at,
            )
            for address, document in self.documents(collection=collection)
            for content in self.usable(
                reading=RowReading.field_by_field(
                    model=model, data=document.data or {}, address=address
                )
            )
        )

    def heading(self) -> BoardHeading:
        """
        :return: The board's heading, its page's address found among the boards it links
            to.
        """
        unnamed = BoardHeading(name=self.name, title=self.name)
        for row in self.rows(
            collection=BoardCollection.BOARD, model=BoardDescription, heading=unnamed
        ):
            title = row.content.title
            links = (link.url for link in row.content.boards if link.title == title)
            return BoardHeading(name=self.name, title=title, url=next(links, None))
        return unnamed

    def steps_of(self, *, map_row: BoardRow[BoardMap]) -> tuple[PlacedStep, ...]:
        """
        :param map_row: A map of the board.
        :return: The map's usable steps.
        """
        steps: list[MapStep] = []
        for number, data in enumerate(map_row.content.steps, start=1):
            reading = RowReading.field_by_field(
                model=MapStep,
                data=data,
                address=self.step_address(
                    map_name=map_row.identifier, name=f"step {number}"
                ),
            )
            steps.extend(self.usable(reading=reading))
        return tuple(
            PlacedStep(board=map_row.board, map_name=map_row.identifier, step=step)
            for step in steps
        )

    def name_unknown_predecessors(self, *, steps: tuple[PlacedStep, ...]) -> None:
        """
        Name the steps that come after one no map of the board has.

        :param steps: The steps of every map of the board.
        """
        names = {placed.step.identifier for placed in steps}
        for placed in steps:
            unknown = tuple(name for name in placed.step.after if name not in names)
            if not unknown:
                continue
            address = self.step_address(
                map_name=placed.map_name, name=placed.step.identifier
            )
            fault = RowFault.UNKNOWN_PREDECESSOR
            self.problems.append(
                RowProblem(address=address, fault=fault, names=unknown)
            )

    @staticmethod
    def finished_with_their_items(
        *, steps: tuple[PlacedStep, ...], items: tuple[BoardRow[BoardItem], ...]
    ) -> tuple[PlacedStep, ...]:
        """
        :param steps: The steps of the board's maps.
        :param items: The board's items.
        :return: The steps, those named like a finished item finished too.
        """
        finished = {
            row.identifier for row in items if row.content.kind is ItemKind.DONE
        }
        return tuple(
            replace(placed, step=replace(placed.step, status=StepStatus.DONE))
            if placed.step.identifier in finished and not placed.step.status.is_finished
            else placed
            for placed in steps
        )

    def answers(self, *, heading: BoardHeading) -> tuple[BoardRow[BoardAnswer], ...]:
        """
        Name the answers without content.

        :param heading: The board's heading.
        :return: The other answers.
        """
        answers = self.rows(
            collection=BoardCollection.ANSWERS, model=BoardAnswer, heading=heading
        )
        self.problems.extend(
            RowProblem(
                address=RowAddress(
                    board_name=self.name,
                    collection=BoardCollection.ANSWERS,
                    identifier=answer.identifier,
                ),
                fault=RowFault.EMPTY_ANSWER,
            )
            for answer in answers
            if not answer.content.content
        )
        return tuple(answer for answer in answers if answer.content.content)

    def name_missing_items(self) -> None:
        """
        Name the board when it has no row of an item, readable or not.
        """
        readings = (
            reading
            for file in self.files
            if file.collection is BoardCollection.ITEMS
            for reading in file.documents()
        )
        if any(reading.content or reading.problems for reading in readings):
            return
        address = RowAddress(board_name=self.name, collection=BoardCollection.ITEMS)
        self.problems.append(RowProblem(address=address, fault=RowFault.NO_ITEMS))

    def step_address(self, *, map_name: str, name: str) -> RowAddress:
        """
        :param map_name: A map of the board.
        :param name: One of its steps.
        :return: The step's address.
        """
        return RowAddress(
            board_name=self.name,
            collection=BoardCollection.MAP,
            identifier=f"{map_name}/{name}",
        )

    def build(self, *, unread_files: tuple[Path, ...]) -> Board:
        """
        :param unread_files: The files beside the board's that hold none of its
            collections.
        :return: The board.
        """
        heading = self.heading()
        self.name_missing_items()
        items = self.rows(
            collection=BoardCollection.ITEMS, model=BoardItem, heading=heading
        )
        maps = self.rows(
            collection=BoardCollection.MAP, model=BoardMap, heading=heading
        )
        steps = tuple(
            chain.from_iterable(self.steps_of(map_row=map_row) for map_row in maps)
        )
        self.name_unknown_predecessors(steps=steps)
        steps = self.finished_with_their_items(steps=steps, items=items)
        return Board(
            heading=heading,
            items=items,
            steps=steps,
            answers=self.answers(heading=heading),
            problems=tuple(self.problems),
            unread_files=unread_files,
        )


# %% every board


@dataclass(frozen=True, kw_only=True)
class BoardExport:
    """
    Folders holding exported boards, at any depth.
    """

    folders: tuple[Path, ...]
    """
    The folders to look in.
    """

    def boards(self) -> tuple[Board, ...]:
        """
        :return: Every board found, in the order of their files, then one without items
            for each folder that holds none.
        :raises NoBoardFound: If the folders hold none.
        """
        paths = sorted(
            path
            for folder in self.folders
            for path in folder.rglob("*")
            if path.suffix in tuple(ExportSuffix)
        )
        files_by_board: dict[tuple[Path, str], list[CollectionFile]] = {}
        unread_files: list[Path] = []
        for path in paths:
            file = CollectionFile.find(path=path)
            if file is None:
                unread_files.append(path)
                continue
            files_by_board.setdefault((path.parent, file.board_name), []).append(file)
        if not files_by_board:
            raise NoBoardFound(folders=self.folders)
        for folder in self.folders_without(
            board_folders=[folder for folder, _ in files_by_board]
        ):
            files_by_board[folder, folder.name] = []
        name_counts = Counter(name for _, name in files_by_board)
        return tuple(
            BoardBuilder(
                name=name
                if name_counts[name] == 1
                else f"{name} in {folder.as_posix()}",
                files=tuple(files),
                problems=[],
            ).build(
                unread_files=tuple(
                    path for path in unread_files if path.parent == folder
                )
            )
            for (folder, name), files in files_by_board.items()
        )

    def folders_without(self, *, board_folders: Iterable[Path]) -> tuple[Path, ...]:
        """
        :param board_folders: The folders holding a board's files.
        :return: The folders beside them where a board was expected and none is.
        """
        holding = {
            path for folder in board_folders for path in (folder, *folder.parents)
        }
        return tuple(
            path
            for folder in self.folders
            for path in sorted(folder.iterdir())
            if path.is_dir() and path not in holding
        )
