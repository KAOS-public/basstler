"""
Tests for json_model.py: reading one model from each shape a payload arrives in.
"""

from __future__ import annotations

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
