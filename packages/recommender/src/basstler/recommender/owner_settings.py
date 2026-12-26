"""
What the owner may choose of the recommender's own rules, each with the value that is
recommended and holds until they choose another.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Container
from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Annotated, Any, Literal

import pydantic
from pydantic import AfterValidator, AwareDatetime, ConfigDict, Field

from basstler.class_property import classproperty
from basstler.github.account import GitHubAccount
from basstler.github.wire_form import AccountLogin
from basstler.recommender.exceptions import (
    SettingFitsNoTarget,
)
from basstler.recommender.locations import PrivateInputFile
from basstler.recommender.page_document import HasPageAnswer, PageDocumentPath
from basstler.recommender.priority_policy import (
    UNSET_LEFT_OUT,
    PolicySection,
    NamedPolicyEntry,
    PriorityPolicy,
    WeeklyTarget,
)
from basstler.recommender.private_inputs import PrivateInputs

# %% what is chosen


class SettingIdentifier(StrEnum):
    """
    The names of the settings.
    """

    TOOLS_MOST_SHARE = "tools_most_share"
    PHD_LEAST_SHARE = "phd_least_share"
    TOOLS_SCOPE = "tools_scope"
    PHD_SCOPE = "phd_scope"
    ENTRIES_A_DAY = "entries_a_day"
    SNOOZE_DAYS = "snooze_days"
    NEW_WORK = "new_work"
    SHARE_COUNTS = "share_counts"
    PAPER_EXPERIMENTS = "paper_experiments"


class ToolsScope(StrEnum):
    """
    What counts towards the most share of the owner's own tools.
    """

    ALL_TOOLS = "all-tools"
    HALF = "half"
    STARTUP = "startup"


class NewWorkRule(StrEnum):
    """
    When the list may offer work nobody started and nothing aims at.
    """

    ONE_OUT_ONE_IN = "one_out_one_in"
    GOALS_ONLY = "goals_only"
    FREE = "free"


class PhdScope(StrEnum):
    """
    What counts towards the least share of the PhD.
    """

    NEEDED = "needed"
    ALL = "all"
    WRITING = "writing"


class ShareCounts(StrEnum):
    """
    What a week's shares are made of.
    """

    MY_TIME = "my_time"
    LANDED_WORK = "landed_work"


class PaperExperimentsArea(StrEnum):
    """
    What an experiment for a paper that was sent in already counts towards.
    """

    PHD = "phd"
    RESEARCH_SOFTWARE = "research_software"


@dataclass(frozen=True, kw_only=True)
class SettingOption[Value]:
    """
    One value the owner is offered.
    """

    value: Value
    """
    The value.
    """

    text: str
    """
    What it means, in plain words.
    """


class FormerSetting(PolicySection):
    """
    What a setting was before an answer of the page changed it.
    """

    value: int | float | str
    """
    The value that held.
    """

    confirmed: bool
    """
    Whether the owner had chosen it.
    """

    changed_at: AwareDatetime | None
    """
    When they had chosen it, ``None`` when nothing says.
    """


class OwnerSetting[Value](NamedPolicyEntry, HasPageAnswer, ABC):
    """
    One of the recommender's own rules with the value that holds.

    A subclass gives :attr:`value` the recommended one as its default.
    """

    identifier: Annotated[SettingIdentifier, Field(alias="id")]
    """
    Which rule it is.
    """

    value: Value
    """
    The value that holds.
    """

    confirmed: bool = False
    """
    Whether the owner chose the value.
    """

    changed_at: AwareDatetime | None = None
    """
    When they chose it, ``None`` when nothing says.
    """

    former: Annotated[FormerSetting | None, UNSET_LEFT_OUT] = None
    """
    What holds again once the answer it was made from is undone, ``None`` when no file
    said anything before.
    """

    @property
    def distinguishing_name(self) -> str:
        return self.identifier.value

    @classproperty
    def known_identifier(cls) -> SettingIdentifier:
        """
        The :attr:`identifier` of every setting of the class.
        """
        return cls.__pydantic_fields__["identifier"].default

    @classproperty
    def recommended_value(cls) -> Value:
        """
        The value that holds until the owner chooses.
        """
        return cls.__pydantic_fields__["value"].default

    @classproperty
    @abstractmethod
    def title(cls) -> str:
        """
        The rule as a question to the owner.
        """

    @classproperty
    @abstractmethod
    def explanation(cls) -> str:
        """
        What the value changes, in plain words.
        """

    @classproperty
    @abstractmethod
    def options(cls) -> tuple[SettingOption[Value], ...]:
        """
        The values the owner is offered, the recommended one among them.
        """

    @classmethod
    def offers(cls, *, value: Any) -> bool:
        """
        :param value: What an answer chose.
        :return: Whether it is one of :attr:`options`.
        """
        return value in [option.value for option in cls.options]

    def is_newer_than(self, *, written: OwnerSetting | None) -> bool:
        """
        :param written: What a file holds of the same rule, ``None`` for nothing.
        :return: Whether this was chosen later, or by the same answer; what nobody dated
            is older than any choice.
        """
        if written is None or written.changed_at is None or self.changed_at is None:
            return True
        if written.page_answer == self.page_answer:
            return self.changed_at >= written.changed_at
        return self.changed_at > written.changed_at

    def in_place_of(self, *, written: OwnerSetting | None) -> OwnerSetting:
        """
        :param written: What a file holds of the same rule, ``None`` for nothing.
        :return: This, remembering what held before the answer it was made from.
        """
        if written is None:
            return self
        if self.page_answer is not None and written.page_answer == self.page_answer:
            return replace(self, former=written.former)
        former = FormerSetting(
            value=written.value,
            confirmed=written.confirmed,
            changed_at=written.changed_at,
        )
        return replace(self, former=former)

    @property
    def before_answer(self) -> OwnerSetting | None:
        """
        The setting as it was before the answer it was made from, ``None`` when no file
        said anything.
        """
        if self.former is None:
            return None
        return type(self)(
            value=self.former.value,
            confirmed=self.former.confirmed,
            changed_at=self.former.changed_at,
        )


# %% each rule


class ShareSetting(OwnerSetting[float], ABC):
    """
    A share of the week one of the policy's weekly targets sets.
    """

    value: Annotated[float, Field(gt=0, le=1)]
    """
    The share, 1 for the whole week.
    """

    @staticmethod
    @abstractmethod
    def target_in(*, policy: PriorityPolicy) -> WeeklyTarget | None:
        """
        :param policy: A policy.
        :return: The target the setting is about, ``None`` when the policy leaves open
            which.
        """

    @classmethod
    @abstractmethod
    def as_planned_by(cls, *, target: WeeklyTarget) -> ShareSetting:
        """
        :param target: The :meth:`target_in` a policy.
        :return: The setting with the policy's own share, not confirmed.
        """

    @abstractmethod
    def set_in(self, *, target: WeeklyTarget) -> WeeklyTarget:
        """
        :param target: The :meth:`target_in` a policy.
        :return: The target with this share in place of its own.
        """

    def applied_to(self, *, policy: PriorityPolicy) -> PriorityPolicy:
        """
        :param policy: A policy.
        :return: The policy with this share, as it is when it leaves open which target
            the setting is about.
        """
        changed = self.target_in(policy=policy)
        return replace(
            policy,
            weekly_targets=tuple(
                self.set_in(target=target) if target == changed else target
                for target in policy.weekly_targets
            ),
        )


class ToolsMostShare(ShareSetting):
    """
    The most of a week's points the owner's own tools take: the policy's one capped
    area.
    """

    identifier: Annotated[
        Literal[SettingIdentifier.TOOLS_MOST_SHARE], Field(alias="id")
    ] = SettingIdentifier.TOOLS_MOST_SHARE
    """
    :attr:`OwnerSetting.identifier`, this one alone.
    """

    value: Annotated[float, Field(gt=0, le=1)] = 0.3
    """
    The most share, 1 for the whole week.
    """

    @classproperty
    def title(cls) -> str:
        return "How much of a week may go to your own tools?"

    @classproperty
    def explanation(cls) -> str:
        return "Once they had that much, no more of them is listed until Monday."

    @classproperty
    def options(cls) -> tuple[SettingOption[float], ...]:
        return tuple(
            SettingOption(value=share, text=f"At most {share:.0%}")
            for share in (0.2, 0.3, 0.4)
        )

    @staticmethod
    def target_in(*, policy: PriorityPolicy) -> WeeklyTarget | None:
        return policy.capped_target

    @classmethod
    def as_planned_by(cls, *, target: WeeklyTarget) -> ToolsMostShare:
        return cls(value=target.most_point_share_of_the_week)

    def set_in(self, *, target: WeeklyTarget) -> WeeklyTarget:
        return replace(target, most_point_share_of_the_week=self.value)


class PhdLeastShare(ShareSetting):
    """
    The least of a week's points the PhD takes: the policy's one area with a least
    share.
    """

    identifier: Annotated[
        Literal[SettingIdentifier.PHD_LEAST_SHARE], Field(alias="id")
    ] = SettingIdentifier.PHD_LEAST_SHARE
    """
    :attr:`OwnerSetting.identifier`, this one alone.
    """

    value: Annotated[float, Field(gt=0, le=1)] = 0.5
    """
    The least share, 1 for the whole week.
    """

    @classproperty
    def title(cls) -> str:
        return "How much of a week should go to your PhD?"

    @classproperty
    def explanation(cls) -> str:
        return "While it has less than that, its useful work comes first."

    @classproperty
    def options(cls) -> tuple[SettingOption[float], ...]:
        return tuple(
            SettingOption(value=share, text=f"At least {share:.0%}")
            for share in (0.4, 0.5, 0.6)
        )

    @staticmethod
    def target_in(*, policy: PriorityPolicy) -> WeeklyTarget | None:
        return policy.leading_target

    @classmethod
    def as_planned_by(cls, *, target: WeeklyTarget) -> PhdLeastShare:
        return cls(value=target.least_point_share_of_the_week)

    def set_in(self, *, target: WeeklyTarget) -> WeeklyTarget:
        return replace(target, least_point_share_of_the_week=self.value)


class ToolsScopeSetting(OwnerSetting[ToolsScope]):
    """
    What counts towards :class:`ToolsMostShare`.
    """

    identifier: Annotated[Literal[SettingIdentifier.TOOLS_SCOPE], Field(alias="id")] = (
        SettingIdentifier.TOOLS_SCOPE
    )
    """
    :attr:`OwnerSetting.identifier`, this one alone.
    """

    value: ToolsScope = ToolsScope.ALL_TOOLS
    """
    What counts.
    """

    @classproperty
    def title(cls) -> str:
        return "What counts as your own tools?"

    @classproperty
    def explanation(cls) -> str:
        return "Each piece of work counts once, for one area."

    @classproperty
    def options(cls) -> tuple[SettingOption[ToolsScope], ...]:
        return (
            SettingOption(
                value=ToolsScope.ALL_TOOLS,
                text="All of it, unless someone else needs that piece",
            ),
            SettingOption(
                value=ToolsScope.HALF, text="Half as your tools, half as startup work"
            ),
            SettingOption(
                value=ToolsScope.STARTUP,
                text="Startup work is separate and has no limit",
            ),
        )


class PhdScopeSetting(OwnerSetting[PhdScope]):
    """
    What counts towards :class:`PhdLeastShare`.
    """

    identifier: Annotated[Literal[SettingIdentifier.PHD_SCOPE], Field(alias="id")] = (
        SettingIdentifier.PHD_SCOPE
    )
    """
    :attr:`OwnerSetting.identifier`, this one alone.
    """

    value: PhdScope = PhdScope.NEEDED
    """
    What counts.
    """

    @classproperty
    def title(cls) -> str:
        return "What counts as work for your PhD?"

    @classproperty
    def explanation(cls) -> str:
        return (
            "The rest of your research code is counted beside it. Until it is written "
            "down which work serves the problem, the area judged for each piece decides."
        )

    @classproperty
    def options(cls) -> tuple[SettingOption[PhdScope], ...]:
        return (
            SettingOption(
                value=PhdScope.NEEDED,
                text="Only what serves the problem it solves",
            ),
            SettingOption(value=PhdScope.ALL, text="All of your research code"),
            SettingOption(
                value=PhdScope.WRITING,
                text="At least half of it must be reading, writing or experiments",
            ),
        )


class EntriesADay(OwnerSetting[int]):
    """
    The most tasks a day's list holds.
    """

    identifier: Annotated[
        Literal[SettingIdentifier.ENTRIES_A_DAY], Field(alias="id")
    ] = SettingIdentifier.ENTRIES_A_DAY
    """
    :attr:`OwnerSetting.identifier`, this one alone.
    """

    value: pydantic.PositiveInt = 5
    """
    The most entries, a question not counted.
    """

    @classproperty
    def title(cls) -> str:
        return "How long should the list be?"

    @classproperty
    def explanation(cls) -> str:
        return "A question about work nobody judged may come on top."

    @classproperty
    def options(cls) -> tuple[SettingOption[int], ...]:
        return tuple(
            SettingOption(value=count, text=f"At most {count} entries")
            for count in (3, 5, 7)
        )


class SnoozeDays(OwnerSetting[int]):
    """
    For how many days work leaves the list when it is put off without a date.
    """

    identifier: Annotated[Literal[SettingIdentifier.SNOOZE_DAYS], Field(alias="id")] = (
        SettingIdentifier.SNOOZE_DAYS
    )
    """
    :attr:`OwnerSetting.identifier`, this one alone.
    """

    value: pydantic.PositiveInt = 7
    """
    Days until the work may come back.
    """

    @classproperty
    def title(cls) -> str:
        return "How long does “Not now” last when you give no date?"

    @classproperty
    def explanation(cls) -> str:
        return "After that the entry may come back."

    @classproperty
    def options(cls) -> tuple[SettingOption[int], ...]:
        return tuple(
            SettingOption(value=days, text=f"{days} days") for days in (3, 7, 14)
        )


class NewWorkSetting(OwnerSetting[NewWorkRule]):
    """
    When the list may offer a new idea.
    """

    identifier: Annotated[Literal[SettingIdentifier.NEW_WORK], Field(alias="id")] = (
        SettingIdentifier.NEW_WORK
    )
    """
    :attr:`OwnerSetting.identifier`, this one alone.
    """

    value: NewWorkRule = NewWorkRule.ONE_OUT_ONE_IN
    """
    The rule that holds.
    """

    @classproperty
    def title(cls) -> str:
        return "When may the list offer a new idea?"

    @classproperty
    def explanation(cls) -> str:
        return (
            "Goals and half-finished work come first either way. Ideas are kept, however "
            "old they are."
        )

    @classproperty
    def options(cls) -> tuple[SettingOption[NewWorkRule], ...]:
        return (
            SettingOption(
                value=NewWorkRule.ONE_OUT_ONE_IN,
                text="One for each piece brought to an end",
            ),
            SettingOption(
                value=NewWorkRule.GOALS_ONLY,
                text="Never, only what I aim at or began",
            ),
            SettingOption(
                value=NewWorkRule.FREE, text="Whenever it helps more than the rest"
            ),
        )


class ShareCountsSetting(OwnerSetting[ShareCounts]):
    """
    What the shares of a week are made of.
    """

    identifier: Annotated[
        Literal[SettingIdentifier.SHARE_COUNTS], Field(alias="id")
    ] = SettingIdentifier.SHARE_COUNTS
    """
    :attr:`OwnerSetting.identifier`, this one alone.
    """

    value: ShareCounts = ShareCounts.MY_TIME
    """
    What counts.
    """

    @classproperty
    def title(cls) -> str:
        return "What fills the shares of a week?"

    @classproperty
    def explanation(cls) -> str:
        return (
            "Both numbers are shown. Only the one you choose decides when a limit is "
            "reached."
        )

    @classproperty
    def options(cls) -> tuple[SettingOption[ShareCounts], ...]:
        return (
            SettingOption(
                value=ShareCounts.MY_TIME,
                text="What I did myself: work done here, reviews, notes, papers",
            ),
            SettingOption(
                value=ShareCounts.LANDED_WORK,
                text="Everything merged, also what sessions finished alone",
            ),
        )


class PaperExperimentsSetting(OwnerSetting[PaperExperimentsArea]):
    """
    What experiments for a paper that was sent in already count towards.
    """

    identifier: Annotated[
        Literal[SettingIdentifier.PAPER_EXPERIMENTS], Field(alias="id")
    ] = SettingIdentifier.PAPER_EXPERIMENTS
    """
    :attr:`OwnerSetting.identifier`, this one alone.
    """

    value: PaperExperimentsArea = PaperExperimentsArea.PHD
    """
    Which area they count for.
    """

    @classproperty
    def title(cls) -> str:
        return "What do experiments for a paper you sent in already count for?"

    @classproperty
    def explanation(cls) -> str:
        return (
            "It is about pull requests with experiments that no plan gives an area. "
            "They fill the share you choose when you work on them or they are merged."
        )

    @classproperty
    def options(cls) -> tuple[SettingOption[PaperExperimentsArea], ...]:
        return (
            SettingOption(value=PaperExperimentsArea.PHD, text="Your PhD"),
            SettingOption(
                value=PaperExperimentsArea.RESEARCH_SOFTWARE, text="Research software"
            ),
        )


type AnyOwnerSetting = Annotated[
    ToolsMostShare
    | PhdLeastShare
    | ToolsScopeSetting
    | PhdScopeSetting
    | EntriesADay
    | SnoozeDays
    | NewWorkSetting
    | ShareCountsSetting
    | PaperExperimentsSetting,
    Field(discriminator="identifier"),
]
"""
Every setting, told apart by its :attr:`OwnerSetting.identifier`.
"""


# %% the file


class OwnerSettings(
    PrivateInputs, config=ConfigDict(title=PrivateInputFile.SETTINGS.name)
):
    """
    The settings written down so far.
    """

    settings: Annotated[
        tuple[AnyOwnerSetting, ...],
        AfterValidator(NamedPolicyEntry.refuse_repeated_names),
    ] = ()
    """
    Each setting at most once; the recommended value holds for one that is missing.
    """

    priority_issue_authors: Annotated[
        tuple[Annotated[GitHubAccount, AccountLogin()], ...],
        Field(exclude_if=lambda accounts: not accounts),
    ] = ()
    """
    The accounts whose open issues go first on the list while they wait for the owner.
    """

    @classproperty
    def every_kind(cls) -> tuple[type[OwnerSetting], ...]:
        """
        Each setting there is, in the order the owner is shown them.
        """
        return (
            PhdLeastShare,
            PhdScopeSetting,
            PaperExperimentsSetting,
            ToolsMostShare,
            ToolsScopeSetting,
            ShareCountsSetting,
            EntriesADay,
            SnoozeDays,
            NewWorkSetting,
        )

    def written[Setting: OwnerSetting](self, *, kind: type[Setting]) -> Setting | None:
        """
        :param kind: One of :attr:`every_kind`.
        :return: The setting as the file holds it, ``None`` when it does not.
        """
        return next(
            (setting for setting in self.settings if isinstance(setting, kind)), None
        )

    def in_effect[Setting: OwnerSetting](self, *, kind: type[Setting]) -> Setting:
        """
        :param kind: One of :attr:`every_kind`.
        :return: The setting as the file holds it, else the recommended one.
        """
        return self.written(kind=kind) or kind()

    def in_effect_under(self, *, policy: PriorityPolicy) -> tuple[OwnerSetting, ...]:
        """
        :param policy: The policy, whose own share holds while the file names none.
        :return: Each setting there is with the value the list is made by.
        """
        return tuple(
            self.written(kind=kind) or self.default_under(kind=kind, policy=policy)
            for kind in self.every_kind
        )

    @staticmethod
    def default_under(
        *, kind: type[OwnerSetting], policy: PriorityPolicy
    ) -> OwnerSetting:
        """
        :param kind: A setting the file does not hold.
        :param policy: The policy.
        :return: The setting with the policy's share where the policy sets it, else the
            recommended one.
        """
        target = (
            kind.target_in(policy=policy) if issubclass(kind, ShareSetting) else None
        )
        return kind() if target is None else kind.as_planned_by(target=target)

    def applied_to(self, *, policy: PriorityPolicy) -> PriorityPolicy:
        """
        :param policy: The policy as its file has it.
        :raises pydantic.ValidationError: If a share breaks a rule of the policy.
        :return: The policy with each share the file holds in place of its own.
        """
        for setting in self._shares:
            policy = setting.applied_to(policy=policy)
        return policy

    @property
    def _shares(self) -> tuple[ShareSetting, ...]:
        """
        The shares the file holds.
        """
        return tuple(
            setting for setting in self.settings if isinstance(setting, ShareSetting)
        )

    def findings_under(
        self, *, policy: PriorityPolicy
    ) -> tuple[SettingFitsNoTarget, ...]:
        """
        :param policy: The policy as its file has it.
        :return: A finding for each share the policy leaves open the area of.
        """
        return tuple(
            SettingFitsNoTarget(setting_name=setting.distinguishing_name)
            for setting in self._shares
            if setting.target_in(policy=policy) is None
        )

    def with_setting(self, *, changed: OwnerSetting) -> OwnerSettings:
        """
        :param changed: A setting.
        :return: The settings with it in place of an earlier one of its kind.
        """
        return replace(
            self,
            settings=(
                *(
                    setting
                    for setting in self.settings
                    if setting.identifier != changed.identifier
                ),
                changed.in_place_of(written=self.written(kind=type(changed))),
            ),
        )

    def made_from(self, *, answer: PageDocumentPath) -> OwnerSetting | None:
        """
        :param answer: An answer of the page.
        :return: The setting it chose, ``None`` when none here is from it.
        """
        return next(
            (setting for setting in self.settings if setting.page_answer == answer),
            None,
        )

    def without_answers(
        self, *, withdrawn: Container[PageDocumentPath]
    ) -> OwnerSettings:
        """
        :param withdrawn: Answers taken back.
        :return: The settings with what held before each of these.
        """
        return replace(
            self,
            settings=tuple(
                held
                for setting in self.settings
                if (
                    held := (
                        setting.before_answer
                        if setting.page_answer in withdrawn
                        else setting
                    )
                )
                is not None
            ),
        )
