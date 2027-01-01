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
from typing import Any, Literal, Self

import pydantic
from krrood.patterns.called_positionally import called_positionally
from pydantic import ConfigDict

from basstler.class_property import classproperty
from basstler.json_model import ValidatedJSONModel
from basstler.locations import ProjectLocation
from basstler.plan.difficulty import ItemDifficulty
from basstler.plan.exceptions import (
    ChoicesNotMatchingScaleError,
    ChoicesWithoutValueError,
    DifficultyWithoutChoiceError,
)
from basstler.plan.model_alias import ModelAlias
from basstler.plan.notes_document import NotesDocument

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


# %% scales


class ModelChoiceScale:
    """
    A scale of model choices, one per :class:`ItemDifficulty`, whose ``str`` is the name a
    setting picks it by.
    """

    choices: Mapping[ItemDifficulty, ModelChoice]
    """
    The choice the scale makes for an item of each difficulty.
    """

    label: str
    """
    What a model picker calls the scale.
    """

    def describe(self) -> str:
        """
        :return: The scale's name, then one line per difficulty with the choice it makes.
        """
        return "\n".join(
            [
                f"{self}:",
                *(
                    f"  {difficulty}: {choice.label}"
                    for difficulty, choice in self.choices.items()
                ),
            ]
        )


class ModelScale(ModelChoiceScale, StrEnum):
    """
    The scales basstler ships.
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


@pydantic.dataclasses.dataclass(frozen=True, kw_only=True)
class OwnScale(ModelChoiceScale):
    """
    A scale a person wrote themselves, which holds its table.
    """

    choices: Mapping[ItemDifficulty, ModelChoice]
    """
    The person's model and effort for every difficulty.
    """

    @classproperty
    def name(cls) -> str:
        """
        The name a setting picks the scale by.
        """
        return "own"

    @called_positionally
    @pydantic.field_validator("choices")
    @classmethod
    def refuse_missing_difficulty(
        cls, choices: Mapping[ItemDifficulty, ModelChoice]
    ) -> Mapping[ItemDifficulty, ModelChoice]:
        """
        :param choices: The table as read.
        :raises DifficultyWithoutChoiceError: If a difficulty has no choice, which no
            other choice may stand in for.
        :return: The same table.
        """
        missing = tuple(
            difficulty for difficulty in ItemDifficulty if difficulty not in choices
        )
        if missing:
            raise DifficultyWithoutChoiceError(difficulties=missing)
        return choices

    def __str__(self) -> str:
        """
        :return: The name a setting picks the scale by.
        """
        return self.name

    @property
    def label(self) -> str:
        """
        What tells the scale from the shipped ones, to the person who wrote it.
        """
        return "Yours"


# %% the personal setting


class StoredModelScale(ValidatedJSONModel, config=ConfigDict(extra="forbid")):
    """
    The keys a setting's file spells its scale with.
    """

    scale: ModelScale | Literal["own"] = ModelScale.STANDARD
    """
    The name of the scale.
    """

    choices: Mapping[ItemDifficulty, ModelChoice] | None = None
    """
    The table of an :class:`OwnScale`, ``None`` beside the name of a shipped scale.
    """


class ModelScaleSetting(NotesDocument, config=ConfigDict(arbitrary_types_allowed=True)):
    """
    The scale a person's plan items are recommended on, as their notes branch holds it.
    """

    scale: ModelChoiceScale = ModelScale.STANDARD
    """
    The scale in force; :attr:`ModelScale.STANDARD` until the person picks another.
    """

    @called_positionally
    @pydantic.model_validator(mode="before")
    @classmethod
    def read_stored_scale(cls, data: object) -> object:
        """
        :param data: The setting as its file holds it, or as the program builds it.
        :raises ChoicesWithoutValueError: If ``choices`` is written without a table.
        :raises ChoicesNotMatchingScaleError: If ``choices`` is missing from an own
            scale, or given beside a shipped one.
        :return: The setting's field, holding the scale the file spells.
        """
        if not isinstance(data, dict):
            return data
        if "choices" in data and data["choices"] is None:
            raise ChoicesWithoutValueError()
        stored = StoredModelScale.from_json(data=data)
        own = OwnScale(choices=data["choices"]) if "choices" in data else None
        if (stored.scale == OwnScale.name) != (own is not None):
            raise ChoicesNotMatchingScaleError(own_scale_name=OwnScale.name)
        return {"scale": own or stored.scale}

    def to_json(self) -> dict[str, Any]:
        """
        See :meth:`~basstler.json_model.ValidatedJSONModel.to_json`.

        An own scale is written as its name beside its table.
        """
        if isinstance(self.scale, OwnScale):
            return StoredModelScale(
                scale=self.scale.name, choices=self.scale.choices
            ).to_json()
        return super().to_json()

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
