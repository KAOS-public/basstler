"""
Whether the clone's own repository stores the token and starts the plan site's build,
and what each other published repository reports.
"""

from __future__ import annotations

import sys
from abc import ABC, abstractmethod
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum
from http import HTTPStatus
from typing import Any

from basstler.environment import GitHubCredentialVariable
from basstler.github.client import GitHubAttemptReader
from basstler.github.exceptions import (
    GitHubCallFailed,
    GitHubCredentialRejected,
    GitHubRequestFailed,
)
from basstler.github.repository import HasRepository, Repository
from basstler.github.repository_visibility import (
    RepositoryVisibility,
    VisibilityReading,
)
from basstler.github.rest_models import RestCommit
from basstler.github.run_listing import ListedRun, RunListing
from basstler.github.states import CheckOutcome
from basstler.json_model import JSONModel
from basstler.locations import ClaudeCodeVariable
from basstler.plan_site import publication
from basstler.plan_site.exceptions import NotesRepositoryUnresolvedError
from basstler.plan_site.local_commands import Desktop
from basstler.plan_site.site_record import FetchedSiteRecord
from basstler.plan_site.site_repository import SiteRepository
from basstler.plan_site.user_service import UserService
from basstler.plan_site.user_steps import LocalSiteRecommendation
from basstler.plan_site.workflows import DispatchWorkflow, PlanSiteSecret
from basstler.setup.report import CheckResult, CheckStatus
from basstler.setup.steps import resolve_repository

# %% a read GitHub refused


@dataclass(frozen=True, kw_only=True)
class ReadRefusal:
    """
    A read of GitHub the check could not make, explained on one report line.
    """

    failure: GitHubCallFailed
    """
    Why the read failed.
    """

    def describe(self) -> str:
        """
        :return: The failure, and that a rejected token is not
            :attr:`PlanSiteSecret.TOKEN`, without line breaks.
        """
        parts = [self.failure.error_message()]
        if isinstance(self.failure, GitHubCredentialRejected):
            parts.append(
                f"it is this session's own credential, not the {PlanSiteSecret.TOKEN} "
                "secret"
            )
        parts.append(self.failure.suggest_correction())
        # A report row is one line, and GitHub's error bodies may span several.
        return " ".join("; ".join(part for part in parts if part).split())


# %% the token each repository stores


class SecretState(StrEnum):
    """
    What GitHub says about the token secret in one repository.
    """

    STORED = "stored"
    """
    The repository stores it.
    """

    MISSING = "missing"
    """
    The repository does not store it.
    """

    UNREADABLE = "unreadable"
    """
    GitHub did not say, as when the credential may not read secrets.
    """


@dataclass(frozen=True, kw_only=True)
class TokenSecret(JSONModel):
    """
    The token secret as one repository stores it, or what keeps it from being known.
    """

    state: SecretState
    """
    Whether it is stored.
    """

    updated_at: datetime | None = None
    """
    When its value was last set, ``None`` unless :attr:`SecretState.STORED`.
    """

    refusal: GitHubCallFailed | None = None
    """
    Why it could not be read, ``None`` unless :attr:`SecretState.UNREADABLE`.
    """

    @classmethod
    def from_json(cls, *, data: dict[str, Any]) -> TokenSecret:
        """
        :param data: A repository secret's REST response.
        :return: The stored secret.
        """
        return cls(
            state=SecretState.STORED,
            updated_at=datetime.fromisoformat(data["updated_at"]),
        )

    @staticmethod
    def path(*, repository: Repository) -> str:
        """
        :param repository: The repository.
        :return: The REST path of its token secret.
        """
        return PlanSiteSecret.TOKEN.path_on(repository=repository)

    @classmethod
    def read(
        cls, *, client: GitHubAttemptReader, repository: Repository
    ) -> TokenSecret:
        """
        :param client: What reads the secret's metadata, never its value.
        :param repository: The repository.
        :return: The secret as GitHub reports it.
        """
        answer = client.attempt_get(path=cls.path(repository=repository))
        if answer.failure is None:
            return cls.from_json(data=answer.body)
        if (
            isinstance(answer.failure, GitHubRequestFailed)
            and answer.failure.status == HTTPStatus.NOT_FOUND
        ):
            return cls(state=SecretState.MISSING)
        return cls(state=SecretState.UNREADABLE, refusal=answer.failure)

    def describe(self, *, repository: Repository) -> str:
        """
        :param repository: The repository it belongs to.
        :return: Whether the repository stores it, in a sentence that names both.
        """
        name = repository.full_name
        match self.state:
            case SecretState.STORED:
                return (
                    f"{name} stores {PlanSiteSecret.TOKEN}, set "
                    f"{self.updated_at:%Y-%m-%d}"
                )
            case SecretState.MISSING:
                return (
                    f"{name} stores no {PlanSiteSecret.TOKEN} secret, so its dispatch "
                    f"runs gh with an empty {GitHubCredentialVariable.GH_TOKEN}"
                )
            case SecretState.UNREADABLE:
                return (
                    f"whether {name} stores {PlanSiteSecret.TOKEN} could not be read: "
                    f"{ReadRefusal(failure=self.refusal).describe()}"
                )


# %% one repository's dispatch


class FailureAfterSuccessCause(StrEnum):
    """
    What makes a dispatch that used to start the build fail, as its run log shows it.
    """

    TOKEN_EXPIRED = (
        f"{PlanSiteSecret.TOKEN} expired or was revoked - the log shows 'HTTP 401' or "
        f"'Bad credentials'; store a new token"
    )
    """
    The token no longer authenticates.
    """

    ACCESS_LOST = (
        f"{PlanSiteSecret.TOKEN} lost access to the site's repository - the log shows "
        "'HTTP 403' or 'HTTP 404'; give the token Actions write access to it again"
    )
    """
    The token authenticates, but may no longer start the site's workflow.
    """

    GITHUB_UNAVAILABLE = (
        "GitHub was unavailable - the log shows 'HTTP 500', 'HTTP 502' or 'HTTP "
        "503', or https://www.githubstatus.com lists an incident then; re-run the run"
    )
    """
    The run failed on GitHub's side, which re-running it fixes.
    """


class DispatchState(StrEnum):
    """
    Where one repository's start of the plan site's build stands.
    """

    TOKEN_MISSING = "token missing"
    """
    The repository stores no token, so its dispatch cannot start the build.
    """

    NEVER_RAN = "never ran"
    """
    The dispatch has not run on the notes branch.
    """

    PUSHES_START_NO_RUN = "pushes start no run"
    """
    The notes branch was pushed long after its latest dispatch run started.
    """

    NO_RESULT_YET = "no result yet"
    """
    The latest run has not ended, and no run before it tells whether the token works as
    it is stored.
    """

    TOKEN_STORED_AFTER_FAILURE = "token stored after failure"
    """
    The latest run did not succeed, but the token was set after it started, so no run
    has used the token yet.
    """

    STOPPED_STARTING_BUILD = "stopped starting build"
    """
    The deciding run did not succeed with the token as it is stored, but an earlier one
    did.
    """

    RUN_FAILED = "run failed"
    """
    No listed run succeeded with the token as it is stored.
    """

    STARTS_BUILD = "starts build"
    """
    The deciding run succeeded.
    """

    @property
    def status(self) -> CheckStatus:
        """
        :return: The status a repository in this state gives the plan site check.
        """
        if self is DispatchState.STARTS_BUILD:
            return CheckStatus.OK
        if self in {
            DispatchState.NO_RESULT_YET,
            DispatchState.TOKEN_STORED_AFTER_FAILURE,
        }:
            return CheckStatus.UNVERIFIED
        return CheckStatus.NEEDS_SETUP


@dataclass(frozen=True, kw_only=True)
class DispatchReading(HasRepository, ABC):
    """
    What reading one published repository's dispatch from GitHub found.
    """

    @property
    @abstractmethod
    def status(self) -> CheckStatus:
        """
        :return: The status this repository gives the plan site check.
        """

    @abstractmethod
    def describe(self) -> str:
        """
        :return: What was found, in a sentence that names the repository.
        """

    @classmethod
    def read(
        cls,
        *,
        runs: GitHubAttemptReader,
        secrets: GitHubAttemptReader,
        repository: Repository,
        notes_branch: str,
    ) -> DispatchReading:
        """
        :param runs: What reads the workflow runs.
        :param secrets: What reads the secret's metadata.
        :param repository: The repository.
        :param notes_branch: The branch its dispatch workflow runs on.
        :return: Its dispatch as GitHub reports it, or why its runs could not be read.
        """
        answer = runs.attempt_get(
            path=RunListing.path(repository=repository, branch=notes_branch)
        )
        if answer.failure is not None:
            return UnreadableDispatch(repository=repository, failure=answer.failure)
        head = runs.attempt_get(path=repository.commit_path(reference=notes_branch))
        return RepositoryDispatch(
            repository=repository,
            notes_branch=notes_branch,
            token=TokenSecret.read(client=secrets, repository=repository),
            runs=RunListing.from_json(data=answer.body).select(
                workflow=DispatchWorkflow.location
            ),
            pushed_at=None
            if head.failure is not None
            else RestCommit.from_json(data=head.body).committed_at,
        )


@dataclass(frozen=True, kw_only=True)
class UnreadableDispatch(DispatchReading):
    """
    A repository whose dispatch runs GitHub would not list.
    """

    failure: GitHubCallFailed
    """
    Why the listing failed.
    """

    @property
    def status(self) -> CheckStatus:
        return CheckStatus.UNVERIFIED

    def describe(self) -> str:
        return (
            f"the dispatch runs of {self.repository.full_name} could not be read: "
            f"{ReadRefusal(failure=self.failure).describe()} - read them at "
            f"{self.repository.url}/actions/workflows/{DispatchWorkflow.location.name}"
        )


@dataclass(frozen=True, kw_only=True)
class RepositoryDispatch(DispatchReading):
    """
    One repository's token secret and its notes branch's dispatch runs.
    """

    notes_branch: str
    """
    The branch its dispatch workflow runs on.
    """

    token: TokenSecret
    """
    Its token secret.
    """

    runs: RunListing
    """
    Its latest dispatch runs, newest first.
    """

    pushed_at: datetime | None = None
    """
    When the notes branch's latest commit was made, ``None`` when it could not be read.
    """

    unstarted_allowance: timedelta = timedelta(days=1)
    """
    How much newer than the latest run the latest commit may be, as one pushed by
    another workflow starts no run.
    """

    @property
    def latest_run(self) -> ListedRun | None:
        """
        :return: Its latest dispatch run, ``None`` when it has none.
        """
        return self.runs.latest(workflow=DispatchWorkflow.location)

    @property
    def deciding_run(self) -> ListedRun | None:
        """
        :return: Its dispatch run that tells whether the dispatch works with the token
            as it is stored, ``None`` when none does.
        """
        return self.runs.deciding_run(
            workflow=DispatchWorkflow.location, not_before=self.token.updated_at
        )

    @property
    def latest_success(self) -> ListedRun | None:
        """
        :return: Its latest dispatch run that succeeded, ``None`` when none listed did.
        """
        return self.runs.latest_success(workflow=DispatchWorkflow.location)

    @property
    def state(self) -> DispatchState:
        """
        :return: Where its start of the build stands.
        """
        if self.token.state is SecretState.MISSING:
            return DispatchState.TOKEN_MISSING
        if self.latest_run is None:
            return DispatchState.NEVER_RAN
        if (
            self.pushed_at is not None
            and self.pushed_at - self.latest_run.created_at > self.unstarted_allowance
        ):
            return DispatchState.PUSHES_START_NO_RUN
        if self.deciding_run is None:
            return DispatchState.NO_RESULT_YET
        if self.deciding_run.outcome is CheckOutcome.SUCCESS:
            return DispatchState.STARTS_BUILD
        if (
            self.token.updated_at is not None
            and self.token.updated_at > self.deciding_run.created_at
        ):
            return DispatchState.TOKEN_STORED_AFTER_FAILURE
        if self.latest_success is not None:
            return DispatchState.STOPPED_STARTING_BUILD
        return DispatchState.RUN_FAILED

    @property
    def status(self) -> CheckStatus:
        return self.state.status

    @property
    def run_history(self) -> str:
        """
        :return: How many of its listed dispatch runs failed, and its latest run.
        """
        if self.latest_run is None:
            return f"it has no dispatch run on '{self.notes_branch}'"
        return (
            f"{self.runs.count(outcome=CheckOutcome.FAILURE)} of its {len(self.runs.workflow_runs)} "
            f"latest dispatch runs failed, the latest is {self.latest_run.outcome} "
            f"({self.latest_run.web_url})"
        )

    @property
    def deciding_run_description(self) -> str:
        """
        :return: How the deciding run ended, and that it is not the latest where it is
            not.
        """
        kind = (
            "latest dispatch run"
            if self.deciding_run == self.latest_run
            else "latest dispatch run with a result"
        )
        return (
            f"{self.repository.full_name}'s {kind} is {self.deciding_run.outcome} "
            f"({self.deciding_run.web_url})"
        )

    @property
    def actions_advice(self) -> str:
        """
        :return: Where to turn the repository's workflows on.
        """
        return (
            f"check that Actions and {DispatchWorkflow.location.name} are turned on "
            f"at {self.repository.url}/actions, as GitHub turns them off on a fork"
        )

    def describe(self) -> str:
        name = self.repository.full_name
        match self.state:
            case DispatchState.TOKEN_MISSING:
                return (
                    f"{self.token.describe(repository=self.repository)}; {self.run_history} - "
                    f"store the token with: gh secret set {PlanSiteSecret.TOKEN} "
                    f"--repo {name}"
                )
            case DispatchState.NEVER_RAN:
                return (
                    f"{name} has never run {DispatchWorkflow.location} on "
                    f"'{self.notes_branch}'; {self.token.describe(repository=self.repository)}; "
                    f"{self.actions_advice}"
                )
            case DispatchState.PUSHES_START_NO_RUN:
                return (
                    f"{name}'s pushes start no plan site build: '{self.notes_branch}' "
                    f"was committed to on {self.pushed_at:%Y-%m-%d}, but its latest "
                    f"dispatch run started on {self.latest_run.created_at:%Y-%m-%d} "
                    f"({self.latest_run.web_url}); {self.actions_advice}"
                )
            case DispatchState.NO_RESULT_YET:
                return (
                    f"{name}'s latest dispatch run has not ended, and no run before it "
                    f"tells whether the token works; {self.run_history}; "
                    f"{self.token.describe(repository=self.repository)}. Wait until the "
                    "run has ended, then run the check again"
                )
            case DispatchState.TOKEN_STORED_AFTER_FAILURE:
                return (
                    f"{name}'s {PlanSiteSecret.TOKEN} was set after its latest "
                    f"dispatch run ({self.latest_run.web_url}), and takes effect at the "
                    f"next push to '{self.notes_branch}'; {self.run_history}"
                )
            case DispatchState.STOPPED_STARTING_BUILD:
                causes = "; or ".join(FailureAfterSuccessCause)
                return (
                    f"{self.deciding_run_description}, though {self.latest_success.web_url} "
                    f"succeeded on {self.latest_success.created_at:%Y-%m-%d}; "
                    f"{self.run_history}; {self.token.describe(repository=self.repository)}. "
                    f"Open the failed run's log to see which happened: {causes}"
                )
            case DispatchState.RUN_FAILED:
                return (
                    f"{self.deciding_run_description}; {self.run_history}; "
                    f"{self.token.describe(repository=self.repository)}"
                )
            case DispatchState.STARTS_BUILD:
                starts = f"{name} starts the plan site's build on every push"
                if self.deciding_run != self.latest_run:
                    starts = (
                        f"{starts}, as of {self.deciding_run.web_url}; its latest "
                        f"dispatch run, started {self.latest_run.created_at:%Y-%m-%d %H:%M %Z}, "
                        f"is {self.latest_run.outcome} ({self.latest_run.web_url})"
                    )
                if self.token.state is SecretState.UNREADABLE:
                    return (
                        f"{starts}; {self.token.describe(repository=self.repository)}"
                    )
                return starts


# %% every repository the plan site publishes


UNVERIFIED_PREFIX = "not verified"
"""
What the detail of an unverified plan site check opens with.
"""


@dataclass(frozen=True, kw_only=True)
class DispatchCheck:
    """
    Whether the clone's own repository starts the plan site's build, and what the other
    repositories the site publishes report.
    """

    own_repository_dispatch_reading: DispatchReading
    """
    What was read of the clone's own repository's dispatch, the only one judged.
    """

    other_repositories_dispatch_readings: list[DispatchReading]
    """
    What was read of each other published repository's dispatch, reported as context.
    """

    site: SiteRepository | None = None
    """
    The site repository the notes branch records, ``None`` when it records none.
    """

    own_repository_visibility: RepositoryVisibility = RepositoryVisibility.UNREADABLE
    """
    Who can read the clone's own repository, as far as this run could tell.
    """

    private_other_repositories: list[Repository] = field(default_factory=list)
    """
    The other published repositories known to be private, whose plans the published
    site leaves out.
    """

    installed_local_site: UserService | None = None
    """
    The local site's service installed for the user running the check, ``None`` when
    none is.
    """

    visibility_refusals: dict[Repository, ReadRefusal] = field(default_factory=dict)
    """
    Why GitHub did not say who can read a repository, for each one it did not.
    """

    @classmethod
    def read_recorded(
        cls, *, record: FetchedSiteRecord, client: GitHubAttemptReader
    ) -> DispatchCheck:
        """
        :meth:`read`, for the repositories and the site a clone's notes record.

        :param record: What the clone's notes say of the site.
        :param client: What reads GitHub.
        :raises NotesRepositoryUnresolvedError: If the notes remote is not on GitHub.
        """
        location = record.notes.branch.location
        notes_repository = resolve_repository(
            record.notes.branch.git.working_directory, location.remote
        )
        if notes_repository is None:
            raise NotesRepositoryUnresolvedError(notes_remote=location.remote)
        hub = record.hub() if record.is_from_configured_remote else None
        return cls.read(
            client=client,
            notes_repository=notes_repository,
            notes_branch_name=location.branch,
            other_repositories=[]
            if hub is None
            else hub.other_published_repositories(
                notes_repository=notes_repository, notes_branch_name=location.branch
            ),
            site=record.site_repository(),
            installed_local_site=Desktop.from_this_computer().service_kind.installed_for_current_user(),
        )

    @classmethod
    def read(
        cls,
        *,
        client: GitHubAttemptReader,
        notes_repository: Repository,
        notes_branch_name: str,
        other_repositories: list[Repository],
        site: SiteRepository | None,
        installed_local_site: UserService | None,
    ) -> DispatchCheck:
        """
        Read every repository's dispatch and visibility from GitHub at the same time.

        :param client: What reads GitHub.
        :param notes_repository: The clone's own repository.
        :param notes_branch_name: The branch the dispatch workflows run on.
        :param other_repositories: The other published repositories.
        :param site: The site repository the notes branch records.
        :param installed_local_site: The local site's service installed for the user.
        :return: The check; a read that raises is raised.
        """
        with ThreadPoolExecutor() as executor:
            readings = [
                executor.submit(
                    DispatchReading.read,
                    runs=client,
                    secrets=client,
                    repository=repository,
                    notes_branch=notes_branch_name,
                )
                for repository in [notes_repository, *other_repositories]
            ]
            visibilities = [
                executor.submit(
                    VisibilityReading.read, github=client, repository=repository
                )
                for repository in [notes_repository, *other_repositories]
            ]
            own_reading, *other_readings = [reading.result() for reading in readings]
            own_visibility, *other_visibilities = [
                visibility.result() for visibility in visibilities
            ]
        return cls(
            own_repository_dispatch_reading=own_reading,
            other_repositories_dispatch_readings=other_readings,
            site=site,
            own_repository_visibility=own_visibility.visibility,
            private_other_repositories=[
                other.repository
                for other in other_visibilities
                if other.visibility is RepositoryVisibility.PRIVATE
            ],
            installed_local_site=installed_local_site,
            visibility_refusals={
                reading.repository: ReadRefusal(failure=reading.failure)
                for reading in [own_visibility, *other_visibilities]
                if reading.failure is not None
            },
        )

    def describe(self, *, reading: DispatchReading) -> str:
        """
        :param reading: What was read of one repository's dispatch.
        :return: What was found, and why it is not known whether the repository is
            private, unless its dispatch could not be read either.
        """
        refusal = self.visibility_refusals.get(reading.repository)
        if refusal is None or isinstance(reading, UnreadableDispatch):
            return reading.describe()
        return (
            f"{reading.describe()}; whether {reading.repository.full_name} is private "
            f"could not be read: {refusal.describe()}"
        )

    @property
    def local_site_recommendation(self) -> str | None:
        """
        :return: The advice to serve the private other repositories' plans on this
            computer, ``None`` when none is private, the local site is installed, or
            this runs in a cloud session, whose computer is not the user's.
        """
        if (
            not self.private_other_repositories
            or self.installed_local_site is not None
            or ClaudeCodeVariable.REMOTE.is_true()
        ):
            return None
        return LocalSiteRecommendation.advise_on_private(
            *self.private_other_repositories
        )

    @property
    def publication_command(self) -> str:
        """
        :return: The command that lists what is left, naming the recorded site.
        """
        command = f"{sys.executable} -m {publication.__name__}"
        if self.site is None:
            return command
        return (
            f"{command} {publication.PublicationOption.SITE_REPOSITORY} "
            f"{self.site.repository.full_name}"
        )

    def result(self) -> CheckResult:
        """
        :return: The own repository's status and what was found of it, with the command
            for what is left unless it starts its build; unverified when its runs could
            not be read; informational, pointing at the local site, when it is private;
            followed by :attr:`local_site_recommendation` when there is one.
        """
        if self.own_repository_visibility is RepositoryVisibility.PRIVATE:
            return CheckResult(
                status=CheckStatus.INFORMATIONAL,
                detail=LocalSiteRecommendation.advise_on_private(
                    self.own_repository_dispatch_reading.repository
                ),
            )
        detail = self.describe(reading=self.own_repository_dispatch_reading)
        if self.own_repository_dispatch_reading.status is not CheckStatus.OK:
            detail = f"{detail} - for what is left, run: {self.publication_command}"
        if self.own_repository_dispatch_reading.status is CheckStatus.UNVERIFIED:
            detail = f"{UNVERIFIED_PREFIX} - {detail}"
        if self.local_site_recommendation is not None:
            detail = f"{detail}; {self.local_site_recommendation}"
        return CheckResult(
            status=self.own_repository_dispatch_reading.status, detail=detail
        )

    def other_results(self) -> list[CheckResult]:
        """
        :return: One informational result for each other repository, naming it and what
            was found, whatever that is.
        """
        return [
            CheckResult(
                status=CheckStatus.INFORMATIONAL, detail=self.describe(reading=other)
            )
            for other in self.other_repositories_dispatch_readings
        ]

    def rows(self) -> list[CheckResult]:
        """
        :return: :meth:`result`, then :meth:`other_results`, in the order they are
            printed.
        """
        return [self.result(), *self.other_results()]
