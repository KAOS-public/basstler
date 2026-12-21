"""
Keeping what the judge predicted and how it compared, one file per pull request.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from basstler.json_model import ValidatedJSONModel
from basstler.locations import FileSuffix
from basstler.review_judge.comparison import Comparison
from basstler.review_judge.judging import Judgement
from basstler.review_judge.store import RepositorySet, StoredList, StoreLocation


@dataclass(frozen=True)
class JudgementLog:
    """
    The judgements and comparisons of one repository's pull requests.
    """

    repository_set: RepositorySet
    """
    The repository's part of the store.
    """

    def judgement(self, number: int) -> Judgement | None:
        """
        :param number: A pull request's number.
        :return: Its last judgement, ``None`` when it was never judged.
        """
        return self._kept(self._file(StoreLocation.JUDGEMENTS, number, Judgement))

    def comparison(self, number: int) -> Comparison | None:
        """
        :param number: A pull request's number.
        :return: Its last comparison, ``None`` when it was never compared.
        """
        return self._kept(self._file(StoreLocation.COMPARISONS, number, Comparison))

    def comparisons(self) -> tuple[Comparison, ...]:
        """
        :return: Every pull request compared, by number.
        """
        directory = self.repository_set.directory / StoreLocation.COMPARISONS
        numbers = sorted(int(file.stem) for file in directory.glob("*"))
        return tuple(
            comparison
            for comparison in map(self.comparison, numbers)
            if comparison is not None
        )

    def keep_judgement(self, judgement: Judgement) -> None:
        """
        :param judgement: The judgement to keep in place of an earlier one.
        """
        self._file(
            StoreLocation.JUDGEMENTS, judgement.pull_request.number, Judgement
        ).write([judgement])

    def keep_comparison(self, comparison: Comparison) -> None:
        """
        :param comparison: The comparison to keep in place of an earlier one.
        """
        self._file(
            StoreLocation.COMPARISONS, comparison.pull_request.number, Comparison
        ).write([comparison])

    def _file[RecordType: ValidatedJSONModel](
        self, directory: Path, number: int, record_type: type[RecordType]
    ) -> StoredList[RecordType]:
        """
        :param directory: The directory holding the kind of record.
        :param number: A pull request's number.
        :param record_type: The class the record is read as.
        :return: The file keeping that pull request's record.
        """
        return self.repository_set.stored_list(
            directory / f"{number}{FileSuffix.YAML}", record_type
        )

    def _kept[RecordType: ValidatedJSONModel](
        self, file: StoredList[RecordType]
    ) -> RecordType | None:
        """
        :param file: A file keeping one record.
        :return: That record, ``None`` when there is no file.
        """
        return next(iter(file.read(self.repository_set)), None)
