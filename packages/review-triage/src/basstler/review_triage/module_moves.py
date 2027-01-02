"""
Finding the modules a pull request moves, as renames of their dotted paths.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass


from basstler.class_property import classproperty
from basstler.old_and_new import OldAndNew
from basstler.review_triage.commit_tree import CommitModules, PythonFileName
from basstler.github.pull_request_changes import PullRequestChanges
from basstler.review_triage.rename_sources import RenameSource
from basstler.review_triage.renames import (
    DOTTED_NAME_SEPARATOR,
    Rename,
    RenameDecisions,
)
from basstler.locations import FileSuffix

# %% detection


@dataclass(frozen=True, kw_only=True)
class ModuleMoveDetection(RenameSource):
    """
    Detects a moved module file as a rename of its dotted path, where the old path is
    gone from the head commit and the new one absent from the base commit.

    .. note:: A moved ``__init__.py`` that is empty, or whose text another moved one
        shares, is skipped: git pairs such files in no meaningful order.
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
        return "file move"

    def decisions(self, *, changes: PullRequestChanges) -> RenameDecisions:
        base, head = CommitModules.from_trees(trees=changes.commits.trees)
        initializer_texts = Counter(
            change.texts.base
            for change in changes.files
            if change.is_moved
            and change.paths.old.name == PythonFileName.PACKAGE_INITIALIZER
        )
        renames: list[Rename] = []
        for change in changes.files:
            if not change.is_moved or {path.suffix for path in change.paths} != {
                FileSuffix.PYTHON
            }:
                continue
            if change.path.name == PythonFileName.PACKAGE_INITIALIZER and (
                not change.texts.base.strip()
                or initializer_texts[change.texts.base] > 1
            ):
                continue
            old = base.module_path(path=change.paths.old)
            new = head.module_path(path=change.path)
            if (
                old != new
                and DOTTED_NAME_SEPARATOR in old
                and not head.tree.mentions(word=old)
                and not base.tree.mentions(word=new)
            ):
                renames.append(
                    Rename(identifiers=OldAndNew(old=old, new=new), found_by=self)
                )
        return RenameDecisions(
            accepted=tuple(sorted(renames, key=lambda rename: rename.identifiers.old))
        )
