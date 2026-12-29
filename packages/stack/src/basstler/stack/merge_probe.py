"""
Whether one branch of a remote merges into another, decided by git from a fresh fetch.

The answer never depends on a hosted service's lazily computed mergeable state: the same
two commits always give the same verdict and the same conflicting paths.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Annotated

from pydantic import TypeAdapter

from basstler.exit_codes import StackExitCode
from basstler.git_vocabulary.option import GitOption
from basstler.git.commands import GitCommandRunner
from basstler.git.commit import GitCommit
from basstler.git.revision import UnresolvedRevision
from basstler.git.trial_merge import TrialMerge
from basstler.git_vocabulary.reference import ReferenceNamespace
from basstler.git_vocabulary.subcommand import RemoteSubcommand
from basstler.github.wire_form import CommitObjectHash
from basstler.stack.exceptions import SharedHistoryIncomplete
from basstler.stack.report import MergeVerdict
from basstler.standard_streams import StandardStreamHandler

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its command prints through.
"""

# %% where the probed branches are kept


class ProbedReference(StrEnum):
    """
    Where a probe keeps the two branches it fetched, so it never moves a remote-tracking
    branch or ``FETCH_HEAD``.
    """

    BASE = "refs/basstler/merge-probe/base"
    """
    The branch merged into.
    """

    HEAD = "refs/basstler/merge-probe/head"
    """
    The branch merged.
    """


# %% the verdict


@dataclass(frozen=True, kw_only=True)
class MergeProbeResult:
    """
    What merging one fetched branch into another gives.
    """

    base_location: str
    """
    The remote name or URL the base branch was fetched from.
    """

    base_commit: Annotated[GitCommit, CommitObjectHash()]
    """
    The commit the base branch pointed at when it was fetched.
    """

    head_commit: Annotated[GitCommit, CommitObjectHash()]
    """
    The commit the head branch pointed at when it was fetched.
    """

    verdict: MergeVerdict
    """
    Whether the merge is clean.
    """

    conflicting_paths: tuple[str, ...]
    """
    Every path the merge conflicts in, sorted; empty when it is clean.
    """

    @property
    def exit_code(self) -> StackExitCode:
        """
        :return: The status the command ends with for this verdict.
        """
        if self.verdict is MergeVerdict.CLEAN:
            return StackExitCode.SUCCESS
        return StackExitCode.MERGE_CONFLICTS

    def print_report(self) -> None:
        """
        Print the result as one JSON object, and describe a conflict on stderr.
        """
        logger.info(
            json.dumps(
                TypeAdapter(type(self)).dump_python(self, mode="json"), sort_keys=True
            )
        )
        if self.verdict is MergeVerdict.CLEAN:
            return
        logger.error(
            "%s: commit %s does not merge cleanly into %s's commit %s; it conflicts "
            "in %s",
            self.exit_code.name_for_a_caller,
            self.head_commit,
            self.base_location,
            self.base_commit,
            ", ".join(self.conflicting_paths),
        )


# %% the probe


@dataclass(frozen=True, kw_only=True)
class MergeProbe:
    """
    A merge of one branch of a remote into another, run without touching any branch or
    the working tree.
    """

    head_location: str
    """
    The remote name or URL the head branch is fetched from.
    """

    base_location: str
    """
    The remote name or URL the base branch is fetched from.
    """

    base: str
    """
    The branch merged into, such as a pull request's base.
    """

    head: str
    """
    The branch merged, such as a pull request's head.
    """

    def run(self, *, working_directory: Path) -> MergeProbeResult:
        """
        Fetch both branches and merge them. A shallow checkout that may lack the last
        commit both branches share is given the whole history first.

        :param working_directory: The checkout to fetch into.
        :return: The verdict on the commits just fetched.
        :raises GitCommandFailed: If either branch cannot be fetched, or git cannot
            merge them for a reason other than a conflict.
        :raises SharedHistoryIncomplete: If the last commit they share may be missing
            even then.
        """
        git = GitCommandRunner(working_directory=working_directory)
        self.fetch_branches(git=git)
        if git.may_miss_a_common_commit(
            first=UnresolvedRevision(expression=ProbedReference.BASE),
            second=UnresolvedRevision(expression=ProbedReference.HEAD),
        ):
            self.fetch_branches(GitOption.WHOLE_HISTORY, git=git)
            if git.may_miss_a_common_commit(
                first=UnresolvedRevision(expression=ProbedReference.BASE),
                second=UnresolvedRevision(expression=ProbedReference.HEAD),
            ):
                raise SharedHistoryIncomplete(base=self.base, head=self.head)
        merge = TrialMerge(
            git=git,
            base=UnresolvedRevision(expression=ProbedReference.BASE),
            head=UnresolvedRevision(expression=ProbedReference.HEAD),
        ).result()
        return MergeProbeResult(
            base_location=self.base_location,
            base_commit=git.commit_at(
                revision=UnresolvedRevision(expression=ProbedReference.BASE)
            ),
            head_commit=git.commit_at(
                revision=UnresolvedRevision(expression=ProbedReference.HEAD)
            ),
            verdict=MergeVerdict.CLEAN if merge.is_clean else MergeVerdict.CONFLICTS,
            conflicting_paths=merge.conflicting_paths,
        )

    def fetch_branches(self, *options: GitOption, git: GitCommandRunner) -> None:
        """
        Fetch both branches to where the probe keeps them.

        :param options: Options for each fetch, beside the ones every probe passes.
        :param git: The checkout to fetch into.
        :raises GitCommandFailed: If either branch cannot be fetched.
        """
        for location, branch, reference in (
            (self.base_location, self.base, ProbedReference.BASE),
            (self.head_location, self.head, ProbedReference.HEAD),
        ):
            git.run(
                RemoteSubcommand.FETCH,
                GitOption.QUIET,
                GitOption.NO_WRITE_FETCH_HEAD,
                *options,
                GitOption.END_OF_OPTIONS,
                location,
                f"+{ReferenceNamespace.BRANCHES}/{branch}:{reference}",
            )
