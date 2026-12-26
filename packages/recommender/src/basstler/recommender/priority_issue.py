"""
Issues of the accounts the owner wants first, which wait for them whatever else is open.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated

from krrood.exceptions import DataclassException
from pydantic import AwareDatetime

from basstler.class_property import classproperty
from basstler.github.account import GitHubAccount
from basstler.github.wire_form import AccountLogin
from basstler.plan.work_classification import WorkKind
from basstler.recommender.priority_policy import (
    UNSET_LEFT_OUT,
    PriorityPolicy,
    SizeBucket,
)
from basstler.recommender.private_inputs import HasWorkReference
from basstler.recommender.work_reference import IssueNamedInFile, IssueReference
from basstler.recommender.work_task import WorkStart, WorkTask

# %% the issue


class PriorityIssue(HasWorkReference):
    """
    An open issue of such an account that is assigned to nobody or to the owner.
    """

    work: IssueNamedInFile
    """
    The issue.
    """

    title: str
    """
    What it is.
    """

    author: Annotated[GitHubAccount, AccountLogin()]
    """
    Who opened it.
    """

    opened_at: AwareDatetime
    """
    When.
    """

    focus_area_name: Annotated[str | None, UNSET_LEFT_OUT] = None
    """
    The area of its repository, ``None`` when nothing says.
    """

    @property
    def reason(self) -> str:
        """
        Why it goes first.
        """
        return f"{self.author.login} waits for you."


# %% the task


@dataclass(frozen=True, kw_only=True)
class PriorityIssueTask(WorkTask):
    """
    Taking up such an issue.
    """

    issue: PriorityIssue
    """
    The issue.
    """

    @classproperty
    def starts_new_work(cls) -> bool:
        return True

    @property
    def start(self) -> WorkStart:
        """
        :attr:`WorkTask.start`: on the issue's page.
        """
        return WorkStart(
            url=self.issue.work.repository.issue_url(number=self.issue.work.number)
        )

    @property
    def work_reference(self) -> IssueReference:
        return self.issue.work

    @property
    def title(self) -> str:
        return self.issue.title

    @property
    def kind(self) -> WorkKind | None:
        return None

    @property
    def focus_area_names(self) -> tuple[str, ...]:
        """
        :attr:`WorkTask.focus_area_names`: the one of its repository.
        """
        area_name = self.issue.focus_area_name
        return () if area_name is None else (area_name,)

    @property
    def actionable_because(self) -> str:
        return self.issue.reason

    def size_bucket_in(self, *, policy: PriorityPolicy) -> SizeBucket | None:
        return None

    def findings_in(self, *, policy: PriorityPolicy) -> tuple[DataclassException, ...]:
        return ()
