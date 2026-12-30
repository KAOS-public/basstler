"""
Tests for json_model.py: reading one model from each shape a payload arrives in.
"""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import ConfigDict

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


def test_a_shape_lists_the_keys_it_reads():
    """
    The keys read are the renamed one and the field name kept.
    """
    assert CamelCasedGreeting.read_keys == frozenset({"sender", "text"})


# %% an object that may have another shape


def test_an_object_of_the_shape_is_read_as_if_it_had_to_have_it():
    """
    Asking whether the object fits changes nothing about one that does.
    """
    data = {"sender": "Ada", "text": "hello"}

    greeting = CamelCasedGreeting.from_json_if_valid(data=data)

    assert greeting == CamelCasedGreeting.from_json(data=data)


@pytest.mark.parametrize(
    "data",
    [None, [], "hello", {}, {"sender": "Ada", "text": None}],
    ids=["null", "a list", "a text", "no key", "a null value"],
)
def test_an_object_of_another_shape_is_none(data: Any):
    """
    Nothing is raised for the caller to stop on.
    """
    assert CamelCasedGreeting.from_json_if_valid(data=data) is None
