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
            if not change.is_moved:
                continue
            paths = self.differing_paths(paths=change.paths)
            old = paths.old
            if old.name == old.as_posix() and file_names[old.name] > 1:
                continue
            if not old.suffix and old.name == old.as_posix():
                continue
            found.setdefault(old.as_posix(), set()).add(paths.new.as_posix())
        renames = [
            Rename(
                identifiers=OldAndNew(old=old, new=next(iter(news))),
                found_by=self,
                is_file_path=True,
            )
            for old, news in sorted(found.items())
            if len(news) == 1
        ]
        return RenameDecisions(accepted=tuple(renames))

    @staticmethod
    def differing_paths(*, paths: OldAndNew[PurePosixPath]) -> OldAndNew[PurePosixPath]:
        """
        :param paths: Where the file was and where it is.
        :return: Both paths without the leading directories they share.
        """
        parts = paths.apply_to_each(function=lambda path: path.parts)
        shared = 0
        while (
            shared < min(map(len, parts)) - 1 and parts.old[shared] == parts.new[shared]
        ):
            shared += 1
        return parts.apply_to_each(
            function=lambda names: PurePosixPath(*names[shared:])
        )
