"""
The GitHub Actions workflows publishing the plan site writes, and the parsed shape of a
written one.
"""

from __future__ import annotations

import getpass
import sys
from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from enum import StrEnum
from typing import TYPE_CHECKING, Any

import yaml

from basstler.class_property import classproperty
from basstler.environment import GitHubCredentialVariable
from basstler.github.actions_secret import ActionsSecret
from basstler.github.repository import Repository
from basstler.github.basstler_project import BasstlerWorkflowInput
from basstler.github.workflows import TriggerEvent
from basstler.json_model import JSONModel
from basstler.locations import ActionsWorkflowFile, WorkflowLocation
from basstler.plan_site.locations import SiteWorkflowLocation
from basstler.plan_site.exceptions import PlanSiteTokenNotEnteredError
from basstler.render_common import create_template_environment
from basstler.upstream_reviews.action.branch import BasstlerSource

if TYPE_CHECKING:
    from basstler.plan_site.site_repository import SiteRepository

# %% names


class PlanSiteSecret(ActionsSecret):
    """
    The Actions secrets the plan site's workflows read.
    """

    TOKEN = "PLAN_SITE_TOKEN"
    """
    The user's fine-grained token, stored on each notes repository, that lets its
    dispatch workflow start the build in the site repository.
    """

    READ_TOKEN = "PLAN_SITE_READ_TOKEN"
    """
    The user's read-only token, stored on the site repository, that lets the build
    read private repositories.
    """

    @classproperty
    def private_repository_correction(cls) -> str:
        """
        How the build comes to read a private repository, as a clause of a correction.
        """
        return (
            f"for a private repository, store a read-only token as {cls.READ_TOKEN} on "
            "the site repository and re-run plan_site.publication "
            "(/setup-personal-notes), so the site workflow passes it to the build"
        )

    def read_value(self) -> str:
        """
        :return: The secret's value, typed at a hidden terminal prompt.
        :raises PlanSiteTokenNotEnteredError: If no terminal is attached or nothing was
            typed.
        """
        if not sys.stdin.isatty():
            raise PlanSiteTokenNotEnteredError(secret=self, terminal=False)
        value = getpass.getpass(f"{self}: ").strip()
        if not value:
            raise PlanSiteTokenNotEnteredError(secret=self, terminal=True)
        return value


class PlanSiteJob(StrEnum):
    """
    The job each of the plan site's workflows runs.
    """

    BUILD = "build"
    """
    The site workflow's job, which calls basstler's build.
    """

    DISPATCH = "dispatch"
    """
    The dispatch workflow's job, which starts the site workflow.
    """


class GitHubCommandLineOption(StrEnum):
    """
    The ``gh`` options the plan site's workflows pass.
    """

    REPOSITORY = "--repo"
    """
    The ``owner/name`` repository a command acts on.
    """


class BuildInput(StrEnum):
    """
    The inputs of basstler's reusable build, :attr:`SiteWorkflowLocation.PLAN_SITE_BUILD`,
    beside :class:`BasstlerWorkflowInput`.
    """

    REGISTRY = "registry"
    """
    The ``owner/name`` repository whose notes hold the complete hub file.
    """


class BuildSecret(StrEnum):
    """
    The secrets basstler's reusable build, :attr:`SiteWorkflowLocation.PLAN_SITE_BUILD`,
    accepts.
    """

    READ_TOKEN = "read_token"
    """
    The token that reads the notes repositories in place of the site repository's own.
    """


class PlanSiteTemplate(StrEnum):
    """
    The templates in :attr:`ShippedPath.TEMPLATES` the site's workflows and the
    token's store command are rendered from.
    """

    SITE_WORKFLOW = "plan_site_workflow.yml"
    """
    The workflow on the site repository.
    """

    DISPATCH_WORKFLOW = "plan_site_dispatch_workflow.yml"
    """
    The workflow on a notes branch.
    """

    STORE_TOKEN_COMMAND = "plan_site_store_token_command.sh"
    """
    The command a user runs on their own computer to prove the token by starting the
    site's build with it, then store it in every repository the site publishes.
    """


@dataclass(frozen=True, kw_only=True)
class TemplateValues(ABC):
    """
    What one template substitutes: a field for each of its placeholders, by its name.
    """

    @classproperty
    @abstractmethod
    def template(cls) -> PlanSiteTemplate:
        """
        The template substituting the values.
        """

    def render(self) -> str:
        """
        :return: The template with the values in it, without its final newline.
        """
        template = create_template_environment().get_template(self.template.value)
        return template.render(asdict(self)).rstrip("\n")


# %% a written workflow, parsed


class WorkflowKey(StrEnum):
    """
    Every key read out of a workflow file.
    """

    TRIGGERS = "on"
    """
    The events that start the workflow, by event.
    """

    BRANCHES = "branches"
    """
    The branches a push to starts the workflow, under :attr:`TriggerEvent.PUSH`.
    """

    JOBS = "jobs"
    """
    The workflow's jobs, by job.
    """

    CONDITION = "if"
    """
    The expression a job runs only when true.
    """

    CALLED_WORKFLOW = "uses"
    """
    The reusable workflow a job calls, as ``owner/name/path@branch-or-tag``.
    """

    INPUTS = "with"
    """
    The inputs a job passes to its called workflow, by input.
    """

    SECRETS = "secrets"
    """
    The secrets a job passes to its called workflow, by secret.
    """

    STEPS = "steps"
    """
    A job's steps, in order.
    """

    ENVIRONMENT = "env"
    """
    The environment variables a step sets, by variable.
    """

    COMMAND = "run"
    """
    The shell command a step runs.
    """


@dataclass(frozen=True, kw_only=True)
class WorkflowStep(JSONModel):
    """
    One step of a job that runs a shell command.
    """

    command: str
    """
    The shell command.
    """

    environment: dict[str, str] = field(default_factory=dict)
    """
    The environment variables it sets, by variable.
    """

    @classmethod
    def from_json(cls, *, data: dict[str, Any]) -> WorkflowStep:
        """
        :param data: One step.
        :return: The parsed step.
        """
        return cls(
            command=data[WorkflowKey.COMMAND],
            environment=data.get(WorkflowKey.ENVIRONMENT, {}),
        )


@dataclass(frozen=True, kw_only=True)
class WorkflowJob(JSONModel):
    """
    One job of a workflow: either it calls a reusable workflow or it runs steps.
    """

    condition: str | None = None
    """
    The expression it runs only when true, ``None`` when it always runs.
    """

    called_workflow: str | None = None
    """
    The reusable workflow it calls, as ``owner/name/path@branch-or-tag``.
    """

    inputs: dict[str, str] = field(default_factory=dict)
    """
    The inputs it passes to :attr:`called_workflow`, by input.
    """

    steps: list[WorkflowStep] = field(default_factory=list)
    """
    The steps it runs, in order.
    """

    secrets: dict[str, str] = field(default_factory=dict)
    """
    The secrets it passes to :attr:`called_workflow`, by secret.
    """

    @classmethod
    def from_json(cls, *, data: dict[str, Any]) -> WorkflowJob:
        """
        :param data: One job.
        :return: The parsed job.
        """
        return cls(
            condition=data.get(WorkflowKey.CONDITION),
            called_workflow=data.get(WorkflowKey.CALLED_WORKFLOW),
            inputs=data.get(WorkflowKey.INPUTS, {}),
            steps=[
                WorkflowStep.from_json(data=step)
                for step in data.get(WorkflowKey.STEPS, [])
            ],
            secrets=data.get(WorkflowKey.SECRETS, {}),
        )


@dataclass(frozen=True, kw_only=True)
class WorkflowFile(JSONModel):
    """
    What a written workflow file says about when it runs and what its jobs do.
    """

    pushed_branches: list[str]
    """
    The branches a push to starts it, empty when no push does.
    """

    jobs: dict[str, WorkflowJob]
    """
    Its jobs, by job.
    """

    @classmethod
    def from_yaml(cls, *, workflow_text: str) -> WorkflowFile:
        """
        :param workflow_text: The workflow file's text.
        :return: The parsed workflow, every value read as text.
        """
        return cls.from_json(data=yaml.load(workflow_text, Loader=yaml.BaseLoader))

    @classmethod
    def from_json(cls, *, data: dict[str, Any]) -> WorkflowFile:
        """
        :param data: The whole workflow file.
        :return: The parsed workflow.
        """
        push = data[WorkflowKey.TRIGGERS].get(TriggerEvent.PUSH, {})
        return cls(
            pushed_branches=push.get(WorkflowKey.BRANCHES, []),
            jobs={
                job: WorkflowJob.from_json(data=job_data)
                for job, job_data in data[WorkflowKey.JOBS].items()
            },
        )


# %% what the templates substitute


@dataclass(frozen=True, kw_only=True)
class SiteWorkflowValues(TemplateValues):
    """
    What the site repository's workflow names.
    """

    called_workflow: str
    """
    Basstler's reusable build, as ``owner/name/path@branch-or-tag``.
    """

    inputs: dict[str, str]
    """
    The inputs passed to the build, by input.
    """

    secrets: dict[str, str]
    """
    The secrets passed to the build, by secret.
    """

    job: PlanSiteJob = PlanSiteJob.BUILD
    """
    The workflow's one job.
    """

    @classproperty
    def template(cls) -> PlanSiteTemplate:
        return PlanSiteTemplate.SITE_WORKFLOW


@dataclass(frozen=True, kw_only=True)
class SiteBuildStartValues(TemplateValues):
    """
    What a script starting the site's build through ``gh`` names.
    """

    site_repository_name: str
    """
    The ``owner/name`` of the site repository, whose workflow is started.
    """

    site_workflow_name: str = WorkflowLocation.PLAN_SITE.name
    """
    The file name of the site repository's workflow.
    """

    repository_option: GitHubCommandLineOption = GitHubCommandLineOption.REPOSITORY
    """
    The ``gh`` option naming the repository a command acts on.
    """

    token_secret: PlanSiteSecret = PlanSiteSecret.TOKEN
    """
    The secret holding the token the build is started with.
    """

    token_variable: GitHubCredentialVariable = GitHubCredentialVariable.GH_TOKEN
    """
    The environment variable ``gh`` reads the token from.
    """


@dataclass(frozen=True, kw_only=True)
class DispatchWorkflowValues(SiteBuildStartValues):
    """
    What a notes branch's workflow names.
    """

    notes_repository_name: str
    """
    The ``owner/name`` of the repository the notes branch belongs to.
    """

    notes_branch: str
    """
    The notes branch, whose pushes start the build.
    """

    token_form_url: str
    """
    The page the token is created on.
    """

    new_actions_secret_url: str
    """
    The page the token is stored on.
    """

    job: PlanSiteJob = PlanSiteJob.DISPATCH
    """
    The workflow's one job.
    """

    @classproperty
    def template(cls) -> PlanSiteTemplate:
        return PlanSiteTemplate.DISPATCH_WORKFLOW


@dataclass(frozen=True, kw_only=True)
class StoreTokenCommandValues(SiteBuildStartValues):
    """
    What the command storing the token names.
    """

    registered_repository_names: str
    """
    The ``owner/name`` of every repository the token is stored in, separated by spaces.
    """

    @classproperty
    def template(cls) -> PlanSiteTemplate:
        return PlanSiteTemplate.STORE_TOKEN_COMMAND


# %% the workflows publishing writes


@dataclass(frozen=True, kw_only=True)
class PlanSiteWorkflow(ABC):
    """
    A workflow file publishing writes, rendered from its template.
    """

    @classproperty
    @abstractmethod
    def location(cls) -> ActionsWorkflowFile:
        """
        Where the workflow is written, relative to its branch's root.
        """

    @property
    @abstractmethod
    def template_values(self) -> TemplateValues:
        """
        What the workflow's template substitutes.
        """

    @property
    def text(self) -> str:
        """:return: The workflow."""
        return self.template_values.render()


@dataclass(frozen=True, kw_only=True)
class SiteWorkflow(PlanSiteWorkflow):
    """
    The site repository's workflow, which calls basstler's build.
    """

    branch_or_tag: str
    """
    The basstler branch or release tag whose build it runs.
    """

    registry: Repository
    """
    The repository whose notes hold the complete hub file.
    """

    @classproperty
    def location(cls) -> ActionsWorkflowFile:
        return WorkflowLocation.PLAN_SITE

    @classmethod
    def from_yaml(cls, *, workflow_text: str) -> SiteWorkflow:
        """
        :param workflow_text: A site workflow as written on the site repository.
        :return: The workflow it is.
        """
        inputs = (
            WorkflowFile.from_yaml(workflow_text=workflow_text)
            .jobs[PlanSiteJob.BUILD]
            .inputs
        )
        return cls(
            branch_or_tag=inputs[BasstlerWorkflowInput.BRANCH_OR_TAG],
            registry=Repository.parse(text=inputs[BuildInput.REGISTRY]),
        )

    @property
    def template_values(self) -> SiteWorkflowValues:
        return SiteWorkflowValues(
            called_workflow=(
                f"{BasstlerSource.REPOSITORY}/"
                f"{SiteWorkflowLocation.PLAN_SITE_BUILD.as_posix()}@{self.branch_or_tag}"
            ),
            inputs={
                BasstlerWorkflowInput.BRANCH_OR_TAG: self.branch_or_tag,
                BuildInput.REGISTRY: self.registry.full_name,
            },
            secrets={
                BuildSecret.READ_TOKEN: f"${{{{ secrets.{PlanSiteSecret.READ_TOKEN} }}}}"
            },
        )


@dataclass(frozen=True, kw_only=True)
class DispatchWorkflow(PlanSiteWorkflow):
    """
    The notes branch's workflow that starts the site workflow on every push to it.
    """

    notes_repository: Repository
    """
    The repository the notes branch belongs to.
    """

    notes_branch: str
    """
    The notes branch.
    """

    site: SiteRepository
    """
    The site repository, whose default branch the site workflow is started on.
    """

    @classproperty
    def location(cls) -> ActionsWorkflowFile:
        return SiteWorkflowLocation.PLAN_SITE_DISPATCH

    @property
    def template_values(self) -> DispatchWorkflowValues:
        return DispatchWorkflowValues(
            notes_repository_name=self.notes_repository.full_name,
            notes_branch=self.notes_branch,
            site_repository_name=self.site.repository.full_name,
            token_form_url=self.site.token_form_url(),
            new_actions_secret_url=self.notes_repository.new_actions_secret_url,
        )
