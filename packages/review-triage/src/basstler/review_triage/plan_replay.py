"""
Proving a file's change mechanical by replaying, on the pull request's base, the code
modification plans its commits record.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path, PurePosixPath

from basstler.code_modification.source_tree import SourceTree
from basstler.git.command_options import GitOption
from basstler.git.commands import GitSubcommand
from basstler.git.commit_range import CommitRange, FileVersions
from basstler.review_triage.comparison import ChangeKind
from basstler.review_triage.recorded_plans import PlanRecord, RecordedPlan

# %% what replaying a plan changes

ReplayedPlanChange = ChangeKind(
    "ReplayedPlanChange",
    [(plan.name, f"{plan.recorded_name} plan replayed") for plan in RecordedPlan],
    module=__name__,
)
"""
The change replaying each :class:`RecordedPlan` makes, a member named after the plan.
"""

# %% the replay


@dataclass(frozen=True, kw_only=True)
class PlanReplay:
    """
    The tree a pull request's triaged changes start from, once the plans its commits
    record are replayed on it.
    """

    replayed: SourceTree = field(default_factory=lambda: SourceTree(files={}))
    """
    The base tree with every plan applied, oldest commit's first.
    """

    plans_by_path: Mapping[Path, frozenset[RecordedPlan]] = field(default_factory=dict)
    """
    The plans whose replay changed each file, by its path.
    """

    head_paths: frozenset[PurePosixPath] = frozenset()
    """
    The path of every file the pull request's head commit holds.
    """

    @classmethod
    def from_records(
        cls, *, records: tuple[PlanRecord, ...], commits: CommitRange
    ) -> PlanReplay:
        """
        :param records: Plans commits applied.
        :param commits: The triaged commits.
        :return: The replay of the plans of *records* whose commit is one of
            *commits*, empty when none is.
        """
        triaged = commits.git.run(
            GitSubcommand.REVISION_LIST,
            GitOption.REVERSE,
            f"{commits.base_commit.object_hash}..{commits.head_commit.object_hash}",
        ).splitlines()
        resolved = {
            record: commits.git.commit_or_none(reference=f"{record.commit}^{{commit}}")
            for record in records
        }
        replayed_records = sorted(
            (record for record in records if resolved[record] in triaged),
            key=lambda record: triaged.index(resolved[record]),
        )
        if not replayed_records:
            return cls()
        tree = SourceTree.from_commit(tree=commits.base_tree)
        plans_by_path: dict[Path, frozenset[RecordedPlan]] = {}
        for record in replayed_records:
            replayed = record.plan.builder.build(target=tree).apply(target=tree).result
            for path in tree.changed_paths(changed=replayed):
                plans_by_path[path] = plans_by_path.get(path, frozenset()) | {
                    record.plan
                }
            tree = replayed
        return cls(
            replayed=tree,
            plans_by_path=plans_by_path,
            head_paths=commits.head_tree.file_paths,
        )

    def plans_changing(self, *, change: FileVersions) -> frozenset[RecordedPlan]:
        """
        :param change: A file the pull request changes.
        :return: The plans whose replay changed the file at its path or at the path it
            was moved from.
        """
        paths = [Path(change.path)]
        if change.previous_path is not None:
            paths.append(Path(change.previous_path))
        return frozenset().union(
            *(self.plans_by_path.get(path, frozenset()) for path in paths)
        )

    def reproduces_deletion(self, *, change: FileVersions) -> bool:
        """
        :param change: A file a replayed plan changed.
        :return: Whether neither the replayed tree nor the head commit holds the file.
        """
        return (
            Path(change.path) not in self.replayed.files
            and change.path not in self.head_paths
        )

    def replayed_version(self, *, change: FileVersions) -> FileVersions:
        """
        :param change: A text file a replayed plan changed.
        :return: The file's change from the replayed tree to the head, at its head path.
        """
        content = self.replayed.files.get(Path(change.path))
        return replace(
            change,
            previous_path=None,
            base_text=None
            if content is None
            else FileVersions.decoded_text(content=content),
        )
