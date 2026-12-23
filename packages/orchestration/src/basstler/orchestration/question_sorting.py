"""
Which questions a session asks before it goes on, and which it goes ahead of.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from functools import cached_property
from typing import Self

from basstler.class_property import classproperty
from basstler.git.command_options import GitOption
from basstler.git.commands import GitCommandRunner
from basstler.git.commit_range import CommitRange
from basstler.orchestration.locations import OrchestrationLocation
from basstler.render_common import TemplatePage

# %% what a question can be


class Handling(StrEnum):
    """
    What a session does with a question before the user has answered it.
    """

    DECIDE = "decide"
    """
    Take the recommended option and write it down, without asking.
    """

    START = "start"
    """
    Begin with the recommended option on a branch, and ask meanwhile.
    """

    WAIT = "wait"
    """
    Ask, and do nothing that depends on the answer.
    """


class UserOnlySubject(StrEnum):
    """
    A subject whose questions always wait for the user.
    """

    MERGE_OR_APPROVE = "merge-or-approve"
    """
    Merging or approving a pull request, or marking it ready.
    """

    REVIEW = "review"
    """
    What a review says, or answering one in the user's name.
    """

    ACCESS = "access"
    """
    Permissions, credentials, or reaching more than the session was given.
    """

    PUBLISHING = "publishing"
    """
    Anything published, posted or sent outside the project.
    """

    DELETION = "deletion"
    """
    Deleting what cannot be restored.
    """

    SPENDING = "spending"
    """
    Spending money or going past a limit the user set.
    """

    FOREIGN_REPOSITORY = "foreign-repository"
    """
    Work in a repository of somebody else.
    """


class SortingRule(StrEnum):
    """
    A rule deciding how a question is handled, in the order they are tried.
    """

    handling: Handling
    """
    What the session does with a question the rule applies to.
    """

    def __new__(cls, reason: str, handling: Handling) -> Self:
        """
        :param reason: Why the rule handles a question so, the member's value.
        :param handling: What the session does with the question.
        """
        member = str.__new__(cls, reason)
        member._value_ = reason
        member.handling = handling
        return member

    USER_ONLY_SUBJECT = "only the user decides on this subject", Handling.WAIT
    """
    The question is about a :class:`UserOnlySubject`.
    """

    NOTHING_RECOMMENDED = "no option is recommended", Handling.WAIT
    """
    There is nothing to go ahead with.
    """

    ONLY_THE_USER_KNOWS = "only the user knows the answer", Handling.WAIT
    """
    The question asks what the user meant, wants or does.
    """

    CANNOT_BE_UNDONE = "going back is not possible", Handling.WAIT
    """
    The recommended option leaves something no later commit takes back.
    """

    LEAVES_WORK_FOR_LATER = (
        "it only leaves work for later, and no user meets the difference",
        Handling.DECIDE,
    )
    """
    The recommended option keeps the work out of this pull request.
    """

    CAN_BE_UNDONE = "it can be taken back on the branch", Handling.START
    """
    None of the other rules applies.
    """


@dataclass(frozen=True, kw_only=True)
class Question:
    """
    A choice a session would put to the user, with what is known about it beforehand.
    """

    text: str
    """
    The question as the user would read it.
    """

    recommended_option: str | None = None
    """
    The option the session would take, ``None`` when it has no recommendation.
    """

    other_options: tuple[str, ...] = ()
    """
    The options the session would not take.
    """

    subjects: tuple[UserOnlySubject, ...] = ()
    """
    The subjects of the choice that are the user's alone.
    """

    only_the_user_knows: bool = False
    """
    Whether no reading of the code or its rules could tell the answer.
    """

    cannot_be_undone: bool = False
    """
    Whether the recommended option leaves something that cannot be taken back.
    """

    leaves_work_for_later: bool = False
    """
    Whether the recommended option leaves the work to another pull request.
    """

    users_see_difference: bool = False
    """
    Whether the options differ in something a user of the project meets.
    """

    @property
    def sorting_rule(self) -> SortingRule:
        """
        The first rule that applies to the question.

        >>> Question(text="Which name?", recommended_option="branch").sorting_rule.name
        'CAN_BE_UNDONE'
        """
        if self.subjects:
            return SortingRule.USER_ONLY_SUBJECT
        if self.recommended_option is None:
            return SortingRule.NOTHING_RECOMMENDED
        if self.only_the_user_knows:
            return SortingRule.ONLY_THE_USER_KNOWS
        if self.cannot_be_undone:
            return SortingRule.CANNOT_BE_UNDONE
        if self.leaves_work_for_later and not self.users_see_difference:
            return SortingRule.LEAVES_WORK_FOR_LATER
        return SortingRule.CAN_BE_UNDONE


# %% the work that went ahead


@dataclass(frozen=True, kw_only=True)
class StartedWork:
    """
    What was committed since the work went ahead of a question.
    """

    git: GitCommandRunner
    """
    The checkout the work is done in.
    """

    start_commit: str
    """
    The commit the branch was at when the work went ahead.
    """

    @cached_property
    def last_commit(self) -> str:
        """
        The commit the checkout is at now.
        """
        return self.git.commit_at(reference="HEAD")

    @cached_property
    def commit_count(self) -> int:
        """
        How many commits undoing the work would drop.
        """
        return int(
            self.git.run(
                "rev-list",
                GitOption.COUNT,
                f"{self.start_commit}..{self.last_commit}",
            )
        )

    @cached_property
    def changed_line_count(self) -> int:
        """
        How many added and removed lines undoing the work would take back.
        """
        return sum(
            change.changed_lines
            for change in CommitRange(
                git=self.git,
                base_commit=self.start_commit,
                head_commit=self.last_commit,
            ).file_changes()
        )


@dataclass(frozen=True, kw_only=True)
class QuestionRecord(TemplatePage):
    """
    What the user reads about a question: how it is handled, why, and how to overrule
    it.
    """

    question: Question
    """
    The question recorded.
    """

    started_work: StartedWork
    """
    The work done ahead of the answer, empty when nothing is committed yet.
    """

    @classproperty
    def template(cls) -> str:
        return OrchestrationLocation.QUESTION_RECORD_TEMPLATE.name

    @property
    def text(self) -> str:
        """
        The record as markdown.
        """
        return self.render_template(
            question=self.question,
            rule=self.question.sorting_rule,
            handling=Handling,
            started_work=self.started_work,
        )
