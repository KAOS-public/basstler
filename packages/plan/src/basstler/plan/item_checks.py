"""
The rules every item of a plan follows, one class per rule.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from basstler.plan.exceptions import (
    InvalidBlockers,
    InvalidDependsOn,
    InvalidExternalDependencies,
    InvalidFocus,
    InvalidSources,
    InvalidWaitsFor,
    ItemServesSeveralAreas,
    MalformedExperiment,
    MissingDifficulty,
    MissingRequiredKey,
    UnknownManifestValue,
    UnknownRecommendedModel,
    UnknownStatus,
    UnknownTrack,
    ValidationProblem,
    VerdictWithoutExperiment,
)
from basstler.plan.dependencies import (
    AwaitedPullRequest,
    DependencyReference,
    ItemReference,
)
from basstler.plan.difficulty import ItemDifficulty
from basstler.plan.model import (
    DueDay,
    ExternalDependency,
    ItemStatus,
    ManifestKey,
    ReferenceSource,
)
from basstler.plan.model_alias import ModelAlias
from basstler.plan.work_classification import WorkKind

if TYPE_CHECKING:
    from basstler.plan.validation import PlanValidator

# %% item checks


@dataclass(frozen=True, kw_only=True)
class ItemCheck(ABC):
    """
    One rule every item of a plan follows; a new rule is a new subclass.
    """

    validator: PlanValidator
    """
    The validation of the plan holding the item.
    """

    @abstractmethod
    def problems(
        self, *, item: dict[str, Any], item_identifier: str
    ) -> list[ValidationProblem]:
        """
        :param item: The item, as loaded.
        :param item_identifier: The item's effective id.
        :return: Every problem the item has under this rule.
        """


@dataclass(frozen=True, kw_only=True)
class TrackCheck(ItemCheck):
    """
    An item's ``track`` names a declared track.
    """

    def problems(
        self, *, item: dict[str, Any], item_identifier: str
    ) -> list[ValidationProblem]:
        track = item.get(ManifestKey.TRACK.key)
        if track in self.validator.track_identifiers:
            return []
        return [UnknownTrack(item_identifier=item_identifier, track=track)]


@dataclass(frozen=True, kw_only=True)
class StatusCheck(ItemCheck):
    """
    An item's ``status`` is one :class:`ItemStatus` accepts.
    """

    def problems(
        self, *, item: dict[str, Any], item_identifier: str
    ) -> list[ValidationProblem]:
        status = item.get(ManifestKey.STATUS.key)
        if status in ItemStatus.accepted_spellings():
            return []
        return [UnknownStatus(item_identifier=item_identifier, status=status)]


@dataclass(frozen=True, kw_only=True)
class DifficultyCheck(ItemCheck):
    """
    A new item has a ``difficulty`` or the model recorded in its place, and any item's
    ``difficulty`` is an :class:`ItemDifficulty`.
    """

    def problems(
        self, *, item: dict[str, Any], item_identifier: str
    ) -> list[ValidationProblem]:
        difficulty = item.get(ManifestKey.DIFFICULTY.key)
        if difficulty in list(ItemDifficulty):
            return []
        if difficulty is not None:
            return [
                UnknownManifestValue(
                    key=ManifestKey.DIFFICULTY,
                    value=difficulty,
                    item_identifier=item_identifier,
                )
            ]
        if item.get(ManifestKey.RECOMMENDED_MODEL.key) is not None:
            return []
        if self.validator.is_new_item(item_identifier=item_identifier):
            return [MissingDifficulty(item_identifier=item_identifier)]
        return []


@dataclass(frozen=True, kw_only=True)
class RecommendedModelCheck(ItemCheck):
    """
    The model an item recorded in place of a difficulty is a :class:`ModelAlias`.
    """

    def problems(
        self, *, item: dict[str, Any], item_identifier: str
    ) -> list[ValidationProblem]:
        recommended_model = item.get(ManifestKey.RECOMMENDED_MODEL.key)
        if recommended_model is None or recommended_model in list(ModelAlias):
            return []
        return [
            UnknownRecommendedModel(
                item_identifier=item_identifier, recommended_model=recommended_model
            )
        ]


@dataclass(frozen=True, kw_only=True)
class KindCheck(ItemCheck):
    """
    An item's ``kind``, when it has one, is an :class:`WorkKind`.
    """

    def problems(
        self, *, item: dict[str, Any], item_identifier: str
    ) -> list[ValidationProblem]:
        kind = item.get(ManifestKey.KIND.key)
        if kind is None or kind in list(WorkKind):
            return []
        return [
            UnknownManifestValue(
                key=ManifestKey.KIND, value=kind, item_identifier=item_identifier
            )
        ]


@dataclass(frozen=True, kw_only=True)
class ItemFocusCheck(ItemCheck):
    """
    An item's ``focus``, when it has one, is the name of one area.
    """

    def problems(
        self, *, item: dict[str, Any], item_identifier: str
    ) -> list[ValidationProblem]:
        focus = item.get(ManifestKey.FOCUS.key)
        if focus is None:
            return []
        if isinstance(focus, list):
            return [
                ItemServesSeveralAreas(item_identifier=item_identifier, areas=focus)
            ]
        if not isinstance(focus, str):
            return [InvalidFocus(value=focus, item_identifier=item_identifier)]
        return []


@dataclass(frozen=True, kw_only=True)
class SizeCheck(ItemCheck):
    """
    An item's ``size``, when it has one, is the name of one size bucket.
    """

    def problems(
        self, *, item: dict[str, Any], item_identifier: str
    ) -> list[ValidationProblem]:
        size = item.get(ManifestKey.SIZE.key)
        if size is None or isinstance(size, str):
            return []
        return [
            UnknownManifestValue(
                key=ManifestKey.SIZE, value=size, item_identifier=item_identifier
            )
        ]


@dataclass(frozen=True, kw_only=True)
class NewItemRequirementCheck(ItemCheck):
    """
    A new item sets every key the configuration's :class:`NewItemRequirement` names.
    """

    def problems(
        self, *, item: dict[str, Any], item_identifier: str
    ) -> list[ValidationProblem]:
        if not self.validator.is_new_item(item_identifier=item_identifier):
            return []
        return [
            MissingRequiredKey(item_identifier=item_identifier, key=requirement.key)
            for requirement in self.validator.configuration.new_item_requirements
            if item.get(requirement.key.key) is None
        ]


@dataclass(frozen=True, kw_only=True)
class DependsOnCheck(ItemCheck):
    """
    An item's ``depends_on`` is a list whose every entry resolves.
    """

    def problems(
        self, *, item: dict[str, Any], item_identifier: str
    ) -> list[ValidationProblem]:
        depends_on = item.get(ManifestKey.DEPENDS_ON.key)
        if depends_on is not None and not isinstance(depends_on, list):
            return [
                InvalidDependsOn(
                    item_identifier=item_identifier, actual_type=type(depends_on)
                )
            ]
        return [
            problem
            for entry in depends_on or []
            if (
                problem := self.validator.dependency_problem(
                    item_identifier=item_identifier, entry=entry
                )
            )
            is not None
        ]


@dataclass(frozen=True, kw_only=True)
class WaitsForCheck(ItemCheck):
    """
    An item's ``waits_for`` is a list of references.

    What they name may have landed and left its plan, so it need not be there.
    """

    def problems(
        self, *, item: dict[str, Any], item_identifier: str
    ) -> list[ValidationProblem]:
        waits_for = item.get(ManifestKey.WAITS_FOR.key)
        if waits_for is not None and not isinstance(waits_for, list):
            return [InvalidWaitsFor(item_identifier=item_identifier, value=waits_for)]
        return [
            InvalidWaitsFor(item_identifier=item_identifier, value=entry)
            for entry in waits_for or []
            if not self.is_reference(entry=entry)
        ]

    @staticmethod
    def is_reference(*, entry: Any) -> bool:
        """
        :param entry: An entry, as loaded.
        :return: Whether it names a pull request, an issue, an item or a plan.
        """
        if not isinstance(entry, str):
            return False
        if entry.startswith("#"):
            return AwaitedPullRequest.from_text(text=entry) is not None
        return DependencyReference.from_text(text=entry).is_well_formed


@dataclass(frozen=True, kw_only=True)
class FoldedIntoCheck(ItemCheck):
    """
    An item's ``folded_into``, when it has one, names one item.
    """

    def problems(
        self, *, item: dict[str, Any], item_identifier: str
    ) -> list[ValidationProblem]:
        successor = item.get(ManifestKey.FOLDED_INTO.key)
        if successor is None:
            return []
        if isinstance(successor, str):
            reference = DependencyReference.from_text(text=successor)
            if isinstance(reference, ItemReference) and reference.is_well_formed:
                return []
        return [
            UnknownManifestValue(
                key=ManifestKey.FOLDED_INTO,
                value=successor,
                item_identifier=item_identifier,
            )
        ]


@dataclass(frozen=True, kw_only=True)
class DueDayCheck(ItemCheck):
    """
    An item's ``due``, when it has one, is a day.
    """

    def problems(
        self, *, item: dict[str, Any], item_identifier: str
    ) -> list[ValidationProblem]:
        return self.due_day_problems(content=item, item_identifier=item_identifier)

    @staticmethod
    def due_day_problems(
        *, content: dict[str, Any], item_identifier: str | None
    ) -> list[ValidationProblem]:
        """
        :param content: An item, a wave or the plan, as loaded.
        :param item_identifier: The item's effective id, ``None`` for another.
        :return: The problem of its day, if it has one.
        """
        wrong_key = DueDay.wrong_key(content=content)
        if wrong_key is None:
            return []
        return [
            UnknownManifestValue(
                key=wrong_key,
                value=content[wrong_key.key],
                item_identifier=item_identifier,
            )
        ]


@dataclass(frozen=True, kw_only=True)
class ExternalDependenciesCheck(ItemCheck):
    """
    An item's ``external_dependencies`` is a list of readable entries.
    """

    def problems(
        self, *, item: dict[str, Any], item_identifier: str
    ) -> list[ValidationProblem]:
        external_dependencies = item.get(ManifestKey.EXTERNAL_DEPENDENCIES.key)
        if external_dependencies is not None and not isinstance(
            external_dependencies, list
        ):
            return [
                InvalidExternalDependencies(
                    item_identifier=item_identifier, actual=external_dependencies
                )
            ]
        return [
            InvalidExternalDependencies(item_identifier=item_identifier, actual=entry)
            for entry in external_dependencies or []
            if not ExternalDependency.is_readable(content=entry)
        ]


@dataclass(frozen=True, kw_only=True)
class BlockersCheck(ItemCheck):
    """
    An item's ``blockers`` is a list.
    """

    def problems(
        self, *, item: dict[str, Any], item_identifier: str
    ) -> list[ValidationProblem]:
        blockers = item.get(ManifestKey.BLOCKERS.key)
        if blockers is None or isinstance(blockers, list):
            return []
        return [
            InvalidBlockers(item_identifier=item_identifier, actual_type=type(blockers))
        ]


@dataclass(frozen=True, kw_only=True)
class SourcesCheck(ItemCheck):
    """
    An item's ``sources`` is a list of readable pages.
    """

    def problems(
        self, *, item: dict[str, Any], item_identifier: str
    ) -> list[ValidationProblem]:
        sources = item.get(ManifestKey.SOURCES.key)
        if sources is not None and not isinstance(sources, list):
            return [InvalidSources(item_identifier=item_identifier, actual=sources)]
        return [
            InvalidSources(item_identifier=item_identifier, actual=entry)
            for entry in sources or []
            if not ReferenceSource.is_readable(content=entry)
        ]


@dataclass(frozen=True, kw_only=True)
class ExperimentCheck(ItemCheck):
    """
    An item's ``experiment``, when it has one, lists the questions it answers.
    """

    def problems(
        self, *, item: dict[str, Any], item_identifier: str
    ) -> list[ValidationProblem]:
        experiment = item.get(ManifestKey.EXPERIMENT.key)
        if experiment is None:
            return []
        problem = MalformedExperiment.from_experiment(
            experiment=experiment, item_identifier=item_identifier
        )
        return [] if problem is None else [problem]


@dataclass(frozen=True, kw_only=True)
class VerdictMarkCheck(ItemCheck):
    """
    An item's ``verdict``, when it has one, is a boolean.
    """

    def problems(
        self, *, item: dict[str, Any], item_identifier: str
    ) -> list[ValidationProblem]:
        verdict = item.get(ManifestKey.VERDICT.key)
        if verdict is None or isinstance(verdict, bool):
            return []
        return [
            UnknownManifestValue(
                key=ManifestKey.VERDICT, value=verdict, item_identifier=item_identifier
            )
        ]


@dataclass(frozen=True, kw_only=True)
class VerdictCheck(ItemCheck):
    """
    A verdict item depends on at least one experiment, unless its saved copy already
    names none: an experiment that landed is removed from its plan and from the verdict.
    """

    def problems(
        self, *, item: dict[str, Any], item_identifier: str
    ) -> list[ValidationProblem]:
        if not self.lacks_experiment(item=item):
            return []
        saved = self.validator.of_saved_copy
        if saved is not None and any(
            VerdictCheck(validator=saved).lacks_experiment(item=saved_item)
            for saved_item in saved.items
            if saved.identifier_of(item=saved_item) == item_identifier
        ):
            return []
        return [VerdictWithoutExperiment(item_identifier=item_identifier)]

    def lacks_experiment(self, *, item: dict[str, Any]) -> bool:
        """
        :param item: An item of the validated plan, as loaded.
        :return: Whether it is a verdict whose ``depends_on`` names no experiment.
        """
        depends_on = item.get(ManifestKey.DEPENDS_ON.key) or []
        return (
            item.get(ManifestKey.VERDICT.key) is True
            and isinstance(depends_on, list)
            and not any(
                self.validator.names_experiment(entry=entry)
                for entry in depends_on
                if isinstance(entry, str)
            )
        )
