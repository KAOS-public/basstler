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

    STANDING_WORK = "data-standing-work"
    """
    On the same line, naming the work of the task it is about.
    """

    REMARKS = "data-remarks"
    """
    On the field for a remark, which stays for the next one, naming their collection.
    """

    DAY_TEXT = "data-day-text"
    """
    On the heading of the day, holding its day as the heading names it.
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

    DAY_PATH = "data-day-path"
    """
    On :attr:`ANSWERS_FORM`, holding where the day that follows from the answers is
    asked for; missing where nothing chooses one.
    """

    ANSWERED = "data-answered"
    """
    On the line in place of what was answered, naming the answer.
    """

    ANSWERED_WORK = "data-answered-work"
    """
    On the same line, naming the work of the task it stands for.
    """

    CHOICE_NOTE = "data-choice-note"
    """
    On the words in such a line that say how choosing the day again goes.
    """


class TodayMark(StrEnum):
    """
    What encloses the day in a page, so that the local server finds it there.
    """

    START = "<!-- today -->"
    END = "<!-- end of today -->"


NOT_SAVED_TEXT = "Not saved. Reload the page and try again."
"""
What a task says when its answer was not stored.
"""

TAKEN_BACK_TEXT = "Taken back. Press Refresh to see it again."
"""
What the page says once an answer to a task it no longer shows was taken back.
"""

CHOOSING_TEXT = "Choosing the list again\N{HORIZONTAL ELLIPSIS}"
"""
What the page says while the day is chosen again after an answer.
"""

NOT_CHOSEN_TEXT = "The list was not chosen again. Press Refresh."
"""
What it says when that failed, with the answer kept.
"""

UNDONE_TEXT = "Taken back."
"""
What stands where an answer was, until its task is back.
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
            "choosing_text": CHOOSING_TEXT,
            "not_chosen_text": NOT_CHOSEN_TEXT,
            "undone_text": UNDONE_TEXT,
            "today_mark": TodayMark,
            "posted_answer_field": PostedAnswerField,
            "private_day_script_template": SiteTemplate.PRIVATE_DAY_SCRIPT.name,
            "private_answers_script_template": (
                SiteTemplate.PRIVATE_ANSWERS_SCRIPT.name
            ),
        }
