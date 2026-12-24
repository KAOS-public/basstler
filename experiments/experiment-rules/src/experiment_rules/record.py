"""
The base of everything read from an experiment's files, and what a reader is told is
wrong with it.
"""

from __future__ import annotations

import string
from dataclasses import dataclass
from enum import StrEnum
from typing import Annotated, Any, Self, get_type_hints

from pydantic import AfterValidator, ConfigDict, Field, StringConstraints, TypeAdapter
from pydantic.dataclasses import dataclass as pydantic_dataclass

# %% what is wrong


@dataclass(frozen=True)
class Problem:
    """
    One thing that breaks a rule.
    """

    place: str
    """
    The file, and the part of it, to look at.
    """

    explanation: str
    """
    What is missing or wrong there.
    """


# %% texts


class Placeholder(StrEnum):
    """
    What people write where a text is still to come.
    """

    TO_DO = "todo"
    TO_BE_DECIDED = "tbd"
    TO_FIX = "fixme"
    NOT_APPLICABLE = "n/a"


def refuse_placeholder(text: str) -> str:
    """
    :param text: A text of a record.
    :return: The same text.
    :raises ValueError: If the text only stands for one that is still to come.
    """
    words = text.lower().strip(string.punctuation + string.whitespace)
    starts = tuple(f"{placeholder}:" for placeholder in Placeholder)
    says_nothing = not any(character.isalnum() for character in text)
    if says_nothing or words in list(Placeholder) or words.startswith(starts):
        raise ValueError(text)
    return text


Word = Annotated[str, Field(min_length=1, coerce_numbers_to_str=True)]
"""
Any text but an empty one; a number is read as one.
"""

Text = Annotated[
    Word,
    StringConstraints(strip_whitespace=True, min_length=1),
    AfterValidator(refuse_placeholder),
]
"""
A text that says something.
"""


# %% the base


class Record:
    """
    A frozen pydantic dataclass by subclassing alone, whose fields are the keys of one
    object in a file.

    Follows krrood's ``ValidatedDataclass``.
    """

    __pydantic_config__ = ConfigDict(extra="forbid", use_attribute_docstrings=True)
    """
    An unknown key is refused, so a misspelled one is noticed.
    """

    def __init_subclass__(cls, config: ConfigDict | None = None, **kwargs: Any) -> None:
        """
        :param config: Settings added to those of the base.
        :param kwargs: Passed on to the next base.
        """
        super().__init_subclass__(**kwargs)
        cls.__pydantic_config__ = ConfigDict(
            **{**cls.__pydantic_config__, **(config or {})}
        )
        pydantic_dataclass(cls, frozen=True)

    @classmethod
    def from_data(cls, *, data: Any) -> Self:
        """
        :param data: The object read from the file, without shape problems.
        """
        return TypeAdapter(cls).validate_python(data)

    @classmethod
    def further_parts(cls, *, data: dict[str, Any]) -> tuple[str, ...]:
        """
        :param data: What was read from the file.
        :return: The names in it that the record does not have.
        """
        return tuple(sorted(data.keys() - cls.__pydantic_fields__.keys(), key=str))

    @classmethod
    def shape_problems(cls, *, data: Any, place: str) -> tuple[Problem, ...]:
        """
        :param data: What was read from the file.
        :param place: The file.
        :return: One problem for each part that is missing, unknown or malformed.
        """
        if not isinstance(data, dict):
            return (Problem(place, "does not hold named parts"),)
        problems = [
            Problem(f"{place}: {key}", "is not a known part; is it misspelled?")
            for key in cls.further_parts(data=data)
            if cls.__pydantic_config__["extra"] == "forbid"
        ]
        types = get_type_hints(cls, include_extras=True)
        for name, field_info in cls.__pydantic_fields__.items():
            meaning = " ".join((field_info.description or "").split())
            if name not in data:
                if field_info.is_required():
                    problems.append(
                        Problem(f"{place}: {name}", f"is missing. {meaning}")
                    )
                continue
            adapter = TypeAdapter(types[name])
            if not adapter.validator.isinstance_python(data[name]):
                problems.append(
                    Problem(
                        f"{place}: {name}",
                        f"is empty, incomplete or malformed. {meaning}",
                    )
                )
        return tuple(sorted(problems, key=lambda problem: problem.place))
