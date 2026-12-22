"""
Tests for review_judge/concerns.py: every comment is read, and a comment on the whole
change weighs more than many on a line.
"""

from __future__ import annotations

import pytest

from basstler.review_judge.concerns import (
    CommentReadings,
    ConcernReach,
    ConcernReader,
    ConcernSubject,
    NumberedCommentReading,
)
from basstler.review_judge.exceptions import UnknownAnswerReferenceError
from basstler.review_judge.owner_comments import OwnerCommentReader

from .samples import OWNER, comment_below, record, thread
from .scripted_model import ScriptedModel

COMMENTS = OwnerCommentReader(OWNER).comments_of(
    record(
        thread(10, (OWNER, "timedelta?")),
        on_whole_change=(comment_below(90, OWNER, "When should I not use it?"),),
    )
)
"""
One comment on a line and one on the whole change.
"""


def readings(*numbers: int) -> CommentReadings:
    """
    :param numbers: The comments read, each into a concern naming its number.
    :return: What a model answers.
    """
    return CommentReadings(
        tuple(
            NumberedCommentReading(
                concern=f"concern {number}",
                subject=ConcernSubject.CONCEPT_AND_DESIGN,
                reach=ConcernReach.WHOLE_CHANGE,
                comment_number=number,
            )
            for number in numbers
        )
    )


def test_each_concern_is_kept_with_its_comment():
    """
    The numbers the model gives, in any order, lead back to the comments.
    """
    read = ConcernReader(ScriptedModel([readings(2, 1)])).read(COMMENTS)
    assert [(concern.concern, concern.comment) for concern in read] == [
        ("concern 1", COMMENTS[0].link),
        ("concern 2", COMMENTS[1].link),
    ]


def test_the_model_is_told_which_comment_is_on_the_whole_change():
    """
    Such a comment has no code to show.
    """
    model = ScriptedModel([readings(1, 2)])
    ConcernReader(model).read(COMMENTS)
    assert "on the whole change" in model.questions[0].material


@pytest.mark.parametrize("numbers", [(1,), (1, 2, 3)], ids=["skipped", "invented"])
def test_a_comment_skipped_or_invented_is_refused(numbers):
    """
    A skipped comment would look like one without a concern.
    """
    with pytest.raises(UnknownAnswerReferenceError):
        ConcernReader(ScriptedModel([readings(*numbers)])).read(COMMENTS)
