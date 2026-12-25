"""
How many lines of a change somebody wrote, rather than a tool.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum

from basstler.github.rest_models import RestPullRequestFile

# %% what nobody writes by hand


class DataSuffix(StrEnum):
    """
    The endings of files that hold data, pictures or what a tool wrote.
    """

    LOCK = ".lock"
    NOTEBOOK = ".ipynb"
    JSON = ".json"
    JSON_LINES = ".jsonl"
    COMMA_SEPARATED = ".csv"
    TAB_SEPARATED = ".tsv"
    PARQUET = ".parquet"
    PICKLE = ".pkl"
    DATABASE = ".db"
    SQLITE = ".sqlite"
    SPREADSHEET = ".xlsx"
    SNAPSHOT = ".snap"
    PATCH = ".patch"
    DIFFERENCE = ".diff"
    SOURCE_MAP = ".map"
    PAGE = ".html"
    VECTOR_PICTURE = ".svg"
    PICTURE = ".png"
    PHOTO = ".jpg"
    ANIMATION = ".gif"
    DOCUMENT = ".pdf"
    ARCHIVE = ".zip"
    COMPRESSED = ".gz"
    BINARY = ".bin"
    FONT = ".woff2"


class DataDirectory(StrEnum):
    """
    The names of directories that hold data or what a tool wrote.
    """

    PACKAGES = "node_modules"
    BUILD = "dist"
    FIXTURE = "fixture"
    FIXTURES = "fixtures"
    DATASET = "dataset"
    DATASETS = "datasets"
    DATA = "data"
    RUNS = "runs"
    EVIDENCE = "evidence"
    SNAPSHOTS = "snapshots"
    RECORDINGS = "recordings"
    TRANSCRIPTS = "transcripts"
    MEASUREMENTS = "measurements"
    RESULTS = "results"


class ToolWrittenName(StrEnum):
    """
    What the names of files a tool writes hold.
    """

    GENERATED = "generated"
    MAPPED_CLASSES = "ormatic_interface"
    PINNED_REQUIREMENTS = "requirements.txt"
    MINIFIED = ".min."


# %% the count


@dataclass(frozen=True, kw_only=True)
class HandWrittenLines:
    """
    The lines a change adds and deletes by hand; a line that only moved counts for
    nothing.
    """

    files: tuple[RestPullRequestFile, ...]
    """
    Every file the change touches.
    """

    @staticmethod
    def is_written_by_hand(*, file: RestPullRequestFile) -> bool:
        """
        :param file: A changed file.
        :return: Whether its name says that somebody wrote it.
        """
        path = file.path
        return not (
            path.suffix.lower() in DataSuffix
            or any(directory in DataDirectory for directory in path.parts[:-1])
            or any(part in path.name.lower() for part in ToolWrittenName)
        )

    @property
    def count(self) -> int:
        """
        The number of lines; a file whose lines GitHub does not show counts whole.
        """
        written = [file for file in self.files if self.is_written_by_hand(file=file)]
        shown_lines = [
            line
            for file in written
            if file.patch is not None
            for line in file.patch.splitlines()
        ]
        added = self._texts_marked(mark="+", lines=shown_lines)
        deleted = self._texts_marked(mark="-", lines=shown_lines)
        moved = added & deleted
        return (
            added.total()
            + deleted.total()
            - 2 * moved.total()
            + sum(file.changes for file in written if file.patch is None)
        )

    @staticmethod
    def _texts_marked(*, mark: str, lines: Iterable[str]) -> Counter[str]:
        """
        :param mark: What a patch puts before lines of one kind.
        :param lines: The lines of patches.
        :return: How often each text stands on such a line, empty lines left out.
        """
        return Counter(
            text
            for line in lines
            if line.startswith(mark) and (text := line.removeprefix(mark).strip())
        )
