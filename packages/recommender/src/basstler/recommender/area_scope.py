"""
Which focus areas a piece of work counts for, by what the owner lets count towards their
PhD and their own tools.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field

from basstler.recommender.exceptions import ScopeNotApplied, TooLittleWriting
from basstler.recommender.owner_settings import (
    OwnerSetting,
    OwnerSettings,
    PaperExperimentsArea,
    PaperExperimentsSetting,
    PhdScope,
    PhdScopeSetting,
    ToolsScope,
    ToolsScopeSetting,
)
from basstler.recommender.phd_work import PhdReason
from basstler.recommender.priority_policy import PriorityPolicy
from basstler.recommender.private_inputs import WorkDone
from basstler.recommender.work_task import TaskKind

RESEARCH_AREA_NAME = "research software"
"""
The focus area that holds research work the PhD does not need.
"""

STARTUP_AREA_NAME = ToolsScope.STARTUP.value
"""
The focus area that holds startup work, which the setting names.
"""


@dataclass(frozen=True, kw_only=True)
class AreaScope:
    """
    The rule giving each piece of work the areas it counts for.
    """

    policy: PriorityPolicy
    """
    The policy, whose one area with a least share is the PhD and whose one area with a
    most share is the owner's own tools.
    """

    settings: OwnerSettings
    """
    What the owner chose.
    """

    phd_reasons_by_work_name: Mapping[str, tuple[PhdReason, ...]] = field(
        default_factory=dict
    )
    """
    Why each piece of the PhD's work counts for it, none while nobody said which does.
    """

    paper_experiment_names: frozenset[str] = frozenset()
    """
    The name of each experiment for a paper that was sent in already.
    """

    @property
    def phd_scope(self) -> PhdScope:
        """
        What counts towards the PhD.
        """
        return self.settings.in_effect(kind=PhdScopeSetting).value

    @property
    def tools_scope(self) -> ToolsScope:
        """
        What counts towards the owner's own tools.
        """
        return self.settings.in_effect(kind=ToolsScopeSetting).value

    @property
    def phd_area_name(self) -> str | None:
        """
        The PhD's area, ``None`` when the policy leaves it open.
        """
        target = self.policy.leading_target
        return None if target is None else target.focus_area_name

    @property
    def tools_area_name(self) -> str | None:
        """
        The own tools' area, ``None`` when the policy leaves it open.
        """
        target = self.policy.capped_target
        return None if target is None else target.focus_area_name

    def areas_counted(
        self,
        *,
        judged_area_name: str | None,
        label: str | None,
        work_name: str | None = None,
    ) -> tuple[str, ...]:
        """
        :param judged_area_name: The area the private inputs give, ``None`` without one.
        :param label: The area the plan itself gives, ``None`` without one.
        :param work_name: The work, its name in lower case; ``None`` for some work not
            among :attr:`phd_reasons_by_work_name`.
        :return: The areas the work's points are split between, none when nothing says.
        """
        own_area_name = judged_area_name or label
        is_labelled_phd = label is not None and label == self.phd_area_name
        if self.phd_scope is PhdScope.ALL and is_labelled_phd:
            return (label,)
        if work_name in self.paper_experiment_names:
            return self._areas_of_paper_experiments()
        if self.is_phd_work_named:
            if work_name in self.phd_reasons_by_work_name:
                return (self.phd_area_name,)
            if own_area_name == self.phd_area_name:
                return self._areas_beside_phd(label=label)
        if own_area_name is None:
            return ()
        is_startup_tool = label == STARTUP_AREA_NAME and own_area_name in (
            self.tools_area_name,
            STARTUP_AREA_NAME,
        )
        if not is_startup_tool or self._reason_tools_not_applied is not None:
            return (own_area_name,)
        return {
            ToolsScope.ALL_TOOLS: (own_area_name,),
            ToolsScope.HALF: (self.tools_area_name, STARTUP_AREA_NAME),
            ToolsScope.STARTUP: (STARTUP_AREA_NAME,),
        }[self.tools_scope]

    @property
    def is_phd_work_named(self) -> bool:
        """
        Whether the PhD's work is exactly that of :attr:`phd_reasons_by_work_name`,
        rather than what was judged to be.
        """
        return (
            self.phd_scope is not PhdScope.ALL
            and self.phd_area_name is not None
            and bool(self.phd_reasons_by_work_name)
        )

    def _areas_beside_phd(self, *, label: str | None) -> tuple[str, ...]:
        """
        :param label: The area a plan gives work that was judged to be for the PhD and
            has no reason to.
        :return: The area it counts for instead, none when nothing says.
        """
        if label not in (None, self.phd_area_name):
            return (label,)
        if RESEARCH_AREA_NAME in self.policy.focus_area_names:
            return (RESEARCH_AREA_NAME,)
        return ()

    def _areas_of_paper_experiments(self) -> tuple[str, ...]:
        """
        :return: The area the owner lets experiments for a paper sent in already count
            for, none when the policy lacks it.
        """
        area_name = {
            PaperExperimentsArea.PHD: self.phd_area_name,
            PaperExperimentsArea.RESEARCH_SOFTWARE: RESEARCH_AREA_NAME,
        }[self.settings.in_effect(kind=PaperExperimentsSetting).value]
        return (area_name,) if area_name in self.policy.focus_area_names else ()

    @property
    def _reason_tools_not_applied(self) -> str | None:
        """
        What the policy lacks to tell startup work from the own tools, ``None`` when
        nothing.
        """
        if self.tools_area_name is None:
            return "the policy has not one area alone with a most share"
        if STARTUP_AREA_NAME not in self.policy.focus_area_names:
            return f"the policy has no area {STARTUP_AREA_NAME!r}"
        return None

    # %% findings

    def findings(self, *, is_any_label_known: bool) -> Iterator[ScopeNotApplied]:
        """
        :param is_any_label_known: Whether any plan's own area is known.
        :return: A finding for each scope that cannot be applied.
        """
        no_label = None if is_any_label_known else "the ranking gives no plan's area"
        no_phd_area = (
            "the policy has not one area alone with a least share"
            if self.phd_area_name is None
            else None
        )
        missing_by_scope = {
            PhdScope.ALL: no_phd_area or no_label,
            PhdScope.WRITING: no_phd_area,
            ToolsScope.HALF: self._reason_tools_not_applied or no_label,
            ToolsScope.STARTUP: self._reason_tools_not_applied or no_label,
        }
        settings: tuple[OwnerSetting, ...] = (
            self.settings.in_effect(kind=PhdScopeSetting),
            self.settings.in_effect(kind=ToolsScopeSetting),
        )
        for setting in settings:
            missing = missing_by_scope.get(setting.value)
            if missing is not None:
                yield ScopeNotApplied(
                    setting_name=setting.distinguishing_name,
                    value=setting.value,
                    missing=missing,
                )

    def writing_findings(
        self, *, work_of_the_week: Iterable[WorkDone]
    ) -> Iterator[TooLittleWriting]:
        """
        :param work_of_the_week: The week's work, done and planned.
        :return: That less than half of the PhD's points are reading, writing or
            experiments, when the owner wants half; work of unknown kind is not.
        """
        if self.phd_scope is not PhdScope.WRITING or self.phd_area_name is None:
            return
        phd_work = [
            work
            for work in work_of_the_week
            if work.focus_area_name == self.phd_area_name
        ]
        all_points = sum(work.points for work in phd_work)
        counting_points = sum(
            work.points
            for work in phd_work
            if work.task_kind in (TaskKind.READ, TaskKind.WRITE, TaskKind.EXPERIMENT)
        )
        if counting_points < all_points / 2:
            yield TooLittleWriting(
                focus_area_name=self.phd_area_name,
                counting_points=counting_points,
                all_points=all_points,
            )
