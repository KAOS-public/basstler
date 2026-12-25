"""
Repositories standing in for GitHub whose commits are made on given days, for tests of
what a history says.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Self

import yaml

from basstler.directory_tree import DirectoryTree
from basstler.git.commands import GitCommandRunner
from basstler.git.commit import GitCommit
from basstler.github.repository import HasRepository, Repository
from basstler.locations import ProjectLocation
from basstler.plan.model import PlanDocument
from basstler.plan_site.hub import PlanHub
from basstler.plan_site.locations import SiteProjectLocation
from basstler.shell_configuration import PersonalNotesSetting
from basstler.text_file import TextFile

DEFAULT_BRANCH = "main"
"""
The default branch of every repository a test makes.
"""


@dataclass(frozen=True, kw_only=True)
class DatedRepository(HasRepository):
    """
    A repository a test commits to on the days it names.
    """

    git: GitCommandRunner
    """
    Runs git in the repository itself, which stands under the remote root.
    """

    @classmethod
    def create_under(cls, *, remote_root: Path, repository: Repository) -> Self:
        """
        :param remote_root: The directory standing in for GitHub.
        :param repository: The repository to create under it.
        :return: The repository, without a commit.
        """
        directory = Path(repository.clone_url_under(root=remote_root.as_posix()))
        directory.mkdir(parents=True)
        git = GitCommandRunner(working_directory=directory)
        git.run("init", "--quiet", f"--initial-branch={DEFAULT_BRANCH}")
        return cls(repository=repository, git=git)

    def fork_under(self, *, remote_root: Path, repository: Repository) -> Self:
        """
        :param remote_root: The directory standing in for GitHub.
        :param repository: The repository to create under it.
        :return: The repository, beginning with this one's commits.
        """
        fork = self.create_under(remote_root=remote_root, repository=repository)
        origin = self.git.working_directory.as_posix()
        fork.git.run("pull", "--quiet", origin, DEFAULT_BRANCH)
        return fork

    def commit(
        self,
        *,
        subject: str,
        day: date,
        files: Mapping[Path, str] | None = None,
        author_name: str = "Someone",
        author_email: str = "someone@example.com",
    ) -> None:
        """
        Commit to the branch checked out.

        :param subject: The commit's subject.
        :param day: The day it is written and committed on.
        :param files: What to write first, by path in the repository.
        :param author_name: Who writes it.
        :param author_email: Their address.
        """
        for path, text in (files or {}).items():
            file = self.git.working_directory / path
            file.parent.mkdir(parents=True, exist_ok=True)
            TextFile(path=file).write(text=text)
        self.git.run("add", "--all")
        self.git.run(
            *("-c", f"user.name={author_name}", "-c", f"user.email={author_email}"),
            *("commit", "--quiet", "--allow-empty", "--message", subject),
            environment=self._dated(day=day),
        )

    def carry(self, *, branch_name: str, day: date) -> None:
        """
        Copy the last commit of a branch to the branch checked out, as a squash or a
        rebase does.

        :param branch_name: The branch.
        :param day: The day it is carried on, its author's day staying what it was.
        """
        self.git.run(
            *("-c", "user.name=Merger", "-c", "user.email=merger@example.com"),
            *("cherry-pick", "--allow-empty", branch_name),
            environment={
                "GIT_COMMITTER_DATE": self._dated(day=day)["GIT_COMMITTER_DATE"]
            },
        )

    def start_branch(self, *, branch_name: str) -> None:
        """
        Check out a new branch at the commit checked out.

        :param branch_name: The branch.
        """
        self.git.run("switch", "--quiet", "--create", branch_name)

    def check_out(self, *, branch_name: str) -> None:
        """
        :param branch_name: A branch that exists.
        """
        self.git.run("switch", "--quiet", branch_name)

    def merge(
        self,
        *,
        branch_name: str,
        day: date,
        subject: str = "Join",
        merger_name: str = "Someone",
    ) -> None:
        """
        Merge a branch into the branch checked out.

        :param branch_name: The branch to merge.
        :param subject: The merge's subject.
        :param day: The day it is merged on.
        :param merger_name: Who merges it.
        """
        self.git.run(
            *("-c", f"user.name={merger_name}", "-c", "user.email=merger@example.com"),
            *("merge", "--quiet", "--no-ff", branch_name, "--message", subject),
            environment=self._dated(day=day),
        )

    def merge_pull_request(
        self, *, number: int, branch_name: str, day: date, merger_name: str = "Someone"
    ) -> None:
        """
        Merge a branch as GitHub merges a pull request: into the branch checked out, or
        into the default branch when that is the branch itself.

        :param number: The pull request's number.
        :param branch_name: Its branch, of the owner ``someone``.
        :param day: The day it is merged on.
        :param merger_name: Who merges it.
        """
        if self.git.run("branch", "--show-current") == branch_name:
            self.return_to_default_branch()
        self.merge(
            branch_name=branch_name,
            subject=f"Merge pull request #{number} from someone/{branch_name}",
            day=day,
            merger_name=merger_name,
        )

    def return_to_default_branch(self) -> None:
        """
        Check out the default branch.
        """
        self.git.run("switch", "--quiet", DEFAULT_BRANCH)

    @staticmethod
    def _dated(*, day: date) -> dict[str, str]:
        """
        :param day: A day.
        :return: What makes git date a commit at its noon.
        """
        noon = f"{day}T12:00:00+00:00"
        return {"GIT_AUTHOR_DATE": noon, "GIT_COMMITTER_DATE": noon}


@dataclass(frozen=True, kw_only=True)
class DatedNotes:
    """
    The notes branch of a repository, whose plans a test saves on the days it names.
    """

    dated_repository: DatedRepository
    """
    The repository, its notes branch checked out from now on.
    """

    @classmethod
    def begin_in(cls, *, dated_repository: DatedRepository) -> Self:
        """
        :param dated_repository: A repository with a commit.
        :return: Its notes branch, holding no plan.
        """
        dated_repository.start_branch(branch_name=PersonalNotesSetting.BRANCH.default)
        return cls(dated_repository=dated_repository)

    def save_hub(self, *, hub: PlanHub, day: date) -> None:
        """
        Save the hub file.

        :param hub: Its content.
        :param day: The day it is saved on.
        """
        self.dated_repository.commit(
            subject="Save the hub",
            day=day,
            files={Path(SiteProjectLocation.PLAN_HUB): hub.to_text()},
        )

    def save_plans(self, *plans: Mapping[str, Any], day: date) -> None:
        """
        Save plans in one commit.

        :param plans: Each plan's manifest.
        :param day: The day they are saved on.
        """
        self.dated_repository.commit(
            subject="Save the plans",
            day=day,
            files={
                ProjectLocation.PLANS / plan["id"] / PlanDocument.MANIFEST: (
                    yaml.safe_dump(plan)
                )
                for plan in plans
            },
        )

    def save_manifest_text(self, *, plan_id: str, text: str, day: date) -> GitCommit:
        """
        Save a plan's file with any text, such as a broken one.

        :param plan_id: The plan.
        :param text: The file's text.
        :param day: The day it is saved on.
        :return: The commit saving it.
        """
        self.dated_repository.commit(
            subject="Save a plan",
            day=day,
            files={ProjectLocation.PLANS / plan_id / PlanDocument.MANIFEST: text},
        )
        return GitCommit(
            object_hash=self.dated_repository.git.commit_at(reference="HEAD")
        )

    def remove_plan(self, *, plan_id: str, day: date) -> None:
        """
        Remove a plan.

        :param plan_id: The plan.
        :param day: The day it is removed on.
        """
        plans = self.dated_repository.git.working_directory / ProjectLocation.PLANS
        DirectoryTree(root=plans / plan_id).remove()
        self.dated_repository.commit(subject="Remove a plan", day=day)
