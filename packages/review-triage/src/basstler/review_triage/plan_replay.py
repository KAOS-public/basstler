"""
Proving a file's change mechanical by replaying, on the pull request's base, the code
modification plans its commits record.
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from pathlib import Path, PurePosixPath

from basstler.code_modification.source_tree import SourceTree
from basstler.git_option import GitOption
from basstler.git.commit import GitCommit
from basstler.git.commit_range import CommitRange, FileVersions
from basstler.git_subcommand import GitSubcommand
from basstler.old_and_new import OldAndNew
from basstler.review_triage.recorded_plans import PlanRecord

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

    changed_paths: frozenset[Path] = frozenset()
    """
    The path of every file a plan's replay changed.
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
        listing = commits.git.run(
            GitSubcommand.REVISION_LIST,
            GitOption.REVERSE,
            f"{commits.end_commits.base}..{commits.end_commits.head}",
        )
        triaged = [
            GitCommit(object_hash=object_hash) for object_hash in listing.splitlines()
        ]
        resolved = {
            record: commits.git.commit_or_none(revision=record.revision)
            for record in records
        }
        replayed_records = sorted(
            (record for record in records if resolved[record] in triaged),
            key=lambda record: triaged.index(resolved[record]),
        )
        if not replayed_records:
            return cls()
        tree = SourceTree.from_commit(tree=commits.trees.base)
        changed_paths: set[Path] = set()
        for record in replayed_records:
            replayed = record.plan.builder.build(target=tree).apply(target=tree).result
            changed_paths |= tree.changed_paths(changed=replayed)
            tree = replayed
        return cls(
            replayed=tree,
            changed_paths=frozenset(changed_paths),
            head_paths=commits.trees.head.file_paths,
        )

    def changes_file(self, *, change: FileVersions) -> bool:
        """
        :param change: A file the pull request changes.
        :return: Whether replaying the plans changed the file at its path or at the path
            it was moved from.
        """
        return Path(change.path) in self.changed_paths or (
            change.previous_path is not None
            and Path(change.previous_path) in self.changed_paths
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
            texts=replace(
                change.texts,
                base=None
                if content is None
                else FileVersions.decoded_text(content=content),
            ),
        )
