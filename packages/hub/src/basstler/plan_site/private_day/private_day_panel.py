"""
The owner's own day as a page of the hub shows it.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from basstler.plan_site.locations import SiteTemplate
from basstler.plan_site.private_day.private_day import PrivateDay
from basstler.plan_site.private_day.task_actions import QuietLabel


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
    On a button that answers something about the task, naming the answer.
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
            "quiet_label": QuietLabel,
            "private_day_script_template": SiteTemplate.PRIVATE_DAY_SCRIPT.name,
        }
