"""
Whether one branch of a remote merges into another, decided by git from a fresh fetch.

The answer never depends on a hosted service's lazily computed mergeable state: the same
two commits always give the same verdict and the same conflicting paths.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from enum import StrEnum
from pathlib import Path

from basstler.exit_codes import StackExitCode
from basstler.git.command_options import GitOption
from basstler.git.commands import (
    GitCommandFailed,
    GitCommandRunner,
    GitMergeTreeExitCode,
    GitOutputMarker,
)
from basstler.stack.checkout import GitArgument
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

    base_commit: str
    """
    The commit the base branch pointed at when it was fetched.
    """

    head_commit: str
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
        logger.info(json.dumps(asdict(self), sort_keys=True))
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
            first=ProbedReference.BASE, second=ProbedReference.HEAD
        ):
            self.fetch_branches(GitOption.WHOLE_HISTORY, git=git)
            if git.may_miss_a_common_commit(
                first=ProbedReference.BASE, second=ProbedReference.HEAD
            ):
                raise SharedHistoryIncomplete(base=self.base, head=self.head)
        merge = git.attempt(
            GitArgument.MERGE_TREE,
            GitOption.WRITE_TREE,
            GitOption.NAME_ONLY,
            GitOption.NO_MESSAGES,
            GitOption.NUL_TERMINATED,
            ProbedReference.BASE,
            ProbedReference.HEAD,
        )
        if merge.exit_status not in set(GitMergeTreeExitCode):
            raise GitCommandFailed(
                status=merge.exit_status,
                detail=merge.error_output,
                arguments=merge.arguments,
            )
        clean = merge.exit_status == GitMergeTreeExitCode.SUCCESS
        _, *conflicting = merge.output.split(GitOutputMarker.PATH_TERMINATOR)
        return MergeProbeResult(
            base_location=self.base_location,
            base_commit=git.run(GitArgument.REVISION_PARSE, ProbedReference.BASE),
            head_commit=git.run(GitArgument.REVISION_PARSE, ProbedReference.HEAD),
            verdict=MergeVerdict.CLEAN if clean else MergeVerdict.CONFLICTS,
            conflicting_paths=tuple(sorted({path for path in conflicting if path})),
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
                GitArgument.FETCH,
                GitOption.QUIET,
                GitOption.NO_WRITE_FETCH_HEAD,
                *options,
                GitOption.END_OF_OPTIONS,
                location,
                f"+refs/heads/{branch}:{reference}",
            )
