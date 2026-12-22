"""
Tests for review_judge/standing.py: what a criterion weighs, and whose work it was
raised on.
"""

from __future__ import annotations

import pytest

from basstler.review_judge.concerns import ConcernReach, ConcernSubject
from basstler.review_judge.exceptions import UnknownAnswerReferenceError
from basstler.review_judge.owner_comments import OwnerCommentReader, OwnerReview
from basstler.review_judge.standing import (
    ConcernSorter,
    SortedConcern,
    SortedConcerns,
)

from .samples import OTHER_REVIEWER, OWNER, concern, record, thread
from .scripted_model import ScriptedModel

REVIEWS: tuple[OwnerReview, ...] = tuple(
    OwnerCommentReader(OWNER).review_in(
        record(
            thread(number * 10, (OWNER, "a word"), number=number),
            thread(number * 10 + 1, (OWNER, "another"), number=number),
            number=number,
            opened_by=opened_by,
        )
    )
    for number, opened_by in ((1, OWNER), (2, OTHER_REVIEWER))
)
"""
Two comments on the owner's own pull request and two on another person's.
"""

LINKS = [comment.link for review in REVIEWS for comment in review.comments]
"""
The four comments.
"""

QUESTIONS = {"names": "Is it named well?", "design": "Does the design hold?"}
"""
Two criteria.
"""


def test_one_concern_about_the_whole_change_outweighs_several_on_a_line():
    """
    The tenth remark on a name matters less than one on the design.
    """
    line_concerns = [
        concern(link, subject=ConcernSubject.WORDING) for link in LINKS[:3]
    ]
    design_concern = concern(
        LINKS[3],
        subject=ConcernSubject.CONCEPT_AND_DESIGN,
        reach=ConcernReach.WHOLE_CHANGE,
    )
    model = ScriptedModel(
        [
            SortedConcerns(
                (
                    *(SortedConcern(number, ("names",)) for number in (1, 2, 3)),
                    SortedConcern(4, ("design",)),
                )
            )
        ]
    )
    design, names = ConcernSorter(model).standings(
        QUESTIONS, [*line_concerns, design_concern], REVIEWS
    )
    assert (design.name, design.subject) == (
        "design",
        ConcernSubject.CONCEPT_AND_DESIGN,
    )
    assert (names.name, names.subject) == ("names", ConcernSubject.WORDING)
    assert (
        names.raised_on_own_work,
        names.raised_on_others_work,
        names.pull_request_count,
    ) == (2, 1, 2)


def test_a_comment_without_a_concern_is_not_sorted():
    """
    Praise raises no criterion.
    """
    model = ScriptedModel([SortedConcerns((SortedConcern(1, ("names",)),))])
    [names] = ConcernSorter(model).standings(
        QUESTIONS, [concern(LINKS[0], text=None), concern(LINKS[1])], REVIEWS
    )
    assert names.evidence == (LINKS[1],)


@pytest.mark.parametrize(
    "sorted_concern",
    [SortedConcern(1, ("invented",)), SortedConcern(2, ("names",))],
    ids=["criterion", "concern"],
)
def test_naming_what_was_not_shown_is_refused(sorted_concern):
    """
    A count never rests on something the model made up.
    """
    with pytest.raises(UnknownAnswerReferenceError):
        ConcernSorter(ScriptedModel([SortedConcerns((sorted_concern,))])).standings(
            QUESTIONS, [concern(LINKS[0])], REVIEWS
        )
