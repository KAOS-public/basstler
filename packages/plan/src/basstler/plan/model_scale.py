"""
The scales that turn a plan item's difficulty into the model and effort to work it with,
and the setting that picks a person's scale.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from types import MappingProxyType
from typing import Any, Self

import pydantic
from krrood.patterns.called_positionally import called_positionally
from pydantic import ConfigDict

from basstler.locations import ProjectLocation
from basstler.plan.difficulty import ItemDifficulty
from basstler.plan.exceptions import (
    ChoicesNotMatchingScaleError,
    ChoicesWithoutValueError,
    DifficultyWithoutChoiceError,
)
from basstler.plan.model_alias import ModelAlias
from basstler.plan.notes_document import NotesDocument
from basstler.plan.own_scale import OwnScale

# %% model choices


class EffortLevel(StrEnum):
    """
    A reasoning effort Claude Code runs a model at, from least to most.
    """

    LOW = "low"
    """
    The least reasoning.
    """

    MEDIUM = "medium"
    """
    More reasoning than :attr:`LOW`.
    """

    HIGH = "high"
    """
    More reasoning than :attr:`MEDIUM`.
    """

    EXTRA_HIGH = "xhigh"
    """
    More reasoning than :attr:`HIGH`, at a higher token spend.
    """

    MAXIMUM = "max"
    """
    The most reasoning a model offers.
    """


@dataclass(frozen=True, kw_only=True)
class ModelChoice:
    """
    A model together with the effort it runs at.
    """

    __pydantic_config__ = ConfigDict(extra="forbid")

    model: ModelAlias
    """
    The model.
    """

    effort: EffortLevel
    """
    The effort the model runs at.
    """

    @property
    def label(self) -> str:
        """
        The choice as a model picker shows it.
        """
        return f"{self.model.label} · {self.effort}"

    @staticmethod
    def describe_table(
        *, heading: str, choices: Mapping[ItemDifficulty, ModelChoice]
    ) -> str:
        """
        :param heading: What the table is called.
        :param choices: The choice for each difficulty.
        :return: The heading, then one line per difficulty with its choice.
        """
        return "\n".join(
            [
                f"{heading}:",
                *(
                    f"  {difficulty}: {choice.label}"
                    for difficulty, choice in choices.items()
                ),
            ]
        )


# %% scales


class ModelScale(StrEnum):
    """
    A scale of model choices, one per :class:`ItemDifficulty`, by the name a setting picks
    it by.
    """

    choices: Mapping[ItemDifficulty, ModelChoice]
    """
    The choice the scale makes for an item of each difficulty.
    """

    def __new__(cls, name: str, choices: dict[ItemDifficulty, ModelChoice]) -> Self:
        """
        :param name: The name a setting picks the scale by, the member's value.
        :param choices: The choice it makes for each difficulty.
        """
        member = str.__new__(cls, name)
        member._value_ = name
        member.choices = MappingProxyType(choices)
        return member

    STANDARD = (
        "standard",
        {
            ItemDifficulty.MECHANICAL: ModelChoice(
                model=ModelAlias.HAIKU, effort=EffortLevel.MEDIUM
            ),
            ItemDifficulty.ROUTINE: ModelChoice(
                model=ModelAlias.SONNET, effort=EffortLevel.MEDIUM
            ),
            ItemDifficulty.INTRICATE: ModelChoice(
                model=ModelAlias.SONNET, effort=EffortLevel.HIGH
            ),
            ItemDifficulty.DESIGN: ModelChoice(
                model=ModelAlias.OPUS, effort=EffortLevel.MEDIUM
            ),
            ItemDifficulty.OPEN_ENDED: ModelChoice(
                model=ModelAlias.OPUS, effort=EffortLevel.HIGH
            ),
        },
    )
    """
    From Haiku to Opus: the scale in force until a person picks another.
    """

    MAX = (
        "max",
        {
            ItemDifficulty.MECHANICAL: ModelChoice(
                model=ModelAlias.SONNET, effort=EffortLevel.MEDIUM
            ),
            ItemDifficulty.ROUTINE: ModelChoice(
                model=ModelAlias.OPUS, effort=EffortLevel.MEDIUM
            ),
            ItemDifficulty.INTRICATE: ModelChoice(
                model=ModelAlias.OPUS, effort=EffortLevel.HIGH
            ),
            ItemDifficulty.DESIGN: ModelChoice(
                model=ModelAlias.OPUS, effort=EffortLevel.EXTRA_HIGH
            ),
            ItemDifficulty.OPEN_ENDED: ModelChoice(
                model=ModelAlias.FABLE, effort=EffortLevel.MEDIUM
            ),
        },
    )
    """
    From Sonnet to Fable, for a Claude Max subscription: only open-ended items run on
    Fable, at medium effort.
    """

    @property
    def label(self) -> str:
        """
        The scale's name as a model picker shows it.
        """
        return self.value.capitalize()

    def describe(self) -> str:
        """
        :return: The scale's name, then one line per difficulty with the choice it makes.
        """
        return ModelChoice.describe_table(heading=str(self), choices=self.choices)


# %% the personal setting


class ModelScaleSetting(NotesDocument, config=ConfigDict(extra="forbid")):
    """
    The scale a person's plan items are recommended on, as their notes branch holds it.
    """

    scale: ModelScale | OwnScale = ModelScale.STANDARD
    """
    The scale in force; :attr:`ModelScale.STANDARD` until the person picks another, or
    :attr:`OwnScale.OWN` to choose by :attr:`choices`.
    """

    choices: Mapping[ItemDifficulty, ModelChoice] | None = None
    """
    The person's own model and effort for every difficulty; given exactly when
    :attr:`scale` is :attr:`OwnScale.OWN`.
    """

    @called_positionally
    @pydantic.model_validator(mode="before")
    @classmethod
    def refuse_choices_without_value(cls, data: object) -> object:
        """
        :param data: The setting as read.
        :raises ChoicesWithoutValueError: If ``choices`` is written without a table.
        :return: The same data.
        """
        if isinstance(data, dict) and "choices" in data and data["choices"] is None:
            raise ChoicesWithoutValueError()
        return data

    @called_positionally
    @pydantic.field_validator("choices")
    @classmethod
    def refuse_missing_difficulty(
        cls, choices: Mapping[ItemDifficulty, ModelChoice] | None
    ) -> Mapping[ItemDifficulty, ModelChoice] | None:
        """
        :param choices: The table as read.
        :raises DifficultyWithoutChoiceError: If a difficulty has no choice, which no
            other choice may stand in for.
        :return: The same table.
        """
        if choices is None:
            return None
        missing = tuple(
            difficulty for difficulty in ItemDifficulty if difficulty not in choices
        )
        if missing:
            raise DifficultyWithoutChoiceError(difficulties=missing)
        return choices

    @pydantic.model_validator(mode="after")
    def require_choices_exactly_for_an_own_scale(self) -> Self:
        """
        :raises ChoicesNotMatchingScaleError: If ``choices`` is missing from an own
            scale, or given beside a named one.
        :return: The same setting.
        """
        if (self.scale is OwnScale.OWN) != (self.choices is not None):
            raise ChoicesNotMatchingScaleError()
        return self

    def to_json(self) -> dict[str, Any]:
        """
        See :meth:`~basstler.json_model.ValidatedJSONModel.to_json`.

        A named scale is written without ``choices``, which a reader refuses as empty.
        """
        return {
            key: value for key, value in super().to_json().items() if value is not None
        }

    @property
    def choices_in_force(self) -> Mapping[ItemDifficulty, ModelChoice]:
        """
        The choice for each difficulty: the person's own table, else their scale's.
        """
        if self.choices is None:
            return self.scale.choices
        return self.choices

    def describe(self) -> str:
        """
        :return: The scale or table in force, one line per difficulty with its choice.
        """
        return ModelChoice.describe_table(
            heading=str(self.scale), choices=self.choices_in_force
        )

    @classmethod
    def personal_file_name(cls, *, login: str) -> str:
        """
        :param login: A person's GitHub login.
        :return: The name of the file holding that person's own setting.
        """
        return f"{login}.yaml"

    @classmethod
    def from_plans_directory(cls, *, plans_directory: Path, login: str | None) -> Self:
        """
        :param plans_directory: The notes branch's ``plans`` directory, checked out.
        :param login: The GitHub login of the person whose scale applies, ``None`` when
            it is unknown.
        :return: The person's own setting; the branch's default when they picked none or
            their login is unknown.
        """
        if login is not None:
            personal = (
                plans_directory
                / ProjectLocation.PERSONAL_MODEL_SCALES.name
                / cls.personal_file_name(login=login)
            )
            if personal.exists():
                return cls.from_file(path=personal)
        return cls.from_file(path=plans_directory / ProjectLocation.MODEL_SCALE.name)
