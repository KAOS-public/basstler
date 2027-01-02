"""
Where a triage goes once it is made: the interface every output implements, and the
built-in outputs.
"""

from __future__ import annotations

from abc import abstractmethod
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from krrood.patterns.interface import Interface

from basstler.class_property import classproperty
from basstler.github.client import GitHubWriter, RetryPolicy
from basstler.github.exceptions import GraphQLErrorsReturned
from basstler.github.graphql import GraphQLRequest
from basstler.review_triage.locations import ReviewTriageLocation
from basstler.progress import ProgressStep, ProgressUnit
from basstler.render_common import TemplatePage
from basstler.review_triage.declaration import TriageDeclaration
from basstler.review_triage.file_listing import (
    FileListing,
    FileListingReader,
    RepeatableRequestSender,
    ViewedFilesVariable,
)
from basstler.review_triage.triage import TriageOutcome
from basstler.review_triage.viewed_checkpoints import ViewedCheckpoints
from basstler.standard_streams import StandardStreamHandler

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which the Markdown report prints through.
"""

# %% the interface


class TriageOutput(Interface):
    """
    Delivers a triage outcome somewhere.
    """

    @abstractmethod
    def publish(self, *, outcome: TriageOutcome) -> None:
        """
        :param outcome: The triaged pull request.
        """


# %% the Markdown report


@dataclass(frozen=True, kw_only=True)
class MarkdownReport(TriageOutput, TemplatePage):
    """
    Prints the triage as a Markdown report to standard output.
    """

    @classproperty
    def template(cls) -> str:
        return ReviewTriageLocation.REPORT_TEMPLATE.name

    def render(self, *, outcome: TriageOutcome) -> str:
        """
        :param outcome: The triaged pull request.
        :return: The report.
        """
        return self.render_template(
            outcome=outcome, declaration_marker=TriageDeclaration.marker
        )

    def publish(self, *, outcome: TriageOutcome) -> None:
        logger.info(self.render(outcome=outcome))


@dataclass(frozen=True, kw_only=True)
class TriageSummary(MarkdownReport):
    """
    Prints only the sentence of :class:`MarkdownReport` counting the files that need
    review.
    """

    @classproperty
    def template(cls) -> str:
        """
        The template of that sentence alone.
        """
        return ReviewTriageLocation.SUMMARY_TEMPLATE.name


# %% marking files viewed


@dataclass(frozen=True, kw_only=True)
class ViewedFiles:
    """
    Files of one pull request to mark viewed with one request.
    """

    pull_request_node_identifier: str
    """
    What GitHub's GraphQL API identifies the pull request by.
    """

    paths: tuple[PurePosixPath, ...]
    """
    The files' paths in the pull request's head commit.
    """

    def request(self) -> GraphQLRequest:
        """
        :return: The mutation marking every file of :attr:`paths` viewed, each path
            sent with forward slashes, as GitHub separates them on every platform.
        """
        paths = {
            f"{ViewedFilesVariable.PATH_PREFIX}{position}": path.as_posix()
            for position, path in enumerate(self.paths)
        }
        document = TemplatePage.render_named_template(
            template_name=ReviewTriageLocation.MARK_FILES_AS_VIEWED_TEMPLATE.name,
            pull_request_variable=ViewedFilesVariable.PULL_REQUEST,
            path_variables=tuple(paths),
        )
        return GraphQLRequest(
            query=document,
            variables={
                ViewedFilesVariable.PULL_REQUEST: self.pull_request_node_identifier
            }
            | paths,
        )


@dataclass(frozen=True, kw_only=True)
class ViewedMarking(TriageOutput):
    """
    Marks every mechanical file GitHub lists in the pull request viewed, except those
    left for review as a sample, for the account whose credential the writer sends.

    :raises PullRequestHeadMoved: Before marking any file, if the pull request was
        pushed to since it was triaged.
    :raises GraphQLErrorsReturned: When GitHub refuses a request.
    """

    github: GitHubWriter
    """
    The writer the requests are sent through.
    """

    files_per_request: int = 50
    """
    How many files one request marks at most.
    """

    retry_policy: RetryPolicy = field(default_factory=RetryPolicy)
    """
    When a request answered with a server error is sent again; reading the files or
    marking one viewed twice changes nothing, so asking again is safe.
    """

    checkpoints: ViewedCheckpoints | None = None
    """
    Where the files marked are recorded as viewed at the head, ``None`` to record
    nothing.
    """

    def publish(self, *, outcome: TriageOutcome) -> None:
        refusals = self.refusals(outcome=outcome)
        if refusals:
            raise GraphQLErrorsReturned(messages=refusals)

    @property
    def request_sender(self) -> RepeatableRequestSender:
        """
        Sends each request.
        """
        return RepeatableRequestSender(
            github=self.github, retry_policy=self.retry_policy
        )

    @staticmethod
    def listed_paths(
        *, outcome: TriageOutcome, listing: FileListing
    ) -> tuple[PurePosixPath, ...]:
        """
        :param outcome: The triaged pull request.
        :param listing: The files GitHub lists in it.
        :return: The files to mark viewed that GitHub lists, warning of each it does not.
        """
        to_mark = [file.change.path for file in outcome.files_to_mark_viewed]
        unlisted = [path for path in to_mark if path not in listing.viewed_states]
        if unlisted:
            names = ", ".join(path.as_posix() for path in unlisted)
            logger.warning(
                "Not marked viewed, as GitHub does not list them in pull request "
                f"{outcome.pull_request.number}: {names}"
            )
        return tuple(path for path in to_mark if path in listing.viewed_states)

    def refusals(self, *, outcome: TriageOutcome) -> tuple[str, ...]:
        """
        Mark the files to mark viewed that GitHub lists, stopping at the first refusal,
        and record each marked one in :attr:`checkpoints`.

        :param outcome: The triaged pull request.
        :return: What GitHub refused with, empty once every listed file is marked.
        :raises PullRequestHeadMoved: If its head commit is no longer the triaged one.
        """
        pull_request = outcome.pull_request
        listed = FileListingReader(request_sender=self.request_sender).read(
            pull_request=pull_request
        )
        if listed.refusals:
            return listed.refusals
        listing: FileListing = listed.result
        paths = self.listed_paths(outcome=outcome, listing=listing)
        with ProgressStep.MARKING_VIEWED.bar(
            total=len(paths), unit=ProgressUnit.FILE
        ) as progress:
            for start in range(0, len(paths), self.files_per_request):
                batch = ViewedFiles(
                    pull_request_node_identifier=pull_request.node_identifier,
                    paths=paths[start : start + self.files_per_request],
                )
                marking = self.request_sender.attempt_send(request=batch.request())
                if marking.refusals:
                    return marking.refusals
                if self.checkpoints is not None:
                    self.checkpoints.record(
                        viewer=listing.viewer,
                        head_commit=pull_request.tips.head.commit,
                        paths=frozenset(batch.paths),
                    )
                progress.update(len(batch.paths))
        return ()
