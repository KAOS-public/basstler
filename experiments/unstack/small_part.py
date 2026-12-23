"""
Ask how much of each own change is left out when only what stands alone is kept.

Usage: ``python small_part.py CLONE HALF``. Prints one JSON object for each change and
commit it is put on; ``data/small_parts.jsonl`` holds those of both halves.
"""

from __future__ import annotations

import json
import sys
import tempfile
from collections.abc import Collection
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path, PurePosixPath

from cases import Half, Question, RecordedCases

from basstler.git.command_options import GitOption
from basstler.git.commands import GitCommandRunner
from basstler.git.commit import GitCommit
from basstler.git.environment import GitVariable
from basstler.unstack.placement import Placement
from basstler.unstack.used_names import CommitUses

LARGEST_SHARE = 0.2
"""
The share of the changed lines that may be left out for the rest to count as standing.
"""


@dataclass(frozen=True, kw_only=True)
class PartialPlacement:
    """
    One own change put on a commit without the files that are in its way.
    """

    alone: Placement
    """
    The change on the commit, with every file.
    """

    scratch: Path
    """
    An empty directory, in which git writes the list of files of the result.
    """

    @cached_property
    def commit(self) -> GitCommit:
        """
        The commit holding the rest of the change.
        """
        return self._commit_without(paths=self.left_out)

    @cached_property
    def left_out(self) -> frozenset[PurePosixPath]:
        """
        The files in conflict, and those using what is missing once these are left out,
        until nothing is missing or more than :data:`LARGEST_SHARE` is left out.
        """
        conflict = self.alone.conflict
        left_out = frozenset(() if conflict is None else conflict.paths)
        while self.share_of(paths=left_out) <= LARGEST_SHARE:
            users = self._paths_missing_something(left_out=left_out)
            if users <= left_out:
                break
            left_out |= users
        return left_out

    def share_of(self, *, paths: Collection[PurePosixPath]) -> float:
        """
        :param paths: Files.
        :return: The share of the changed lines they hold.
        """
        own_change = self.alone.change.own_change
        held = sum(
            change.changed_lines
            for change in own_change.changed_files
            if change.path in paths or change.previous_path in paths
        )
        return held / own_change.line_count

    def _paths_missing_something(
        self, *, left_out: Collection[PurePosixPath]
    ) -> frozenset[PurePosixPath]:
        """
        :param left_out: The files left out.
        :return: The changed files that use something the result lacks.
        """
        own_change = self.alone.change.own_change
        uses_of = self.alone.reader.uses_of
        result = uses_of(commit=self._commit_without(paths=left_out))
        branch = uses_of(commit=own_change.head_commit)
        lacked_already = self._target.undeclared_among(known=branch)
        lacking = result.undeclared_among(known=branch) | result.undeclared_among(
            known=self._target
        )
        return own_change.paths & {
            path
            for use, paths in lacking.items()
            if use not in lacked_already
            for path in paths
        }

    @cached_property
    def _target(self) -> CommitUses:
        """
        What the commit it is put on declares and uses.
        """
        return self.alone.reader.uses_of(commit=self.alone.target)

    def _commit_without(self, *, paths: Collection[PurePosixPath]) -> GitCommit:
        """
        :param paths: The files left out.
        :return: The change on the commit, with those files as the commit has them.
        """
        git = self.alone.change.own_change.git
        target = self.alone.target
        environment = {
            GitVariable.INDEX_FILE: (self.scratch / "index").as_posix(),
            "GIT_WORK_TREE": self.scratch.as_posix(),
        }
        git.run("read-tree", self.alone.commit.object_hash, environment=environment)
        kept = {file.path: file.blob for file in self._target.files}
        for path in paths:
            words = (
                ("--add", "--cacheinfo", f"100644,{kept[path]},{path.as_posix()}")
                if path in kept
                else ("--force-remove", path.as_posix())
            )
            git.run("update-index", *words, environment=environment)
        tree = git.run("write-tree", environment=environment)
        return GitCommit(
            object_hash=git.run(
                "commit-tree",
                tree,
                GitOption.PARENT,
                target.object_hash,
                GitOption.MESSAGE,
                "Put part of a change on another commit",
            )
        )


def main() -> None:
    """
    Answer for one half, on the default branch and at the start of the stacks.
    """
    clone, half = sys.argv[1:]
    cases = RecordedCases(clone=GitCommandRunner(working_directory=Path(clone)))
    with tempfile.TemporaryDirectory() as directory:
        for question in (Question.MAIN, Question.START):
            for case in cases.of_question(question=question):
                if case.half is not Half(half):
                    continue
                partial = PartialPlacement(
                    alone=cases.alone(case=case), scratch=Path(directory)
                )
                answer = {
                    "question": question,
                    "half": half,
                    "number": case.change.number,
                    "left_out": sorted(path.as_posix() for path in partial.left_out),
                    "share": round(partial.share_of(paths=partial.left_out), 3),
                }
                print(json.dumps(answer), flush=True)


if __name__ == "__main__":
    main()
