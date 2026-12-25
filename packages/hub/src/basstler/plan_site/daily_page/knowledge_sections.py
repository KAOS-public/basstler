"""
The documents of the owner's page that come from their private files alone: the
settings, what was noticed about how they work, and how often each problem was met.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from basstler.class_property import classproperty
from basstler.plan_site.daily_page.facts import PageSection
from basstler.recommender.owner_settings import (
    OwnerSetting,
    OwnerSettings,
    PhdScope,
    SettingIdentifier,
)
from basstler.recommender.page_document import PageCollection, PageDocumentPath
from basstler.recommender.page_documents import (
    NamedWork,
    NeedCountDocument,
    OfferedValue,
    SettingDocument,
    WeeklyFindingDocument,
)
from basstler.recommender.private_inputs import NeedStrength, Problem

# %% settings


@dataclass(frozen=True, kw_only=True)
class SettingsSection(PageSection):
    """
    Every setting with the value that holds.
    """

    @classproperty
    def collection(cls) -> PageCollection:
        return PageCollection.SETTINGS

    @property
    def settings(self) -> tuple[OwnerSetting, ...]:
        """
        Each setting as it holds, chosen or not.
        """
        return self.facts.knowledge.settings.in_effect_under(policy=self.facts.policy)

    @property
    def confirmation_note(self) -> str:
        """
        How many settings the owner has not confirmed, empty when they confirmed all.
        """
        kind_count = len(OwnerSettings.every_kind)
        open_count = sum(not setting.confirmed for setting in self.settings)
        if open_count == 0:
            return ""
        return f"{open_count} of {kind_count} settings are not confirmed yet."

    def made_documents(self) -> Iterator[tuple[PageDocumentPath, SettingDocument]]:
        for place, setting in enumerate(self.settings, start=1):
            yield (
                self._path_of(identifier=setting.distinguishing_name),
                SettingDocument(
                    order=place,
                    title=setting.title,
                    text=self._text_of(setting=setting),
                    value=setting.value,
                    options=tuple(
                        OfferedValue(
                            value=option.value,
                            text=option.text,
                            recommended=option.value == setting.recommended_value,
                        )
                        for option in setting.options
                    ),
                    confirmed=setting.confirmed,
                ),
            )

    def _text_of(self, *, setting: OwnerSetting) -> str:
        """
        :param setting: A setting as it holds.
        :return: What it changes, and for the PhD's what the count rests on.
        """
        is_phd_counted_by_need = (
            setting.identifier is SettingIdentifier.PHD_SCOPE
            and setting.value is not PhdScope.ALL
        )
        if not is_phd_counted_by_need:
            return setting.explanation
        knowledge = self.facts.knowledge
        if not knowledge.served_parts.names_any_work:
            return (
                f"{setting.explanation} Nobody wrote down yet which work serves your "
                "PhD's problem, so a judgement of each piece of work counts until then."
            )
        if not knowledge.phd_problem.confirmed:
            return f"{setting.explanation} Your PhD problem is still a draft."
        return setting.explanation


# %% what was noticed


@dataclass(frozen=True, kw_only=True)
class WeeklyFindingsSection(PageSection):
    """
    What was noticed about how the owner works, one new finding a week.
    """

    @classproperty
    def collection(cls) -> PageCollection:
        return PageCollection.FINDINGS

    def kept_documents(self) -> dict[PageDocumentPath, dict[str, Any]]:
        """
        :meth:`PageSection.kept_documents`: every finding shown so far.
        """
        return self.facts.exported_in(collection=self.collection)

    def made_documents(
        self,
    ) -> Iterator[tuple[PageDocumentPath, WeeklyFindingDocument]]:
        shown = self.kept_documents()
        weeks = {
            document.week
            for document in self.facts.documents_in(
                collection=self.collection, kind=WeeklyFindingDocument
            ).values()
        }
        if self.facts.monday in weeks:
            return
        for finding in self.facts.findings.findings:
            path = self._path_of(identifier=finding.identifier)
            if path in shown:
                continue
            yield (
                path,
                WeeklyFindingDocument(
                    week=self.facts.monday,
                    order=1,
                    title=finding.title,
                    text=finding.text,
                    evidence=finding.evidence,
                    basis=finding.basis,
                    confidence=finding.confidence,
                    try_this=finding.try_this,
                ),
            )
            return


# %% needs


@dataclass(frozen=True, kw_only=True)
class NeedCountsSection(PageSection):
    """
    On how many days each problem was met, the one that stopped work most first.
    """

    @classproperty
    def collection(cls) -> PageCollection:
        return PageCollection.NEED_COUNTS

    def made_documents(self) -> Iterator[tuple[PageDocumentPath, NeedCountDocument]]:
        met = [
            problem
            for problem in self.facts.knowledge.problems.problems
            if problem.real_occurrences
        ]
        met.sort(
            key=lambda problem: (
                len(problem.days_met(strength=NeedStrength.BLOCKED)),
                len(problem.days_met()),
                max(problem.days_met()),
            ),
            reverse=True,
        )
        for place, problem in enumerate(met, start=1):
            yield (
                self._path_of(identifier=problem.identifier),
                self._count_of(problem=problem, place=place),
            )

    def _count_of(self, *, problem: Problem, place: int) -> NeedCountDocument:
        """
        :param problem: A problem that was really met.
        :param place: Its place among them.
        :return: How often it was met.

        .. note:: A solution the owner named counts for no work: only a judgement that
            compared work with other ways to solve the problem names it here.
        """
        occurrences = problem.real_occurrences
        days = problem.days_met()
        stopped_days = set(problem.days_met(strength=NeedStrength.BLOCKED))
        helped_days = set(problem.days_met(strength=NeedStrength.WOULD_HAVE_HELPED))
        latest_first = sorted(
            occurrences, key=lambda occurrence: occurrence.day, reverse=True
        )
        return NeedCountDocument(
            order=place,
            title=self._title_of(problem=problem),
            days=len(days),
            stopped=len(stopped_days),
            helped=len(helped_days - stopped_days),
            named_solution=sum(
                occurrence.named_solution is not None for occurrence in occurrences
            ),
            first_at=min(days),
            last_at=max(days),
            words_shown=next(
                (
                    occurrence.words
                    for occurrence in latest_first
                    if occurrence.words is not None
                ),
                None,
            ),
            open_work=tuple(
                NamedWork(
                    title=task.plain_title, url=self.shown_url(url=task.start.url)
                )
                for task in self.facts.tasks
                if problem in task.solved_problems and task.is_listable
            ),
        )

    def _title_of(self, *, problem: Problem) -> str:
        """
        :param problem: A problem.
        :return: The problem, and that it was only met while working on the own tools
            where that is so, since it then says nothing of research.
        """
        tools_target = self.facts.settled_policy.capped_target
        if tools_target is None or not problem.is_met_only_in(
            area_name=tools_target.focus_area_name
        ):
            return problem.statement
        return f"{problem.statement} (only met while working on your own tools)"
