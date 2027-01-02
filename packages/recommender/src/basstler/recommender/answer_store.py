"""
The file one person's answers are kept in, which several programs may add to at once.
"""

from __future__ import annotations

import json
import os
import stat
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Self

from basstler.environment import UserDirectoryVariable
from basstler.file_lock import FileLock
from basstler.recommender.locations import RecommenderUserLocation
from basstler.recommender.work_answer import AnswerLog, WorkAnswer
from basstler.text_file import TextFile

# %% the store


@dataclass(frozen=True, kw_only=True)
class AnswerStore:
    """
    The log of answers in one folder.

    An answer is only ever added to it. Where the system keeps permissions, only its
    owner can read the log, and a folder the store makes.
    """

    folder: Path
    """
    The folder holding the log and its lock.
    """

    @classmethod
    def from_current_user(cls) -> Self:
        """
        :return: The store in the configuration directory of the person running this.
        """
        configuration = UserDirectoryVariable.CONFIGURATION_HOME.directory(
            environment=os.environ
        )
        return cls(folder=configuration / RecommenderUserLocation.FOLDER)

    @classmethod
    def kept_in(cls, *, folder: Path | None) -> Self:
        """
        :param folder: The folder a person named, ``None`` when they named none.
        :return: The store in it, :meth:`from_current_user` without one.
        """
        return cls.from_current_user() if folder is None else cls(folder=folder)

    @property
    def log_path(self) -> Path:
        """
        The file of the log.
        """
        return self.folder / RecommenderUserLocation.ANSWER_LOG

    @property
    def lock(self) -> FileLock:
        """
        What keeps two programs from changing the log at once.
        """
        return FileLock(path=self.folder / RecommenderUserLocation.ANSWER_LOG_LOCK)

    def read(self) -> AnswerLog:
        """
        :return: The log, an empty one before the first answer.
        :raises AnswerLogUnreadable: If the file holds no log this release reads.
        """
        if not self.log_path.exists():
            return AnswerLog.empty()
        with self.lock.held():
            return AnswerLog.from_file(path=self.log_path)

    def add(self, *, answers: tuple[WorkAnswer, ...]) -> None:
        """
        :param answers: New answers, kept after every one the file holds by then.
        :raises AnswerLogUnreadable: If the file holds no log this release reads, which
            is then left as it is.
        """
        self.folder.mkdir(mode=stat.S_IRWXU, parents=True, exist_ok=True)
        with self.lock.held():
            kept = (
                AnswerLog.from_file(path=self.log_path)
                if self.log_path.exists()
                else AnswerLog.empty()
            )
            log = replace(kept, answers=(*kept.answers, *answers))
            TextFile(path=self.log_path).write_whole(
                text=f"{json.dumps(log.to_json(), indent=2)}\n",
                permissions=stat.S_IRUSR | stat.S_IWUSR,
            )
