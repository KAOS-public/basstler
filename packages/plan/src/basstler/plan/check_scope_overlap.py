#!/usr/bin/env python3
"""
Answer the two mechanical questions in ``scope-decision.md``: which paths a piece of
work touches are absent from the base branch, and which unlanded branches touch them.
Prints one line of JSON::

    {"paths_absent_from_base": ["<path>", ...],
     "candidates": [{"label": "<label>", "branch": "<branch>",
                     "shared_paths": ["<path>", ...],
                     "changed_paths": ["<path>", ...]}, ...]}
"""

from __future__ import annotations

import json
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path, PurePosixPath
from typing import Annotated, Any

from cyclopts import App, Parameter

from basstler.bash import LocatedProgram
from basstler.class_property import classproperty
from basstler.exit_codes import CommandFailure, ExitCode, ScopeOverlapExitCode
from basstler.git.commands import GitCommandRunner, GitOutputMarker
from basstler.git.revision import UnresolvedRevision
from basstler.git_vocabulary.subcommand import GitSubcommand
from basstler.standard_streams import StandardStreamHandler
from basstler.git_vocabulary.option import GitOption

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its command prints through.
"""


class ReportKey(StrEnum):
    """
    The keys of the JSON document this script prints.

    Named here so the reader that consumes the report and the code that builds it cannot
    drift apart, and so a caller never spells one out as a bare string.
    """

    PATHS_ABSENT_FROM_BASE = "paths_absent_from_base"
    """
    The requested paths the base branch doesn't contain yet.
    """

    CANDIDATES = "candidates"
    """
    One overlap entry per requested candidate branch.
    """

    LABEL = "label"
    """
    How a candidate was named on the command line.
    """

    BRANCH = "branch"
    """
    The candidate's branch name.
    """

    SHARED_PATHS = "shared_paths"
    """
    The requested paths a candidate already changes.
    """

    CHANGED_PATHS = "changed_paths"
    """
    Every path a candidate changes, for comparing by purpose.
    """


@dataclass(kw_only=True)
class UnknownBranchError(CommandFailure, ValueError):
    """
    Raised when a requested base or candidate branch doesn't resolve in the repository.
    """

    @classproperty
    def exit_code(cls) -> ScopeOverlapExitCode:
        """:return: The status this kind of error ends a command with."""
        return ScopeOverlapExitCode.UNREADABLE_INPUT

    git_command: str
    """
    The git command that failed.
    """
    result_stderr: str
    """
    The git error message.
    """

    def __str__(self) -> str:
        """:return: The git command that failed and what it printed."""
        return f"git {self.git_command} failed: {self.result_stderr}"


@dataclass(kw_only=True)
class MalformedCandidateError(CommandFailure, ValueError):
    """
    Raised when a ``--candidate`` argument isn't in ``<label>=<branch>`` form.
    """

    @classproperty
    def exit_code(cls) -> ScopeOverlapExitCode:
        """:return: The status this kind of error ends a command with."""
        return ScopeOverlapExitCode.UNREADABLE_INPUT

    expected_candidate: str
    """
    The expected format.
    """
    wrong_candidate: str
    """
    The argument that failed to parse.
    """

    def __str__(self) -> str:
        """:return: The form a candidate takes, beside the candidate given."""
        return f"expected {self.expected_candidate!r}, got {self.wrong_candidate!r}"


# %% inputs and results


@dataclass(frozen=True, kw_only=True)
class Candidate:
    """
    An unlanded branch the work might already belong to.
    """

    label: str
    """
    How the candidate is named back to the reader, typically a plan item id or pull
    request title.
    """

    branch: str
    """
    The branch to compare against.
    """

    @classproperty
    def separator(cls) -> str:
        """
        Separates a ``--candidate`` argument's label from its branch name.
        """
        return "="

    @classmethod
    def parse(cls, *, argument: str) -> Candidate:
        """
        Build a candidate from a ``<label>=<branch>`` command line argument.

        :param argument: The raw argument value.
        :raises MalformedCandidateError: If the separator is missing or either side is
            empty.
        :return: The parsed candidate.
        """
        label, separator, branch = argument.partition(cls.separator)
        if not separator or not label.strip() or not branch.strip():
            raise MalformedCandidateError(
                expected_candidate=f"'<label>{cls.separator}<branch>'",
                wrong_candidate=argument,
            )
        return cls(label=label.strip(), branch=branch.strip())


@dataclass(frozen=True, kw_only=True)
class CandidateOverlap:
    """
    What one candidate branch changes, and how much of that the work would touch too.
    """

    candidate: Candidate
    """
    The branch this overlap was computed for.
    """

    shared_paths: list[str]
    """
    The files this candidate changes that the requested paths cover.
    """

    changed_paths: list[str]
    """
    Every path this candidate changes, relative to its merge base with the base branch.
    """

    def to_json(self) -> dict[str, Any]:
        """
        Render the overlap in the output shape documented in the module docstring.
        """
        return {
            ReportKey.LABEL: self.candidate.label,
            ReportKey.BRANCH: self.candidate.branch,
            ReportKey.SHARED_PATHS: self.shared_paths,
            ReportKey.CHANGED_PATHS: self.changed_paths,
        }


@dataclass(frozen=True, kw_only=True)
class RequestedPath:
    """
    A path the work touches: one file, or a directory with every file below it.
    """

    path: str
    """
    The path as requested, relative to the repository root.
    """

    def covers(self, *, file: str) -> bool:
        """
        :param file: A file's path, relative to the repository root.
        :return: Whether the file is this path or lies below it.
        """
        return PurePosixPath(file).is_relative_to(self.path.rstrip("/"))


@dataclass(frozen=True, kw_only=True)
class ScopeReport:
    """
    The full evidence for one scope decision.
    """

    paths_absent_from_base: list[str]
    """
    The requested paths the base branch doesn't contain yet.
    """

    candidates: list[CandidateOverlap]
    """
    One entry per requested candidate, in the order they were given.
    """

    def to_json(self) -> dict[str, Any]:
        """
        Render the report in the output shape documented in the module docstring.
        """
        return {
            ReportKey.PATHS_ABSENT_FROM_BASE: self.paths_absent_from_base,
            ReportKey.CANDIDATES: [overlap.to_json() for overlap in self.candidates],
        }


# %% git plumbing


def run_git(repository_path: Path, *arguments: str) -> str:
    """
    Run git in *repository_path* and return its standard output.

    :param repository_path: The repository to run in.
    :param arguments: The arguments to pass to git.
    :raises UnknownBranchError: If git reports a revision it cannot resolve.
    :return: Git's standard output, stripped of the trailing newline.
    """
    result = GitCommandRunner(working_directory=repository_path).attempt(
        *arguments, strip_output=False
    )
    if not result.succeeded:
        raise UnknownBranchError(
            git_command=f"git {' '.join(arguments)}",
            result_stderr=result.error_output,
        )
    return result.output.rstrip("\n")


def paths_present_on(
    repository_path: Path, branch: str, paths: Sequence[str]
) -> set[str]:
    """
    Report which of *paths* the given branch's tree already contains.

    :param repository_path: The repository to inspect.
    :param branch: The branch whose tree to look in.
    :param paths: The paths to look for.
    :raises UnknownBranchError: If *branch* doesn't resolve.
    :return: The subset of *paths* that exist there.
    """
    git = GitCommandRunner(working_directory=repository_path)
    commit = git.commit_or_none(revision=UnresolvedRevision(expression=branch))
    if commit is None:
        raise UnknownBranchError(
            git_command=f"{LocatedProgram.GIT} {GitSubcommand.REVISION_PARSE} {GitOption.VERIFY} {branch}",
            result_stderr=f"{branch!r} names no commit",
        )
    found = [file.as_posix() for file in git.paths_at(*paths, revision=commit)]
    return {
        path
        for path in paths
        if any(RequestedPath(path=path).covers(file=file) for file in found)
    }


def changed_paths_since_base(
    repository_path: Path, base_branch: str, branch: str
) -> list[str]:
    """
    List everything *branch* changes relative to its merge base with *base_branch*.

    Using the merge base rather than the base branch's tip keeps commits that landed on
    the base after *branch* forked out of the result.

    :param repository_path: The repository to inspect.
    :param base_branch: The branch the work ultimately targets.
    :param branch: The candidate branch.
    :raises UnknownBranchError: If either branch doesn't resolve.
    :return: The changed paths, in git's own order; a renamed file is both its paths.
    """
    merge_base = run_git(repository_path, GitSubcommand.MERGE_BASE, base_branch, branch)
    listing = run_git(
        repository_path,
        GitSubcommand.DIFF,
        GitOption.NAME_ONLY,
        GitOption.NO_RENAMES,
        GitOption.NUL_TERMINATED,
        f"{merge_base}..{branch}",
    )
    return [path for path in listing.split(GitOutputMarker.PATH_TERMINATOR) if path]


# %% the report


def build_scope_report(
    repository_path: Path,
    base_branch: str,
    paths: Sequence[str],
    candidates: Sequence[Candidate],
) -> ScopeReport:
    """
    Gather the evidence for one scope decision.

    :param repository_path: The repository to inspect.
    :param base_branch: The branch the work ultimately targets.
    :param paths: The paths the work would create or modify.
    :param candidates: The unlanded branches to compare against.
    :raises UnknownBranchError: If the base or any candidate branch doesn't resolve.
    :return: The assembled report.
    """
    present = paths_present_on(repository_path, base_branch, paths)
    requested = [RequestedPath(path=path) for path in paths]
    overlaps = []
    for candidate in candidates:
        changed = changed_paths_since_base(
            repository_path, base_branch, candidate.branch
        )
        overlaps.append(
            CandidateOverlap(
                candidate=candidate,
                shared_paths=[
                    file
                    for file in changed
                    if any(path.covers(file=file) for path in requested)
                ],
                changed_paths=changed,
            )
        )
    return ScopeReport(
        paths_absent_from_base=[path for path in paths if path not in present],
        candidates=overlaps,
    )


class ScopeOverlapOption(StrEnum):
    """
    The options this script's command line takes.
    """

    REPOSITORY = "--repository"
    """
    The repository to inspect.
    """

    BASE = "--base"
    """
    The branch the work ultimately targets.
    """

    PATH = "--path"
    """
    A path the work would create or modify, repeated per path.
    """

    CANDIDATE = "--candidate"
    """
    An unlanded branch to compare against, as ``<label>=<branch>``, repeated per branch.
    """


scope_overlap_app = App(
    name="basstler.plan.check_scope_overlap",
    help="Report which paths the base lacks and which unlanded branches touch them.",
)
"""
This module's command line.
"""


@scope_overlap_app.default
def check(
    *,
    base: Annotated[str, Parameter(name=ScopeOverlapOption.BASE)],
    paths: Annotated[list[str], Parameter(name=ScopeOverlapOption.PATH)],
    candidates: Annotated[
        tuple[str, ...], Parameter(name=ScopeOverlapOption.CANDIDATE)
    ] = (),
    repository: Annotated[Path, Parameter(name=ScopeOverlapOption.REPOSITORY)] = Path(
        "."
    ),
) -> ScopeOverlapExitCode:
    """
    Print the scope report as one line of JSON.

    :param base: The branch the work ultimately targets.
    :param paths: A path the work would create or modify; repeat for each one.
    :param candidates: An unlanded branch to compare against, as
        ``<label>=<branch>``; repeat for each one.
    :param repository: The repository to inspect.
    """
    report = build_scope_report(
        repository,
        base,
        paths,
        [Candidate.parse(argument=candidate) for candidate in candidates],
    )
    logger.info(json.dumps(report.to_json()))
    return ScopeOverlapExitCode.SUCCESS


def main() -> ExitCode:
    """
    Run the command line, ending with the status a refusal carries.

    :return: The process exit code.
    """
    try:
        return scope_overlap_app(sys.argv[1:], result_action="return_value")
    except CommandFailure as error:
        logger.error(f"{error}")
        return error.exit_code


if __name__ == "__main__":
    sys.exit(main())
