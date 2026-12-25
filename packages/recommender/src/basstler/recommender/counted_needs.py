"""
What a reading of the owner's reviews and chats says of their problems: which open work
one of them led to, and on how many days each was named.
"""

from __future__ import annotations

from datetime import date
from enum import StrEnum
from functools import cached_property
from typing import Annotated
from urllib.parse import urldefrag

import pydantic
from pydantic import AfterValidator, ConfigDict, Field

from basstler.recommender.locations import PrivateInputFile
from basstler.recommender.priority_policy import NamedPolicyEntry, PolicySection
from basstler.recommender.private_inputs import (
    CalendarDayText,
    HasWorkReference,
    PrivateInputs,
)

# %% work a review led to


class ReviewLinkCertainty(StrEnum):
    """
    Whether a review comment is known to be what a piece of work came from.
    """

    SURE = "sure"
    LIKELY = "likely"


class ReviewCommentContent(StrEnum):
    """
    What the owner wrote in the review comments a piece of work came from.
    """

    PROBLEM = "problem"
    SOLUTION = "solution"
    IDEA = "idea"
    """
    Something new, with no word of a problem.
    """


class ReviewedWork(
    NamedPolicyEntry, HasWorkReference, config=ConfigDict(extra="ignore")
):
    """
    A piece of work that came from review comments of the owner.
    """

    problem: str
    """
    The problem behind it, in one sentence.
    """

    content: Annotated[ReviewCommentContent, Field(alias="came_from")]
    """
    What the comments hold.
    """

    certainty: Annotated[ReviewLinkCertainty, Field(alias="link")]
    """
    Whether the work is known to come from them.
    """

    comment_urls: Annotated[tuple[str, ...], Field(alias="comments")]
    """
    The page of each comment about this very work, none when only comments like it were
    found, which is no fact about it.
    """

    day_count: Annotated[pydantic.NonNegativeInt, Field(alias="days")]
    """
    On how many days they were written.
    """

    @property
    def distinguishing_name(self) -> str:
        return self.work_name

    @property
    def names_problem(self) -> bool:
        """
        Whether a comment is about its problem, rather than only an idea.
        """
        return bool(self.comment_urls) and self.content is not ReviewCommentContent.IDEA

    @property
    def is_noted_idea(self) -> bool:
        """
        Whether the owner wrote it down as an idea.
        """
        return bool(self.comment_urls) and self.content is ReviewCommentContent.IDEA

    @property
    def review_urls(self) -> tuple[str, ...]:
        """
        The first comment on each pull request.
        """
        first_by_page: dict[str, str] = {}
        for comment_url in self.comment_urls:
            first_by_page.setdefault(urldefrag(comment_url).url, comment_url)
        return tuple(first_by_page.values())


class ReviewedWorks(
    PrivateInputs, config=ConfigDict(title=PrivateInputFile.REVIEWED_WORK.name)
):
    """
    The open work that came from the owner's reviews.
    """

    works: Annotated[
        tuple[ReviewedWork, ...], AfterValidator(NamedPolicyEntry.refuse_repeated_names)
    ] = ()
    """
    Each piece of it once.
    """

    @cached_property
    def by_work_name(self) -> dict[str, ReviewedWork]:
        """
        Each by its :attr:`~HasWorkReference.work_name`.
        """
        return {work.work_name: work for work in self.works}


# %% needs


class NeedSource(StrEnum):
    """
    Where a problem was counted.

    Each counts something else, so their numbers are never added.
    """

    REVIEWS = "reviews"
    CHATS = "chats"
    PAGE = "page"


class CountedNeed(PolicySection, config=ConfigDict(extra="ignore")):
    """
    On how many days the owner named one problem in one source.
    """

    need: str
    """
    What they needed, in a few words.
    """

    source: NeedSource
    """
    Where it was counted.
    """

    day_count: Annotated[pydantic.PositiveInt, Field(alias="days")]
    """
    On how many days it was named.
    """

    stopped_count: Annotated[pydantic.NonNegativeInt | None, Field(alias="stopped")] = (
        None
    )
    """
    How often it stopped the work, ``None`` when the source does not say.
    """

    pull_request_count: Annotated[
        pydantic.PositiveInt | None, Field(alias="pull_requests")
    ] = None
    """
    On how many pull requests it was named, ``None`` when that was not counted.
    """

    pull_requests_read: Annotated[pydantic.PositiveInt | None, Field(alias="of")] = None
    """
    How many pull requests were read for that, ``None`` when nothing says.
    """

    first_day: Annotated[date | None, CalendarDayText()] = None
    """
    The first of the days, ``None`` when nothing says.
    """

    last_day: Annotated[date | None, CalendarDayText()] = None
    """
    The last of them, ``None`` when nothing says.
    """

    @property
    def title(self) -> str:
        """
        The need, with its share of the pull requests read where that is known.
        """
        if self.pull_request_count is None or self.pull_requests_read is None:
            return self.need
        return (
            f"{self.need} (in {self.pull_request_count} of "
            f"{self.pull_requests_read} pull requests read)"
        )


class CountedNeeds(
    PrivateInputs, config=ConfigDict(title=PrivateInputFile.COUNTED_NEEDS.name)
):
    """
    The problems counted in the owner's reviews and chats.
    """

    needs: tuple[CountedNeed, ...] = ()
    """
    Each with its count in one source, the clearest first.
    """
