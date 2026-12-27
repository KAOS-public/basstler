"""
Tests for json_model.py: reading one model from each shape a payload arrives in.
"""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ConfigDict, ValidationError

from basstler.json_model import RenamedKeys, ValidatedJSONModel

# %% a shape renaming some keys


class Greeting(ValidatedJSONModel):
    """
    A model whose fields every shape below shares.
    """

    sender_name: str
    """
    Who sent it.
    """

    text: str
    """
    What it says.
    """


class CamelCasedGreeting(
    Greeting,
    config=ConfigDict(alias_generator=RenamedKeys(keys={"sender_name": "sender"})),
):
    """
    A shape that spells one key its own way and the other as the field is named.
    """


def test_a_shape_reads_its_renamed_keys_and_the_rest_by_field_name():
    """
    The renamed field is read under its key, the other under its own name.
    """
    greeting = CamelCasedGreeting.from_json(data={"sender": "Ada", "text": "hello"})

    assert (greeting.sender_name, greeting.text) == ("Ada", "hello")


def test_a_shape_writes_its_renamed_keys():
    """
    The shape writes the keys it reads.
    """
    greeting = CamelCasedGreeting.from_json(data={"sender": "Ada", "text": "hello"})

    assert greeting.to_json() == {"sender": "Ada", "text": "hello"}


def test_a_setting_of_a_shape_comes_before_the_one_it_inherits():
    """
    The base refuses a key it does not know, the shape reads past it.
    """

    class StrictGreeting(Greeting, config=ConfigDict(extra="forbid")):
        """
        A greeting of known keys alone.
        """

    class LenientGreeting(StrictGreeting, config=ConfigDict(extra="ignore")):
        """
        The same with any other key beside them.
        """

    data = {"sender_name": "Ada", "text": "hello", "language": "English"}

    assert LenientGreeting.from_json(data=data).text == "hello"
    with pytest.raises(ValidationError):
        StrictGreeting.from_json(data=data)


def test_a_shape_lists_the_keys_it_reads():
    """
    The keys read are the renamed one and the field name kept.
    """
    assert CamelCasedGreeting.read_keys == frozenset({"sender", "text"})


# %% telling one shape from another


def model_with(**field_types: Any) -> type[ValidatedJSONModel]:
    """
    :param field_types: The type of each field by its name.
    :return: A model of these fields.
    """
    return type("Turn", (ValidatedJSONModel,), {"__annotations__": field_types})


@pytest.mark.parametrize(
    ("turn", "is_same"),
    [
        (model_with(text=str), True),
        (model_with(text=int), False),
        (model_with(text=str, language=str), False),
    ],
    ids=["the same fields", "another type", "another field"],
)
def test_a_shape_digest_changes_with_the_fields_of_a_nested_model(
    turn: type[ValidatedJSONModel], is_same: bool
):
    """
    Two models of the same fields share it.
    """
    before = model_with(turns=tuple[model_with(text=str), ...])

    after = model_with(turns=tuple[turn, ...])

    assert (after.shape_digest == before.shape_digest) is is_same


def test_a_shape_digest_changes_with_a_key():
    """
    A renamed key is read from other data.
    """
    assert CamelCasedGreeting.shape_digest != Greeting.shape_digest


# %% what may not be the object


@pytest.mark.parametrize(
    ("data", "read"),
    [
        (
            {"sender_name": "Ada", "text": "hello"},
            Greeting(sender_name="Ada", text="hello"),
        ),
        ({"sender_name": "Ada"}, None),
        ("hello", None),
        (None, None),
    ],
)
def test_what_is_not_the_object_is_read_as_nothing(data: Any, read: Greeting | None):
    """
    No error is raised for it.
    """
    assert Greeting.from_json_if_valid(data=data) == read
