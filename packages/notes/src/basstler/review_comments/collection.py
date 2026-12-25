"""
Saving at session start the review comments of the pull requests updated since the last
collection that no resolve read since.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime

from basstler.github.client import GitHubReader
from basstler.github.issue import IssueListing, IssueState
from basstler.github.repository import PullRequestReference
from basstler.github.rest_models import IssueUpdate
from basstler.review_comments.notes import ReviewCommentNotes, ReviewCommentWrite
from basstler.review_comments.records import PullRequestReviewRecord
from basstler.standard_streams import StandardStreamHandler
from basstler.upstream_reviews.readers import PullRequestSource

logger = StandardStreamHandler.logger_for(module_name=__name__)
"""
This module's logger, which is also what the command collecting prints through.
"""


@dataclass(frozen=True, kw_only=True)
class ReviewCommentCollection:
    """
    Saves the review comments a repository gained since its last collection.
    """

    notes: ReviewCommentNotes
    """
    The repository's review comments, collected into.
    """

    pull_request_source: PullRequestSource
    """
    Reads the review threads of one of the repository's pull requests.
    """

    github: GitHubReader
    """
    Lists the repository's updated pull requests.
    """

    def collect(self, *, now: datetime) -> list[PullRequestReference] | None:
        """
        Save the comments of every pull request updated since the last collection whose
        record was read before that update, reading them side by side, and mark *now* as
        the last collection; the first collection only marks, and one finding nothing to
        read pushes nothing. Notes that cannot be read are said to be.

        :param now: When the collection runs.
        :return: The pull requests whose comments were saved, ``None`` when the
            repository has no personal-notes branch.
        """
        fetch = self.notes.branch.fetch_from_candidates()
        if fetch.failure is not None:
            logger.info(
                "Review comments were not collected: the personal notes could not be "
                f"read: {fetch.failure.error_output}"
            )
            return []
        if fetch.remote is None:
            return None
        last_collection = self.notes.last_collection()
        if last_collection is None:
            self.notes.save(write=ReviewCommentWrite(collected_at=now))
            return []
        pull_requests = [
            PullRequestReference(repository=self.notes.repository, number=number)
            for number in self.unread_since(last_collection=last_collection)
        ]
        if not pull_requests:
            return []
        with ThreadPoolExecutor() as executor:
            threads = executor.map(
                lambda number: self.pull_request_source.read_review_threads(
                    pull_request_number=number
                ),
                [pull_request.number for pull_request in pull_requests],
            )
            records = tuple(
                PullRequestReviewRecord.from_threads(
                    pull_request=pull_request, threads=read, read_at=now
                )
                for pull_request, read in zip(pull_requests, threads, strict=True)
            )
        self.notes.save(write=ReviewCommentWrite(records=records, collected_at=now))
        return pull_requests

    def unread_since(self, *, last_collection: datetime) -> list[int]:
        """
        :param last_collection: When comments were last collected.
        :return: The pull requests updated since then whose saved record, if any, was
            read before their last update.
        """
        listing = IssueListing(state=IssueState.ALL, since=last_collection)
        updates = [
            IssueUpdate.from_json(data=entry)
            for entry in self.github.get_entries(
                path=self.notes.repository.issue_listing_path(query=listing.query)
            )
        ]
        return [
            update.number
            for update in updates
            if update.pull_request_web_url is not None
            and not self._read_since(number=update.number, updated_at=update.updated_at)
        ]

    def _read_since(self, *, number: int, updated_at: datetime) -> bool:
        """
        :param number: A pull request's number.
        :param updated_at: When it last changed.
        :return: Whether its saved record was read no earlier than that.
        """
        saved = self.notes.saved(number=number)
        return saved is not None and saved.was_read_since(update=updated_at)
