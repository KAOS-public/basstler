"""
The documents of the owner's page that come from their private files alone: the
settings, what was noticed about how they work, and how often each problem was met.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, replace
from typing import Any

from basstler.class_property import classproperty
from basstler.plan_site.daily_page.facts import PageSection
from basstler.plan_site.daily_page.work_links import WorkLinks
from basstler.recommender.counted_needs import NeedSource
from basstler.recommender.owner_settings import (
    OwnerSetting,
    OwnerSettings,
    PhdScope,
    SettingIdentifier,
)
from basstler.recommender.page_document import PageCollection, PageDocumentPath
from basstler.recommender.page_documents import (
    NeedCountDocument,
    OfferedValue,
    SettingDocument,
    WeeklyFindingDocument,
)
from basstler.recommender.private_inputs import (
    PAGE_PROBLEM_PREFIX,
    NeedStrength,
    Problem,
)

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
                    links=finding.links,
                ),
            )
            return


# %% needs


@dataclass(frozen=True, kw_only=True)
class NeedCountsSection(PageSection):
    """
    On how many days each problem was met, the one that stopped work most first and
    before those counted in reviews and chats.
    """

    @classproperty
    def collection(cls) -> PageCollection:
        return PageCollection.NEED_COUNTS

    def made_documents(self) -> Iterator[tuple[PageDocumentPath, NeedCountDocument]]:
        met = sorted(
            self._met_by_source(),
            key=lambda counted: (
                len(counted[1].days_met(strength=NeedStrength.BLOCKED)),
                len(counted[1].days_met()),
                max(counted[1].days_met()),
            ),
            reverse=True,
        )
        for place, (source, problem) in enumerate(met, start=1):
            is_named_for_page = problem.is_from_page or source is not NeedSource.PAGE
            prefix = "" if is_named_for_page else PAGE_PROBLEM_PREFIX
            yield (
                self._path_of(identifier=f"{prefix}{problem.identifier}"),
                self._count_of(problem=problem, source=source, place=place),
            )
        for place, counted in enumerate(
            self.facts.knowledge.counted_needs.needs, start=len(met) + 1
        ):
            yield (
                PageDocumentPath.of_name(
                    collection=self.collection, name=f"{counted.source} {counted.need}"
                ),
                NeedCountDocument(
                    order=place,
                    title=counted.title,
                    source=counted.source,
                    days=counted.day_count,
                    stopped=counted.stopped_count,
                    first_at=counted.first_day,
                    last_at=counted.last_day,
                ),
            )

    def _met_by_source(self) -> Iterator[tuple[NeedSource, Problem]]:
        """
        :return: Each problem that was really met with what one source says of it, twice
            when both the page and a reader of the chats noted it.
        """
        for problem in self.facts.knowledge.problems.problems:
            for source, is_from_page in (
                (NeedSource.PAGE, True),
                (NeedSource.CHATS, False),
            ):
                part = replace(
                    problem,
                    occurrences=tuple(
                        occurrence
                        for occurrence in problem.real_occurrences
                        if (occurrence.page_answer is not None) == is_from_page
                    ),
                )
                if part.occurrences:
                    yield source, part

    def _count_of(
        self, *, problem: Problem, source: NeedSource, place: int
    ) -> NeedCountDocument:
        """
        :param problem: A problem with what one source says of it.
        :param source: That source.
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
            source=source,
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
                WorkLinks(facts=self.facts).named(work=task.work_reference)
                for task in self.facts.tasks
                if task.is_listable
                and any(
                    solved.identifier == problem.identifier
                    for solved in task.solved_problems
                )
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
