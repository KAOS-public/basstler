"""
The owner's own day as a page of the hub shows it.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from basstler.plan_site.locations import SiteTemplate
from basstler.plan_site.private_day.answer_desk import PostedAnswerField
from basstler.plan_site.private_day.private_day import PrivateDay
from basstler.plan_site.private_day.task_actions import AnsweringLabel
from basstler.recommender.page_documents import AnswerNeed


class PrivateDayAttribute(StrEnum):
    """
    The data attributes marking what a task's buttons are about.
    """

    WORK = "data-work"
    """
    On a task, naming its work as a private file does.
    """

    PASTING_HINT = "data-pasting-hint"
    """
    On the line under a task's buttons, holding where a copied text goes.
    """

    ANSWER = "data-answer"
    """
    On a button that answers something, naming the answer.
    """

    ANSWER_DETAILS = "data-answer-details"
    """
    On the form for what an answer needs, naming the answer.
    """

    ANSWERS_FORM = "data-answers-form"
    """
    On the hidden form the local server adds to the page, which every answer is posted
    with.
    """

    STANDING_ANSWER = "data-standing-answer"
    """
    On the line of an answer that was given already, naming the answer.
    """

    WISHES = "data-wishes"
    """
    On what holds the buttons for more and less of an area, which stay once one is
    pressed; names the wish an earlier answer elsewhere left standing.
    """

    LIST_DAY = "data-list-day"
    """
    On the line saying that the list is an old one, holding the day of the list.
    """

    ANSWERED_TODAY = "data-answered-today"
    """
    On the fold of the answers whose tasks the page no longer shows.
    """

    TAKEN_BACK = "data-taken-back"
    """
    On the line saying that an answer of that fold was taken back.
    """


NOT_SAVED_TEXT = "Not saved. Reload the page and try again."
"""
What a task says when its answer was not stored.
"""

TAKEN_BACK_TEXT = "Taken back. Press Refresh to see it again."
"""
What the page says once an answer to a task it no longer shows was taken back.
"""


@dataclass(frozen=True, kw_only=True)
class PrivateDayPanel:
    """
    The owner's own day in place of the ranking every reader sees.
    """

    private_day: PrivateDay
    """
    The day.
    """

    first_task_count: int = 10
    """
    How many tasks of an area are shown before the others are asked for.
    """

    @property
    def template_context(self) -> dict[str, Any]:
        """
        What the panel's templates and script are written with.
        """
        return {
            "private_day_panel": self,
            "private_day_attribute": PrivateDayAttribute,
            "answering_label": AnsweringLabel,
            "answer_need": AnswerNeed,
            "not_saved_text": NOT_SAVED_TEXT,
            "taken_back_text": TAKEN_BACK_TEXT,
            "posted_answer_field": PostedAnswerField,
            "private_day_script_template": SiteTemplate.PRIVATE_DAY_SCRIPT.name,
            "private_answers_script_template": (
                SiteTemplate.PRIVATE_ANSWERS_SCRIPT.name
            ),
        }
