"""
The one-click link that opens a fork branch's pull request on the upstream.
"""

from __future__ import annotations

from dataclasses import dataclass

from basstler.git.base_and_head import BaseAndHead
from basstler.git.branch import Branch
from basstler.class_property import classproperty
from basstler.github.pull_request_ends import PullRequestText
from basstler.github.pull_request_form import (
    PrefilledPullRequestLink,
    PullRequestForm,
)
from basstler.github.repository import Repository
from basstler.github.stack_configuration import (
    CommittedStackConfiguration,
    MissingUpstreamRepositoryError,
)
from basstler.locations import ProjectLocation
from basstler.stack.exceptions import PromotionLinkTooLongError
from basstler.stack.settings import Configuration
from basstler.standard_streams import StandardStreamHandler

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what its command prints through.
"""

# %% promotion links


@dataclass(frozen=True, kw_only=True)
class PromotionTarget:
    """
    Where a fork branch is promoted to: the upstream branch, and the fork the branch
    lives in.
    """

    upstream_base: Branch[Repository]
    """
    The upstream branch the pull request merges into, on the repository it is opened on.
    """

    fork: Repository
    """
    The fork the promoted branch lives in.
    """

    @classmethod
    def from_configuration(cls, *, configuration: Configuration) -> PromotionTarget:
        """
        :param configuration: The resolved configuration naming both repositories.
        :return: The target it describes.
        :raises MissingUpstreamRepositoryError: If the project names no upstream.
        """
        upstream_repository = configuration.upstream_repository
        if upstream_repository is None:
            raise MissingUpstreamRepositoryError(
                project_file=CommittedStackConfiguration().project_file,
                personal_file=ProjectLocation.PERSONAL_STACK_CONFIGURATION.value,
            )
        return cls(
            upstream_base=Branch(
                repository=upstream_repository, name=configuration.upstream_base
            ),
            fork=configuration.fork_repository,
        )


@dataclass(frozen=True, kw_only=True)
class PromotionLink(PrefilledPullRequestLink):
    """
    A one-click compare-and-create link opening a fork branch's pull request upstream.
    """

    @classproperty
    def url_character_limit(cls) -> int:
        """
        Longest URL to build, as :attr:`PullRequestForm.url_character_limit`.
        """
        return PullRequestForm.url_character_limit

    @classproperty
    def truncation_marker(cls) -> str:
        """
        Appended to a shortened body, as :attr:`PullRequestForm.truncation_marker`.
        """
        return PullRequestForm.truncation_marker

    @classmethod
    def build(
        cls, *, configuration: Configuration, branch: str, text: PullRequestText
    ) -> PromotionLink:
        """
        Build the link promoting a fork branch to the upstream base.

        :param configuration: The resolved configuration naming both repositories.
        :param branch: The fork branch to promote.
        :param text: The title and description to prefill, the description shortened if
            the URL would not otherwise fit.
        :return: The link, flagged if the body was shortened.
        :raises MissingUpstreamRepositoryError: If the project names no upstream.
        """
        return cls.from_target(
            target=PromotionTarget.from_configuration(configuration=configuration),
            branch=branch,
            text=text,
        )

    @classmethod
    def from_target(
        cls, *, target: PromotionTarget, branch: str, text: PullRequestText
    ) -> PromotionLink:
        """
        Build the link promoting a fork branch to a target.

        :param target: Where the branch is promoted to.
        :param branch: The fork branch to promote.
        :param text: The title and description to prefill, the description shortened if
            the URL would not otherwise fit.
        :return: The link, flagged if the body was shortened.
        """
        form = PullRequestForm(
            branches=BaseAndHead(
                base=target.upstream_base,
                head=Branch(repository=target.fork, name=branch),
            ),
            title=text.title,
            body=text.body,
        )
        link = form.link
        if link is None:
            raise PromotionLinkTooLongError(
                branch=branch,
                length_without_a_description=len(form.url_without_description),
                url_character_limit=cls.url_character_limit,
            )
        return cls(url=link.url, body_was_truncated=link.body_was_truncated)

    def print_url(self) -> None:
        """
        Print the compare-and-create URL, reporting on stderr if the body was shortened.
        """
        logger.info(self.url)
        if self.body_was_truncated:
            logger.error("the description was shortened to fit the URL length limit")
