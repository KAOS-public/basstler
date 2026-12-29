"""
The git checkout the stack commands run in, asked through plain ``git``.
"""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING

from basstler.exceptions import UnresolvableReferenceError
from basstler.git.command_options import GitOption
from basstler.git.commands import GitCommandRunner
from basstler.git.revision import UnresolvedRevision
from basstler.stack.exceptions import HistoryCutOff

if TYPE_CHECKING:
    from basstler.stack.settings import Configuration

# %% git vocabulary


class GitArgument(StrEnum):
    """
    The git executable, subcommands and reference namespaces the stack commands use.
    """

    GIT = "git"
    """
    The git executable itself.
    """

    REMOTE = "remote"
    """
    Lists the remotes, or with :attr:`GET_URL` reads one's URL.
    """

    GET_URL = "get-url"
    """
    The :attr:`REMOTE` subcommand reading a remote's fetch URL.
    """

    REVISION_LIST = "rev-list"
    """
    Lists the commits in a revision range.
    """

    FETCH = "fetch"
    """
    Updates references from a remote.
    """

    REVISION_PARSE = "rev-parse"
    """
    Resolves a name to the object it stands for.
    """

    MERGE_BASE = "merge-base"
    """
    Answers questions about two commits' common history.
    """

    MERGE_TREE = "merge-tree"
    """
    Merges two commits without touching the work tree.
    """

    BRANCH = "branch"
    """
    Reports on local branches.
    """

    FOR_EACH_REFERENCE = "for-each-ref"
    """
    Lists references, optionally only those a commit contains.
    """

    REMOTE_REFERENCES = "refs/remotes"
    """
    The namespace holding every remote's tracking references.
    """

    LIST_REMOTE = "ls-remote"
    """
    Lists the references a remote has, without fetching anything.
    """

    BRANCH_REFERENCES = "refs/heads"
    """
    The namespace holding every branch's reference.
    """


# %% what a refresh found


@dataclass(frozen=True, kw_only=True)
class ForkRefresh:
    """
    What refreshing the fork's references left out.
    """

    missing_branches: tuple[str, ...] = ()
    """
    The branches the board names that the fork does not have, so their state is unknown.
    """


# %% the checkout


@dataclass(frozen=True, kw_only=True)
class CurrentCheckout:
    """
    The git checkout the command runs in.
    """

    @staticmethod
    def run(*arguments: str) -> subprocess.CompletedProcess[str]:
        """
        Run a git command in the working directory, capturing its output.

        :param arguments: The git subcommand and its arguments.
        :return: The finished command.
        """
        return subprocess.run(
            [GitArgument.GIT, *arguments],
            capture_output=True,
            encoding="utf-8",
            cwd=Path.cwd(),
        )

    @classmethod
    def output(cls, *arguments: str) -> str:
        """
        :param arguments: The git subcommand and its arguments.
        :return: The command's stripped stdout, empty when it failed.
        """
        return cls.run(*arguments).stdout.strip()

    @classmethod
    def succeeds(cls, *arguments: str) -> bool:
        """
        :param arguments: The git subcommand and its arguments.
        :return: Whether the command exited successfully.
        """
        return cls.run(*arguments).returncode == 0

    @classmethod
    def remote_urls(cls) -> dict[str, str]:
        """
        :return: Every remote in this checkout, mapped to its fetch URL.
        """
        listed = cls.output(GitArgument.REMOTE).splitlines()
        return {
            name: cls.output(GitArgument.REMOTE, GitArgument.GET_URL, name)
            for name in listed
            if name
        }

    @classmethod
    def commit_count(cls, *, revision_range: str) -> int | None:
        """
        :param revision_range: A git revision-range expression.
        :return: The number of commits in it, or ``None`` if a reference is missing.
        """
        counted = cls.output(GitArgument.REVISION_LIST, GitOption.COUNT, revision_range)
        return int(counted) if counted.isdigit() else None

    @classmethod
    def fetch(cls, *, configuration: Configuration, branches: list[str]) -> ForkRefresh:
        """
        Refresh the references the stack names, so drift and landed branches are current.

        A branch the fork does not have is left out, so it cannot stop the others being
        fetched. A shallow clone is given their whole history, without which a branch
        contained in another may read as not contained.

        :param configuration: The static configuration.
        :param branches: The fork branch names to fetch.
        :return: The branches the fork does not have, in the order given.
        :raises GitCommandFailed: If a remote cannot be read or a fetch fails.
        :raises HistoryCutOff: If a remote lacks part of the history too.
        """
        git = GitCommandRunner(working_directory=Path.cwd())
        published = cls.published_branches(
            git=git, remote=configuration.fork_remote, branches=branches
        )
        references = (
            configuration.upstream_base_reference,
            *(configuration.reference_on_fork(name=branch) for branch in published),
        )
        cls._fetch_branches(git=git, configuration=configuration, branches=published)
        if git.cut_off_commits(*references):
            cls._fetch_branches(
                GitOption.WHOLE_HISTORY,
                git=git,
                configuration=configuration,
                branches=published,
            )
            if git.cut_off_commits(*references):
                raise HistoryCutOff(
                    references=tuple(
                        str(reference)
                        for reference in references
                        if git.cut_off_commits(reference)
                    )
                )
        return ForkRefresh(
            missing_branches=tuple(
                branch for branch in branches if branch not in published
            )
        )

    @staticmethod
    def _fetch_branches(
        *options: GitOption,
        git: GitCommandRunner,
        configuration: Configuration,
        branches: list[str],
    ) -> None:
        """
        Fetch the upstream base and branches of the fork into their tracking references.

        :param options: What else git is told about each fetch.
        :param git: The checkout to fetch into.
        :param configuration: The static configuration.
        :param branches: Branches the fork has.
        :raises GitCommandFailed: If a fetch fails.
        """
        git.fetch_branch(
            location=configuration.upstream_location,
            branch=configuration.upstream_base,
            tracking_remote=configuration.upstream_remote,
            options=options,
        ).raise_if_failed()
        if branches:
            git.fetch_tracked_branches(
                *branches, remote=configuration.fork_remote, options=options
            )

    @classmethod
    def published_branches(
        cls, *, git: GitCommandRunner, remote: str, branches: list[str]
    ) -> list[str]:
        """
        :param git: The runner to ask through.
        :param remote: The remote to ask.
        :param branches: Branch names.
        :return: The ones the remote has, in the order given.
        :raises GitCommandFailed: If the remote cannot be read.
        """
        if not branches:
            return []
        listing = (
            git.attempt(
                GitArgument.LIST_REMOTE,
                GitOption.HEADS,
                GitOption.END_OF_OPTIONS,
                remote,
                *(f"{GitArgument.BRANCH_REFERENCES}/{branch}" for branch in branches),
            )
            .raise_if_failed()
            .output
        )
        published = {line.split("\t", maxsplit=1)[1] for line in listing.splitlines()}
        return [
            branch
            for branch in branches
            if f"{GitArgument.BRANCH_REFERENCES}/{branch}" in published
        ]

    @classmethod
    def containment_predicate(
        cls, *, configuration: Configuration
    ) -> Callable[[str, str], bool]:
        """
        :param configuration: The resolved configuration naming the fork remote.
        :return: A predicate testing whether one fork branch's commits are contained in
            another's, which refuses a branch whose reference does not resolve rather
            than answering for it.
        """

        def is_contained_by(candidate: str, container: str) -> bool:
            """
            :return: Whether *candidate*'s tip on the fork is an ancestor of
            *container*'s.
            """
            return cls.succeeds(
                GitArgument.MERGE_BASE,
                GitOption.IS_ANCESTOR,
                str(
                    cls.resolved_on_fork(configuration=configuration, branch=candidate)
                ),
                str(
                    cls.resolved_on_fork(configuration=configuration, branch=container)
                ),
            )

        return is_contained_by

    @classmethod
    def missing_references(cls, *references: UnresolvedRevision) -> list[str]:
        """
        :param references: References to look up.
        :return: The ones that name no commit here, in the order given.
        """
        return [
            str(reference)
            for reference in references
            if not cls.succeeds(
                GitArgument.REVISION_PARSE,
                GitOption.VERIFY,
                GitOption.QUIET,
                f"{reference}^{{commit}}",
            )
        ]

    @classmethod
    def resolved_on_fork(
        cls, *, configuration: Configuration, branch: str
    ) -> UnresolvedRevision:
        """
        :param configuration: The resolved configuration naming the fork remote.
        :param branch: A fork branch name.
        :return: The reference to the fork's copy of it, once known to name a commit.
        :raises UnresolvableReferenceError: If it names none here.
        """
        reference = configuration.reference_on_fork(name=branch)
        if cls.missing_references(reference):
            raise UnresolvableReferenceError(reference=str(reference))
        return reference


# %% which fork branches have landed upstream


@dataclass(frozen=True, kw_only=True)
class LandedBranches:
    """
    The fork branches the upstream base contained when this snapshot was taken.
    """

    configuration: Configuration
    """
    The resolved configuration naming the fork remote and the upstream base.
    """

    landed_references: frozenset[str]
    """
    The full names of the fork's tracking references the upstream base contained.
    """

    @classmethod
    def from_checkout(cls, *, configuration: Configuration) -> LandedBranches:
        """
        :param configuration: The resolved configuration naming the fork remote and the
            upstream base.
        :return: The fork branches the current checkout's upstream base contains now.
        :raises GitCommandFailed: If the question cannot be answered, such as when the
            upstream base was never fetched, so it is never read as none having landed.
        """
        listed = GitCommandRunner(working_directory=Path.cwd()).run(
            GitArgument.FOR_EACH_REFERENCE,
            f"{GitOption.MERGED}={configuration.upstream_remote}/{configuration.upstream_base}",
            GitOption.REFERENCE_NAME_FORMAT,
            f"{GitArgument.REMOTE_REFERENCES}/{configuration.fork_remote}/",
        )
        return cls(
            configuration=configuration,
            landed_references=frozenset(listed.splitlines()),
        )

    def contains(self, *, name: str) -> bool:
        """
        :param name: A fork branch name.
        :return: Whether the upstream base contained the fork's copy of it.
        """
        return (
            f"{GitArgument.REMOTE_REFERENCES}/{self.configuration.reference_on_fork(name=name)}"
            in self.landed_references
        )
