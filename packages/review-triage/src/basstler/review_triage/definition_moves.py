"""
Finding the definitions a pull request moves from one module to another, as renames of
their dotted paths, and judging the modules they move between.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass

from basstler.class_property import classproperty
from basstler.review_triage.commit_tree import CommitModules
from basstler.review_triage.comparison import FileVersions
from basstler.github.pull_request_changes import PullRequestChanges
from basstler.review_triage.python_source import PythonSource
from basstler.review_triage.rename_sources import RenameSource
from basstler.review_triage.renames import (
    DOTTED_NAME_SEPARATOR,
    Rename,
    RenameDecisions,
)
from basstler.locations import FileSuffix

# %% detection


@dataclass(frozen=True, kw_only=True)
class DefinitionMoveDetection(RenameSource):
    """
    Detects a top-level definition that leaves a module the head commit keeps and is
    added to exactly one other module, as a rename of its dotted path.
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
        return "definition move"

    def decisions(self, *, changes: PullRequestChanges) -> RenameDecisions:
        base = CommitModules(tree=changes.commits.base_tree)
        head = CommitModules(tree=changes.commits.head_tree)
        modules = [
            change
            for change in changes.files
            if change.path.suffix == FileSuffix.PYTHON
            and PythonSource.every_version_parses(change=change)
        ]
        gained: dict[str, list[str]] = {}
        for change in modules:
            for name in self.added_names(change=change):
                gained.setdefault(name, []).append(head.module_path(path=change.path))
        renames = [
            Rename(
                old=f"{old_module}.{name}",
                new=f"{new_modules[0]}.{name}",
                found_by=self,
            )
            for change in modules
            for old_module, name in self.removed_names(change=change, base=base)
            if len(new_modules := gained.get(name, [])) == 1
            and DOTTED_NAME_SEPARATOR in old_module
        ]
        return RenameDecisions(
            accepted=tuple(sorted(renames, key=lambda rename: rename.old))
        )

    @staticmethod
    def added_names(*, change: FileVersions) -> frozenset[str]:
        """
        :param change: A changed module.
        :return: The names its head version defines and its base version did not.
        """
        if change.head_text is None:
            return frozenset()
        head_names = PythonSource(text=change.head_text).defined_names
        if change.base_text is None:
            return head_names
        return head_names - PythonSource(text=change.base_text).defined_names

    @staticmethod
    def removed_names(
        *, change: FileVersions, base: CommitModules
    ) -> Iterator[tuple[str, str]]:
        """
        :param change: A changed module.
        :param base: The base commit.
        :return: The module's dotted path in the base commit with each name its base
            version defines and its head version no longer does.
        """
        if change.base_text is None or change.head_text is None:
            return
        module = base.module_path(path=change.previous_path or change.path)
        removed = (
            PythonSource(text=change.base_text).defined_names
            - PythonSource(text=change.head_text).defined_names
        )
        for name in sorted(removed):
            yield module, name
