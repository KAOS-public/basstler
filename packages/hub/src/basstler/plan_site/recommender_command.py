"""
The ``basstler recommender`` commands: checking the owner's priority policy and the plans
against it, and following what the plans' items wait on.
"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

import yaml
from cyclopts import App, Parameter, validators

from basstler.exit_codes import ExitCode
from basstler.git.commands import GitCommandRunner
from basstler.github.pull_request_source import GitHubPullRequestSource
from basstler.github.repository import GitHubAddress, Repository
from basstler.github.repository_option import RepositoryOption
from basstler.personal_notes.access import NotesRepositoryAccess
from basstler.plan.dependencies import PlanDirectory
from basstler.plan.exceptions import UnknownManifestValue
from basstler.plan.structure import Plan
from basstler.plan.validation import PlanValidator
from basstler.plan_site.__main__ import HubSite, PlanSource
from basstler.plan_site.exceptions import (
    NoRegistryNamed,
    RegistryFileMissing,
    UnwritableOutputFile,
)
from basstler.plan_site.hub import NotesBranch, PlanHub
from basstler.plan_site.local_commands import ServeSettings
from basstler.plan_site.locations import SiteProjectLocation
from basstler.plan_site.wait_reading import WaitReader
from basstler.recommender.locations import RecommenderProjectLocation
from basstler.recommender.priority_policy import PriorityPolicy
from basstler.shell_configuration import PersonalNotesSetting
from basstler.standard_streams import StandardStreamHandler
from basstler.text_file import TextFile

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its commands print through.
"""

# %% exit statuses


class RecommenderExitCode(ExitCode):
    """
    What a ``basstler recommender`` command's exit status tells its caller.
    """

    SUCCESS = 0
    """
    The command did what it was asked.
    """

    UNDECLARED_FOCUS = 1
    """
    A plan or an item serves a focus area the policy does not declare.
    """


# %% a hub's policy


@dataclass(frozen=True, kw_only=True)
class HubPriorityPolicy:
    """
    The priority policy the plans of one plan hub's repositories are ranked by.
    """

    hub: PlanHub
    """
    The hub file naming the repositories whose plans the policy ranks.
    """

    policy: PriorityPolicy
    """
    The policy kept beside the hub file.
    """

    @classmethod
    def from_registry(
        cls, *, registry: Repository | None, remote_root: str = GitHubAddress.WEB
    ) -> HubPriorityPolicy:
        """
        :param registry: The repository whose notes hold the policy and the hub file,
            ``None`` for the one the notes of the working directory's checkout name.
        :param remote_root: Where repositories are fetched from, as
            :meth:`Repository.clone_url_under` takes it.
        :raises NoRegistryNamed: If none is given and that checkout's notes name none.
        :raises RegistryUnreadableError: If the registry's notes branch cannot be
            fetched.
        :raises RegistryFileMissing: If the registry's notes lack either file.
        :raises pydantic.ValidationError: If the policy file breaks a rule of the policy.
        :return: The registry's policy beside its hub file.
        """
        registry = registry or ServeSettings.registry_of_checkout(
            project_root=Path.cwd()
        )
        if registry is None:
            raise NoRegistryNamed(working_directory=Path.cwd())
        policy = HubSite.read_priority_policy(
            registry=registry, remote_root=remote_root
        )
        if policy is None:
            raise RegistryFileMissing(
                registry=registry, path=RecommenderProjectLocation.PRIORITY_POLICY
            )
        hub = PlanHub.from_registry(registry=registry, remote_root=remote_root)
        if hub is None:
            raise RegistryFileMissing(
                registry=registry, path=SiteProjectLocation.PLAN_HUB
            )
        return cls(hub=hub, policy=policy)

    def undeclared_focus_for_hub_plans(
        self, *, remote_root: str = GitHubAddress.WEB
    ) -> dict[str, tuple[UnknownManifestValue, ...]]:
        """
        :param remote_root: Where repositories are fetched from.
        :raises PlansCheckoutFailedError: If a repository's plans cannot be written out.
        :return: For each valid plan of the hub's repositories that serves an area the
            policy does not declare, by ``<owner>/<repository>/<plan>``, each such
            ``focus``. A repository whose notes cannot be fetched is left out.
        """
        with tempfile.TemporaryDirectory() as scratch:
            fetched = [
                NotesBranch.fetch(
                    repository=Repository.parse(text=listed),
                    branch=self.hub.notes_branch,
                    remote_root=remote_root,
                    scratch=Path(scratch) / str(position),
                )
                for position, listed in enumerate(self.hub.repositories)
            ]
            return {
                plan_path: found
                for notes in fetched
                if notes is not None
                for plan_path, found in self.undeclared_focus_for_notes_branch_plans(
                    notes=notes
                ).items()
            }

    def undeclared_focus_for_notes_branch_plans(
        self, *, notes: NotesBranch
    ) -> dict[str, tuple[UnknownManifestValue, ...]]:
        """
        :param notes: One repository's fetched notes branch.
        :raises PlansCheckoutFailedError: If its plans cannot be written out.
        :return: As :meth:`undeclared_focus_for_hub_plans`, for that repository's plans.
        """
        plans_directory = notes.check_out_plans()
        plan_directory = PlanDirectory(directory=plans_directory)
        undeclared: dict[str, tuple[UnknownManifestValue, ...]] = {}
        for source in PlanSource.every_plan_in(plans_directory=plans_directory):
            plan_path = f"{notes.repository}/{source.directory_name}"
            if PlanValidator(
                manifest=source.manifest, plan_directory=plan_directory
            ).problems:
                logger.warning(f"{plan_path} is not checked: it is not valid.")
                continue
            found = self.policy.undeclared_focus_of(
                plan=Plan.from_mapping(data=source.manifest)
            )
            if found:
                undeclared[plan_path] = found
        return undeclared


# %% reporting


def report_undeclared_focus(
    undeclared_by_plan: dict[str, tuple[UnknownManifestValue, ...]],
    policy: PriorityPolicy,
) -> RecommenderExitCode:
    """
    Print each ``focus`` a policy does not declare, and how to correct one.

    :param undeclared_by_plan: Each such ``focus``, by the plan holding it.
    :param policy: The policy they were checked against.
    :return: Whether any plan holds one.
    """
    if not undeclared_by_plan:
        return RecommenderExitCode.SUCCESS
    for plan_path, found in undeclared_by_plan.items():
        for focus in found:
            logger.error(f"{plan_path}: {focus.error_message()}")
    declared = ", ".join(policy.focus_area_names) or "none so far"
    logger.error(
        f"Name one of the policy's focus areas ({declared}), or declare the area in "
        f"focus_areas of {RecommenderProjectLocation.PRIORITY_POLICY.name}."
    )
    return RecommenderExitCode.UNDECLARED_FOCUS


# %% what the waits command is given

PositiveCount = Annotated[int, Parameter(validator=validators.Number(gt=0))]
"""
How many of something to print, at least one.
"""

OutputFileOption = Annotated[
    Path | None, Parameter(validator=UnwritableOutputFile.refuse)
]
"""
Where to write something, refused before anything is read when it cannot be written.
"""

# %% the commands

recommender_app = App(
    name="recommender",
    help="Rank what to work on next by the owner's priority policy.",
)
"""
The ``recommender`` command group.
"""


@recommender_app.command(name="show-policy")
def show_policy(
    registry: RepositoryOption = None, remote_root: str = GitHubAddress.WEB.value
) -> RecommenderExitCode:
    """
    Print the priority policy the registry's notes hold, once it reads as valid.

    :param registry: The repository whose notes hold the policy and the hub file, by
        default the registry the checkout's notes name.
    :param remote_root: Where repositories are fetched from: GitHub, or a directory
        standing in for it.
    :raises NoRegistryNamed: If no registry is given and the checkout's notes name none.
    :raises RegistryFileMissing: If the registry's notes lack the policy or the hub file.
    :raises pydantic.ValidationError: If the policy file breaks a rule of the policy.
    """
    hub_policy = HubPriorityPolicy.from_registry(
        registry=registry, remote_root=remote_root
    )
    logger.info(hub_policy.policy.render().rstrip("\n"))
    return RecommenderExitCode.SUCCESS


@recommender_app.command(name="check-focus")
def check_focus(
    registry: RepositoryOption = None, remote_root: str = GitHubAddress.WEB.value
) -> RecommenderExitCode:
    """
    Name every plan and item, across the hub's repositories, whose ``focus`` is an area
    the registry's priority policy does not declare.

    :param registry: The repository whose notes hold the policy and the hub file, by
        default the registry the checkout's notes name.
    :param remote_root: Where repositories are fetched from: GitHub, or a directory
        standing in for it.
    :raises NoRegistryNamed: If no registry is given and the checkout's notes name none.
    :raises RegistryFileMissing: If the registry's notes lack the policy or the hub file.
    :raises pydantic.ValidationError: If the policy file breaks a rule of the policy.
    """
    hub_policy = HubPriorityPolicy.from_registry(
        registry=registry, remote_root=remote_root
    )
    return report_undeclared_focus(
        hub_policy.undeclared_focus_for_hub_plans(remote_root=remote_root),
        hub_policy.policy,
    )


@recommender_app.command(name="check-plan-focus")
def check_plan_focus(manifest: Path, policy: Path) -> RecommenderExitCode:
    """
    Name every ``focus`` of one valid plan, and of its items, that a priority policy
    file does not declare.

    :param manifest: The plan's ``plan.yaml``.
    :param policy: The priority policy file to check the plan against.
    :raises pydantic.ValidationError: If the policy file breaks a rule of the policy.
    """
    priority_policy = PriorityPolicy.from_yaml(text=TextFile(path=policy).read())
    plan = Plan.from_mapping(data=yaml.safe_load(TextFile(path=manifest).read()))
    undeclared = priority_policy.undeclared_focus_of(plan=plan)
    return report_undeclared_focus(
        {plan.id: undeclared} if undeclared else {}, priority_policy
    )


@recommender_app.command(name="waits")
def show_waits(
    repository: RepositoryOption = None,
    limit: PositiveCount = 15,
    data: OutputFileOption = None,
    remote_root: str = GitHubAddress.WEB.value,
) -> RecommenderExitCode:
    """
    Follow what every open plan item waits on to the end, and print the ends, the one
    freeing the most items first, each with a way out.

    :param repository: Whose plans to read, by default this checkout's.
    :param limit: How many ends to print.
    :param data: Where to write the ends as JSON.
    :param remote_root: Where repositories are fetched from: GitHub, or a directory
        standing in for it.
    :raises NotesBranchUnavailableError: If the plans cannot be fetched.
    """
    project_root = Path.cwd()
    git = GitCommandRunner(working_directory=project_root)
    access = (
        NotesRepositoryAccess.from_clone(
            project_root=project_root, environment=os.environ
        )
        if repository is None
        else None
    )
    followed = repository or Repository.from_configured_remote(git=git)
    with tempfile.TemporaryDirectory() as scratch:
        report = WaitReader(
            repository=followed,
            notes_repository=followed if access is None else access.notes_repository,
            notes_branch_name=PersonalNotesSetting.BRANCH.resolve(
                project_root=project_root, environment=os.environ
            ),
            pull_requests=GitHubPullRequestSource.from_environment(
                reads_upstream_pull_requests=False
            ),
            scratch=Path(scratch),
            remote_root=remote_root,
        ).read()
        logger.info(report.text(limit=limit))
        if data is not None:
            TextFile(path=data).write(text=json.dumps(report.to_json(), indent=1))
    return RecommenderExitCode.SUCCESS


if __name__ == "__main__":
    recommender_app()
