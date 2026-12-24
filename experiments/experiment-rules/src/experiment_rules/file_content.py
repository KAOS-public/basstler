"""
Reading the text formats of an experiment's files, a key given twice refused.
"""

from __future__ import annotations

import io
import json
from collections import Counter
from dataclasses import dataclass
from typing import Any, Self

import yaml
from pydantic import Json, TypeAdapter
from yaml.constructor import ConstructorError

from experiment_rules.record import Problem

# %% JSON


@dataclass(frozen=True)
class JSONContent:
    """
    What a JSON text holds.
    """

    value: Any
    """
    The parsed value; ``None`` where the text is broken.
    """

    problems: tuple[Problem, ...]
    """
    Why the text cannot be used.
    """

    @classmethod
    def parse(cls, *, content: bytes, place: str) -> Self:
        """
        :param content: The text.
        :param place: Where it stands.
        """
        if not TypeAdapter(Json).validator.isinstance_python(content):
            return cls(None, (Problem(place, "is not valid JSON"),))
        repeated = []

        def unique_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
            """
            :param pairs: The keys and values of one object.
            """
            counts = Counter(key for key, _ in pairs)
            repeated.extend(key for key, count in counts.items() if count > 1)
            return dict(pairs)

        value = json.loads(content, object_pairs_hook=unique_pairs)
        problems = tuple(Problem(f"{place}: {key}", "stands twice") for key in repeated)
        return cls(None if problems else value, problems)


# %% YAML


class UniqueKeyLoader(yaml.SafeLoader):
    """
    A YAML loader that refuses a key given twice.
    """

    def construct_mapping(self, node: yaml.MappingNode, deep: bool = False) -> dict:
        """
        :raises ConstructorError: If a key stands twice in the mapping.
        """
        seen = set()
        for key, _ in node.value:
            if key.value in seen:
                raise ConstructorError(
                    problem=f"{key.value} stands twice", problem_mark=key.start_mark
                )
            if isinstance(key, yaml.ScalarNode):
                seen.add(key.value)
        return super().construct_mapping(node, deep=deep)


def parse_yaml(*, content: bytes, place: str) -> Any:
    """
    :param content: The text.
    :param place: Where it stands, as an error names it.
    :raises yaml.YAMLError: If the text is broken or gives a key twice.
    """
    stream = io.BytesIO(content)
    stream.name = place
    return yaml.load(stream, Loader=UniqueKeyLoader)
