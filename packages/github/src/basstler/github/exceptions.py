"""
The failures of a call to the GitHub REST API, and the ways a workflow breaks the
Actions budget.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from http import HTTPStatus
from pathlib import Path
from typing import TYPE_CHECKING

from krrood.exceptions import DataclassException

from basstler.class_property import classproperty
from basstler.credential_origin import CredentialOrigin
from basstler.exceptions import ExternalCallFailed
from basstler.exit_codes import CommandFailure, StackExitCode
from basstler.markdown_code_block import CodeBlockLanguage

if TYPE_CHECKING:
    from basstler.github.repository import Repository

REDIRECTION_STATUSES = range(HTTPStatus.MULTIPLE_CHOICES, HTTPStatus.BAD_REQUEST)
"""
Every status of the 3xx class, with which the API answers a path naming a moved resource.
"""

RATE_LIMIT_NAME = "rate limit"
"""
What the message of a 403 calls the limit when it is the reason, and not a missing
permission.
"""


@dataclass(kw_only=True)
class GitHubCredentialUnavailableError(CommandFailure, RuntimeError):
    """
    Raised when no token is available to authenticate the API calls with.
    """

    @classproperty
    def exit_code(cls) -> StackExitCode:
        """:return: The status this kind of error ends a command with."""
        return StackExitCode.CREDENTIAL_UNAVAILABLE

    variables: tuple[str, ...]
    """
    The environment variables that were consulted.
    """

    def __str__(self) -> str:
        """:return: What was looked for, so the caller can supply it."""
        return (
            f"no GitHub token: set one of {', '.join(self.variables)}, log in with "
            f"`gh auth login`, or run this with a caller that has one"
        )


@dataclass(kw_only=True)
class GitHubCallFailed(CommandFailure, DataclassException):
    """
    Base for a call to the API that did not succeed.
    """

    @classproperty
    def exit_code(cls) -> StackExitCode:
        """:return: The status this kind of error ends a command with."""
        return StackExitCode.GITHUB_REQUEST_FAILED

    method: str
    """
    The HTTP method used.
    """
    path: str
    """
    The API path called, without the host.
    """

    @property
    def call(self) -> str:
        """:return: The request line, as issued."""
        return f"{self.method} {self.path}"


@dataclass(kw_only=True)
class GitHubRequestFailed(GitHubCallFailed, ExternalCallFailed):
    """
    Raised when the API refuses a call.
    """

    credential_origin: CredentialOrigin
    """
    Where the token the call authenticated with came from.
    """

    @classmethod
    def from_status(
        cls,
        *,
        status: int,
        detail: str,
        method: str,
        path: str,
        credential_origin: CredentialOrigin,
        retry_time: datetime | None = None,
    ) -> GitHubRequestFailed:
        """
        :param retry_time: When GitHub says to call again, ``None`` when it does not.
        :return: The refusal, a :class:`GitHubCredentialRejected` for a 401, a
            :class:`GitHubRepositoryMoved` for a redirection and a
            :class:`GitHubRateLimitReached` for a call over the rate limit.
        """
        if status == HTTPStatus.TOO_MANY_REQUESTS or (
            status == HTTPStatus.FORBIDDEN and RATE_LIMIT_NAME in detail.lower()
        ):
            return GitHubRateLimitReached(
                status=status,
                detail=detail,
                method=method,
                path=path,
                credential_origin=credential_origin,
                retry_time=retry_time,
            )
        refusal = cls
        if status == HTTPStatus.UNAUTHORIZED:
            refusal = GitHubCredentialRejected
        if status in REDIRECTION_STATUSES:
            refusal = GitHubRepositoryMoved
        return refusal(
            status=status,
            detail=detail,
            method=method,
            path=path,
            credential_origin=credential_origin,
        )

    def error_message(self) -> str:
        """
        :return: :meth:`ExternalCallFailed.error_message`, naming the credential.
        """
        return (
            f"{self.call} failed with {self.status} using "
            f"{self.credential_origin.describe_credential()}: "
            f"{self.detail}"
        )

    def describe_unread_repository(self, *, repository: Repository) -> str:
        """
        :param repository: The repository whose read ended in this failure.
        :return: That it was not read, and why.
        """
        return f"{repository} cannot be read: {self.error_message()}"


@dataclass(kw_only=True)
class GitHubRateLimitReached(GitHubRequestFailed):
    """
    Raised when the API answers nothing more for now, which says nothing about what the
    call asked for.
    """

    retry_time: datetime | None
    """
    When GitHub says to call again, ``None`` when it does not say.
    """

    def error_message(self) -> str:
        """:meth:`GitHubRequestFailed.error_message`, saying the rate limit was reached."""
        return (
            f"{self.call} was not answered: GitHub's rate limit is reached for "
            f"{self.credential_origin.describe_credential()}"
        )

    def suggest_correction(self) -> str:
        """:meth:`ExternalCallFailed.suggest_correction`, saying when to call again."""
        return f"Run the command again {self.renewal_description}."

    @property
    def renewal_description(self) -> str:
        """
        When GitHub answers again, as the end of a sentence.
        """
        if self.retry_time is None:
            return "in an hour, by when GitHub renews the limit"
        return f"after {self.retry_time:%Y-%m-%d %H:%M:%S} UTC"

    def describe_unread_repository(self, *, repository: Repository) -> str:
        """
        :meth:`GitHubRequestFailed.describe_unread_repository`, which may well be
        readable.
        """
        return (
            f"{repository} was not checked: {self.error_message()}. "
            f"It can be checked again {self.renewal_description}."
        )


@dataclass(kw_only=True)
class GitHubCredentialRejected(GitHubRequestFailed):
    """
    Raised when the API rejects the call's token as invalid or expired.
    """

    def error_message(self) -> str:
        """
        :return: That GitHub rejects the credential, unlike
            :meth:`GitHubRequestFailed.error_message`.
        """
        return (
            f"GitHub rejects {self.credential_origin.describe_credential()} as "
            f"invalid or expired: {self.call} failed with {self.status}"
        )

    def suggest_correction(self) -> str:
        """
        :return: How to renew the credential, where
            :meth:`ExternalCallFailed.suggest_correction` has no advice.
        """
        return self.credential_origin.suggest_renewal()


@dataclass(kw_only=True)
class GitHubRepositoryMoved(GitHubRequestFailed):
    """
    Raised when the API redirects the call because the repository it names was renamed
    or transferred.
    """

    def error_message(self) -> str:
        """:meth:`GitHubRequestFailed.error_message`, saying the repository moved."""
        return (
            f"{self.call} names a repository that moved: GitHub answered "
            f"{self.status} with {self.detail}"
        )

    def suggest_correction(self) -> str:
        """
        :meth:`ExternalCallFailed.suggest_correction`, pointing at the repository's new
        name.
        """
        return (
            "Look up the repository's new owner and name on github.com, then point the "
            "git remote, configuration or plan that named the old one at it."
        )


@dataclass(kw_only=True)
class GitHubUnreachableError(GitHubCallFailed, ConnectionError):
    """
    Raised when a call gets no answer from the API, such as when the network is down.
    """

    reason: str
    """
    What stopped the call.
    """

    def error_message(self) -> str:
        return f"{self.call} got no answer from GitHub: {self.reason}"

    def suggest_correction(self) -> str:
        return "Check the network connection to GitHub, then run the command again."


@dataclass(kw_only=True)
class GitHubRequestTimedOut(GitHubUnreachableError):
    """
    Raised when a call gets no answer from the API within the time allowed.
    """

    def error_message(self) -> str:
        """:meth:`GitHubUnreachableError.error_message`, saying the call ran out of time."""
        return f"{self.call} got no answer from GitHub in time: {self.reason}"

    def suggest_correction(self) -> str:
        """:meth:`GitHubUnreachableError.suggest_correction`, for a call that ran out of time."""
        return "Run the command again when GitHub answers faster."


@dataclass(kw_only=True)
class GraphQLErrorsReturned(DataclassException):
    """
    Raised when GitHub answers a GraphQL request with errors.
    """

    messages: tuple[str, ...]
    """
    Every message GitHub reported.
    """

    def error_message(self) -> str:
        return "GitHub answered with errors: " + "; ".join(self.messages)

    def suggest_correction(self) -> str:
        return (
            "Check that what the request names exists and that the account gh is "
            "logged in as may read or change it: gh auth status"
        )


@dataclass(kw_only=True)
class BasstlerSourceUnknown(DataclassException):
    """
    Raised when the installed package's metadata names no source repository.
    """

    distribution: str
    """
    The distribution whose metadata was read.
    """

    project_urls: tuple[str, ...]
    """
    Every ``Project-URL`` entry it declares.
    """

    def error_message(self) -> str:
        return (
            f"the {self.distribution} package's metadata names no Source among its "
            f"project URLs ({', '.join(self.project_urls) or 'none'})"
        )

    def suggest_correction(self) -> str:
        return (
            f"Reinstall {self.distribution} from its published release or repository, "
            "whose pyproject.toml declares its Source URL"
        )


# %% reading what a repository owns out of a payload


@dataclass(kw_only=True)
class RepositoryUnknown(DataclassException, ValueError):
    """
    Raised when a payload names a branch or a pull request but nothing says which
    repository it is of.
    """

    owned_text: str
    """
    The branch or pull request as the payload writes it.
    """

    def error_message(self) -> str:
        return f"no repository is known for {self.owned_text!r}"

    def suggest_correction(self) -> str:
        return (
            "Parse the payload through the read that was served it, so what it names "
            "takes that read's repository; a pull request whose head fork was deleted "
            "names no repository for its head and cannot be read"
        )


# %% reading an upstream pull request


class UpstreamReadError(DataclassException, ABC):
    """
    Base class for every failure reading an upstream pull request.
    """


# %% Actions budget violations


@dataclass(kw_only=True)
class BudgetViolation(DataclassException):
    """
    One way a workflow breaks the Actions budget, carrying what a reader needs to fix
    it.
    """

    workflow: str
    """
    The file name of the workflow that breaks it.
    """

    def error_message(self) -> str:
        return f"{self.workflow}: {self.problem()}"

    @abstractmethod
    def problem(self) -> str:
        """
        :return: What is wrong with the workflow.
        """


@dataclass(kw_only=True)
class ScheduledWorkflow(BudgetViolation):
    """
    The workflow runs on a schedule, which nothing in this repository may.
    """

    def problem(self) -> str:
        return "runs on a schedule"

    def suggest_correction(self) -> str:
        return "trigger it on the event it is waiting for instead"


@dataclass(kw_only=True)
class MissingPullRequestCancellation(BudgetViolation):
    """
    The workflow runs on every push to a pull request without cancelling the run for the
    commit before.
    """

    def problem(self) -> str:
        return "runs on every pull-request push without cancel-in-progress concurrency"

    def suggest_correction(self) -> str:
        return "add a concurrency group with cancel-in-progress: true"


@dataclass(kw_only=True)
class MissingJobTimeout(BudgetViolation):
    """
    A job that takes a runner declares no ``timeout-minutes``, so a hang holds the
    runner for GitHub's six-hour default.
    """

    job: str
    """
    The job's key.
    """

    def problem(self) -> str:
        return f"job {self.job} has no timeout-minutes"

    def suggest_correction(self) -> str:
        return f"set timeout-minutes on job {self.job}"


@dataclass(kw_only=True)
class JobTimeoutOverCeiling(BudgetViolation):
    """
    A job's ``timeout-minutes`` is above the workflow's ceiling.
    """

    job: str
    """
    The job's key.
    """

    timeout_minutes: int
    """
    The job's timeout.
    """

    ceiling_minutes: int
    """
    The workflow's ceiling.
    """

    def problem(self) -> str:
        return (
            f"job {self.job} times out after {self.timeout_minutes} minutes, "
            f"above the ceiling of {self.ceiling_minutes}"
        )

    def suggest_correction(self) -> str:
        return (
            f"lower the timeout of job {self.job}, or raise the workflow's ceiling "
            "in the budget file"
        )


@dataclass(kw_only=True)
class MissingForkGuard(BudgetViolation):
    """
    A first job of a workflow answering ``push`` does not skip a push to a fork.
    """

    job: str
    """
    The job's key.
    """

    condition: str
    """
    The condition the job has to carry.
    """

    def problem(self) -> str:
        return f"job {self.job} does not skip a push to a fork"

    def suggest_correction(self) -> str:
        return (
            f"add `if: {self.condition}` to job {self.job}, or run it in one "
            "repository only with `if: github.repository == '<owner>/<name>'`"
        )


@dataclass(kw_only=True)
class MissingLabelGuard(BudgetViolation):
    """
    A first job of a workflow answering ``labeled`` runs for any label, without
    comparing the one added.
    """

    job: str
    """
    The job's key.
    """

    def problem(self) -> str:
        return f"job {self.job} runs for any label"

    def suggest_correction(self) -> str:
        return f"compare github.event.label.name in the `if:` of job {self.job}"


@dataclass(kw_only=True)
class TooManyJobsOnEveryPush(BudgetViolation):
    """
    A workflow running on every push takes runners for more jobs a run than its ceiling
    allows.
    """

    jobs: int
    """
    The most jobs one run takes runners for.
    """

    ceiling: int
    """
    The workflow's ceiling.
    """

    def problem(self) -> str:
        return (
            f"runs up to {self.jobs} jobs on every push, above the ceiling of "
            f"{self.ceiling}"
        )

    def suggest_correction(self) -> str:
        return "narrow its triggers or raise its jobs_per_push_run"


@dataclass(kw_only=True)
class UncountableJobs(BudgetViolation):
    """
    A workflow running on every push has jobs whose number is only known at run time, so
    its ceiling cannot be checked.
    """

    def problem(self) -> str:
        return (
            "runs on every push with a matrix computed at run time or a reusable "
            "workflow from another repository, so its jobs cannot be counted"
        )

    def suggest_correction(self) -> str:
        return "use a literal matrix and reusable workflows from this repository"


@dataclass(kw_only=True)
class OverrideWithoutWorkflow(BudgetViolation):
    """
    The budget sets limits for a workflow file the repository does not have.
    """

    def problem(self) -> str:
        return "has limits in the budget but no workflow file"

    def suggest_correction(self) -> str:
        return "remove its override"


@dataclass(kw_only=True)
class BudgetFileExists(DataclassException, FileExistsError):
    """
    A budget file is already where a new one would be written.

    Once written, the file is reviewed by hand, so writing over it would bless whatever
    the workflows do now.
    """

    path: Path
    """
    The existing file.
    """

    def error_message(self) -> str:
        return f"{self.path} already exists"

    def suggest_correction(self) -> str:
        return "edit it instead of writing a new one"


@dataclass(kw_only=True)
class MissingBudgetFunction(DataclassException, LookupError):
    """
    A budget file does not define the function that returns its budget.
    """

    path: Path
    """
    The budget file.
    """

    function: str
    """
    The name of the function it has to define.
    """

    def error_message(self) -> str:
        return f"{self.path} defines no {self.function}()"

    def suggest_correction(self) -> str:
        return f"define {self.function}() returning its ActionsBudget"


# %% posts


@dataclass(kw_only=True)
class BodyIsNotAKnownTemplate(DataclassException):
    """
    Raised when an issue or a comment is given a body that is not a post.
    """

    given_type: str
    """
    The name of the type the body was given as.
    """

    def error_message(self) -> str:
        return f"an issue or comment body was given as {self.given_type}, not a post"

    def suggest_correction(self) -> str:
        return (
            "build the body from a GitHubPost subclass (basstler.github.post), "
            "declaring one for this post if none fits"
        )


@dataclass(kw_only=True)
class PostKindMismatch(DataclassException):
    """
    Raised when a body read as a post does not open with that post's marker.
    """

    kind: str
    """
    The kind of post the body was read as.
    """

    def error_message(self) -> str:
        return f"the body is not a {self.kind} post: it does not open with its marker"

    def suggest_correction(self) -> str:
        return "read it as the post its marker names, or as prose a person wrote"


@dataclass(kw_only=True)
class SectionlessPostField(DataclassException):
    """
    Raised when a field of a post is annotated with no section.
    """

    post: str
    """
    The name of the post's class.
    """

    field_name: str
    """
    The field without a section.
    """

    def error_message(self) -> str:
        return f"{self.post}.{self.field_name} is annotated with no PostSection"

    def suggest_correction(self) -> str:
        return (
            "annotate it as Annotated[str, PostSection(...)], or move it off the post"
        )


@dataclass(kw_only=True)
class SectionIsNotACodeBlock(DataclassException):
    """
    Raised when a post's section that holds data as a code block holds anything else.
    """

    language: CodeBlockLanguage
    """
    The language of the code block the section holds.
    """

    def error_message(self) -> str:
        return f"the section does not hold exactly one {self.language} code block"

    def suggest_correction(self) -> str:
        return (
            "re-render what a person wrote into the post's template, its data in the"
            " code block, before reading it"
        )


@dataclass(kw_only=True)
class RepeatedYAMLKey(DataclassException):
    """
    Raised when a mapping in a post's code block sets one key twice.
    """

    key: str
    """
    The key set twice.
    """

    def error_message(self) -> str:
        return f"the code block sets the key {self.key!r} twice in one mapping"

    def suggest_correction(self) -> str:
        return "start each entry of a list with its own dash, and set each key once"


# %% reading pull request data


@dataclass(kw_only=True)
class MissingMergeTimestampError(DataclassException, ValueError):
    """
    Raised when a closed pull request's ``pr_data.json`` entry omits ``merged_at``,
    which leaves no way to tell a merged pull request from one closed unmerged.
    """

    def error_message(self) -> str:
        return "a closed pull request entry must carry merged_at (null included)"

    def suggest_correction(self) -> str:
        return "write merged_at: null for a pull request closed without merging"


@dataclass(kw_only=True)
class MalformedPullRequestDataError(DataclassException, ValueError):
    """
    Raised when ``pr_data.json`` is not keyed by repository, then by pull request
    number, down to each pull request's fields.
    """

    repository: str
    """
    The top-level key the malformed part lies under.
    """

    pull_request_number: str | None = None
    """
    The pull request whose entry is malformed, ``None`` when the top-level key itself
    does not map a repository to its pull requests.
    """

    entry: object
    """
    The malformed value.
    """

    def error_message(self) -> str:
        if self.pull_request_number is None:
            return (
                f"top-level key {self.repository!r} does not map an 'owner/repo' to "
                "its pull requests"
            )
        return (
            f"{self.repository}#{self.pull_request_number}: cannot read the pull "
            f"request's fields from {self.entry!r}"
        )

    def suggest_correction(self) -> str:
        return 'write pr_data.json as {"<owner>/<repo>": {"<pr_number>": {...}}}'


# %% generic bases


@dataclass(kw_only=True)
class UnboundTypeArgumentError(DataclassException, TypeError):
    """
    Raised when a class leaves the parameter of a generic base unbound.
    """

    binding_class: type
    """
    The class expected to bind the parameter.
    """

    generic_base: type
    """
    The generic base whose parameter it leaves unbound.
    """

    def error_message(self) -> str:
        return (
            f"{self.binding_class.__name__} binds no type to "
            f"{self.generic_base.__name__}"
        )

    def suggest_correction(self) -> str:
        return (
            f"subclass {self.generic_base.__name__}[ConcreteType] in "
            f"{self.binding_class.__name__} or one of its bases"
        )
