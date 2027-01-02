"""
Finding the files a pull request moves, as renames of the paths prose refers to them by.
"""

from __future__ import annotations


from dataclasses import dataclass

from collections import Counter
from pathlib import PurePosixPath

from basstler.class_property import classproperty
from basstler.git_subcommand import GitSubcommand
from basstler.github.pull_request_changes import PullRequestChanges
from basstler.old_and_new import OldAndNew
from basstler.review_triage.rename_sources import RenameSource
from basstler.review_triage.renames import Rename, RenameDecisions
from basstler.git_option import GitOption

# %% detection


@dataclass(frozen=True, kw_only=True)
class FileMoveDetection(RenameSource):
    """
    Detects a moved file as a rename of its path from the first directory the move
    changes, the directories both paths share left out.

    .. note:: A path that is a bare file name is renamed only when no other file of the
        base commit has that name, and a path without a separator or a suffix never.
    """

    @classproperty
    def finds_moves(cls) -> bool:
        """
        :meth:`RenameSource.finds_moves`: a moved file or definition leaves no name to
        judge.
        """
        return True

    @classproperty
    def label(cls) -> str:
        return "file path move"

    def decisions(self, *, changes: PullRequestChanges) -> RenameDecisions:
        base_files = changes.commits.git.run(
            GitSubcommand.LIST_TREE,
            GitOption.RECURSIVE,
            GitOption.NAME_ONLY,
            changes.commits.end_commits.base.object_hash,
        ).splitlines()
        file_names = Counter(PurePosixPath(file).name for file in base_files)
        found: dict[str, set[str]] = {}
        for change in changes.files:
            if change.previous_path is None:
                continue
            old, new = self.differing_paths(old=change.previous_path, new=change.path)
            if old.name == str(old) and file_names[old.name] > 1:
                continue
            if not old.suffix and old.name == str(old):
                continue
            found.setdefault(str(old), set()).add(str(new))
        renames = [
            Rename(old=old, new=next(iter(news)), found_by=self, is_file_path=True)
            for old, news in sorted(found.items())
            if len(news) == 1
        ]
        return RenameDecisions(accepted=tuple(renames))

    @staticmethod
    def differing_paths(
        *, old: PurePosixPath, new: PurePosixPath
    ) -> tuple[PurePosixPath, PurePosixPath]:
        """
        :param old: Where the file was.
        :param new: Where it is.
        :return: Both paths without the leading directories they share.
        """
        shared = 0
        while (
            shared < min(len(old.parts), len(new.parts)) - 1
            and old.parts[shared] == new.parts[shared]
        ):
            shared += 1
        return PurePosixPath(*old.parts[shared:]), PurePosixPath(*new.parts[shared:])
