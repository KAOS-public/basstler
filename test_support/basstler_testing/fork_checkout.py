"""
A work clone with bare repositories standing in for its fork and its upstream, so
nothing touches the network.
"""

from __future__ import annotations

import pytest

import shutil
import subprocess
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from basstler.bash import LocatedProgram
from basstler.git.commands import GitCommandRunner
from basstler.git.commit import GitCommit
from basstler.git.revision import UnresolvedRevision
from basstler.git_vocabulary.configuration import GitConfigurationKey
from basstler.git_vocabulary.option import GitOption
from basstler.git_vocabulary.reference import ReferenceNamespace, SymbolicReference
from basstler.git_vocabulary.subcommand import (
    GitSubcommand,
    RemoteAction,
    RemoteSubcommand,
)
from basstler.locations import ProjectLocation

from basstler_testing.constants.paths import DatasetLocation
from basstler_testing.constants.stack import RemoteName
from basstler_testing.scratch_repository import (
    ScratchClone,
    initialize_bare_repository,
)
from basstler.text_file import TextFile

# %% the branch every stack targets


UPSTREAM_BASE = "main"
"""
The branch every stack in these tests ultimately targets.
"""

# %% a real fork checkout to execute against


class GitFileNamingRemotes(StrEnum):
    """
    The files of a clone's git directory that hold its remotes' addresses.
    """

    CONFIGURATION = "config"
    """
    The clone's configuration, naming each remote.
    """

    FETCHED_HEADS = SymbolicReference.FETCH_HEAD.value
    """
    What the last fetch brought, and from where.
    """


@dataclass(kw_only=True)
class ForkCheckout(ScratchClone):
    """
    A work clone plus the bare repositories standing in for its fork and its upstream.

    Bare repositories live at paths ending ``<owner>/<name>.git`` and are addressed as
    ``file://`` URLs, because a remote is matched by the repository its URL names and a
    plain local path deliberately names none.
    """

    fork_path: Path
    """
    The bare repository the fork remote points at.
    """

    upstream_path: Path
    """
    The bare repository the upstream remote points at.
    """

    @classmethod
    def create(cls, *, parent_directory: Path) -> ForkCheckout:
        """
        Build a checkout with both remotes wired up and ``main`` published to each.

        :param parent_directory: Where to put the clone and the bare repositories.
        :return: The new checkout.
        """
        project_root = parent_directory / "project"
        project_root.mkdir(parents=True)
        checkout = cls(
            project_root=project_root,
            fork_path=cls._bare_repository(
                path=parent_directory / "a-fork-owner" / "a-fork.git"
            ),
            upstream_path=cls._bare_repository(
                path=parent_directory / "an-upstream-owner" / "a-project.git"
            ),
        )
        checkout.run_git(GitSubcommand.INITIALIZE, GitOption.QUIET)
        checkout.run_git(
            GitSubcommand.SYMBOLIC_REFERENCE,
            SymbolicReference.HEAD,
            f"{ReferenceNamespace.BRANCHES}/{UPSTREAM_BASE}",
        )
        checkout.run_git(
            GitSubcommand.CONFIGURATION, GitConfigurationKey.USER_NAME, "Scratch Fork"
        )
        checkout.run_git(
            GitSubcommand.CONFIGURATION,
            GitConfigurationKey.USER_EMAIL,
            "scratch-fork@example.com",
        )
        checkout.run_git(
            GitSubcommand.REMOTE,
            RemoteAction.ADD,
            RemoteName.ORIGIN,
            checkout.fork_path.as_uri(),
        )
        checkout.run_git(
            GitSubcommand.REMOTE,
            RemoteAction.ADD,
            RemoteName.UPSTREAM,
            checkout.upstream_path.as_uri(),
        )
        checkout.commit(name="a-file", content="the first line\n")
        checkout.run_git(
            RemoteSubcommand.PUSH, GitOption.QUIET, RemoteName.ORIGIN, UPSTREAM_BASE
        )
        checkout.run_git(
            RemoteSubcommand.PUSH, GitOption.QUIET, RemoteName.UPSTREAM, UPSTREAM_BASE
        )
        checkout.run_git(RemoteSubcommand.FETCH, GitOption.QUIET, RemoteName.ORIGIN)
        checkout.run_git(RemoteSubcommand.FETCH, GitOption.QUIET, RemoteName.UPSTREAM)
        return checkout

    def copy_into(self, *, parent_directory: Path) -> ForkCheckout:
        """
        Copy the checkout with its two bare repositories, which the copy's remotes then
        point at.

        :param parent_directory: Where to put the copies, laid out as :meth:`create`
            lays them out.
        :return: The copy, whose clone git finds unchanged.
        """
        source_directory = self.project_root.parent
        shutil.copytree(source_directory, parent_directory, dirs_exist_ok=True)
        copy = ForkCheckout(
            project_root=parent_directory
            / self.project_root.relative_to(source_directory),
            fork_path=parent_directory / self.fork_path.relative_to(source_directory),
            upstream_path=parent_directory
            / self.upstream_path.relative_to(source_directory),
        )
        for name in GitFileNamingRemotes:
            file = TextFile(path=copy.project_root / ".git" / name)
            file.write(
                text=file.read().replace(
                    source_directory.as_uri(), parent_directory.as_uri()
                )
            )
        # The index records when and where each file was written, which copying changed.
        copy.run_git(GitSubcommand.UPDATE_INDEX, GitOption.REFRESH)
        return copy

    def name_the_upstream(self) -> None:
        """
        Write the project's stack settings naming its upstream, untracked, so checking
        out a branch these tests cut never deletes them.
        """
        destination = self.project_root / ProjectLocation.PROJECT_STACK_CONFIGURATION
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(DatasetLocation.SCRATCH_FORK_STACK_CONFIGURATION, destination)

    @staticmethod
    def _bare_repository(*, path: Path) -> Path:
        """
        :param path: Where to create the bare repository, parents included.
        :return: The same path.
        """
        path.parent.mkdir(parents=True, exist_ok=True)
        return initialize_bare_repository(path)

    def run_git(self, *arguments: str) -> str:
        """
        Run git in the clone, failing the test if it reports an error.

        :param arguments: The arguments to pass to git.
        :return: The command's stripped stdout.
        """
        result = subprocess.run(
            [LocatedProgram.GIT, *arguments],
            cwd=self.project_root,
            capture_output=True,
            encoding="utf-8",
        )
        if result.returncode != 0:
            pytest.fail(result.stderr)
        return result.stdout.strip()

    def commit(self, *, name: str, content: str) -> GitCommit:
        """
        Write a file and commit it on the checked-out branch.

        :param name: The file to write.
        :param content: What to write into it.
        :return: The new commit.
        """
        TextFile(path=self.project_root / name).write(text=content)
        self.run_git(GitSubcommand.ADD, name)
        self.run_git(
            GitSubcommand.COMMIT, GitOption.QUIET, GitOption.MESSAGE, f"write {name}"
        )
        return self.git.commit_at(revision=UnresolvedRevision.head)

    def branch_from(self, *, name: str, start_point: str) -> GitCommit:
        """
        Create a branch with a commit of its own, and publish it to the fork.

        The commit is what makes the branch a stack node rather than another name for
        its start point: a branch containing nothing of its own is an ancestor of the
        upstream base, which the derived stack reads - correctly - as already landed.

        :param name: The branch to create.
        :param start_point: What to start it from.
        :return: The branch's published commit.
        """
        self.run_git(
            GitSubcommand.CHECKOUT,
            GitOption.QUIET,
            GitOption.MOVE_AND_CHECK_OUT,
            name,
            start_point,
        )
        commit = self.commit(
            name=self.own_file(branch=name), content=f"the work on {name}\n"
        )
        self.run_git(
            RemoteSubcommand.PUSH, GitOption.QUIET, RemoteName.ORIGIN, f"{name}:{name}"
        )
        self.run_git(RemoteSubcommand.FETCH, GitOption.QUIET, RemoteName.ORIGIN)
        return commit

    @staticmethod
    def own_file(*, branch: str) -> str:
        """
        :param branch: The branch whose own file is wanted.
        :return: The file :meth:`branch_from` writes to give that branch a commit of its
            own, which is also what a test rewrites to move it. It sits at the top of
            the checkout whatever slashes the branch name has.
        """
        return f"{branch.replace('/', '-')}-file"

    def commit_on(self, *, branch: str, name: str, content: str) -> GitCommit:
        """
        Add a commit to a branch and publish it to the fork.

        :param branch: The branch to commit on.
        :param name: The file to write.
        :param content: What to write into it.
        :return: The branch's new published commit.
        """
        self.run_git(GitSubcommand.CHECKOUT, GitOption.QUIET, branch)
        commit = self.commit(name=name, content=content)
        self.run_git(
            RemoteSubcommand.PUSH,
            GitOption.QUIET,
            RemoteName.ORIGIN,
            f"{branch}:{branch}",
        )
        self.run_git(RemoteSubcommand.FETCH, GitOption.QUIET, RemoteName.ORIGIN)
        return commit

    def published_commit(self, *, remote: str, branch: str) -> GitCommit:
        """
        :param remote: The remote to read from.
        :param branch: The branch to read.
        :return: The commit that branch points at on that remote.
        """
        return self.git.commit_at(
            revision=UnresolvedRevision(expression=f"{remote}/{branch}")
        )

    def published_file(self, *, remote: str, branch: str, name: str) -> str:
        """
        :param remote: The remote to read from.
        :param branch: The branch to read.
        :param name: The file to read out of it.
        :return: That file's contents on that branch.
        """
        return self.run_git(GitSubcommand.SHOW, f"{remote}/{branch}:{name}") + "\n"

    def follow_only_the_base(self) -> None:
        """
        Have a plain fetch of the fork refresh the base alone, as in a clone made with
        ``--single-branch`` or ``--depth``.
        """
        self.run_git(
            GitSubcommand.REMOTE,
            RemoteAction.SET_BRANCHES,
            RemoteName.ORIGIN,
            UPSTREAM_BASE,
        )

    def commit_on_the_fork(self, *, branch: str) -> GitCommit:
        """
        Read a branch from the fork itself rather than from this clone's view of it.

        :param branch: The branch to read.
        :return: The commit the fork has that branch pointing at.
        """
        listed = self.run_git(
            RemoteSubcommand.LIST_REMOTE,
            RemoteName.ORIGIN,
            f"{ReferenceNamespace.BRANCHES}/{branch}",
        )
        return GitCommit(object_hash=listed.split()[0])

    @property
    def git(self) -> GitCommandRunner:
        """
        :return: The runner the executor drives this checkout through.
        """
        return GitCommandRunner(working_directory=self.project_root)
